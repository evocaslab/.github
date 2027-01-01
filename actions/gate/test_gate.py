#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pyyaml==6.0.3", "defusedxml==0.7.1"]
#
# [tool.uv]
# exclude-newer = "7 days"
# ///
"""Tests of gate.py (nothing is installed: every child process is mocked)."""

import contextlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import gate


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


if __name__ == "__main__":
    _ = unittest.main()
