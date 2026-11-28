# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""DocType metadata read straight from the JSON files on disk.

The sample dataset is designed to be checked **without a bench**, and the offline
suite has no ``frappe.get_meta``.  These helpers read the same JSON files the
framework reads, so the checker and the loader always agree on what a field is
called and whether it is required.

Nothing here imports ``frappe``: ``evaluation.experimental_data.coverage`` and the
offline tests use it, and the loader converts real meta objects with
:func:`to_dict` instead.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2]
DOCTYPE_JSON = "*.json"

#: layout fields carry no data and are skipped everywhere
LAYOUT = {"Section Break", "Column Break", "Tab Break", "Fold", "Heading"}

#: fieldtypes whose value is the name of another document
LINK_TYPES = {"Link", "Dynamic Link"}

#: fieldtypes whose value is a list of child rows
TABLE_TYPES = {"Table", "Table MultiSelect"}


@dataclass(frozen=True)
class Field:
	"""One DocType field, reduced to what the dataset needs."""

	fieldname: str
	fieldtype: str
	options: str = ""
	required: bool = False
	unique: bool = False
	default: object = None
	read_only: bool = False
	in_list_view: bool = False
	length: int = 0

	@property
	def is_link(self) -> bool:
		return self.fieldtype in LINK_TYPES

	@property
	def is_table(self) -> bool:
		return self.fieldtype in TABLE_TYPES

	def select_options(self) -> tuple[str, ...]:
		"""The options of a Select field, newestline-separated in the JSON."""
		if self.fieldtype != "Select":
			return ()
		return tuple(option.strip() for option in (self.options or "").split("\n") if option.strip())


@dataclass(frozen=True)
class Meta:
	"""A DocType definition."""

	name: str
	module: str
	fields: tuple[Field, ...]
	istable: bool = False
	issingle: bool = False
	is_submittable: bool = False
	is_tree: bool = False
	autoname: str = ""
	nsm_parent_field: str = ""
	title_field: str = ""

	@property
	def fieldnames(self) -> tuple[str, ...]:
		return tuple(field.fieldname for field in self.fields)

	def get(self, fieldname: str) -> Field | None:
		for field in self.fields:
			if field.fieldname == fieldname:
				return field
		return None

	def child_tables(self) -> dict[str, str]:
		"""``{fieldname: child doctype}`` for every table field."""
		return {field.fieldname: field.options for field in self.fields if field.is_table}

	def link_fields(self) -> dict[str, str]:
		"""``{fieldname: target doctype}`` for every Link field (Dynamic Link maps to ``""``)."""
		return {field.fieldname: field.options for field in self.fields if field.is_link}

	def required_fields(self) -> tuple[str, ...]:
		return tuple(field.fieldname for field in self.fields if field.required)

	def select_fields(self) -> dict[str, tuple[str, ...]]:
		return {
			field.fieldname: field.select_options() for field in self.fields if field.fieldtype == "Select"
		}

	@property
	def is_parent(self) -> bool:
		"""True for DocTypes the dataset has to create documents for."""
		return not self.istable and not self.issingle


def _read_doctype_file(path: Path) -> dict | None:
	try:
		data = json.loads(path.read_text(encoding="utf-8"))
	except (OSError, ValueError):  # pragma: no cover - guard against a corrupt file
		return None
	if not isinstance(data, dict) or data.get("doctype") != "DocType":
		return None
	return data


def build_meta(data: dict, module: str) -> Meta:
	fields = tuple(
		Field(
			fieldname=field["fieldname"],
			fieldtype=field.get("fieldtype") or "Data",
			options=field.get("options") or "",
			required=bool(field.get("reqd")),
			unique=bool(field.get("unique")),
			default=field.get("default"),
			read_only=bool(field.get("read_only")),
			in_list_view=bool(field.get("in_list_view")),
			length=int(field.get("length") or 0),
		)
		for field in data.get("fields", [])
		if field.get("fieldname") and field.get("fieldtype") not in LAYOUT
	)
	return Meta(
		name=data["name"],
		module=module,
		fields=fields,
		istable=bool(data.get("istable")),
		issingle=bool(data.get("issingle")),
		is_submittable=bool(data.get("is_submittable")),
		is_tree=bool(data.get("is_tree")),
		autoname=data.get("autoname") or "",
		nsm_parent_field=data.get("nsm_parent_field") or "",
		title_field=data.get("title_field") or "",
	)


@lru_cache(maxsize=1)
def all_meta() -> dict[str, Meta]:
	"""Every DocType of the app, keyed by name."""
	out: dict[str, Meta] = {}
	for path in sorted(APP_ROOT.glob("evaluation/*/doctype/*/*.json")):
		data = _read_doctype_file(path)
		if not data:
			continue
		# evaluation/<module>/doctype/<doctype>/<doctype>.json
		module = path.parent.parent.parent.name
		meta = build_meta(data, module)
		out[meta.name] = meta
	return out


def get_meta(doctype: str) -> Meta:
	"""Metadata for ``doctype``; raises ``KeyError`` with a readable message."""
	try:
		return all_meta()[doctype]
	except KeyError:  # pragma: no cover - a typo in the dataset
		raise KeyError(f"Unknown DocType {doctype!r}") from None


def docnames() -> list[str]:
	return sorted(all_meta())


def parent_doctypes() -> list[str]:
	"""DocTypes that hold their own table rows (children and singles excluded)."""
	return sorted(meta.name for meta in all_meta().values() if meta.is_parent)


def child_doctypes() -> list[str]:
	return sorted(meta.name for meta in all_meta().values() if meta.istable)


def tree_doctypes() -> list[str]:
	return sorted(meta.name for meta in all_meta().values() if meta.is_tree)


def to_dict(meta_object) -> dict:
	"""Convert a live ``frappe.model.meta.Meta`` into the shape :func:`build_meta` takes.

	The loader checks documents against the *same* metadata the site uses, but the
	checker uses the JSON.  Keeping one conversion point makes a drift obvious.
	"""
	return {
		"name": meta_object.name,
		"istable": meta_object.istable,
		"issingle": meta_object.issingle,
		"is_submittable": meta_object.is_submittable,
		"is_tree": meta_object.is_tree,
		"autoname": meta_object.autoname,
		"nsm_parent_field": meta_object.get("nsm_parent_field") or "",
		"title_field": meta_object.get("title_field") or "",
		"fields": [
			{
				"fieldname": field.fieldname,
				"fieldtype": field.fieldtype,
				"options": field.options,
				"reqd": field.reqd,
				"unique": field.unique,
				"default": field.default,
				"read_only": field.read_only,
				"in_list_view": field.in_list_view,
			}
			for field in meta_object.fields
		],
	}


def derive_match(meta: Meta, record: dict) -> dict | None:
	"""The business key used to decide whether a record already exists.

	* an explicit ``_match`` wins
	* ``autoname = field:foo`` means the docname **is** that field
	* otherwise the first unique field the record sets
	* otherwise the first required ``Data``/``Small Text`` field the record sets

	``None`` means "this record cannot be recognised again", which the coverage
	checker treats as an error so the loader stays idempotent.
	"""
	if record.get("_match"):
		return dict(record["_match"])

	autoname = meta.autoname or ""
	if autoname.startswith("field:"):
		fieldname = autoname.split(":", 1)[1]
		if record.get(fieldname):
			return {fieldname: record[fieldname]}

	for field in meta.fields:
		if field.unique and record.get(field.fieldname):
			return {field.fieldname: record[field.fieldname]}

	for field in meta.fields:
		if field.required and field.fieldtype in ("Data", "Small Text") and record.get(field.fieldname):
			return {field.fieldname: record[field.fieldname]}

	return None
