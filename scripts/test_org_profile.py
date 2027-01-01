#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Tests of org_profile.py."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import org_profile

TOOL = {
    "name": "a_tool",
    "title": "A tool",
    "description": "Does <b>this</b> [there](https://x).",
    "repo": "https://github.com/evocaslab/a_tool",
    "guide": "https://docs.evocaslab.com/a_tool/",
    "release": "v1.0.0",
    "release_url": "https://github.com/evocaslab/a_tool/releases/tag/v1.0.0",
    "released_at": "2026-01-02T00:00:00Z",
}


def data(*tools: dict[str, object]) -> dict[str, object]:
    return {"sections": [{"title": "Group", "tools": list(tools)}]}


class ProfileTest(unittest.TestCase):
    def test_hand_written_text_stays_and_a_second_run_changes_nothing(self) -> None:
        readme = f"# Lab\n\nby hand\n\n{org_profile.BEGIN}\nold\n{org_profile.END}\n\nalso by hand\n"
        new = org_profile.replaced(readme, org_profile.block(data(TOOL)))
        self.assertTrue(new.startswith("# Lab\n\nby hand\n\n"))
        self.assertTrue(new.endswith("\n\nalso by hand\n"))
        self.assertNotIn("old", new)
        self.assertEqual(new, org_profile.replaced(new, org_profile.block(data(TOOL))))

    def test_data_cannot_add_markup_or_foreign_links(self) -> None:
        found = org_profile.block(data(TOOL))
        self.assertIn("Does &lt;b&gt;this&lt;/b&gt; \\[there\\](https://x).", found)
        self.assertIn("### Latest releases\n\n- 2026-01-02: [A tool v1.0.0](", found)
        with self.assertRaises(ValueError):
            org_profile.block(data(TOOL | {"repo": "https://example.com/a_tool"}))

    def test_an_empty_source_or_missing_markers_stop(self) -> None:
        with self.assertRaises(ValueError):
            org_profile.block({"sections": []})
        with self.assertRaises(ValueError):
            org_profile.replaced("no markers", "x")

    def test_reversed_or_duplicate_markers_stop(self) -> None:
        begin, end = org_profile.BEGIN, org_profile.END
        cases = {
            "end before begin": f"{end}\nold\n{begin}\n",
            "two begin markers": f"{begin}\n{begin}\nold\n{end}\n",
            "two end markers": f"{begin}\nold\n{end}\n{end}\n",
        }
        for name, readme in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                org_profile.replaced(readme, "x")

    def test_missing_or_none_release_is_skipped(self) -> None:
        without_release = {k: v for k, v in TOOL.items() if k != "release"}
        for tool in (without_release, TOOL | {"release": None}):
            found = org_profile.block(data(tool))
            self.assertNotIn("Latest releases", found)

    def test_main_returns_nonzero_and_leaves_readme_unchanged_on_bad_input(self) -> None:
        original = f"# Lab\n\n{org_profile.BEGIN}\nold\n{org_profile.END}\n"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            readme = root / "README.md"
            readme.write_text(original, encoding="utf-8")
            missing = root / "missing.json"
            bad = root / "tools.json"
            cases: list[tuple[Path, str | None]] = [
                (missing, None),
                (bad, "{not json"),
                (bad, "{}"),
                (bad, "[]"),
            ]
            for source, content in cases:
                if content is not None:
                    source.write_text(content, encoding="utf-8")
                stderr = io.StringIO()
                argv = ["org_profile.py", "--from", str(source), "--readme", str(readme)]
                with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(stderr):
                    code = org_profile.main()
                self.assertEqual(code, 1)
                self.assertIn("org_profile:", stderr.getvalue())
                self.assertEqual(readme.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()
