# Server API — whitelisted endpoints

Every function below is decorated with ``@frappe.whitelist()`` and is therefore reachable
at ``/api/method/<module>.<function>``. They are the **supported** server surface of the
app: the desk calls most of them with ``frappe.call``, and ``bench --site <site> execute``
runs them for maintenance. Everything else in the package is internal and may change.

Conventions that apply to all of them:

* **Authentication**: session cookie (desk), ``token <api_key>:<api_secret>`` or OAuth
  bearer. No endpoint is ``allow_guest``.
* **Permissions**: each function either starts from a document and calls
  ``doc.check_permission(...)`` / ``frappe.only_for(...)``, or is bound to a DocType whose
  role permissions and unit scoping already applied when the document was loaded. Never
  pass ``ignore_permissions`` from these entry points.
* **Arguments** are keyword arguments; the desk sends them as the ``args`` payload.
* **Errors** are raised as ``frappe.ValidationError`` / ``frappe.PermissionError`` and come
  back as HTTP 417 / 403 with the message in ``_server_messages``.

Generated from the source by ``scripts/api_index.py``; ``tests/offline/test_api_doc.py``
fails if a whitelisted function is missing from this table.

## `evaluation.activity_processing_engine`

| Function | Arguments | Purpose |
|---|---|---|
| `reprocess_activity` | `activity` | Re-run the engine for one submitted observation (form button). |

## `evaluation.evaluation.doctype.evaluation_criteria.evaluation_criteria`

| Function | Arguments | Purpose |
|---|---|---|
| `get_criteria_for` | `applies_to` | Return the active criteria of a subject type, ordered for display. |
| `test_expression` | `expression`, `value`, `max_value`, `weight` | Evaluate a formula criterion without saving it (used by the desk editor). |

## `evaluation.evaluation.doctype.evaluation_criteria_group.evaluation_criteria_group`

| Function | Arguments | Purpose |
|---|---|---|
| `apply_group_to_card` | `group`, `score_card` | Fill a score card's lines from a criteria group (idempotent). |

## `evaluation.evaluation.doctype.evaluation_score_card.evaluation_score_card`

| Function | Arguments | Purpose |
|---|---|---|
| `build_score_card` | `subject_type`, `subject`, `criteria_group`, `evaluation_unit`, `period_from`, `period_to` | Create a draft score card pre-filled from a criteria group. |
| `freeze` | — | Lock a reviewed card - no more edits allowed. |
| `recalculate` | — | Recompute the total from the current line values. |

## `evaluation.evaluation.doctype.evaluation_unit.evaluation_unit`

| Function | Arguments | Purpose |
|---|---|---|
| `get_default_unit` | — | — |

## `evaluation.evaluation.mixins`

| Function | Arguments | Purpose |
|---|---|---|
| `find_links` | `doctype`, `name`, `limit` | Return documents that reference ``doctype/name`` through a Link field. |

## `evaluation.health`

| Function | Arguments | Purpose |
|---|---|---|
| `health` | — | Whitelisted variant for monitoring endpoints (``/api/method/evaluation.health.health``). |

## `evaluation.operations.doctype.casualty_report.casualty_report`

| Function | Arguments | Purpose |
|---|---|---|
| `cumulative_losses` | `force_arrangement`, `days` | — |
| `recalculate` | — | — |

## `evaluation.operations.doctype.intel_report.intel_report`

| Function | Arguments | Purpose |
|---|---|---|
| `get_confidence` | — | — |
| `link_to_enemy_unit` | `report`, `enemy_unit` | — |

## `evaluation.operations.doctype.operation_order.operation_order`

| Function | Arguments | Purpose |
|---|---|---|
| `activate` | — | — |
| `complete` | — | — |
| `progress` | — | — |
| `sync_targets_with_operation` | `operation` | Copy the operation's linked targets onto the target documents. |

## `evaluation.operations.doctype.situation_report.situation_report`

| Function | Arguments | Purpose |
|---|---|---|
| `capture_snapshot` | — | Freeze the current state of the sector's units into snapshot lines. |
| `compare_sitreps` | `older`, `newer` | Diff two SITREPs - returns changed units per field. |

## `evaluation.operations.doctype.threat_assessment.threat_assessment`

| Function | Arguments | Purpose |
|---|---|---|
| `refresh` | — | — |
| `sector_threat_history` | `sector`, `limit` | — |

## `evaluation.order_of_battle.doctype.enemy_order_of_battle.enemy_order_of_battle`

| Function | Arguments | Purpose |
|---|---|---|
| `import_orbat` | `rows` | Bulk-create an order of battle from ``[{name, parent, strength, type}]``. |
| `link_force_arrangement` | `force_arrangement` | Attach a live observed unit to this EOB node. |

## `evaluation.order_of_battle.doctype.force_arrangement.force_arrangement`

| Function | Arguments | Purpose |
|---|---|---|
| `get_subtree` | — | Return the unit and all its descendants (for the map / OB tree). |
| `recompute_all_indexes` | `evaluation_unit` | Bulk refresh used after a weight change or a data import. |
| `refresh_index` | — | Recompute and persist the combat power index. |

## `evaluation.personnel.doctype.personality.personality`

| Function | Arguments | Purpose |
|---|---|---|
| `get_org_chart` | `personality`, `depth` | Nested dict of the reporting tree rooted at ``personality``. |
| `transfer_personality` | `personality`, `new_unit`, `new_branch` | Move a person to another evaluation unit (keeps an audit trail). |

## `evaluation.reconnaissance.doctype.daily_activities.daily_activities`

| Function | Arguments | Purpose |
|---|---|---|
| `create_intel_report` | — | Raise (or return the existing) intel report for this observation. |
| `nominate_target` | — | Create a draft target from this observation. |

## `evaluation.report_builder`

| Function | Arguments | Purpose |
|---|---|---|
| `run_report` | `report_name`, `filters` | Execute a report by name and return ``columns`` + ``result`` rows. |

## `evaluation.targeting.doctype.target.target`

| Function | Arguments | Purpose |
|---|---|---|
| `recompute_all_priorities` | `limit` | Recompute every open target's priority (list view action). |
| `refresh_priority` | `target` | Recompute the priority of a single target (used by the form button). |

## `evaluation.utils`

| Function | Arguments | Purpose |
|---|---|---|
| `get_dashboard_stats` | `evaluation_unit` | Aggregate counters rendered on the Evaluation workspace. |
| `get_unit_hierarchy` | `force_arrangement` | Return the parent chain of an observed unit (for breadcrumbs). |
| `search_enemy_forces` | `txt`, `limit` | Type-ahead used by the link fields on recon documents. |
