# Architecture

Frappe **v15** app. 79 DocTypes (46 document types + 33 child tables) across
8 modules, one event-driven engine, one review centre.

---

## 1. Layers

```
hooks.py                 wiring only: doc_events, scheduler, permissions, fixtures
        │
        ▼
controllers              <module>/doctype/<doctype>/<doctype>.py
        │                business rules, validation, whitelisted actions
        ├── mixins.py    shared behaviour for master records and transaction docs
        ├── permissions.py  row level security (scope + classification)
        ├── utils.py     cross-cutting helpers, dashboard KPI payloads
        └── tasks.py     scheduled jobs (idempotent, self-logging)
        │
        ▼
activity_processing_engine/   pure functions over a Daily Activities document
        │  entity_extractor → entity_matcher → integrators → review_center
        ▼
data_review_center/     Data Review Queue → Decision → Change Log
```

### Conventions

| Rule | Why |
|---|---|
| Controller holds the logic, `hooks.py` holds only dotted paths | a hook path that does not resolve breaks *every* document of that type |
| One module level function per event, named `<verb>_<noun>` (`validate_target`, `after_submit_activity`) | greppable, testable without a document |
| No `frappe.db.commit()` in controllers | rolling back the caller's transaction must also roll back the side effect |
| Cross-document writes use `frappe.db.set_value(..., update_modified=False)` | re-saving a submitted document is blocked by Frappe |
| Every automatic decision is logged | the audit trail is the product's trust anchor |
| `has_column()` / `has_field()` guards before new-field lookups | the app must survive a partially migrated site |

---

## 2. Controller names

Frappe resolves the controller class by stripping **spaces and hyphens only** from the
DocType name:

```python
# frappe/model/document.py (v15)
classname = doctype.replace(" ", "").replace("-", "")
```

So the mapping is mechanical, and not always pretty:

| DocType | Required class |
|---|---|
| `Target` | `Target` |
| `Daily Activities` | `DailyActivities` |
| `Enemy Order of Battle` | `EnemyOrderofBattle` |
| `Enemy Order Of Battle` (wrong casing) | would need `EnemyOrderOfBattle`, and Frappe would look for `EnemyOrderofBattle` → **ImportError** |

`enemy_order_of_battle.py` keeps the readable class `EnemyOrderOfBattle` and adds

```python
EnemyOrderofBattle = EnemyOrderOfBattle  # the name Frappe looks for
```

`python scripts/preflight.py` verifies this for all 79 DocTypes and also checks that
every `is_tree` controller inherits `NestedSet` (otherwise `lft`/`rgt` are never
maintained and tree views stay empty).

---

## 3. Module map

| Module | Folder | DocTypes | Notes |
|---|---|---|---|
| Evaluation | `evaluation/evaluation/` | 7 (4 child) | `Evaluation Unit` is a tree; score cards aggregate weighted criteria |
| Reconnaissance | `evaluation/reconnaissance/` | 9 (7 child) | `Daily Activities` is the only submittable document here |
| Order Of Battle | `evaluation/order_of_battle/` | 10 (7 child) | three trees: EOB, Force Arrangement, Military Divisions |
| Targeting | `evaluation/targeting/` | 3 (3 child) | Target + CARVER lines + BDA lines + category tree |
| Operations | `evaluation/operations/` | 6 (9 child) | 5 submittable documents |
| Personnel | `evaluation/personnel/` | 7 (3 child) | `Personality` is a tree; `Army Chief` is a document (promoted from a child table in v0.2) |
| Activity Processing Engine | `evaluation/activity_processing_engine/` | – | engine modules + Activity Intelligence report |
| Data Review Center | `evaluation/data_review_center/` | 4 | queue, decision, change log, match candidate + dashboard |

Standard records (fixtures) **must** sit in
`<module folder>/<type folder>/<record name>/<record name>.json`. Frappe v15 discovers
them by that path; a report in `evaluation/report/...` is simply never imported.
`scripts/preflight.py` warns when the folder does not match the record's `module`.

This app deliberately ships **no** fixture JSON for its desk records. They are built from
the Python specs as non-standard documents, because standard records are re-exported into
the checkout on every save when `developer_mode` is on
(`frappe/modules/export_file.py`); see `docs/WORKSPACE.md` §7.4. The `module` field is
still set on every record — that is what puts it in the right desk module.

---

## 4. Data flow

```
Daily Activities (submitted)
   │  text_summary
   ├─► extract_entities() ──► persons[], units[], locations[], coordinates
   │        │
   │        ├─► create_or_link_personality() ──► Personality (+ timeline comment)
   │        ├─► suggest_unit_links()/link_activity_to_unit() ──► Force Arrangement
   │        └─► normalize_and_store() ──► Geolocation (lat/lon and/or MGRS)
   │
   ├─► enqueue_for_review() ──► Data Review Queue ──► decide_review()
   │                                                   └─► Data Review Decision
   └─► log_change() ──► Data Change Log (append only)

Daily Activities ──create_intel_report()──► Intel Report ──escalate_targets()──► Target
Target ──refresh_priority()──► priority_score/priority_range ──► Target Status Log
Operation Order ──activate()──► sync_targets_with_operation()
```

### Engine contract

```python
from evaluation.activity_processing_engine import process_activity

result = process_activity(doc)  # never commits, never raises for a single entity
# {"activity": "...", "extracted": {...}, "summary": "person linked: X; ..."}
```

`reprocess_activity(activity: str)` is the whitelisted wrapper used by the form button; it
loads the submitted document, checks write permission and runs the engine inside the
request transaction (Frappe commits when the request ends).

Thresholds live in exactly one place each:

| Constant | Value | Where |
|---|---|---|
| `AUTO_LINK_THRESHOLD` | 0.80 | `activity_processing_engine/__init__.py` |
| `EXACT_MATCH_THRESHOLD` | 0.90 | `personality_integrator.py` |
| candidate floor | 0.45 | `entity_matcher.py` |
| coordinate precision | 5 decimals | `coordinate_normalizer.py` |
| `TST_VALIDITY_HOURS` | 6 | `targeting/doctype/target/target.py` |

---

## 5. Document events

Registered in `hooks.py`:

| Event | Handler | Purpose |
|---|---|---|
| `"*".validate` | `utils.validate_common_rules` | trims text fields, rejects inverted date ranges. Guarded: returns immediately unless `doc.meta.module` belongs to this app |
| `Daily Activities.after_submit` | `...daily_activities.after_submit_activity` | runs the engine inside the submit transaction |
| `Daily Activities.on_cancel` | `...on_cancel_activity` | marks derived records as cancelled instead of deleting them |
| `Target.validate` | `target.validate_target` | priority score + status log (single write path) |
| `User.on_update` / `Evaluation Unit.on_update` | `permissions.clear_scope_cache` | bumps the scope cache generation |
| `Evaluation Criteria*.validate` | criteria controllers | weight validation, expression safety |

The `"*"` registration is deliberate but must stay cheap: it is the first statement of
the handler that returns for foreign modules. It is the only place that performs
whitespace normalisation, so do not move it into individual controllers without moving
all of them.

---

## 6. Scheduled jobs

| Frequency | Job |
|---|---|
| hourly | `tasks.recompute_priority_scores` |
| daily | `tasks.expire_targets`, `tasks.refresh_observation_freshness` |
| weekly | `tasks.flag_stale_intel` |

Everything in `tasks.py` is idempotent, wraps its body in `try/except`, and logs the
traceback with `frappe.logger("evaluation")` — a broken job never blocks the queue or
retries forever. `morning_intel_digest` builds per-unit digests and mails only the users
assigned to that unit (whole-token match on `User.evaluation_units`).

---

## 7. Desk surfaces

| Surface | Shipped by | Count |
|---|---|---|
| Workspaces | `workspace_builder.WORKSPACE_SPECS` | 6 |
| Charts | workspace blocks + `DASHBOARD_SPECS[*].chart_defs` | 12 |
| Number cards | workspace blocks + `DASHBOARD_SPECS[*].card_defs` | 19 |
| Dashboards | `workspace_builder.DASHBOARD_SPECS` | 5 |
| Shortcuts | `workspace_builder.WORKSPACE_SPECS` | 24 |
| Reports | `report_builder.REPORT_SPECS` (17 Query + 2 Script) | 19 |
| Print formats | `print_builder.PRINT_FORMATS` | 5 |
| Notifications | `notification_builder.NOTIFICATIONS` | 4 |
| Email templates | `notification_builder` | 2 |
| Workflows | `setup_data.WORKFLOWS` | 6 |

Every count above is asserted by `evaluation/health.py` (derived from the same specs), so
this table and the installer cannot drift apart.

All of them are generated from Python specs during `after_install` / `after_migrate`, so
a release can change a report without a manual import. **The specs are the single source
of truth**: no exported copies of those records are shipped in the module folders, because
a stale copy would be imported by `bench migrate` before `after_migrate` runs and then
silently overwritten (or, worse, imported on a site that skips the hook). The only
standard records kept as JSON are the ones that are pure data: module onboarding, the
review-centre dashboard/chart/card and the two module reports. `health.run_checks(full=True)`
executes every report and fails if one raises.

---

## 8. Adding a DocType (checklist)

1. Create the folder `evaluation/<module>/doctype/<doctype_snake>/`.
2. `<doctype_snake>.json` — `"doctype": "DocType"`, `module`, fields, permissions
   (roles from `setup_data.DEFAULT_ROLES`), keywords/English labels.
3. `<doctype_snake>.py` — class name derived per §2; `from __future__ import annotations`.
4. `<doctype_snake>.js` — only if the form needs behaviour; register via `doctype_js`.
5. Add the English labels to `translations/ar.csv` if an Arabic UI is needed.
6. If the record belongs to a unit, add `evaluation_unit` and register the DocType in
   `permissions.UNIT_SCOPED` **and** in `hooks._UNIT_SCOPED`.
7. `python scripts/preflight.py && ruff check .`
8. `bench --site <site> migrate` and check the desk.

---

## 9. Extension points

| Need | Hook / API |
|---|---|
| Extra validation on a shipped DocType | `doc_events` in a *custom app*, not by editing this one |
| Different matching thresholds | override `AUTO_LINK_THRESHOLD` in a patch or wrap `process_activity()` |
| Custom KPI on the desk | `utils.get_dashboard_stats()` payload, extended by a `boot_session` consumer |
| Report scoping | follow the pattern in `activity_processing_engine/report/activity_intelligence.py` (`_build_conditions` + `permissions.get_user_units()`) |

---

## Sample data

`evaluation/experimental_data/` holds a declarative dataset for all 79 DocTypes plus the
machines that check and load it. The dataset is importable without `frappe` (the
coverage checks run in CI), and the loader inserts documents in an order derived from
the links themselves, so it cannot drift from the schema. See
[`EXPERIMENTAL-DATA.md`](EXPERIMENTAL-DATA.md) and
the core/experimental boundary in [`DATA-LAYERS.md`](DATA-LAYERS.md).
