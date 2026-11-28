# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Core data: what the app needs to work, and never removes.

Two layers of data exist in this application, and they must not be confused:

**Core data** - this module. The reference tables the doctypes lean on (Division
Size, Military Rank, Target Category, ...) and the desk surfaces built from them.
It ships with the app, is created by ``bench install-app`` / ``bench migrate``
(``after_install`` / ``after_migrate``) and is part of the product: a site without
it is broken, not empty. Nothing in this module deletes anything.

**Experimental data** - :mod:`evaluation.experimental_data`. A few hundred
documents that describe one sector for one month, so every doctype, dropdown and
workflow can be exercised on a fresh site. It is *not* part of the product: it is
loaded on demand, it is removable in one command, and a site without it is
perfectly usable.

The boundary is enforced, not just documented:

* :func:`ensure_core_data` is the only thing that writes core rows, and the
  experimental loader calls it before it writes anything of its own;
* :func:`missing_core` lets a caller refuse to start on a site whose core data is
  absent, instead of quietly creating half of it;
* the experiment layer identifies what it owns by business key, so
  ``delete_experimental_data`` can only ever remove its own documents - see
  :mod:`evaluation.experimental_data.loader`.
"""

from __future__ import annotations

#: DocTypes whose rows are core data: the seeded reference tables. Derived from the
#: seed data itself, so the two lists cannot drift apart.
from evaluation.setup_data import BOOTSTRAP_DOCS as _BOOTSTRAP_DOCS

CORE_DOCTYPES: tuple[str, ...] = tuple(sorted(_BOOTSTRAP_DOCS))

#: the desk surfaces the app builds on install and on every migrate; listed here so
#: "is core data present?" has one answer for both halves of the layer
CORE_SURFACES: tuple[str, ...] = (
	"Workspace",
	"Report",
	"Dashboard Chart",
	"Number Card",
	"Dashboard",
	"Print Format",
	"Notification",
	"Workflow",
	"Role",
)


def is_core_doctype(doctype: str) -> bool:
	"""True when ``doctype`` holds core rows."""
	return doctype in CORE_DOCTYPES


def ensure_core_data() -> dict[str, int]:
	"""Create the reference rows that are missing. Idempotent, never deletes.

	Returns the DocTypes it touched, so a caller can say what it did.
	"""
	from evaluation.setup import seed_reference_data  # noqa: PLC0415

	before = counts()
	seed_reference_data()
	after = counts()
	return {
		doctype: after[doctype] - before.get(doctype, 0)
		for doctype in after
		if after[doctype] != before.get(doctype, 0)
	}


def counts() -> dict[str, int]:
	"""Rows per core DocType on the current site (``{}`` when there is no site)."""
	import frappe  # noqa: PLC0415

	return {doctype: frappe.db.count(doctype) for doctype in CORE_DOCTYPES}


def missing_core() -> list[str]:
	"""Core DocTypes with no rows at all: the site has not been seeded."""
	return [doctype for doctype, count in counts().items() if not count]


def status() -> dict:
	"""A one-call summary of the layer split, for health checks and the CLI."""
	counts_ = counts()
	missing = [doctype for doctype, count in counts_.items() if not count]
	return {
		"core_doctypes": len(CORE_DOCTYPES),
		"core_rows": sum(counts_.values()),
		"missing": missing,
		"ok": not missing,
	}
