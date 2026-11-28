# Project status

Live tracking document for the v15 delivery. Statuses: **Not started · In progress ·
Implemented · Tested · Verified · Blocked**.

`Implemented` = code in the tree. `Tested` = an automated test exercises it in an
environment that can run it. `Verified` = exercised on a real Frappe v15 bench.

Last updated: 2026-11-28.

---

## Workstream board

| WS | Scope | Status | Evidence / blocker |
|---|---|---|---|
| WS-0 | Repository baseline audit | **Verified** | `docs/AUDIT.md`: 19 findings, each with file, consequence, fix and verification |
| WS-1 | Install / migrate / test on a real bench | **Verified** for a fresh install (`803ff94`) and for the upgrade from an exported-standard-records site (`f4c8935`); browser rendering still unverified | fresh install (`803ff94`) and upgrade of an exported-records site (`f4c8935`) both complete: install `--force`, migrate (silent), build, `list-apps`, `run-tests` (**193 tests, OK**); `health` surface counts match the specs exactly. Browser rendering of the workspaces/dashboards still unverified |
| WS-2 | Install tooling & documentation | **Implemented + Tested** | `docs/INSTALL.md` (7 scenarios), `setup.py` idempotent hooks, `health.run_checks`, `scripts/preflight.py`, CI workflow (never executed) |
| WS-3 | Architecture | **Implemented** | `docs/ARCHITECTURE.md`; engine / controllers / permissions / builders separated; single source of truth for desk surfaces |
| WS-4 | Database & DocType integrity | **Implemented + Tested (static)**; one data-model defect resolved (`Army Chief`) | preflight: controller names, `NestedSet`, links, child tables, roles, field references, seed data, folders, patches. Runtime schema sync **unverified** |
| WS-5 | Security & access control | **Implemented, partially Tested** | 11 unit-scoped DocTypes wired, generation-based scope cache, schema guards, `frappe/tests/test_permissions.py` (bench, unrun). Classification gating on form data **not implemented** (debt #3) |
| WS-6 | Functional completeness (engine, targeting, intel, OOB, force, personnel, scoring) | **Implemented, partially Tested** | scoring/matching/coordinates covered by 64 offline tests; engine end-to-end, workflows, jobs **unverified** |
| WS-7 | UI / UX | **Implemented (baseline)** | form scripts, list views, 6 workspaces, 5 dashboards, 12 charts, 19 cards, 19 reports, 5 print formats, all **non-standard** (nothing writes into the app tree); telemetry linted offline; no browser verification done |
| WS-8 | Testing & QA | **In progress** | 268 offline tests + 193 bench tests green; sample data complete offline, **not yet loaded**; controller/engine integration, security and installation suites **not started**; `health_gate` unrun |
| WS-9 | Documentation (English) | **In progress** | README, INSTALL, ARCHITECTURE, PERMISSIONS, API (generated), ROADMAP, TESTING, AUDIT, PROJECT_STATUS, TECHNICAL_DEBT, WORKSPACE, PLATFORM-GUIDE, CONTRIBUTING, CHANGELOG exist. DATABASE, MODULES, DEPLOYMENT, TROUBLESHOOTING, MAINTENANCE, SECURITY **missing** |
| WS-10 | Deployment & production readiness | **Not started** | needs a bench to measure anything honestly |

---

## Data layers (2026-11-28) — core, and experimental on top of it

| Layer | What it is | Created by | Removed by |
|---|---|---|---|
| **Core** | 13 reference tables (146 rows) + the 6 workspaces, 19 reports, 12 charts, 19 cards, 5 dashboards, 5 print formats, 4 notifications, 6 workflows, 7 roles | `install-app`, `migrate` | nothing in this app |
| **Experimental** | **234 documents / 772 child rows** covering all 79 DocTypes: every field, every Select option, all 33 child tables, 7 trees, 6 workflows, 6 submittable DocTypes | `create_experimental_data` | `delete_experimental_data` |

The boundary is enforced in code (`evaluation/core_data.py` +
`evaluation/experimental_data/`), not just described: see
[`DATA-LAYERS.md`](DATA-LAYERS.md). The experimental loader seeds *missing* core rows
and never modifies an existing one; deletion is scoped by the dataset's own business
keys, so it cannot reach a core row.

`scripts/experimental_data_report.py` proves the dataset complete offline (CI step),
and `tests/offline/test_experimental_data.py` pins it with 48 cases, four of which are
about the layer boundary. **Not yet fully loaded on a bench** - runs 7 and 8 loaded
part of it and found four defects (§Bench run 8).

## Platform study (2026-11-28)

`docs/PLATFORM-GUIDE.md` and `docs/WORKSPACE.md` were written from the `version-15` sources
(`workspace.py`, `workspace.json`, the block renderers, `installer.py`, `esbuild`, `bench`).
Writing the workspace linter against those sources surfaced two defects in this app that no
existing check could see:

| Defect | Effect | Closed by |
|---|---|---|
| `shortcuts` child table never populated | every shortcut card empty on all six workspaces | `workspace_values()` + `test_shortcut_row_is_populated` |
| `doc_type` key written into link and shortcut rows | dead data that looked like configuration | lint rule over the real child-table field sets |

A third, structural change came out of the same reading: `after_install` built workspaces
before the charts and reports they reference. The step order is now explicit and asserted.

## Bench run 11 (2026-11-28, `b70200c`) - the load is atomic, one naming defect left

| Step | Evidence | Status |
|---|---|---|
| `git pull --ff-only` | fast-forward `e866715..b70200c`, 10 files | **Verified** |
| `clear-cache` + `restart` | web + socketio + schedule + workers restarted | **Verified** |
| `health.run_checks --kwargs '{"full": True}'` | **31 passed, 0 failed**, including the new *doctype fields match the code* | **Verified** |
| `verify_experimental_data` | `orphans` block: 4 leftover `THR-*`, plus `Gender` and `Governorate` rows that belong to other apps on the site (a world governorate list) | **Verified** - and it shows the report must be read, not trusted blindly |
| `create_experimental_data` | 3 DocTypes matched, then `SampleDataError: Governorate: [gov_nineveh] No Label is required` | **defect**: the site's DocType record names `Governorate` from a field called `label`; the app's JSON has always said `field:governorate_name`. Every *field* was present, so the new field check passed - the registered DocType differs in its `autoname` |
| after that failure | `verify` shows **only** the rows that existed before the run (units 6, genders 2, salutations 4); everything this run had inserted is gone | **Verified** - the transaction rolled back whole. This is the first bench evidence that a failed load leaves nothing behind |
| `--kwargs '{"verbose": true}'` | `NameError: name 'true' is not defined` | **the recipe was wrong** (again): `bench execute` `eval()`s the string, so it is `True` |

Fixes in the next commit: the loader names `field:`-autonamed DocTypes itself (the
declared value, which is what Frappe would compute), the health report compares DocType
*settings* as well as fields (`autoname`, `is_tree`, module, ...), and a record whose
autoname field is empty fails offline.

## Bench run 8 (2026-11-28, `2b8a436`) - fifteen more DocTypes loaded, two defects left

| Step | Evidence | Status |
|---|---|---|
| `git pull --ff-only` | fast-forward `341dc7f..2b8a436` | **Verified** |
| `create_experimental_data` | 15 DocTypes loaded (Geolocation 11, Situation Layer 6, Target Category 4, Activity Side 8, ...), then `SampleDataError: Data Change Log.source_name: unknown sample key '@queue_entity_01'` | **defect**: the insertion order was derived from Link fields only, so a `Data` field holding a docname did not constrain it |
| second `create_experimental_data` | all 15 reported `0 created / n already there`, then the same failure at `Data Change Log` | idempotency **Verified** on a 130-document partial load |
| `verify_experimental_data` | 15 DocTypes found, 19 missing, no traceback | **Verified** |
| `health.run_checks --kwargs '{"full": True}'` | **30 passed, 0 failed** ("Target Category 14 rows" - the four experimental sub-categories sit in a core table, by design) | **Verified** |
| browser, `Evaluation Unit` form | `set_open_count` 500: `Unknown column 'tabTarget.evaluation_unit' in 'WHERE'` | **defect**: `Evaluation Unit.links` declared a connection on a field `Target` does not have; `Target` was also unscoped in `permissions.py` |
| offline audit of the same class | 8 more connection entries pointed at fields that do not exist, 10 DocTypes had fields missing from `field_order` (never rendered), `Target` referenced four section breaks it did not have | **found and fixed** before the next run |

Fixes in the next commit: the order is derived from every `@key`, not just links;
`Target.evaluation_unit` exists (and the sample targets set it); 8 broken connections
repointed or dropped; 8 layouts repaired; two new preflight checks (connections,
layout) so none of that can reach a bench again; and the experimental layer split from
core data (§Data layers).

## Bench run 7 (2026-11-28, `7c34efb`) - the sample data reached a bench and failed

| Step | Evidence | Status |
|---|---|---|
| `git pull --ff-only` on `frappe.com` | fast-forward `e1682a5..7c34efb`, 24 files, 6777 insertions | **Verified** |
| `backup --with-files` | database 1.7 MiB, public 10.0 KiB, private 20.0 KiB | **Verified** |
| `migrate` | `Reports: 0 created, 19 updated`, `Notifications: 0 created, 4 updated`, `Print formats: 0 created, 5 updated`, no traceback | **Verified** (upgrade path) |
| `build --app evaluation`, `clear-cache`, `restart` | bundle built, web + socketio + schedule + workers restarted | **Verified** |
| `run-tests --app evaluation` | **193 tests, OK** | **Verified** |
| `health.run_checks --kwargs '{"full": true}'` | `NameError: name 'true' is not defined` | **the doc was wrong**, not the code - `bench execute` `eval()`s the string; recipes now use `True` |
| `sample_data.create_sample_data` | created Evaluation Unit, Evaluation Salutation, Governorate, then `SampleDataError: [geo_mosul_west] dict can not be used as parameter` | **defect**: a GeoJSON value put in a `Geolocation` field as a dict, and `"@geo_key"` references written into `Geolocation` fields |
| `sample_data.verify_sample_data` / `delete_sample_data` | `SampleDataError: Threat Assessment._match: unknown sample key '@fa_3rd_bde'` | **defect found and fixed**: lookups must be lenient about an absent parent; also deletion reset its index per DocType |
| `health.run_checks --kwargs '{"full": True}'` | **30 passed, 0 failed** | **Verified** - every query report executes |
| second `create_sample_data` | 0 created / 6 already there for the four loaded DocTypes, then the same GeoJSON failure | idempotency of the partial load **Verified** |
| `verify_sample_data` after the failure | 4 DocTypes found, 230 missing, no traceback | **Verified** (the lenient lookup) |

Fixes in the next commit: one read path (`survey()`) behind `verify` and `delete`, strict
on write and lenient on read; GeoJSON fields hold serialised strings; the corrected
`--kwargs` examples; and three new offline rules (reference placement, value shapes,
literal link targets) that make this class of defect fail without a bench. The dataset is
still **not loaded** - §5 of `EXPERIMENTAL-DATA.md` remains the open verification.

## Bench run 6 (2026-11-28, `f4c8935`) - the upgrade is clean

| Step | Evidence | Status |
|---|---|---|
| `migrate` after `git pull` | `Updating DocTypes for evaluation: 100%` → `after_migrate` → **`Reports: 0 created, 19 updated`, `Notifications: 0 created, 4 updated`, `Print formats: 0 created, 5 updated`**, no traceback | **Verified** (upgrade path) |
| `bench build --app evaluation`, `clear-cache`, `restart` | assets linked, web + socketio + schedule + workers restarted | **Verified** |
| `evaluation.health.run_checks` | 22 passed, 2 failed | the two failures were **the check's bugs**, not the site's - see AUDIT #44; fixed, expect 0 after re-running |
| surface counts from health | Workspaces 6, Reports 19, Dashboard Charts 12, Number Cards 19, Dashboards 5, Print Formats 5, Notifications 4, Workflows 6, Roles 7 | **Verified** - matches the specs exactly |
| `run-tests --app evaluation` | **193 tests, OK** | **Verified** |

That closes WS-1 for both a fresh install (`803ff94`) and an upgrade (`f4c8935`). What is
still unverified on a bench: browser rendering of the five dashboards and the six
workspaces, and `health_gate` in CI.

## Bench run 5 (2026-11-28, `0db72e7`) — adoption works, one framework guard left

| Step | Result |
|---|---|
| `clean_exported_desk_records.py --write` | **60 files deleted** (11 charts, 4 dashboards, 4 notifications, 19 cards, 5 print formats, 17 reports) |
| `migrate` → `create_reports` | **`Reports: 0 created, 19 updated`** - adoption and filter writing work |
| `migrate` → `create_dashboards` | **Failed**: `CannotChangeConstantError: Value cannot be changed for Chart Type` on `Pending Reviews Count` |
| `bench build`, `clear-cache`, `restart` | OK |
| `run-tests --app evaluation` | **193 tests, OK** |

The chart that the old fixture created has **no `chart_type` stored**, and `chart_type` is
`set_only_once`, so Frappe refuses the save that would set it (AUDIT #43). Fixed by
`desk_writer.settle_immutable_fields()`; re-run `migrate` - no cleanup step needed this
time.

## Bench run 4 (2026-11-28, `876ae46`) — the upgrade path was broken, and is now fixed

The first run after the deep clean **failed**, on the same site that had installed cleanly an
hour earlier. That is the point of re-running: the failure was in the upgrade, not the code.

| Step | Result | Cause |
|---|---|---|
| `install-app --force` | **Failed** at `create_reports`: `Cannot edit a standard report` | the site's reports are *standard* records exported by the previous version; `Report.validate` refuses any save of one (AUDIT #39) |
| `migrate` | **Failed** in `after_migrate`, same error | same |
| `bench build` | OK | - |
| `run-tests --app evaluation` | **193 tests, OK** | the test suite does not exercise the upgrade path |
| `scripts/preflight.py` | 79 DocTypes, 0 errors, **4 warnings** | the warnings are stale exported `evaluation_dashboard/*.json` in the checkout (now removable with `scripts/clean_exported_desk_records.py`) |
| `scripts/run_offline_tests.py` | **192 tests, 2 failed** | the two failures are the fixture guards finding those same stale exports - they were right |
| browser console | `KeyError: 'priority_range'` on `CARVER Matrix`; `"" is not a valid color` on every line/bar chart; a blank tree page with `message: Array(0)` | AUDIT #40, #41, #42 |

Fixed since: standard-record adoption, the report filter override, the chart colour, the
cleanup script, a tree-root health check, and preflight validation of
`override_doctype_class`. **Status: implemented and tested offline; the upgrade itself is
still to be verified on the bench** (re-run §6.1 of `docs/INSTALL.md`).

## Bench verification 2026-11-28 (second run, commit `803ff94`)

The install finally completed end to end. Every line below is from the owner's log on
`frappe.com` (frappe 15.127.1) - this is the first time the word *Verified* is justified
for the installation workstream.

| Gate | Evidence | Status |
|---|---|---|
| `install-app evaluation --force` | `Installing evaluation...` → DocTypes 100 % → `Evaluation app initialised successfully.` | **Verified** |
| `after_install` | `Reports: 17 created`, charts + number cards + 4 dashboards, `Notifications: 4 created`, `Print formats: 5 created` | **Verified** |
| `migrate` | full run, `after_migrate` executed, `Reports: 0 created, 17 updated` (idempotent) | **Verified** |
| `bench build --app evaluation` | esbuild produced `evaluation.bundle.*.js` + css + css-rtl, `Application Assets Linked` | **Verified** |
| `clear-cache` + `restart` | web, socketio, schedule and both workers restarted | **Verified** |
| `list-apps` | `evaluation 0.1.0 arena/af55ed9d-evaluation` | **Verified** |
| `run-tests --app evaluation` | **193 tests, OK, 0 failures, 0 errors** | **Verified** |

What that run also exposed, and what this deep clean closed:

* every standard document the builders create was being **written into the app source tree**
  by developer mode (60+ files per migrate);
* charts, cards, dashboards, notifications and print formats were all filed under the
  `Evaluation` module regardless of their domain;
* charts and cards were built **twice** per run (`after_migrate` asks twice);
* two number cards could never return a non-zero value (`start_of_event = "Today"` on a
  `Date`, `workflow_state = "Active"` on a workflow that never reaches it) and one card
  was an exact duplicate of another on the same dashboard.

## Bench run 2026-11-28 (owner's site `frappe.com`, frappe 15.127.1)

The first real install reached `after_install` and produced evidence for the whole
pipeline. Status words follow the register: *Implemented* / *Tested offline* / *Verified by
bench log*.

| Observation | Reading | State |
|---|---|---|
| preflight 79 DocTypes, 0 errors, 0 warnings | the wildcard `doc_events` warning is gone (AUDIT #38) | **Verified** |
| offline suite 131 → 194 → 224 → 268 tests, 0 failed | grew with every fix; still green | **Verified** |
| `bench --site frappe.com migrate` reached `after_migrate`, then `create_custom_fields()` raised `ValidationError: A field with the name entity_extraction_done already exists in Daily Activities` | five Custom Fields duplicated fields their DocType already ships; the throw lands **after** the DocTypes are synced | **fixed, awaiting re-run** |
| `install-app evaluation --force` got past `add_module_defs` and `sync_for` (79 DocTypes), then failed in the same `create_custom_fields()` | `--force` did its job: the module-def blocker is gone | **fix verified by log** |
| `run-tests --app evaluation` → 190 tests, 3 errors + 2 failures | errors: `super().on_trash()` on `Document` (no such method in v15); failures: priority band fixture drift, scope epoch masked by the request cache | **all three fixed, awaiting re-run** |
| `list-apps` lists `evaluation 0.1.0` although `after_install` never completed | the site records the app as installed; the desk surfaces are therefore absent | re-run `install-app --force` to complete `after_install` |

## This session (2026-11-28)

| Task | Status | Files | Tests |
|---|---|---|---|
| Verify the reported 230-file restructuring | Verified | — | `git diff --stat efaf7f8d HEAD` |
| Produce the baseline audit document | Verified | `docs/AUDIT.md` | 19 findings recorded |
| Schema-contract check: Python and JS field references vs DocType JSON | Tested | `scripts/preflight.py` | `tests/offline/test_preflight_contracts.py` (6 drift cases) |
| Fix `target.LIVE_STATES` (`Active` is not a Target workflow state) | Tested | `evaluation/targeting/doctype/target/target.py` | `test_target_scoring.py::test_live_states_exist_in_the_workflow` |
| `expire_targets` records the acting user instead of hard-coded `Administrator` | Tested | same | covered by the same module's fake-document tests |
| Bound the GeoLocation name-collision loop (was `while exists():` — can hang a job) | Tested | `activity_processing_engine/coordinate_normalizer.py` | `test_coordinates.py::test_collision_search_is_bounded` |
| Offline unit-test harness (no bench needed) | Tested | `tests/offline/*`, `scripts/run_offline_tests.py` | 71 tests, 0 failures |
| Wire offline tests into CI static job | Implemented | `.github/workflows/ci.yml` | workflow parses as YAML; never executed |
| Schema contract generator + checker (`--write`, `--check-db`) | Tested (generator) | `scripts/schema_contract.py`, `docs/schema_contract.json` | `test_schema_contract.py` (7 tests) |
| Tree-metadata contract check (`is_tree` ⇔ `lft`/`rgt`), found `Army Chief` | Tested | `scripts/preflight.py` | preflight warning + debt #8 |
| **Promote `Army Chief` to a document DocType** (product decision), convert `Force Arrangement.army_chief` from Table to Link, data-preserving patch | Implemented, **Tested (contract)** | `personnel/doctype/army_chief/*`, `order_of_battle/.../force_arrangement.json`, `patches/v0_2/promote_army_chief.py`, `patches.txt` | `test_army_chief_promotion.py` (143 assertions across 9 tests); patch execution itself needs the bench |
| New links/tables contract (a `Link` may not target a child table) | Tested | `scripts/preflight.py` | `test_preflight_contracts.py::test_link_to_a_child_table_is_reported` |
| Schema contract split into `links` and `tables` | Tested | `scripts/schema_contract.py`, `docs/schema_contract.json` | `test_schema_contract.py` |
| Offline suites grown to 71 tests | Tested | `tests/offline/*` | `python scripts/run_offline_tests.py` |
| Tracking documents | Implemented | `docs/PROJECT_STATUS.md`, `docs/TECHNICAL_DEBT.md`, `docs/TESTING.md` | — |

Nothing from this session is `Verified`: verification requires the bench (WS-1).

---

## What WS-1 needs (gate definition)

Exact sequence, to be run by or for the owner of a v15 bench:

```bash
cd <bench>
bench --site <site> list-apps
bench get-app evaluation /home/user/evaluation
bench --site <site> install-app evaluation
bench --site <site> migrate
bench build --app evaluation
bench --site <site> clear-cache
./env/bin/python apps/evaluation/scripts/health_gate.py --site <site> --full
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app evaluation
```

Gate passes when: `install-app` and `migrate` exit 0, `health.run_checks` reports
`0 failed`, and `run-tests` is green. Any failure is fixed at the source and the
corresponding assertion is added to `scripts/preflight.py` or `tests/offline/` when it is
statically detectable.

---

## First bench run (2026-11-28) - what it proved

Owner's environment: `bench` 5.31.0, python venv `frappe@green`, site `frappe.com`
with `frappe, business_theme, erpnext, hrms` already installed.

| Step | Result |
|---|---|
| `bench get-app ... --branch arena/af55ed9d-evaluation` | clone OK (501 objects), `uv pip install -e` OK, `yarn install` OK |
| automatic `bench build --app evaluation` | **failed**: `TypeError [ERR_INVALID_ARG_TYPE]: paths[0] must be of type string` at `esbuild.js:192` |
| `bench --site frappe.com install-app evaluation` | **failed**: `Exception: App evaluation not in apps.txt` |
| `bench --site frappe.com migrate` | ran for the other four apps; evaluation was not installed, so no app patches ran |

**Root cause (fixed in `evaluation/patches.txt`).** `bench.utils.is_frappe_app()` decides
whether a directory is an app by globbing `<app>/*/hooks.py`, `<app>/*/modules.txt` and
`<app>/*/patches.txt` - one level deep. This repository kept `patches.txt` at the root
(where Frappe itself never looks), so bench classified the clone as not-an-app and dropped
it from `sites/apps.txt`. `esbuild` then found no public path for `"evaluation"`
(`TypeError`), and `frappe.installer` refused the missing entry. Every real app keeps the
file inside its package (`frappe/patches.txt`, `erpnext/patches.txt`); this app now does too.

**Secondary notes from the same run**

* `bench get-app` names the git remote `upstream`, not `origin` - pull with `git pull`
  (the branch tracks `upstream`), not `git fetch origin`.
* `bench setup requirements` re-installs every app in the bench (8 here); it is not needed
  for this app, which has no Python dependencies.
* The site carries ERPNext and HRMS. `validate_common_rules` is registered on `"*"` but
  returns immediately unless `doc.meta.module` belongs to this app, so foreign documents
  are unaffected (only the preflight warning about the hook's cost remains).
* Assets, translations and `supervisorctl restart` all completed - the failures are limited
  to the two steps above, not to the app's Python code.

**Verified on the bench (python 3.12):** the static layer ran in the owner's environment and
agreed with the sandbox - `scripts/preflight.py` -> `79 DocTypes, 0 errors, 1 warnings`, and
`scripts/run_offline_tests.py` -> `96 tests, OK`. That upgrades WS-8's static layer from
"tested in the sandbox" to "verified on a v15 bench interpreter"; it says nothing about
install/migrate, which had not run yet.

### Fourth run: DocType sync passed, Module Defs blocked the retry

After `aa00e75` the fixtures imported cleanly and sync completed, then the installer stopped at
`add_module_defs()`:

```
DuplicateEntryError: ('Module Def', 'Reconnaissance', IntegrityError(1062, "Duplicate entry
'Reconnaissance' for key 'PRIMARY'"))
```

Not an app defect: the **previous** failed run had already created the eight Module Defs and
died later, in `sync_for()`. `frappe/installer.py` calls
`add_module_defs(name, ignore_if_duplicate=force)` before `sync_for`, so a retry without
`--force` always trips over its own leftovers. The documented resume is
`bench --site <site> install-app <app> --force` (INSTALL §9, with a table of what the flag
changes). The app is still not installed; `after_install` has still never run.

### Third run: `install-app` reached the DocTypes and failed on a fixture shape

With the bench healthy (`list-apps` clean, `apps.txt` repaired, 9 apps), `install-app
evaluation` began syncing and failed at 93%:

```
Updating DocTypes for evaluation : [====93%]
An error occurred while installing evaluation: 'str' object does not support item assignment
```

Cause: `Activity Intelligence Report` (and later `Data Review Queue Report`) stored
`filters` - a **child table** (`Report Filter`) - as a JSON string. The importer does
`doc.update(row)` → `extend(field, value)` → `append('[')`, so it walked the string
character by character. Both fixtures now carry a list of rows; preflight's new
`check_fixture_shapes` checks every shipped fixture's child tables, and two tests pin it
(one fails on the real files if the string form returns, one on a synthetic fixture).

The site is left with the app's DocTypes partially imported and **no** `evaluation` entry in
`installed_apps`, so `install-app` has to be re-run after this fix.

### Second run (same day): the repair instruction was wrong

The app fix (`evaluation/patches.txt`) reached the owner's bench, `pip install -e` and
`preflight`/`96 offline tests` passed there - but the suggested one-liner
`echo evaluation >> sites/apps.txt` corrupted `sites/apps.txt`: its last line
(`naidapa_theme`) had **no trailing newline**, so the append produced one ghost app,
`naidapa_themeevaluation`, and lost both real ones. Symptom: every `frappe.init` died with
`ModuleNotFoundError: No module named 'naidapa_themeevaluation'`, and `install-app` still
said "App evaluation not in apps.txt".

Fix: `scripts/register_app_in_bench.py` (12 tests) repairs the file - splits a merged line,
drops blanks/duplicates, keeps `frappe` first, guarantees a trailing newline, writes a
`.bak`. It is now the documented step 2.2a in INSTALL; the naive `echo >>` idiom is called
out as unsafe.

**Not yet proven:** `install-app`, `migrate` (incl. `v0_2/promote_army_chief`), `bench build`
after the fix, `run-tests --app evaluation`, `health_gate`.

## Why the GitHub Actions route is not usable yet

The owner chose GitHub Actions as the bench. Verified on 2026-11-28 from this sandbox as
`mohajdjhd57-lab`:

| Probe | Result |
|---|---|
| `gh run list` / `gh workflow list` | empty |
| `GET /repos/.../actions/runs` | `total_count: 0` (the workflow has never run) |
| `GET /repos/.../actions/permissions` | `403 Resource not accessible by integration` |
| `POST /actions/workflows/ci.yml/dispatches` | `404 Not Found` |

So the workflow exists in the repository but the token cannot dispatch it. Two things must
change before CI can be the bench: (a) Actions enabled/authorised for the repository and
the token, and (b) the commit under test pushed — CI tests a commit, not this working tree,
and this session is under instructions not to commit or push. Even then, CI on a private
repository consumes Actions minutes.

Meanwhile the `server` job was hardened against the failures that most often bite a first
run (service host/port config for MariaDB and Redis, and a real health gate instead of
`bench execute`, which always exits 0). **None of that is verified** — the job has never
executed.

## Open questions for the product owner

1. Bench path and site name (or confirmation that no bench exists yet, in which case a
   throwaway `bench init --frappe-branch version-15` on a machine with MariaDB/Redis is the
   prerequisite). *Alternatively:* enable Actions, permit a commit+push, and let the
   `server` job be the bench — that requires the owner to lift the "do not commit" rule for
   this session.
2. ~~`Army Chief` is a child table~~ **decided**: promoted to a document DocType (v0.2
   patch). Remaining sub-question: should the Employee-derived fields (bank details,
   exit interview, contract dates) stay on it, or be trimmed once existing data is
   reviewed?
3. Is ERPNext part of the target stack, or Frappe only? Current `required_apps = ["frappe"]`.
