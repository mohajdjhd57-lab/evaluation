# Repository audit — baseline verification

Date: 2026-11-28 · Branch: `arena/af55ed9d-evaluation` · Base commit: `efaf7f8d`

This document records what was **independently verified** in the repository, what was
found broken, and what remains unverified because the required infrastructure is not
available in the review environment. It is the baseline for all further work; nothing in
here is taken from a previous report on trust.

---

## 1. Environment of this audit

| Item | Value |
|---|---|
| Python | 3.11.2 |
| Node | v22.22.3 (yarn 1.x, npm present) |
| `bench` | **not installed** |
| MariaDB / MySQL | **not installed** |
| Redis | **not installed** |
| `frappe` package | **not installed** |
| Network | only `github.com`, `codeload.github.com`, `api.github.com`, `registry.npmjs.org`, `pypi.org`, `files.pythonhosted.org` |

Consequence: a real `bench install-app` / `migrate` / `run-tests` **cannot be executed
here**. Every claim in this document is therefore either (a) produced by a command that
was actually run in this environment, or (b) explicitly marked *unverified*.

---

## 2. Repository state

| Claim from the previous report | Verified? | Evidence |
|---|---|---|
| ~230 files changed vs. base | **Yes** | `git diff --stat efaf7f8d HEAD` → 230 files, +4659/−4034 |
| 79 DocTypes | **Yes** | `scripts/preflight.py` → `79 DocTypes` (46 document + 33 child after the Army Chief promotion) |
| Targets Frappe v15 | **Yes** | `pyproject.toml`: `requires-python = ">=3.11,<3.15"`, `frappe = ">=15.0.0,<16.0.0"` |
| 8 modules | **Yes** | `evaluation/modules.txt`; every module folder exists with `__init__.py` |
| English documentation | **Partial** | `README.md`, `docs/INSTALL.md`, `ARCHITECTURE.md`, `PERMISSIONS.md`, `ROADMAP.md`, `CONTRIBUTING.md`, `CHANGELOG.md` are English. `docs/DATABASE.md`, `API.md`, `MODULES.md`, `DEPLOYMENT.md`, `TROUBLESHOOTING.md`, `MAINTENANCE.md`, `SECURITY.md` **do not exist yet** (see `PROJECT_STATUS.md`) |
| Arabic UI preserved | **Yes** | `evaluation/translations/ar.csv` > 340 rows; bilingual keyword/transliteration tables kept as data |
| Ruff clean | **Yes** | `ruff check .` → *All checks passed* |
| Byte-compiles | **Yes** | `python -m compileall -q evaluation` → exit 0 |
| Preflight green | **Yes** | `python scripts/preflight.py` → 79 DocTypes, 0 errors, 0 warnings |
| Offline unit tests | **Yes (added in this audit)** | `python scripts/run_offline_tests.py` → 64 tests, 0 failures |
| Bench tests (`evaluation/tests`) | **Unverified** | require a bench + database; 54 generated smoke tests + 3 new suites |
| CI workflow | **Unverified** | `.github/workflows/ci.yml` is syntactically valid but has never run (no remote runner here) |

---

## 3. Findings

Severity: **S1** installation blocker · **S2** wrong results / security · **S3** maintainability.

| # | Sev | Location | Finding | Consequence | Correction | Verification |
|---|---|---|---|---|---|---|
| 1 | S1 | `pyproject.toml` | declared Frappe v16 / Python 3.14 | bench refuses the app on v15 | retargeted to v15 + Python ≥3.11 | file inspected |
| 2 | S1 | `evaluation/enemy_order_of_battle.py` class name | Frappe resolves `EnemyOrderofBattle` | `get_doc` → ImportError, DocType unusable | readable class + alias | `preflight` controller check |
| 3 | S1 | 7 tree DocTypes | controllers did not call `NestedSet.on_update()` | `lft`/`rgt` never maintained, trees empty | `super().on_update()` | `preflight` NestedSet check |
| 4 | S1 | `report_builder.REPORT_SPECS` | 3 reports referenced columns that do not exist (`Target.priority`, `no_strike`, `restrike_recommended`, `Situation Activity Link.daily_activity`) | report raises `Unknown column` | rewritten on real columns | `preflight` report checker + `test_preflight_contracts` |
| 5 | S1 | 28 DocType JSONs | permission rows for a role `Evaluation` that is never created | grants nothing, audit noise | mapped to `Evaluation User` / dropped | `preflight` role check |
| 6 | S1 | 4 DocType JSONs | `Link` options `Linked Activities`, a DocType that does not exist | link fields unusable | retargeted to `Daily Activities` | `preflight` link check |
| 7 | S1 | `evaluation/report/*`, `evaluation_dashboard/*` | standard records outside the folders v15 scans | reports/dashboards never imported | moved into module folders, then de-duplicated | `preflight` folder checks |
| 8 | S2 | `Daily Activities`, `Personality`, `Intel Report`, `Target`, `Combat Posture`, `Division Size` | code wrote fields the DocType did not declare | values silently dropped (Frappe accepts `doc.x = y` for unknown fields) | fields added to the schema | `preflight` field-reference check + `test_preflight_contracts` |
| 9 | S2 | `target.LIVE_STATES` | contained `Active`, a state the Target workflow never reaches | TST expiry ignored live targets | corrected to `Validated`/`Approved` | `test_target_scoring` (fails on the old value) |
| 10 | S2 | `coordinate_normalizer._make_display_name` | unbounded `while exists()` when generating unique names | a background job can hang | bounded scan + hash fallback | `test_coordinates` |
| 11 | S2 | row-level security | hooks covered 3 of 11 unit-scoped DocTypes; `has_permission` threw on DocTypes without `evaluation_unit` | cross-unit data visible | generated hooks for all 11, schema guards | `evaluation/tests/test_permissions.py` (bench), preflight wiring check |
| 12 | S2 | 5 modules | `frappe.db.commit()` inside request/job code paths | partial writes survive a failure | removed from all non-install paths | `grep -c 'frappe.db.commit()'` per module |
| 13 | S2 | `setup.py after_migrate` | did not refresh notifications / email templates | fixes never reach an installed site | added | file inspected |
| 14 | S2 | `print_builder`, `notification_builder` | skipped existing records instead of updating | same | now update in place | file inspected |
| 15 | S2 | `patches/v0_1/set_evaluation_unit_scope` | joined on `Target.assigned_unit`, a column that never existed | migration fails on every site | schema guards, real link fields only | `preflight` patch check |
| 16 | S3 | module reports | `Query Report` with a stored SQL string **and** a scoped `execute()` | scoped code was dead, report bypassed unit security | converted to `Script Report` | file inspected |
| 17 | S3 | exported JSON duplicates of builder output | two sources of truth, drifting | churn on every migrate | builders are the single source | `docs/ARCHITECTURE.md` §7 |
| 18 | S3 | `demo_data.py` | demo Targets set 4 non-existent fields | demo data silently incomplete | real fields only | `preflight` seed/demo audit |
| 19 | S3 | `setup_data.BOOTSTRAP_DOCS` | seeded `Combat Posture.description`, `Division Size.sort_order` | seed values dropped | fields added | `preflight` seed check |
| 20 | S2 | `personnel/doctype/army_chief/army_chief.json`, `order_of_battle/.../force_arrangement.json` | `Army Chief` was a **child table** (`istable=1`) with copied `lft`/`rgt`, yet `Evaluation Score Card.subject_type` offers it and `army_chief` is a **Link** to it; `Force Arrangement.army_chief` was a Table field pointing at it | the score card link can never resolve to a document; the tree columns are dead | **fixed**: promoted to a document DocType (permissions, title field, tree columns removed), `Force Arrangement.army_chief` converted to a Link, data-preserving patch `v0_2/promote_army_chief` | `test_army_chief_promotion.py`, preflight links/tables check |
| 21 | S1 | `patches.txt` (repository root) | the patch list sat at the repo root; `bench.utils.is_frappe_app()` globs `<app>/*/patches.txt` one level deep, so bench never classified the app | `bench get-app` cloned the app but **dropped it from `sites/apps.txt`**: `bench build` died with `TypeError: paths[0] must be of type string` and `install-app` said "App evaluation not in apps.txt" - the app could not be installed at all | **fixed**: moved to `evaluation/patches.txt` (Frappe reads it there anyway); preflight now errors on a root-level file and on a missing package file | `test_preflight_contracts.py::test_root_level_patches_txt_is_reported`, `test_patches_txt_lives_inside_the_package`; confirmed by the owner's bench run |
| 22 | S1 | `activity_processing_engine/report/activity_intelligence_report/*.json`, `data_review_center/report/data_review_queue_report/*.json` | `filters` (a child table, `Report Filter`) was stored as a JSON **string** instead of a list of rows | `install-app` imported 93% of the DocTypes and then died with `TypeError: 'str' object does not support item assignment` - the importer walked the string character by character; the app could not be installed | **fixed**: both fixtures carry a list; preflight now checks every shipped fixture's child tables (`check_fixture_shapes`) | `test_report_fixtures_encode_child_tables_as_lists`, `test_string_encoded_child_table_is_reported`; found by the owner's third bench run |
| 22 | S1 | `setup.CUSTOM_FIELDS` | five Custom Fields re-declared fields that their DocType already ships (`Daily Activities.entity_extraction_done`, `extraction_summary`; `Personality.normalized_name`, `extraction_confidence`, `verification_status`) | `Custom Field.validate()` throws, so `install-app` and **every** `migrate` aborted after the DocTypes had already been synced - a half-installed site | specs removed (the fields live in the DocType JSON, with `read_only`/`in_list_view` the Custom Field never had); `create_custom_fields()` now skips any field the target DocType already has | `test_framework_contracts` (duplicate + foreign-DocType cases), `preflight.check_custom_fields` |
| 23 | S1 | `evaluation/evaluation/mixins.py` `MasterRecord.on_trash` | called `super().on_trash()`, but v15's `Document` defines **no** `on_trash` (only `NestedSet` does) | `AttributeError: 'super' object has no attribute 'on_trash'` on every delete of a non-tree master record - 3 bench tests errored in teardown | parent hook is called only when a base class provides one | `test_framework_contracts.TestSuperHookContract` (AST scan of the MRO) |
| 24 | S2 | `evaluation/permissions.py` `_scope_epoch` | read the epoch with `frappe.cache.get_value()` without `expires=True`, so the per-request copy of the cache masked a bump made in the same request | `clear_scope_cache()` looked like a no-op in-request; the bench test proved it | read with `expires=True` | `test_permissions.TestScopeCache` (bench) |
| 25 | S1 | all desk builders | `except Exception: frappe.log_error(...)` around every write | install/migrate could "succeed" while charts, reports, notifications and print formats were never created - the workspaces then pointed at nothing | `evaluation/desk_writer.save_standard_doc()` raises with doctype + name; `setup.insert_if_missing()` no longer swallows `ValidationError` | `test_framework_contracts.TestDeskWritersFailLoudly`, `TestSeedDataFailsLoudly` |
| 26 | S3 | `evaluation/tests/test_core.py::test_priority_score_bands` | fixture used a `priority` attribute Target does not have and `confidence = "Probable"`, which is not one of the Select options | the "Critical" case scored 50.0 (45 CARVER + 5 freshness) and failed | fixture rewritten with valid vocabulary plus exact-composition and unrated-sourcing cases | `test_core.py` (bench) |
| 27 | S2 | `evaluation/setup.py` + builders | every builder created standard documents; with `developer_mode` on, Frappe's `export_file.write_document_file()` wrote 60+ JSON files **into the app source tree** on every install and migrate | the checkout dirtied itself on every run, and two sources of truth appeared (Python specs + exported JSON) | builders create non-standard records (`is_standard` 0 / `"No"`); the specs stay the only source | `test_workspace_surfaces` (spec/order), `workspace_lint`, health counts derived from specs |
| 28 | S2 | `workspace_builder`, `print_builder`, `notification_builder` | `module` hard-coded to `Evaluation` for every chart, card, dashboard, notification and print format | a Reconnaissance chart was filed under Evaluation in the desk and exported into `evaluation/evaluation/…` | module taken from the owning workspace spec, or from the target DocType's meta | `test_workspace_telemetry` + lint; visible in the next run's file paths |
| 29 | S3 | `create_dashboards` | charts and number cards were written twice per install/migrate (dashboards and the number-card helper both rebuilt them) | 30 redundant writes per run and a doubled export | `_ensure_charts_and_cards()` builds once per process | `test_workspace_surfaces.TestInstallOrder` |
| 30 | S1 | number card `Observations Today` | compared the `Date` column `start_of_event` to the string `"Today"` | the card always showed 0 | `Timespan` / `today`, expanded server-side by `db_query` | `test_workspace_telemetry` (fails on the old filter) |
| 31 | S1 | number card `Active Targets` | filtered `workflow_state = "Active"`; the Target workflow reaches Draft / Validated / Approved / Closed / Rejected | the card always showed 0 | filters on `LIVE_STATES` (`Validated`, `Approved`) | `test_workspace_telemetry` (workflow-state rule) |
| 32 | S3 | number cards | `Units Under Observation` was an exact duplicate of `Observed Units` (same DocType, function and filter) and both sat on the Recon Overview dashboard | a dashboard showed the same number twice | duplicate removed from the spec and the dashboard | `lint_collection` duplicate rule |
| 33 | S3 | 9 modules | dead code: `_upsert`/`_link`/`_card` (old spec DSL), `has_activity_permission`/`has_intel_permission` (shadowed by the generated hooks), `days_between`/`freshness_label`/`is_stale`, `flag_missing_observations`, `evaluation/data_review_center/dashboard.py`, `seed_documents` | unreachable code that looked like behaviour | removed; the whitelisted surface is now documented in `docs/API.md` and guarded by a test | `test_api_doc`, `test_docs_commands`, hook-target test |
| 34 | S2 | `README.md`, `docs/INSTALL.md` | documented `evaluation.demo_data.clear_demo_data`; the function is `delete_demo_data` | copy-pasted maintenance command failed | docs corrected | `test_docs_commands` |
| 35 | S1 | `report_builder.build_reports` | wrote `report_name`, `ref_doctype`, `query` only: `filters`, `roles` and `report_type` from every spec were dropped | all 17 reports opened unfiltered and invisible to non-System-Manager roles | filters and roles are written as `Report Filter` / `Has Role` child rows; `report_type` comes from the spec | `test_desk_surfaces_source.TestReportSpecs` |
| 36 | S2 | `Activity Intelligence Report`, `Data Review Queue Report` | shipped as standard fixture JSON, absent from `REPORT_SPECS` | a report nobody's spec knew about, and one more record exported on every save | both are Script Report specs; the JSON is deleted | `test_script_reports_have_their_python_module`, `TestNoFixtureJson` |
| 37 | S2 | `Pending Reviews` dashboard + `Pending Reviews Count` chart + `Total Pending Reviews` card | same: fixtures only, and the chart was `Group By` with **no** `group_by_based_on` | a dashboard that only worked because the JSON was imported, and a chart that rendered an empty frame | declared by `DASHBOARD_SPECS` under `chart_defs`/`card_defs`, grouping by `item_type`; JSON deleted | `TestDashboardTelemetry` |
| 38 | S2 | `hooks.py` | `doc_events["*"]` ran `validate_common_rules` for every document of every installed app | a per-save cost on ERPNext/HRMS writes for a rule that only applies here | the rules are listed for the 79 DocTypes the app ships, common rules first, read from the tree | `test_framework_contracts.TestDocEvents`; `preflight` now reports 0 warnings |
| 39 | S1 | `desk_writer.save_standard_doc` | a record created by an earlier version is stored with `is_standard = "Yes"`; `Report.validate` refuses **any** save of it (`Cannot edit a standard report`), so install and migrate aborted at `create_reports` | the app could not be upgraded on a site installed from an older checkout - the bench run of 2026-11-28 died here | `adopt_standard_record()` clears the flag with a direct `db.set_value` before save; `scripts/clean_exported_desk_records.py` deletes the JSON that re-imports them | `test_framework_contracts.TestStandardRecordAdoption`, `test_desk_surfaces_source.TestNoFixtureJson` |
| 40 | S1 | `report_builder` / every Query Report | the SQL uses `%(name)s` placeholders, but the desk sends *only* filters with a value (`query_report.js: get_filter_values`) and Frappe runs `db.sql(query, filters)` verbatim | every report 500s with `KeyError` when a filter is left empty - seen on `CARVER Matrix` | `evaluation.overrides.EvaluationReport` fills declared filters with `None` before execution | `test_desk_surfaces_source.TestEmptyReportFilters` |
| 41 | S2 | `workspace_builder.chart_values` | the specs declare a `color` for every chart; the builder wrote every field **except** `color` | `chart_widget.js` builds `colors = [chart.color \|\| []]`, so every line/bar chart logged `"" is not a valid color` | colour is written, with `DEFAULT_CHART_COLOR` for line/bar charts that declare none | `test_workspace_telemetry.TestChartColour`, `test_desk_surfaces_source.TestChartColourIsWritten`, lint rule |
| 42 | S3 | `evaluation/health.py` | nothing noticed a tree DocType whose rows have no root | the tree page stays blank and the console shows `message: Array(0)`; finding out needed a browser | health reports trees with rows but no root | `test_health_checks.TestTreeRoots` |
| 43 | S1 | `desk_writer` | `Dashboard Chart.chart_type` / `document_type` and `Notification.channel` are `set_only_once`; `Document.validate_set_only_once` throws `CannotChangeConstantError` when a save changes them - and a chart imported from an old fixture has **no** `chart_type` at all, so no save can ever fix it | migrate aborted at `create_dashboards` on `Pending Reviews Count` (bench run 5) | `settle_immutable_fields()` fills an empty immutable field with a direct write, drops it from the save when it already matches, and raises with both values on a real conflict | `test_framework_contracts.TestSetOnlyOnceFields` (4 tests) |
| 44 | S2 | `evaluation/health.py` | the reference-data check hard-coded 8 DocTypes, one of them `Evaluation Unit` - which `seed_reference_data` never creates; the tree-root count used `{parent: ("in", ("", None))}`, and SQL `IN ('', NULL)` never matches a NULL row, while a link left unset is stored as NULL | the first real health run reported **2 false failures** ("Evaluation Unit 0 rows", "Target Category: 10 nodes but no root") on a healthy site | the list is derived from `BOOTSTRAP_DOCS`; roots are counted as `""` **plus** `None`, matching Frappe's own `ifnull(parent, '') = ''` | `test_health_checks.TestSeededReferenceData`, `TestTreeRootCounting` |

All 20 findings have a fix in the tree;
 #4, #8, #9, #10, #11, #15 additionally have a
regression assertion that fails without the fix (see `docs/TESTING.md`).

---

## 4. Residual risk register (unverified areas)

| Area | Why unverified | What a bench run must prove |
|---|---|---|
| Installation | no bench/db/redis | `install-app` completes, `after_install` creates roles/workflows/seed/surfaces |
| Migrations | no db | `bench migrate` on a fresh site **and** on a site with the old schema; patches execute |
| Schema sync | no db | every JSON field exists as a column; no orphan columns |
| Row-level security | no db | cross-unit read/list/report/API denial |
| Workflows | no db | the 6 workflows import, transitions allowed for the documented roles |
| Reports/dashboards | no db | every report executes; dashboards render |
| Scheduled jobs | no db | 4 registered jobs run without exceptions |
| Assets build | no bench (esbuild lives in `frappe/`) | `bench build --app evaluation` emits `evaluation.bundle.js/css` |
| CI | no runner | the `server` job goes green on `version-15` |

---

## 5. Audit tooling produced

* `scripts/preflight.py` — 14 contract checks (encoding, syntax, controller names,
  `NestedSet`, links, roles, hook paths, assets, locale catalogues, report SQL,
  field references, seed data, record folders, patches, modules).
* `scripts/schema_contract.py` — generates `docs/schema_contract.json` (79 DocTypes, every
  column, fieldtype, link, role) so the install gate can diff a real database against the
  contract (`--check-db`), and a test fails if the committed contract goes stale.
* `scripts/run_offline_tests.py` — 71 unit tests executed against a minimal `frappe`
  stand-in: priority scoring, Arabic matching, coordinates, and the contract checks
  themselves (including deliberately broken fixtures that must be detected).
* `docs/TESTING.md` — what each suite covers, what it cannot cover, and the bench
  commands for the rest.