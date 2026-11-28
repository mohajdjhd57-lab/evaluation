# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Row level permissions for the Evaluation app.

The app has three layers of access:

1. **Role permissions** (declared on every DocType) - who may read/write the
   doctype at all.
2. **Evaluation Unit scoping** - a user assigned to one or more Evaluation Units
   only sees records belonging to those units (and their descendants).
3. **Classification gating** - only users with an Intel/Officer role may read
   raw coordinates or un-redacted intel.

All functions below are wired into ``hooks.py`` (``permission_query_conditions``
and ``has_permission``) and can be called directly from controllers.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint

SCOPE_EXEMPT_ROLES = {"System Manager", "Administrator", "Evaluation Manager"}
INTEL_ROLES = {
	"System Manager",
	"Administrator",
	"Evaluation Manager",
	"Evaluation Commander",
	"Evaluation Intel Officer",
}

#: cache key prefix for the resolved unit scope of a user
_SCOPE_CACHE_KEY = "evaluation_unit_scope"
#: bumping this counter invalidates every cached scope at once, which avoids a
#: wildcard delete (redis KEYS is O(n) and disabled on many managed servers)
_SCOPE_EPOCH_KEY = "evaluation_unit_scope_epoch"


# ---------------------------------------------------------------------------
# Scope resolution
# ---------------------------------------------------------------------------
def get_user_units(user: str | None = None) -> list[str]:
	"""Evaluation Units the user may see.

	Resolution order:

	1. ``System Manager`` / ``Evaluation Manager`` -> all units (empty list means
	   "no restriction").
	2. ``Evaluation Unit`` child table on the User document (field
	   ``evaluation_units``) -> explicit assignment.
	3. Fallback: units where the user's linked Personality works.
	"""
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	if roles & SCOPE_EXEMPT_ROLES:
		return []

	cache_key = f"{_SCOPE_CACHE_KEY}:{_scope_epoch()}:{user}"
	cached = frappe.cache.get_value(cache_key)
	if cached is not None:
		return cached

	units: list[str] = []

	# explicit assignment on the user record (custom field, created in setup.py)
	if frappe.db.has_column("User", "evaluation_units"):
		assigned = frappe.db.get_value("User", user, "evaluation_units")
		if assigned:
			units = [u.strip() for u in assigned.split(",") if u.strip()]

	# fallback: the personnel record linked to this user.  ``Personality`` does
	# not ship a ``user`` field today, so the lookup is schema-guarded instead of
	# raising "Unknown column" for every user without an explicit assignment.
	if not units and frappe.db.has_column("Personality", "user"):
		person = frappe.db.get_value("Personality", {"user": user}, "evaluation_unit")
		if person:
			units = [person]

	# expand to descendants so a parent-unit user sees child units too
	expanded: list[str] = []
	for unit in units:
		expanded.append(unit)
		row = frappe.db.get_value("Evaluation Unit", unit, ["lft", "rgt"], as_dict=True)
		if row:
			expanded.extend(
				d.name
				for d in frappe.get_all(
					"Evaluation Unit",
					filters={"lft": (">", row.lft), "rgt": ("<", row.rgt)},
					fields=["name"],
				)
			)

	units = sorted(set(expanded))
	frappe.cache.set_value(cache_key, units, expires_in_sec=3600)
	return units


def _scope_epoch() -> int:
	"""Current cache generation for unit scopes.

	``expires=True`` keeps the value out of ``frappe.local.cache`` (the per-request
	copy of the redis cache).  Without it a bump made inside the same request is
	invisible to the next read, which is exactly what a permission change does.
	"""
	try:
		return cint(frappe.cache.get_value(_SCOPE_EPOCH_KEY, expires=True)) or 1
	except Exception:  # cache unavailable: never block a save because of it
		return 1


def clear_scope_cache(doc=None, method=None):
	"""Drop the cached unit scope of every user.

	Hooked on ``User.on_update``/``after_delete`` and
	``Evaluation Unit.on_update``/``on_trash`` in ``hooks.py`` so a permission
	change takes effect on the next request instead of after an hour.

	The cache key embeds a generation counter, so bumping the counter is enough:
	no wildcard ``KEYS`` scan is needed and old entries simply expire.
	"""
	try:
		frappe.cache.set_value(_SCOPE_EPOCH_KEY, _scope_epoch() + 1, expires_in_sec=60 * 60 * 24 * 30)
	except Exception:
		frappe.logger("evaluation").warning(
			"could not invalidate the unit scope cache", exc_info=True
		)
		frappe.clear_cache()


def _scope_condition(doctype: str, user: str | None = None) -> str | None:
	"""Build a ``tabX.evaluation_unit in (...)`` SQL fragment or ``None``."""
	units = get_user_units(user)
	if not units:
		return None

	if not frappe.db.has_column(doctype, "evaluation_unit"):
		return None

	values = ", ".join(frappe.db.escape(u) for u in units)
	return f"`tab{doctype}`.`evaluation_unit` in ({values})"


# ---------------------------------------------------------------------------
# Permission query conditions (list view / reports)
# ---------------------------------------------------------------------------
#: DocTypes whose rows belong to exactly one Evaluation Unit, mapped to the
#: function name prefix used in ``hooks.py``.  Every entry gets a
#: ``<slug>_query`` (list filtering) and ``has_<slug>_permission`` (single doc).
UNIT_SCOPED: dict[str, str] = {
	"Daily Activities": "daily_activities",
	"Evaluation Score Card": "evaluation_score_card",
	"Casualty Report": "casualty_report",
	"Intel Report": "intel_report",
	"Operation Order": "operation_order",
	"Situation Report": "situation_report",
	"Threat Assessment": "threat_assessment",
	"Enemy Order of Battle": "enemy_order_of_battle",
	"Force Arrangement": "force_arrangement",
	"Personality": "personality",
	"Target": "target",
}


def _make_query_function(doctype: str, slug: str):
	def query(user: str | None = None) -> str:
		return _scope_condition(doctype, user) or ""

	query.__name__ = f"{slug}_query"
	query.__qualname__ = query.__name__
	query.__doc__ = f"permission_query_conditions for {doctype}."
	return query


def _make_has_permission(doctype: str, slug: str):
	def has_permission(doc, ptype=None, user=None, debug=False):
		return _has_unit_access(doctype, getattr(doc, "name", None), user)

	has_permission.__name__ = f"has_{slug}_permission"
	has_permission.__qualname__ = has_permission.__name__
	has_permission.__doc__ = f"has_permission hook for {doctype}."
	return has_permission


for _doctype, _slug in UNIT_SCOPED.items():
	globals()[f"{_slug}_query"] = _make_query_function(_doctype, _slug)
	globals()[f"has_{_slug}_permission"] = _make_has_permission(_doctype, _slug)
del _doctype, _slug


# ---------------------------------------------------------------------------
# has_permission hooks (single document access)
# ---------------------------------------------------------------------------
def _has_unit_access(doctype: str, docname: str | None, user: str | None = None) -> bool | None:
	"""``None`` means "no opinion, fall through to role permissions"."""
	if not docname:
		return None
	units = get_user_units(user)
	if not units:
		return None
	if not frappe.db.has_column(doctype, "evaluation_unit"):
		return None  # doctype is not unit scoped
	unit = frappe.db.get_value(doctype, docname, "evaluation_unit")
	if not unit:
		return None
	return unit in units


def has_activity_permission(doc, ptype=None, user=None, debug=False):
	return _has_unit_access("Daily Activities", getattr(doc, "name", None), user)


def has_intel_permission(doc, ptype=None, user=None, debug=False):
	return _has_unit_access("Intel Report", getattr(doc, "name", None), user)


def has_target_permission(doc, ptype=None, user=None, debug=False):
	return _has_unit_access("Target", getattr(doc, "name", None), user)


# ---------------------------------------------------------------------------
# Classification helpers used by controllers
# ---------------------------------------------------------------------------
def can_view_precise_coordinates(user: str | None = None) -> bool:
	return bool(set(frappe.get_roles(user or frappe.session.user)) & INTEL_ROLES)


def scrub_doc_for_user(doc, user: str | None = None):
	"""Mask sensitive fields in place when the user lacks clearance."""
	if can_view_precise_coordinates(user):
		return doc

	if doc.meta.has_field("latitude"):
		doc.latitude = None
	if doc.meta.has_field("longitude"):
		doc.longitude = None
	if doc.meta.has_field("mgrs"):
		doc.mgrs = None
	return doc


def require_role(*roles: str):
	"""Decorator - raise :class:`frappe.PermissionError` when role is missing."""

	def wrapper(fn):
		def inner(*args, **kwargs):
			if not set(frappe.get_roles()) & set(roles):
				frappe.throw(
					_("You need one of these roles to continue: {0}").format(", ".join(roles)),
					frappe.PermissionError,
				)
			return fn(*args, **kwargs)

		inner.__name__ = fn.__name__
		inner.__doc__ = fn.__doc__
		return inner

	return wrapper


__all__ = [
	"UNIT_SCOPED",
	"get_user_units",
	"clear_scope_cache",
	"can_view_precise_coordinates",
	"scrub_doc_for_user",
	"require_role",
	*[f"{slug}_query" for slug in UNIT_SCOPED.values()],
	*[f"has_{slug}_permission" for slug in UNIT_SCOPED.values()],
]
