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


def run_gate(base: Path, counts: str) -> tuple[subprocess.CompletedProcess[str], str]:
    """Run run.sh on a local repo with a stand-in `uv` that reports `counts`; return it and the job summary."""
    env = {"PATH": os.environ["PATH"], "HOME": str(base), "GIT_CONFIG_NOSYSTEM": "1"}
    origin = base / "owner" / "repo.git"
    origin.mkdir(parents=True)
    git = ["git", "-C", str(origin), "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
    for command in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "sample"]):
        _ = subprocess.run([*git, *command], env=env, check=True)
    head = subprocess.run([*git, "rev-parse", "HEAD"], env=env, check=True, capture_output=True, text=True)
    uv = base / ".local" / "bin" / "uv"
    uv.parent.mkdir(parents=True)
    _ = uv.write_text(
        "#!/bin/sh\n"
        'echo {} >"$REPORT/ci-summary.json"\n'
        f"echo '{counts}' >\"$REPORT/counts.txt\"\n"
    )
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


if __name__ == "__main__":
    _ = unittest.main()
