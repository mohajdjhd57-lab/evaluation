# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Minimal stand-in for the parts of Frappe that the pure modules touch.

Why this exists
---------------
Running the real test suite needs a bench, MariaDB and Redis. Most of the
business logic in this app - the priority score, the Arabic name matcher, the
coordinate normaliser, the greeting-free helpers - is pure and can be tested in
a plain interpreter. This module installs a tiny ``frappe`` package into
``sys.modules`` so those modules can be imported and exercised anywhere
(developer machine, CI static job, review sandbox), which is what gives the
algorithmic claims of the app actual test evidence.

It is **only** for unit tests. Anything that needs real document semantics
(permissions, workflows, transactions) must be tested on a bench with
``FrappeTestCase``; see ``evaluation/tests``.

Usage::

    from tests.offline.frappe_stub import install
    install()
    from evaluation.targeting.doctype.target import target
"""

from __future__ import annotations

import logging
import sys
import types
from datetime import date, datetime, timedelta

STUB_VERSION = "15.0.0-stub"


class FrappeStubError(Exception):
	"""Stand-in for ``frappe.ValidationError``."""


class _DB:
	"""Just enough of ``frappe.db`` for the pure code paths."""

	def __init__(self):
		self.values = {}  # (doctype, filters/fn) -> value, set by tests
		self.get_value_calls = []
		self.set_value_calls = []
		self.exists_calls = []
		self.columns = {}  # doctype -> set of columns
		self.commits = 0

	# ------------------------------------------------------------------ reads
	def get_value(self, doctype, filters=None, fieldname="name", as_dict=False, **kwargs):
		self.get_value_calls.append((doctype, filters, fieldname))
		key = (doctype, _freeze(filters), _freeze(fieldname))
		if key in self.values:
			return self.values[key]
		return None

	def has_column(self, doctype, column):
		return column in self.columns.get(doctype, set())

	def exists(self, doctype, filters=None, **kwargs):
		self.exists_calls.append((doctype, filters))
		return None

	def count(self, doctype, filters=None, **kwargs):
		return 0

	def get_all(self, doctype, **kwargs):
		key = ("get_all", doctype)
		return self.values.get(key, [])

	def sql(self, query, values=None, as_dict=False, **kwargs):
		return []

	def get_list(self, *args, **kwargs):
		return []

	# ----------------------------------------------------------------- writes
	def set_value(self, doctype, name, field, value=None, **kwargs):
		payload = {field: value} if isinstance(field, str) else dict(field)
		self.set_value_calls.append((doctype, name, payload))

	def delete(self, *args, **kwargs):
		return 0

	def commit(self):
		self.commits += 1


def _freeze(value):
	"""Make a filters dict usable as a dict key."""
	if isinstance(value, dict):
		return tuple(sorted((k, str(v)) for k, v in value.items()))
	if isinstance(value, (list, tuple)):
		return tuple(str(v) for v in value)
	return value


class _Cache:
	def __init__(self):
		self.store = {}

	def get_value(self, key):
		return self.store.get(key)

	def set_value(self, key, value, expires_in_sec=None):
		self.store[key] = value

	def delete_value(self, key, **kwargs):
		self.store.pop(key, None)

	def delete_keys(self, *keys):
		for key in keys:
			self.store.pop(key, None)


class _Meta:
	def __init__(self, doctype="Stub", fields=()):
		self.name = doctype
		self.fields = list(fields)

	def has_field(self, fieldname):
		return any(getattr(f, "fieldname", f) == fieldname for f in self.fields)

	def get_field(self, fieldname):
		for field in self.fields:
			if getattr(field, "fieldname", field) == fieldname:
				return field
		return None

	def get_set_only_once_fields(self):
		return [field for field in self.fields if getattr(field, "set_only_once", 0)]


def _float(value, precision=None):
	if value in (None, ""):
		return 0.0
	try:
		number = float(str(value).replace(",", ""))
	except (TypeError, ValueError):
		return 0.0
	return round(number, precision) if precision is not None else number


def _int(value):
	try:
		return int(_float(value))
	except (TypeError, ValueError):
		return 0


def _str(value):
	if value is None:
		return ""
	return str(value)


def _getdate(value=None):
	if value in (None, ""):
		return date.today()
	if isinstance(value, datetime):
		return value.date()
	if isinstance(value, date):
		return value
	text = str(value)[:10]
	return datetime.strptime(text, "%Y-%m-%d").date()


def _get_datetime(value=None):
	if value in (None, ""):
		return datetime.now()
	if isinstance(value, datetime):
		return value
	if isinstance(value, date):
		return datetime(value.year, value.month, value.day)
	text = str(value)
	for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
		try:
			return datetime.strptime(text, fmt)
		except ValueError:
			continue
	raise ValueError(f"cannot parse datetime: {value!r}")


def _strip_html(text):
	import re

	return re.sub(r"<[^>]+>", " ", _str(text)).strip()


def _time_diff_in_hours(end, start=None):
	end = _get_datetime(end)
	start = _get_datetime(start) if start is not None else datetime.now()
	return (end - start).total_seconds() / 3600.0


def _add_days(value, days):
	return _get_datetime(value) + timedelta(days=_int(days))


def _add_to_date(value=None, **kwargs):
	base = _get_datetime(value)
	return base + timedelta(
		**{k: v for k, v in kwargs.items() if k in {"days", "hours", "minutes", "seconds"}}
	)


class _Document:
	"""Base class stand-in; controllers only need it to exist as a base type."""

	def __init__(self, *args, **kwargs):
		self.flags = types.SimpleNamespace()
		self._fields = dict(kwargs)
		self.meta = _Meta()
		# a loaded Document exposes fields as plain attributes (real Frappe does too), and
		# ``Document.get`` reads ``self.__dict__`` - mirror that here so a controller under
		# test sees what it would see on a bench
		self.__dict__.update(kwargs)

	def get(self, key, default=None):
		if key in self.__dict__:
			return self.__dict__[key]
		return self._fields.get(key, default)

	def set(self, key, value):
		self._fields[key] = value
		self.__dict__[key] = value

	def db_set(self, key, value, **kwargs):
		self.set(key, value)

	def append(self, key, value):
		self._fields.setdefault(key, []).append(value)


def install() -> types.ModuleType:
	"""Register the stub package in ``sys.modules`` and return it."""
	if getattr(sys.modules.get("frappe"), "STUBBED", False):
		return sys.modules["frappe"]

	frappe = types.ModuleType("frappe")
	frappe.STUBBED = True
	frappe.__version__ = STUB_VERSION
	frappe.STUB_VERSION = STUB_VERSION
	frappe._ = lambda message, *args, **kwargs: message
	frappe.__dict__["_"] = frappe._
	frappe._dict = dict
	frappe.ValidationError = FrappeStubError
	frappe.DuplicateEntryError = type("DuplicateEntryError", (FrappeStubError,), {})
	frappe.PermissionError = PermissionError

	def _throw(message, exc=FrappeStubError, **kwargs):
		raise (exc or FrappeStubError)(message)

	frappe.throw = _throw
	frappe.bold = lambda text: f"<b>{text}</b>"

	class _DoesNotExistError(FrappeStubError):
		pass

	frappe.DoesNotExistError = _DoesNotExistError
	frappe.db = _DB()
	frappe.cache = _Cache()
	frappe.session = types.SimpleNamespace(user="Administrator")
	frappe.local = types.SimpleNamespace()
	frappe.logger = lambda name="evaluation": logging.getLogger(f"stub.{name}")
	frappe.log_error = lambda *args, **kwargs: None
	frappe.get_traceback = lambda: ""
	frappe.clear_cache = lambda: None
	frappe.get_roles = lambda user=None: ["System Manager"]
	frappe.only_for = lambda roles, *a, **k: None
	frappe.has_permission = lambda *a, **k: True
	frappe.get_meta = lambda doctype: _Meta(doctype)
	frappe.get_doc = lambda *a, **k: (_ for _ in ()).throw(
		FrappeStubError("frappe.get_doc is not available in offline tests")
	)
	frappe.new_doc = frappe.get_doc
	frappe.get_all = lambda doctype, **kwargs: frappe.db.get_all(doctype, **kwargs)
	frappe.get_list = lambda doctype, **kwargs: frappe.db.get_all(doctype, **kwargs)
	frappe.get_value = frappe.db.get_value
	frappe.get_attr = lambda path: None
	frappe.whitelist = lambda *a, **k: lambda fn: fn

	import hashlib

	def _generate_hash(txt=None, length=10):
		seed = txt if txt is not None else str(datetime.now().timestamp())
		return hashlib.sha1(str(seed).encode()).hexdigest()[:length]

	frappe.generate_hash = _generate_hash

	utils = types.ModuleType("frappe.utils")
	utils.flt = _float
	utils.cint = _int
	utils.cstr = _str
	utils.sbool = lambda v: _int(v) == 1
	utils.strip_html = _strip_html
	utils.getdate = _getdate
	utils.nowdate = lambda: date.today().isoformat()
	utils.now_datetime = lambda: datetime.now()
	utils.now = lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
	utils.get_datetime = _get_datetime
	utils.time_diff_in_hours = _time_diff_in_hours
	utils.add_days = _add_days
	utils.add_to_date = _add_to_date
	utils.add_months = lambda value, months: _get_datetime(value)
	utils.date_diff = lambda a, b: (_getdate(a) - _getdate(b)).days
	utils.comma_or = lambda values: ", ".join(values)
	utils.fmt_money = lambda value, **kwargs: str(value)
	utils.validate_email_address = lambda value, **kwargs: value
	utils.escape_html = _str
	utils.random_string = lambda length=10: "x" * length
	utils.get_url = lambda path=None, *a, **k: path or ""
	utils.__path__ = []  # a package: controllers import frappe.utils.nestedset
	frappe.utils = utils

	# NestedSet is the only v15 base class that defines lifecycle hooks: ``Document``
	# defines none of them.  Mirroring that here is what lets the offline suite catch
	# ``super().on_trash()`` on a non-tree controller.
	nestedset = types.ModuleType("frappe.utils.nestedset")

	class _NestedSet(_Document):
		def on_update(self):
			return None

		def on_trash(self):
			return None

		def after_insert(self):
			return None

		def validate(self):
			return None

	nestedset.NestedSet = _NestedSet
	utils.nestedset = nestedset

	# ``evaluation/overrides.py`` subclasses the real Report controller, so the stub needs
	# that module to exist: Report is the one core class this app overrides.
	core = types.ModuleType("frappe.core")
	core.__path__ = []
	core_doctype = types.ModuleType("frappe.core.doctype")
	core_doctype.__path__ = []
	core_report = types.ModuleType("frappe.core.doctype.report")
	core_report.__path__ = []
	report_controller = types.ModuleType("frappe.core.doctype.report.report")

	class _Report(_Document):
		"""Records what the base class was asked to execute."""

		def __init__(self, *args, **kwargs):
			super().__init__(*args, **kwargs)
			self.executed_filters = None

		def execute_query_report(self, filters):
			self.executed_filters = filters
			return {"result": [], "columns": []}

	report_controller.Report = _Report
	core_report.report = report_controller
	core_doctype.report = core_report
	core.doctype = core_doctype
	frappe.core = core

	model = types.ModuleType("frappe.model")
	model.__path__ = []  # mark as a package
	document = types.ModuleType("frappe.model.document")
	document.Document = _Document
	model.document = document
	frappe.model = model

	for name, module in (
		("frappe", frappe),
		("frappe.utils", utils),
		("frappe.model", model),
		("frappe.model.document", document),
		("frappe.utils.nestedset", nestedset),
		("frappe.core", core),
		("frappe.core.doctype", core_doctype),
		("frappe.core.doctype.report", core_report),
		("frappe.core.doctype.report.report", report_controller),
	):
		sys.modules[name] = module

	return frappe
