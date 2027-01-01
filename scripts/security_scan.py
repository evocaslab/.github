#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""The scan step of .github/workflows/security.yml: pinned scanners, SARIF out, counts only in the log.

Usage: security_scan.py --out DIR    (in the root of a git checkout with its whole history)

Installs the tools of security-tools.toml (exact version, SHA256 of the download), proves each one on a known-bad
sample, then runs osv-scanner over the tracked lockfiles, zizmor over the workflows and gitleaks over the history.
One SARIF file per tool that ran goes to DIR, for the code scanning page of the repo. A tool that did not run writes
no file (so its open alerts stay) and fails the run. The log never names a finding: tool and count only.
Exit 0 only when every tool proved itself, ran and found nothing.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import secrets
import string
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.parse
import urllib.request
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

PINS = Path(__file__).resolve().with_name("security-tools.toml")
LOCKFILES = frozenset(
    {
        "uv.lock", "pnpm-lock.yaml", "Cargo.lock", "package-lock.json", "yarn.lock", "poetry.lock", "bun.lock",
        "requirements.txt",
    }
)
ALLOW_FILE = "osv-scanner.toml"
MAX_ALLOW_DAYS = 90
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
TOOLS = ("osv-scanner", "zizmor", "gitleaks")
TIMEOUT = 600

Sarif = dict[str, Any]


class NotCheckedError(Exception):
    """A tool did not give a whole answer."""


def command(cmd: list[str], cwd: Path) -> tuple[int, str]:
    """Run a tool and return its exit code and stdout; stderr is dropped so no finding reaches the log."""
    try:
        done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False, timeout=TIMEOUT)
    except subprocess.TimeoutExpired as error:
        raise NotCheckedError("timed out") from error
    return done.returncode, done.stdout


def install(name: str, pin: dict[str, str], into: Path) -> Path:
    if not pin["url"].startswith("https://github.com/"):
        raise NotCheckedError("the pin's url is not a GitHub release")
    with urllib.request.urlopen(pin["url"], timeout=120) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != pin["sha256"]:
        raise NotCheckedError("the download does not match the pinned sha256")
    if pin["member"]:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            extracted = tar.extractfile(pin["member"])
            if extracted is None:
                raise NotCheckedError("the archive has no binary")
            data = extracted.read()
    path = into / name
    path.write_bytes(data)
    path.chmod(0o755)
    return path


def tracked(root: Path) -> list[str]:
    code, out = command(["git", "ls-files", "-z"], root)
    if code:
        raise NotCheckedError("git ls-files failed")
    return [p for p in out.split("\0") if p]


def read_sarif(text: str) -> Sarif:
    try:
        doc = json.loads(text)
        run = doc["runs"][0]
        if not isinstance(run["results"], list):
            raise NotCheckedError("no result list in the SARIF")
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise NotCheckedError("the output is not SARIF") from error
    return doc


def empty_sarif(tool: str) -> Sarif:
    """Return a run with no results: uploading it closes the alerts of files that are gone."""
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{"tool": {"driver": {"name": tool, "rules": []}}, "results": []}],
    }


# --- the three scanners -------------------------------------------------------------------------------------------


def lock_inputs(files: list[str]) -> list[str]:
    """Return the lockfiles, in any folder: the workflow template starts a scan for a nested one too."""
    return [p for p in files if Path(p).name in LOCKFILES]


def scan_osv(binary: Path, root: Path, config: Path) -> Sarif | None:
    locks = lock_inputs(tracked(root))
    if not locks:
        return None
    cmd = [str(binary), "scan", "source", "--format", "sarif", f"--config={config}", "--no-call-analysis=go"]
    for lock in locks:
        cmd += ["-L", lock]
    code, out = command(cmd, root)
    if code == 128:  # no packages in any lockfile
        return None
    if code not in {0, 1}:
        raise NotCheckedError(f"exit {code}")
    doc = read_sarif(out)
    if code == 1 and not doc["runs"][0]["results"]:
        raise NotCheckedError("exit 1 but no result")
    relative_paths(doc, root)
    return doc


def workflow_inputs(files: list[str]) -> list[str]:
    """Return the files GitHub reads in this repo: its workflows, Dependabot config and actions.

    Not every `.github` folder of the tree: test fixtures and templates hold workflows that never run.
    """
    return [
        p
        for p in files
        if p.endswith((".yml", ".yaml"))
        and (
            p.startswith(".github/workflows/")
            or p in {".github/dependabot.yml", ".github/dependabot.yaml"}
            or (Path(p).stem == "action" and (p.count("/") == 0 or p.startswith(("actions/", ".github/actions/"))))
        )
    ]


def scan_zizmor(binary: Path, root: Path) -> Sarif | None:
    inputs = workflow_inputs(tracked(root))
    if not inputs:
        return None
    code, out = command([str(binary), "--format", "sarif", "--no-online-audits", "--no-exit-codes", *inputs], root)
    if code:
        raise NotCheckedError(f"exit {code}")
    return read_sarif(out)


def scan_gitleaks(binary: Path, root: Path) -> Sarif:
    code, out = command(["git", "rev-parse", "--is-shallow-repository"], root)
    if code or out.strip() != "false":
        raise NotCheckedError("the checkout does not have the whole history")
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "gitleaks.sarif"
        cmd = [str(binary), "git", "--redact", "--no-banner", "--exit-code", "0", "-f", "sarif", "-r", str(report), "."]
        code, _ = command(cmd, root)
        if code or not report.exists():
            raise NotCheckedError(f"exit {code}")
        doc = read_sarif(report.read_text())
    strip_secrets(doc)
    return doc


# --- SARIF clean-up -----------------------------------------------------------------------------------------------


def relative_paths(doc: Sarif, root: Path) -> None:
    """Turn osv-scanner's absolute file:// URIs into paths from the repo root, as code scanning needs."""
    prefix = root.resolve().as_posix().rstrip("/") + "/"
    for result in doc["runs"][0]["results"]:
        for location in result.get("locations", []):
            artifact = location.get("physicalLocation", {}).get("artifactLocation", {})
            path = urllib.parse.unquote(artifact.get("uri", "").removeprefix("file://"))
            artifact["uri"] = urllib.parse.quote(path.removeprefix(prefix))


def strip_secrets(doc: Sarif) -> None:
    """Keep file, line, rule and commit of a gitleaks result; drop the snippet, the author and the commit message."""
    for result in doc["runs"][0]["results"]:
        rule = result.get("ruleId", "secret")
        physical = result["locations"][0]["physicalLocation"]
        uri = physical["artifactLocation"]["uri"]
        line = physical.get("region", {}).get("startLine", 1)
        commit = result.get("partialFingerprints", {}).get("commitSha", "")
        key = hashlib.sha256(f"{commit}|{uri}|{rule}|{line}".encode()).hexdigest()[:32]
        for name in set(result) - {"ruleId"}:
            del result[name]
        result["level"] = "error"
        result["message"] = {
            "text": f"{rule}: a secret in {uri}, commit {commit[:12]}. Rotate it first, then clean the history."
        }
        result["locations"] = [{"physicalLocation": {"artifactLocation": {"uri": uri}, "region": {"startLine": line}}}]
        result["partialFingerprints"] = {"primaryLocationLineHash": key}
    for item in doc["runs"][0]["tool"]["driver"].get("rules", []):
        item.setdefault("properties", {})["security-severity"] = "9.0"


def load_kev() -> set[str] | None:
    try:
        with urllib.request.urlopen(KEV_URL, timeout=60) as response:
            ids = {v["cveID"] for v in json.load(response)["vulnerabilities"]}
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return ids or None


def mark_exploited(doc: Sarif, kev: set[str]) -> int:
    """Raise the advisories of the CISA KEV catalog to the top of the list; return how many results they are."""
    exploited: set[str] = set()
    for rule in doc["runs"][0]["tool"]["driver"].get("rules", []):
        if kev.intersection((rule.get("id", ""), *rule.get("deprecatedIds", []))):
            exploited.add(rule["id"])
            rule.setdefault("properties", {})["security-severity"] = "10.0"
            text = rule.get("shortDescription", {}).get("text", rule["id"])
            rule["shortDescription"] = {"text": f"Known exploited: {text}"}
    count = 0
    for result in doc["runs"][0]["results"]:
        if result.get("ruleId") in exploited:
            result["level"] = "error"
            result["message"]["text"] = f"Known exploited, fix first. {result['message']['text']}"
            count += 1
    return count


# --- accepted findings --------------------------------------------------------------------------------------------


def allow_problems(text: str, today: date) -> list[str]:
    """Return why the repo's osv-scanner.toml is refused: only dated, reasoned `[[IgnoredVulns]]` entries pass."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return ["not valid TOML"]
    problems = [f"only IgnoredVulns is allowed, not {key}" for key in sorted(set(data) - {"IgnoredVulns"})]
    entries = data.get("IgnoredVulns", [])
    if not isinstance(entries, list):
        problems.append("IgnoredVulns must be [[IgnoredVulns]] tables")
        return problems
    for number, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            problems.append(f"entry {number}: must be a [[IgnoredVulns]] table")
            continue
        until = entry.get("ignoreUntil")
        if isinstance(until, datetime):
            until = until.date()
        if not entry.get("id") or not str(entry.get("reason", "")).strip():
            problems.append(f"entry {number}: needs an id and a reason")
        if not isinstance(until, date):
            problems.append(f"entry {number}: needs ignoreUntil = YYYY-MM-DD")
        elif not today <= until <= today + timedelta(days=MAX_ALLOW_DAYS):
            problems.append(f"entry {number}: ignoreUntil is past or more than {MAX_ALLOW_DAYS} days away")
    return problems


# --- the known-bad samples ----------------------------------------------------------------------------------------


def write_samples(root: Path) -> None:
    """Make a repo that every scanner must flag. The token is random and generated here, so nothing is committed."""
    (root / ".github" / "workflows").mkdir(parents=True)
    (root / ".github" / "workflows" / "bad.yml").write_text(
        "on: pull_request_target\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n"
        '      - run: echo "${{ github.event.pull_request.title }}"\n'
    )
    (root / "app").mkdir()  # not at the root: the scan must find a nested file
    (root / "app" / "requirements.txt").write_text("jinja2==2.4.1\n")
    token = "ghp_" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(36))
    (root / "sample.txt").write_text(f'token = "{token}"\n')
    identity = ["-c", "user.name=selftest", "-c", "user.email=selftest@localhost", "-c", "commit.gpgsign=false"]
    for cmd in (["init", "-q"], ["add", "."], ["commit", "-qm", "sample"]):
        code, _ = command(["git", *identity, *cmd], root)
        if code:
            raise NotCheckedError("could not build the sample repo")


def run_scanner(tool: str, binary: Path, root: Path, config: Path) -> Sarif | None:
    if tool == "osv-scanner":
        return scan_osv(binary, root, config)
    if tool == "zizmor":
        return scan_zizmor(binary, root)
    return scan_gitleaks(binary, root)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    out: Path = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    root = Path.cwd()
    pins = tomllib.loads(PINS.read_text())
    failed = False
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        empty = work / "empty.toml"
        empty.write_text("")
        sample = work / "sample"
        sample.mkdir()
        write_samples(sample)
        config = empty
        allow = root / ALLOW_FILE
        if allow.is_file():
            problems = allow_problems(allow.read_text(), datetime.now(UTC).date())
            for problem in problems:
                print(f"not checked  allowlist    {ALLOW_FILE}: {problem}")
            failed = bool(problems)
            config = empty if problems else allow
        for tool in TOOLS:
            try:
                binary = install(tool, pins[tool], work)
                proof = run_scanner(tool, binary, sample, empty)
                if proof is None or not proof["runs"][0]["results"]:
                    raise NotCheckedError("it did not find the known-bad sample")
                doc = run_scanner(tool, binary, root, config)
            except (NotCheckedError, OSError, tarfile.TarError) as error:
                reason = str(error) if isinstance(error, NotCheckedError) else type(error).__name__
                print(f"not checked  {tool:<12} {reason}")
                failed = True
                continue
            status = "n/a" if doc is None else "ok"
            doc = doc or empty_sarif(tool)
            detail = ""
            count = len(doc["runs"][0]["results"])
            if count:
                status, failed, detail = "FINDINGS", True, f"{count}, see the Security tab"
                if tool == "osv-scanner":
                    kev = load_kev()
                    detail += " (KEV not checked)" if kev is None else f" ({mark_exploited(doc, kev)} known exploited)"
            doc["runs"][0]["automationDetails"] = {"id": f"security/{tool}/"}
            (out / f"{tool}.sarif").write_text(json.dumps(doc))
            print(f"{status:<11}  {tool:<12} {detail}".rstrip())
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
