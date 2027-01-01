#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pyyaml==6.0.3", "defusedxml==0.7.1"]
#
# [tool.uv]
# exclude-newer = "7 days"
# ///
"""Tests of gate.py and run.sh (no network, nothing is installed)."""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import gate

RUN_SH = Path(__file__).resolve().parent / "run.sh"


class AptNameTest(unittest.TestCase):
    def test_a_name_that_is_not_a_package_never_reaches_apt(self) -> None:
        for name in ("-o=APT::Update::Pre-Invoke::=id", "pkg;bad"):
            needs = f'needs:\n- {{kind: service, name: x, contexts: [ci], apt: ["{name}"]}}\n'
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp):
                _ = Path("needs.yaml").write_text(needs)
                with (
                    mock.patch.dict(os.environ, {"HOST": "github-hosted"}),
                    mock.patch.object(gate.subprocess, "run") as run,
                ):
                    with self.assertRaisesRegex(ValueError, "invalid apt package name"):
                        gate.setup({})
                    run.assert_not_called()


class MainTest(unittest.TestCase):
    def run_main(self, tmp: str, xml: str | None = None) -> tuple[int, str, str]:
        """Run main() in `tmp`, with `xml` as a JUnit report; return the status, failure class and counts line."""
        report = Path(tmp) / "report"
        (report / "junit").mkdir(parents=True)
        if xml is not None:
            _ = (report / "junit" / "report.xml").write_text(xml)
        env = {"REPORT": str(report), "BOOTSTRAP_SECONDS": "0", "HOST": "github-hosted"}
        with mock.patch.dict(os.environ, env), contextlib.chdir(tmp), contextlib.redirect_stderr(io.StringIO()):
            status = gate.main()
        data = json.loads((report / "ci-summary.json").read_text())
        return status, data["failure_class"], (report / "counts.txt").read_text()

    def test_malformed_or_negative_junit_fails_a_passing_gate(self) -> None:
        for xml in ("<testsuite", '<testsuite tests="-1"/>'):
            with (
                self.subTest(xml),
                tempfile.TemporaryDirectory() as tmp,
                mock.patch.object(gate, "setup"),
                mock.patch.object(gate.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)),
            ):
                status, failure, _ = self.run_main(tmp, xml)
                self.assertEqual((status, failure), (1, "junit"))

    def test_invalid_needs_yaml_is_recorded_as_a_setup_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _ = (Path(tmp) / "needs.yaml").write_text("needs: [\n")
            status, failure, counts = self.run_main(tmp)
            self.assertEqual((status, failure), (1, "setup"))
            self.assertTrue(counts.startswith("Gate exit=1 "), counts)


def run_gate(
    base: Path, counts: str | None, extra: dict[str, str] | None = None
) -> tuple[subprocess.CompletedProcess[str], str]:
    """Run run.sh on a local repo with a stand-in `uv` that reports `counts`; return it and the job summary.

    With `counts` None the stand-in writes no `counts.txt`. `extra` overrides the environment of run.sh.
    """
    env = {"PATH": os.environ["PATH"], "HOME": str(base), "GIT_CONFIG_NOSYSTEM": "1"}
    origin = base / "owner" / "repo.git"
    origin.mkdir(parents=True)
    git = ["git", "-C", str(origin), "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
    for command in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "sample"]):
        _ = subprocess.run([*git, *command], env=env, check=True)
    head = subprocess.run([*git, "rev-parse", "HEAD"], env=env, check=True, capture_output=True, text=True)
    uv = base / ".local" / "bin" / "uv"
    uv.parent.mkdir(parents=True)
    report = "" if counts is None else f"echo '{counts}' >\"$REPORT/counts.txt\"\n"
    _ = uv.write_text(f'#!/bin/sh\necho {{}} >"$REPORT/ci-summary.json"\n{report}')
    uv.chmod(0o755)
    workspace = base / "workspace"
    workspace.mkdir()
    summary = base / "summary"
    summary.touch()
    env |= {
        "SENSITIVE": "false",
        "HOST": "github-hosted",
        "TOKEN": "",
        "RUNNER_TEMP": str(base),
        "GITHUB_ACTION_PATH": str(RUN_SH.parent),
        "GITHUB_SERVER_URL": f"file://{base}",
        "GITHUB_REPOSITORY": "owner/repo",
        "GITHUB_SHA": head.stdout.strip(),
        "GITHUB_RUN_ID": "1",
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_STEP_SUMMARY": str(summary),
    }
    env |= extra or {}
    done = subprocess.run(["bash", str(RUN_SH)], cwd=workspace, env=env, check=False, capture_output=True, text=True)
    return done, summary.read_text()


class CountsTest(unittest.TestCase):
    def test_only_a_line_of_counts_leaves_the_report(self) -> None:
        good = "Gate exit=0 stages=2"
        for counts, code in ((good, 0), (f"{good} private text", 1)):
            with self.subTest(counts), tempfile.TemporaryDirectory() as tmp:
                done, summary = run_gate(Path(tmp), counts)
                self.assertEqual(done.returncode, code, done.stderr)
                shown = f"{counts}\n" if code == 0 else ""
                self.assertEqual((done.stdout, summary), (shown, shown))

    def test_a_zero_exit_without_counts_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            done, summary = run_gate(Path(tmp), None)
            self.assertEqual((done.returncode, done.stdout, summary), (1, "", ""), done.stderr)

    def test_a_failed_checkout_is_reported_as_a_bootstrap_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            done, summary = run_gate(base, "Gate exit=0 stages=2", {"GITHUB_SHA": "0" * 40})
            line = f"Gate exit={done.returncode} stages=1\n"
            self.assertNotEqual(done.returncode, 0)
            self.assertEqual((done.stdout, summary), (line, line), done.stderr)
            data = json.loads((base / "gate" / "ci-summary.json").read_text())
            self.assertEqual(data["failure_class"], "bootstrap")


class SensitiveTest(unittest.TestCase):
    def test_sensitive_mode_refuses_a_github_hosted_runner(self) -> None:
        # Two guards refuse this; the stub `mkdir` shows that nothing ran past them.
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            marker = base / "mkdir-ran"
            stub = base / "bin" / "mkdir"
            stub.parent.mkdir()
            _ = stub.write_text(f"#!/bin/sh\n: >'{marker}'\n")
            stub.chmod(0o755)
            extra = {"SENSITIVE": "true", "PATH": f"{stub.parent}:{os.environ['PATH']}"}
            done, summary = run_gate(base, "Gate exit=0 stages=2", extra)
            self.assertEqual((done.returncode, done.stdout, summary), (1, "", ""))
            self.assertFalse(marker.exists())

    def test_sensitive_mode_refuses_self_hosted_without_a_cache_mount(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            marker = base / "mkdir-ran"
            stubs = base / "bin"
            stubs.mkdir()
            for name, script in (("mkdir", f": >'{marker}'"), ("mountpoint", "exit 1")):
                _ = (stubs / name).write_text(f"#!/bin/sh\n{script}\n")
                (stubs / name).chmod(0o755)
            extra = {"SENSITIVE": "true", "HOST": "self-hosted", "PATH": f"{stubs}:{os.environ['PATH']}"}
            done, summary = run_gate(base, "Gate exit=0 stages=2", extra)
            self.assertEqual((done.returncode, done.stdout, summary), (1, "", ""))
            self.assertFalse(marker.exists())


if __name__ == "__main__":
    _ = unittest.main()
