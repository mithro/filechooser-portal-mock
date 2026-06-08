# SPDX-License-Identifier: Apache-2.0
"""Smoke test: the example scripts import cleanly (guards against bit-rot)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


@pytest.mark.parametrize("name", ["dynamic_portal.py", "selenium_load_unpacked.py"])
def test_example_module_imports(name):
    path = EXAMPLES_DIR / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # runs top-level imports/definitions only
    assert callable(module.main)
