#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Tests of security_scan.py (no network: the scanners themselves prove themselves in every run)."""

import unittest
from datetime import date
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
