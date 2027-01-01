#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Tests of security_scan.py (no network: the scanners themselves prove themselves in every run)."""

import contextlib
import io
import json
import sys
import tarfile
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import security_scan as scan


class AllowTest(unittest.TestCase):
    today = date(2026, 11, 1)

    def problems(self, body: str) -> list[str]:
        return scan.allow_problems(body, self.today)

    def test_dated_and_reasoned_entry_passes(self) -> None:
        body = '[[IgnoredVulns]]\nid = "GHSA-x"\nreason = "not shipped"\nignoreUntil = 2026-12-01\n'
        self.assertEqual(self.problems(body), [])

    def test_expired_far_undated_and_unreasoned_entries_fail(self) -> None:
        for body in (
            '[[IgnoredVulns]]\nid = "a"\nreason = "r"\nignoreUntil = 2026-10-31\n',
            '[[IgnoredVulns]]\nid = "a"\nreason = "r"\nignoreUntil = 2027-06-01\n',
            '[[IgnoredVulns]]\nid = "a"\nreason = "r"\n',
            '[[IgnoredVulns]]\nid = "a"\nignoreUntil = 2026-12-01\n',
            "[[PackageOverrides]]\nignore = true\n",
            "not toml [",
        ):
            self.assertNotEqual(self.problems(body), [], body)

    def test_non_table_ignored_vulns_fail(self) -> None:
        for body in (
            '[IgnoredVulns]\nid = "a"\nreason = "r"\nignoreUntil = 2026-12-01\n',
            'IgnoredVulns = ["GHSA-x"]\n',
            "IgnoredVulns = 1\n",
        ):
            self.assertNotEqual(self.problems(body), [], body)


class InputTest(unittest.TestCase):
    def test_fixture_workflows_are_left_out(self) -> None:
        kept = [".github/workflows/ci.yml", ".github/dependabot.yml", "actions/gate/action.yml", "action.yaml"]
        left = ["tests/golden/x/.github/workflows/ci.yml", "tests/action.yml", ".github/pull_request_template.md"]
        self.assertEqual(scan.workflow_inputs([*kept, *left]), kept)

    def test_lockfiles_are_found_in_any_folder(self) -> None:
        kept = ["requirements.txt", "app/requirements.txt", "web/pnpm-lock.yaml"]
        self.assertEqual(scan.lock_inputs([*kept, "app/requirements.in", "docs/requirements.txt.md"]), kept)


class SarifTest(unittest.TestCase):
    def test_a_secret_result_keeps_no_snippet_author_or_message(self) -> None:
        result = {
            "ruleId": "github-pat",
            "message": {"text": "old"},
            "locations": [{"physicalLocation": {
                "artifactLocation": {"uri": "a.txt"},
                "region": {"startLine": 3, "snippet": {"text": "SNIPPET"}},
            }}],
            "partialFingerprints": {"commitSha": "c" * 40, "email": "EMAIL", "commitMessage": "MESSAGE"},
        }
        doc = {"runs": [{"tool": {"driver": {"rules": [{"id": "github-pat"}]}}, "results": [result]}]}
        scan.strip_secrets(doc)
        text = str(doc)
        for word in ("SNIPPET", "EMAIL", "MESSAGE"):
            self.assertNotIn(word, text)
        self.assertIn("a.txt", text)

    def test_osv_paths_become_relative(self) -> None:
        uri = {"uri": "file:///work/repo/web/package-lock.json"}
        doc = {"runs": [{"results": [{"locations": [{"physicalLocation": {"artifactLocation": uri}}]}]}]}
        scan.relative_paths(doc, Path("/work/repo"))
        self.assertEqual(uri["uri"], "web/package-lock.json")

    def test_known_exploited_is_raised_by_an_alias(self) -> None:
        rules = [{"id": "GHSA-a", "deprecatedIds": ["CVE-1"]}, {"id": "GHSA-b"}]
        results = [{"ruleId": "GHSA-a", "message": {"text": "m"}}, {"ruleId": "GHSA-b", "message": {"text": "m"}}]
        doc = {"runs": [{"tool": {"driver": {"rules": rules}}, "results": results}]}
        self.assertEqual(scan.mark_exploited(doc, {"CVE-1"}), 1)
        self.assertEqual(results[0]["level"], "error")
        self.assertNotIn("level", results[1])

    def test_read_sarif_rejects_malformed_or_incomplete_output(self) -> None:
        for text in ("not json", "{}", '{"runs": []}', '{"runs": [{}]}', "[]"):
            with self.assertRaisesRegex(scan.NotCheckedError, "not SARIF"):
                scan.read_sarif(text)

    def test_load_kev_returns_none_on_network_or_schema_errors(self) -> None:
        with mock.patch.object(scan.urllib.request, "urlopen", side_effect=OSError("offline")):
            self.assertIsNone(scan.load_kev())
        for payload in (b"not json", b"{}", b'{"vulnerabilities":[{}]}', b'{"vulnerabilities":[1]}'):
            with mock.patch.object(scan.urllib.request, "urlopen", return_value=io.BytesIO(payload)):
                self.assertIsNone(scan.load_kev())


class InstallTest(unittest.TestCase):
    def test_install_rejects_non_github_url(self) -> None:
        pin = {"url": "https://example.com/tool", "sha256": "0" * 64, "member": ""}
        with tempfile.TemporaryDirectory() as tmp:
            into = Path(tmp)
            with mock.patch.object(scan.urllib.request, "urlopen") as urlopen:
                with self.assertRaisesRegex(scan.NotCheckedError, "GitHub"):
                    scan.install("tool", pin, into)
            urlopen.assert_not_called()
            self.assertEqual(list(into.iterdir()), [])

    def test_install_rejects_sha256_mismatch(self) -> None:
        pin = {
            "url": "https://github.com/example/tool/releases/download/v1.0.0/tool",
            "sha256": "0" * 64,
            "member": "",
        }
        with tempfile.TemporaryDirectory() as tmp:
            into = Path(tmp)
            with mock.patch.object(scan.urllib.request, "urlopen", return_value=io.BytesIO(b"unexpected")) as urlopen:
                with self.assertRaisesRegex(scan.NotCheckedError, "sha256"):
                    scan.install("tool", pin, into)
            urlopen.assert_called_once_with(pin["url"], timeout=120)
            self.assertEqual(list(into.iterdir()), [])


class ScanTest(unittest.TestCase):
    def test_scan_gitleaks_rejects_shallow_checkout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for result in ((0, "true\n"), (128, "")):
                with mock.patch.object(scan, "command", return_value=result) as cmd:
                    with self.assertRaisesRegex(scan.NotCheckedError, "whole history"):
                        scan.scan_gitleaks(root / "gitleaks", root)
                cmd.assert_called_once_with(["git", "rev-parse", "--is-shallow-repository"], root)

    def test_scan_gitleaks_rejects_nonzero_exit_or_missing_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # exit 2 leaves a valid report behind, so only the exit code can refuse it
            for code, writes in ((2, True), (0, False)):

                def fake_command(
                    cmd: list[str], _cwd: Path, code: int = code, writes: bool = writes
                ) -> tuple[int, str]:
                    if cmd[0] == "git":
                        return 0, "false\n"
                    if writes:
                        _ = Path(cmd[cmd.index("-r") + 1]).write_text('{"runs":[{"results":[]}]}')
                    return code, ""

                with (
                    self.subTest(code=code),
                    mock.patch.object(scan, "command", side_effect=fake_command),
                    self.assertRaisesRegex(scan.NotCheckedError, f"exit {code}"),
                ):
                    scan.scan_gitleaks(root / "gitleaks", root)

    def test_scan_osv_rejects_exit_1_with_empty_results(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (
                mock.patch.object(scan, "tracked", return_value=["requirements.txt"]),
                mock.patch.object(scan, "command", return_value=(1, '{"runs":[{"results":[]}]}')),
            ):
                with self.assertRaisesRegex(scan.NotCheckedError, "exit 1 but no result"):
                    scan.scan_osv(root / "osv-scanner", root, root / "empty.toml")

    def test_write_samples_refuses_when_git_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(scan, "command", return_value=(1, "")):
                with self.assertRaisesRegex(scan.NotCheckedError, "could not build the sample repo"):
                    scan.write_samples(Path(tmp))

    def test_a_tool_that_times_out_is_not_checked(self) -> None:
        expired = scan.subprocess.TimeoutExpired(["git"], 1)
        with mock.patch.object(scan.subprocess, "run", side_effect=expired):
            with self.assertRaisesRegex(scan.NotCheckedError, "timed out"):
                scan.command(["git"], Path.cwd())


class MainTest(unittest.TestCase):
    def test_main_fails_and_skips_sarif_when_scanner_misses_sample(self) -> None:
        for bad_proof in (None, {"runs": [{"results": []}]}):
            with tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                repo = base / "repo"
                repo.mkdir()
                out = base / "out"
                scanned: list[str] = []

                def fake_run(
                    tool: str,
                    _binary: Path,
                    target: Path,
                    _config: Path,
                    *,
                    repo: Path = repo,
                    scanned: list[str] = scanned,
                    missed: scan.Sarif | None = bad_proof,
                ) -> scan.Sarif | None:
                    if target != repo:
                        return missed if tool == "osv-scanner" else {"runs": [{"results": [{"ruleId": "x"}]}]}
                    scanned.append(tool)
                    return None

                stdout = io.StringIO()
                with (
                    mock.patch.object(sys, "argv", ["security_scan.py", "--out", str(out)]),
                    mock.patch.object(scan.Path, "cwd", return_value=repo),
                    mock.patch.object(scan, "write_samples"),
                    mock.patch.object(scan, "install", side_effect=lambda tool, _pin, work: work / tool),
                    mock.patch.object(scan, "run_scanner", side_effect=fake_run),
                    contextlib.redirect_stdout(stdout),
                ):
                    code = scan.main()

                self.assertEqual(code, 1)
                self.assertIn("not checked  osv-scanner  it did not find the known-bad sample", stdout.getvalue())
                self.assertFalse((out / "osv-scanner.sarif").exists())
                self.assertEqual(scanned, ["zizmor", "gitleaks"])
                for tool in ("zizmor", "gitleaks"):
                    sarif = json.loads((out / f"{tool}.sarif").read_text())
                    self.assertEqual(sarif["runs"][0]["automationDetails"], {"id": f"security/{tool}/"})

    def test_main_scans_without_an_allowlist_that_is_not_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "repo"
            repo.mkdir()
            expired = '[[IgnoredVulns]]\nid = "GHSA-x"\nreason = "r"\nignoreUntil = 2020-01-01\n'
            (repo / scan.ALLOW_FILE).write_text(expired)
            configs: list[str] = []

            def fake_run(_tool: str, _binary: Path, target: Path, config: Path) -> scan.Sarif | None:
                if target != repo:
                    return {"runs": [{"results": [{"ruleId": "x"}]}]}
                configs.append(config.name)
                return None

            stdout = io.StringIO()
            with (
                mock.patch.object(sys, "argv", ["security_scan.py", "--out", str(base / "out")]),
                mock.patch.object(scan.Path, "cwd", return_value=repo),
                mock.patch.object(scan, "write_samples"),
                mock.patch.object(scan, "install", side_effect=lambda tool, _pin, work: work / tool),
                mock.patch.object(scan, "run_scanner", side_effect=fake_run),
                contextlib.redirect_stdout(stdout),
            ):
                code = scan.main()

            self.assertEqual(code, 1)
            self.assertIn("not checked  allowlist    osv-scanner.toml: ", stdout.getvalue())
            self.assertEqual(configs, ["empty.toml"] * len(scan.TOOLS))

    def test_main_handles_tool_errors_and_continues_remaining_tools(self) -> None:
        for error, error_name in ((OSError("secret detail"), "OSError"), (tarfile.TarError("corrupt"), "TarError")):
            with tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                repo = base / "repo"
                repo.mkdir()
                out = base / "out"

                def fake_install(
                    tool: str, _pin: dict[str, str], work: Path, *, failure: Exception = error
                ) -> Path:
                    if tool == "osv-scanner":
                        raise failure
                    return work / tool

                def fake_run(
                    tool: str, _binary: Path, target: Path, _config: Path, *, repo: Path = repo
                ) -> scan.Sarif | None:
                    if target != repo:
                        return {"runs": [{"results": [{"ruleId": "x"}]}]}
                    return scan.empty_sarif(tool)

                stdout = io.StringIO()
                with (
                    mock.patch.object(sys, "argv", ["security_scan.py", "--out", str(out)]),
                    mock.patch.object(scan.Path, "cwd", return_value=repo),
                    mock.patch.object(scan, "write_samples"),
                    mock.patch.object(scan, "install", side_effect=fake_install),
                    mock.patch.object(scan, "run_scanner", side_effect=fake_run),
                    contextlib.redirect_stdout(stdout),
                ):
                    code = scan.main()

                output = stdout.getvalue()
                self.assertEqual(code, 1)
                self.assertFalse((out / "osv-scanner.sarif").exists())
                self.assertIn(f"not checked  osv-scanner  {error_name}\n", output)
                self.assertNotIn(str(error), output)
                for tool in ("zizmor", "gitleaks"):
                    self.assertTrue((out / f"{tool}.sarif").exists())


if __name__ == "__main__":
    unittest.main()
