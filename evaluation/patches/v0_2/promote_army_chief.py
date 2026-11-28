# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""v0.2 - promote ``Army Chief`` from a child table to a document DocType.

Before this patch ``Army Chief`` was ``istable=1`` and reached only through
``Force Arrangement.army_chief`` (a Table field). That made it impossible to
evaluate: ``Evaluation Score Card.subject_type`` offers "Army Chief" but the
Link could never resolve to a document.

The patch preserves the data that exists:

1. every former child row keeps a link to its unit in ``army_commander``;
2. each unit keeps a pointer to its first commander in the new
   ``Force Arrangement.army_chief`` Link column;
3. the vestigial ``lft``/``rgt``/``old_parent`` columns are dropped **only** when
   they carry no data.

It is idempotent: running it twice changes nothing.
"""

from __future__ import annotations

import frappe


def execute():
	if not frappe.db.table_exists("Army Chief"):
		print("  Army Chief: table does not exist yet, nothing to promote")
		return

	_link_rows_to_units()
	_link_units_to_commander()
	_drop_empty_tree_columns()
	frappe.db.commit()


def _link_rows_to_units():
	"""Each promoted record keeps pointing at the unit it was observed under."""
	if not frappe.db.has_column("Army Chief", "army_commander"):
		return

	rows = frappe.db.sql(
		"""
		SELECT name, parent
		FROM `tabArmy Chief`
		WHERE IFNULL(parent, '') <> ''
		""",
		as_dict=True,
	)
	updated = 0
	for row in rows:
		if frappe.db.get_value("Army Chief", row.name, "army_commander"):
			continue
		frappe.db.set_value(
			"Army Chief", row.name, "army_commander", row.parent, update_modified=False
		)
		updated += 1
	print(f"  Army Chief: {updated} records linked to their unit")


def _link_units_to_commander():
	"""Give each unit a single commanding officer (its first observed commander)."""
	if not frappe.db.has_column("Force Arrangement", "army_chief"):
		return

	rows = frappe.db.sql(
		"""
		SELECT ac.name, ac.parent
		FROM `tabArmy Chief` ac
		INNER JOIN `tabForce Arrangement` fa ON fa.name = ac.parent
		WHERE IFNULL(fa.army_chief, '') = ''
		ORDER BY ac.parent, ac.idx
		""",
		as_dict=True,
	)
	first_per_unit: dict[str, str] = {}
	for row in rows:
		first_per_unit.setdefault(row.parent, row.name)

	for unit, commander in first_per_unit.items():
		frappe.db.set_value(
			"Force Arrangement", unit, "army_chief", commander, update_modified=False
		)
	print(f"  Force Arrangement: {len(first_per_unit)} units linked to their commander")


def _drop_empty_tree_columns():
	"""The columns were copied from a tree DocType and were never maintained."""
	for column in ("lft", "rgt", "old_parent"):
		if not frappe.db.has_column("Army Chief", column):
			continue
		populated = frappe.db.sql(
			f"SELECT COUNT(*) FROM `tabArmy Chief` WHERE IFNULL(`{column}`, 0) <> 0"
		)
		count = int(populated[0][0]) if populated else 0
		if count:
			print(f"  Army Chief.{column}: kept, {count} rows carry data")
			continue
		frappe.db.sql_ddl(f"ALTER TABLE `tabArmy Chief` DROP COLUMN `{column}`")
		print(f"  Army Chief.{column}: dropped (empty)")
