# SPDX-License-Identifier: Apache-2.0
"""Tests for the command-line interface and argument handling."""
from __future__ import annotations

import re
import subprocess
import sys

import pytest

from filechooser_portal.cli import build_parser


def _run(*args):
    return subprocess.run(
        [sys.executable, "-m", "filechooser_portal", *args],
        capture_output=True, text=True,
    )


def test_help_runs_without_a_desktop_stack():
    result = _run("--help")
    assert result.returncode == 0
    assert "filechooser-portal" in result.stdout
    assert "FileChooser" in result.stdout


def test_version_reports_package_version():
    result = _run("--version")
    assert result.returncode == 0
    out = result.stdout.strip()
    # Version is derived from git (e.g. "0.1" or "0.1.post3"); don't hard-code it.
    assert re.match(r"filechooser-portal \d+\.\d", out), out


def test_requires_an_answer_mode():
    # A bus is given but no PATH / --cancel / --error -> usage error.
    result = _run("--bus", "unix:path=/nonexistent")
    assert result.returncode == 2
    assert "PATH" in result.stderr or "cancel" in result.stderr


def test_cancel_and_error_are_mutually_exclusive():
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["--cancel", "--error"])


def test_bus_and_isolated_bus_are_mutually_exclusive():
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["--bus", "x", "--isolated-bus", "/tmp/x"])
