#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pyyaml==6.0.3", "defusedxml==0.7.1", "evocaslab-needs==0.1.2"]
#
# [tool.uv]
# exclude-newer = "7 days"
# ///
# pyright: standard
"""Usage: run.sh invokes this after checkout. Child processes never receive the job summary file."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Final, cast
from xml.etree.ElementTree import ParseError

import yaml
from defusedxml import ElementTree

TOOLS: Final = {"just": "rust-just==1.59.0", "prek": "prek==0.6.1"}
MAX_TESTS: Final = 20_000  # per summary; a test case is about 150 bytes, the collector reads at most 8 MB


def setup(hits: dict[str, bool]) -> None:
    manifest = cast(
        "dict[str, list[dict[str, object]]]",
        yaml.load(Path("needs.yaml").read_text(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader)),  # noqa: S506  # a safe loader, the C one when built
    )
    tools = {"just"}
    packages: set[str] = set()
    for need in manifest["needs"]:
        if "ci" not in cast("list[str]", need["contexts"]) or need.get("level") == "optional":
            continue
        if "linux" not in cast("list[str]", need.get("os", ["linux"])):
            continue
        if need["kind"] == "tool":
            tools.add(str(need["name"]))
        packages.update(cast("list[str]", need.get("apt", [])))
    if packages and os.environ["HOST"] == "github-hosted":
        if not all(re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", pkg) for pkg in packages):
            raise ValueError("invalid apt package name")
        _ = subprocess.run(["sudo", "apt-get", "update"], check=True)
        _ = subprocess.run(["sudo", "apt-get", "install", "-y", *sorted(packages)], check=True)
    for tool in sorted(tools.intersection(TOOLS)):
        if not shutil.which(tool):
            install = ["uv", "tool", "install", TOOLS[tool]]
            hits[tool] = subprocess.run([*install, "--offline"], check=False).returncode == 0
            if not hits[tool]:
                _ = subprocess.run(install, check=True)
    repo_setup()
    _ = subprocess.run(["needs", "check", "--context", "ci"], check=True)


def repo_setup() -> None:
    """Run the repo's own CI setup (browsers, pnpm install, extra tools) before the needs check that expects them."""
    if subprocess.run(["just", "--show", "ci-setup"], capture_output=True, check=False).returncode == 0:
        _ = subprocess.run(["just", "ci-setup"], check=True)


def report_counts(report: Path) -> dict[str, int]:
    root = ElementTree.parse(report).getroot()
    if root is None or root.tag not in {"testsuite", "testsuites"}:
        raise ValueError("expected a JUnit testsuite or testsuites root")
    # Parent suites often repeat the counts of their children. Some reporters emit cases only.
    totals: dict[str, int] = dict.fromkeys(("tests", "failures", "errors", "skipped"), 0)
    for suite in root.iter("testsuite"):
        cases = suite.findall("testcase")
        direct = {
            "tests": len(cases),
            "failures": len(suite.findall("testcase/failure")),
            "errors": len(suite.findall("testcase/error")),
            "skipped": len(suite.findall("testcase/skipped")),
        }
        for key, fallback in direct.items():
            count = int(suite.get(key, str(fallback))) if suite.find("testsuite") is None else fallback
            if count < 0:
                raise ValueError("negative JUnit count")
            totals[key] += count
    return totals


def report_tests(report: Path) -> list[dict[str, object]]:
    """Return one entry per test case: suite, classname, name, seconds, status. No messages or output."""
    root = ElementTree.parse(report).getroot()
    tests: list[dict[str, object]] = []
    for suite in root.iter("testsuite") if root is not None else ():
        for case in suite.findall("testcase"):
            tags = {child.tag for child in case}
            status = "pass"
            for tag, name in (("skipped", "skip"), ("flakyFailure", "flaky"), ("failure", "fail"), ("error", "error")):
                status = name if tag in tags else status
            try:
                seconds: float | None = float(case.get("time", ""))
            except ValueError:
                seconds = None
            tests.append(
                {
                    "suite": suite.get("name", "")[:300],
                    "classname": case.get("classname", "")[:300],
                    "name": case.get("name", "")[:300],
                    "seconds": seconds if seconds is not None and 0 <= seconds < float("inf") else None,
                    "status": status,
                }
            )
    return tests


def junit(directory: Path, tests: list[dict[str, object]]) -> tuple[dict[str, int], bool]:
    totals: dict[str, int] = dict.fromkeys(("tests", "failures", "errors", "skipped"), 0)
    valid = True
    for report in directory.rglob("*.xml"):
        try:
            counts = report_counts(report)
            tests.extend(report_tests(report)[: max(0, MAX_TESTS - len(tests))])
        except (OSError, ValueError, ParseError) as error:
            print(error, file=sys.stderr)
            valid = False
            continue
        for key, count in counts.items():
            totals[key] += count
    return totals, valid


def main() -> int:
    report = Path(os.environ["REPORT"])
    directory = report / "junit"
    directory.mkdir(exist_ok=True)
    _ = os.environ.pop("GITHUB_STEP_SUMMARY", None)
    for key in ("GITHUB_OUTPUT", "GITHUB_PATH", "GITHUB_ENV", "GITHUB_STATE"):
        _ = os.environ.pop(key, None)
    os.environ["JUNIT_DIR"] = str(directory)
    options = os.environ.get("PYTEST_ADDOPTS", "")
    output = shlex.quote(str(directory / "pytest.xml"))
    os.environ["PYTEST_ADDOPTS"] = f"{options} --junitxml={output}"
    os.environ["PLAYWRIGHT_JUNIT_OUTPUT_FILE"] = str(directory / "playwright.xml")
    hits: dict[str, bool] = {}
    stages: list[dict[str, object]] = [
        {"name": "bootstrap", "seconds": int(os.environ["BOOTSTRAP_SECONDS"]), "exit_code": 0}
    ]
    status = 0
    for name in ("setup", "q-check"):
        start = time.monotonic()
        try:
            if name == "setup":
                setup(hits)
            else:
                status = subprocess.run(["just", "q-check"], check=False).returncode
        except subprocess.CalledProcessError as error:
            status = error.returncode
        except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as error:
            print(error, file=sys.stderr)
            status = 1
        stages.append({"name": name, "seconds": round(time.monotonic() - start, 3), "exit_code": status})
        if status:
            break
    tests: list[dict[str, object]] = []
    totals, valid = junit(directory, tests)
    failure = stages[-1]["name"] if status else None
    if not valid and not status:
        status = 1
        failure = "junit"
    data = {
        "stages": stages,
        "cache_hits": hits,
        "junit": totals,
        "exit_code": status,
        "failure_class": failure,
        "tests": tests,
    }
    _ = (report / "ci-summary.json").write_text(json.dumps(data) + "\n")
    counts = " ".join(f"{key}={value}" for key, value in totals.items())
    _ = (report / "counts.txt").write_text(f"Gate exit={status} stages={len(stages)} {counts}\n")
    return status


if __name__ == "__main__":
    sys.exit(main())
