# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Read the workflow definitions without importing frappe.

``evaluation/setup_data.py`` is a pure data module (no frappe import), so the
tests can load it directly and assert that the vocabulary used by the code
(priority bands, live states, allowed roles) exists in the shipped workflows.
"""

from __future__ import annotations

import importlib.util
import pathlib
import sys

APP_ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOWS_PATH = APP_ROOT / "evaluation" / "setup_data.py"


def _load():
    spec = importlib.util.spec_from_file_location("evaluation_setup_data_offline", WORKFLOWS_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_DATA = _load()


def workflow_states(doctype: str) -> set[str]:
    """States of the workflow attached to ``doctype``."""
    for workflow in _DATA.WORKFLOWS:
        if workflow["document_type"] == doctype:
            return {state["state"] for state in workflow["states"]}
    raise KeyError(f"no workflow for {doctype!r}")


def workflow_roles() -> set[str]:
    return {row[0] for row in _DATA.DEFAULT_ROLES}


def seed_documents() -> dict:
    return _DATA.BOOTSTRAP_DOCS
