# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Coordinate normalisation: store extracted coordinates in ``Geolocation``.

The module accepts decimal degrees or an MGRS string, de-duplicates on the
rounded coordinate (about one metre), and keeps every activity that referenced
the same point in ``source_activities``.
"""

from __future__ import annotations

import frappe
from frappe.utils import cstr, flt, nowdate

#: coordinates are stored rounded to this many decimals (1e-5 deg ~ 1.1 m)
COORD_PRECISION = 5

DEFAULT_SYSTEM = "degrees"

#: how many readable name suffixes to try before falling back to a hash
MAX_NAME_ATTEMPTS = 100


def normalize_and_store(
	raw_text: str,
	latitude: float | None = None,
	longitude: float | None = None,
	mgrs: str | None = None,
	source_activity: str | None = None,
	coordinate_system: str = DEFAULT_SYSTEM,
) -> str:
	"""Create (or reuse) a ``Geolocation`` record and return its name.

	A record without coordinates is still created, but flagged ``Unverified`` so
	it shows up in the review centre.
	"""
	lat = _clean_float(latitude)
	lon = _clean_float(longitude)
	mgrs = cstr(mgrs).strip().upper() or None
	raw_text = cstr(raw_text).strip()

	if lat is None and lon is None and not mgrs:
		return _store_text_only(raw_text, source_activity, coordinate_system)

	existing = _find_existing(lat, lon, mgrs)
	if existing:
		_add_source_activity(existing, source_activity)
		return existing

	doc = frappe.new_doc("Geolocation")
	doc.name1 = _make_display_name(raw_text, lat, lon, mgrs)
	doc.raw_text = raw_text
	doc.latitude = lat
	doc.longitude = lon
	doc.mgrs = mgrs
	# no usable coordinates: keep the place name, but do not pretend to have a grid
	doc.coordinate_system = "text"
	doc.source_activity = source_activity
	doc.source_activities = source_activity or ""
	doc.verification_status = "Unverified"
	doc.date = nowdate()
	doc.insert(ignore_permissions=True)
	return doc.name


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _clean_float(value) -> float | None:
	"""Return a rounded float, or None when the value is empty.

	``0`` is a valid coordinate, so it must not be treated as "missing".
	"""
	if value is None or value == "":
		return None
	number = flt(value)
	return round(number, COORD_PRECISION)


def _find_existing(lat: float | None, lon: float | None, mgrs: str | None) -> str | None:
	filters = {}
	if lat is not None and lon is not None:
		filters = {"latitude": lat, "longitude": lon}
	elif mgrs:
		filters = {"mgrs": mgrs}
	if not filters:
		return None
	return frappe.db.get_value("Geolocation", filters, "name")


def _store_text_only(raw_text: str, source_activity: str | None, coordinate_system: str) -> str:
	existing = frappe.db.get_value(
		"Geolocation", {"raw_text": raw_text, "source_activity": source_activity}, "name"
	)
	if existing:
		return existing

	doc = frappe.new_doc("Geolocation")
	doc.name1 = _make_display_name(raw_text, None, None, None)
	doc.raw_text = raw_text
	doc.source_activity = source_activity
	doc.source_activities = source_activity or ""
	# no usable coordinates: keep the place name, but do not pretend to have a grid
	doc.coordinate_system = "text"
	doc.verification_status = "Unverified"
	doc.date = nowdate()
	doc.insert(ignore_permissions=True)
	return doc.name


def _add_source_activity(geolocation: str, source_activity: str | None):
	if not source_activity:
		return
	known = cstr(frappe.db.get_value("Geolocation", geolocation, "source_activities"))
	activities = [value.strip() for value in known.split(",") if value.strip()]
	if source_activity in activities:
		return
	activities.append(source_activity)
	frappe.db.set_value(
		"Geolocation",
		geolocation,
		{"source_activities": ", ".join(activities)},
		update_modified=False,
	)


def _make_display_name(
	raw_text: str, lat: float | None, lon: float | None, mgrs: str | None
) -> str:
	"""Build a unique, human readable name for the record.

	``Geolocation`` is named after ``name1``, so this value has to be unique.
	"""
	if lat is not None and lon is not None:
		label = f"{lat}, {lon}"
	elif mgrs:
		label = mgrs
	else:
		label = raw_text[:100] or "Unmapped location"

	if not frappe.db.exists("Geolocation", label):
		return label

	# keep the label readable but make it unique.  The search is bounded: a
	# background job must never hang because every candidate name happens to be
	# taken (e.g. after a bad import).
	for suffix in range(2, MAX_NAME_ATTEMPTS + 2):
		candidate = f"{label} ({suffix})"
		if not frappe.db.exists("Geolocation", candidate):
			return candidate

	# exhausted the readable range: fall back to a random suffix
	return f"{label} ({frappe.generate_hash(length=6)})"
