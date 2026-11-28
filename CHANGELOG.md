# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the
project uses [Semantic Versioning](https://semver.org/).

## 2026-11-28 — bench run 11: atomicity proven, naming taken off the site

Run 11 confirmed two things and found one. Confirmed: the three-phase load leaves nothing
behind when it fails (a rollback, verified on the site) and the field check catches
registry drift. Found: `Governorate` still refused to be named — `No Label is required` —
while every field the app ships existed on the site.

### Fixed
- **`field:`-autonamed DocTypes are named by the loader.** Frappe builds the name from
  the DocType record in *its* registry, and `frappe.com` has one that looks for a field
  called `label` on `Governorate` (the file has always said `governorate_name`). The
  loader now sets the docname itself from the declared value - identical on a healthy
  site, immune to a registry that disagrees - and series-named DocTypes still let Frappe
  count.
- **The health report compares DocType settings, not just fields.**
  `doctype definitions match the code` covers `autoname`, `module`, `is_table`,
  `is_single`, `is_tree`, `nsm_parent_field` and `title_field`; a site whose record
  differs from the file now says so by name. `meta_drift()` is the pure decision.

### Added
- Offline rule: a DocType named from a field (`autoname: "field:<x>"`) must have that
  field set on every record - the message Frappe prints for the alternative names no
  field at all.
- `verify_experimental_data` grows `orphans`: rows in the experimental DocTypes that no
  declaration matches (a failed load from an older revision, or another app's documents in
  a shared table). Reported, never deleted.
- 8 new tests (301 total).

## 2026-11-28 — bench run 10: the hooks run last, and a failed load leaves nothing

Run 10 got through twenty-four DocTypes and stopped on `Daily Activities
[activity_patrol_01]`: *"Could not find Linked Target: Ammunition Depot Alpha"*, raised
from the app's own submit hook. Two things were wrong, and the way the loader handled the
failure made the next run look worse than it was.

### Fixed
- **A label where a docname belongs.** `Daily Activities.linked_target` is a `Data` field,
  so Frappe stores any string; `after_submit_activity` copies it into
  `Intel Report.linked_target`, which is a **Link**. "Ammunition Depot Alpha" is that
  target's `target_name` - its docname is a series value. The activity now points at
  `@tgt_ammo_depot`, resolved in the patch pass. `coverage.py` knows the pair
  (`COPIED_INTO_LINKS`) and refuses a non-docname value - that is what would have caught
  it offline.
- **Workflow actions ran before the links they need.** The load is now three phases:
  insert (drafts), patch (deferred references, held-back child rows), transitions
  (actions, submits, cancels). Hooks that *write* documents therefore run when everything
  they reference exists. Only records created in this run are transitioned, so a second
  `create` cannot replay a transition.
- **A failed load left twenty DocTypes behind.** Commits are gone from the per-DocType
  loop: the dataset is one transaction, rolled back whole on error. Run 10's second
  attempt reported "0 created, 14 already there" for rows the first attempt had left
  behind - an artefact of that commit pattern, not of the data.
- **`No Label is required`** - the second run stopped on `Governorate [gov_nineveh]`
  because the site's DocType registry had no `governorate_name`, so the autoname had
  nothing to build a name from. Frappe drops fields it does not know *silently*, which is
  why the message named nothing. `health.run_checks` now compares every JSON field with
  the site's meta (*doctype fields match the code*), `evaluation.health.resync_doctypes()`
  force-reloads them, and the loader refuses to run against a registry older than the app.

### Added
- `evaluation.health.field_drift()`, `schema_drift()`, `resync_doctypes()` - the drift is
  reported by name and fixable with one command.
- Teardown also removes a `Target` the submit hook had to nominate (found through the
  activity's `linked_target`), not only the intel reports.
- 13 new offline tests (295 total): the three phases and their order, atomicity, the
  copied-link rule, the registry guard, and the drift helper.

## 2026-11-28 — bench run 9: the controller is the specification

Run 9 was green except for one thing: `create_experimental_data` aborted on
`Force Arrangement [fa_3rd_bde]` with *"Sub-units must belong to the same Evaluation Unit
as their parent (Northern Evaluation Directorate)"*. Every offline gate had passed - the
rule lives in `validate_force()`, not in the DocType metadata, so nothing could see it.
The dataset was wrong (branches declared their own units under a Northern parent) **and**
the checker was blind. Both are fixed, and the delete path - never exercised on a bench -
was audited against the framework before it could fail the same way.

### Fixed
- **The force tree is scoped to one evaluation unit.** New `_settle_force_tree()` in
  `records_battlefield.py` cascades the root's `evaluation_unit` down
  `parent_force_arrangement` and sets `is_group` from the children a node actually has,
  exactly as the controller would. The semantic change: branches now report under the
  parent's unit (`fa_3rd_bde`, `fa_5th_arty`, `fa_9th_bn`, ... -> Northern), overriding the
  per-branch units declared earlier. The other units still exist in the organisation tree.
- **Delete would have stopped on the first submitted document.** `delete_doc` rejects a
  submitted row even with `force=1` (`check_permission_and_not_submitted` ignores it), and
  the dataset submits six documents and approves several through workflows. Teardown now
  cancels first, then deletes.
- **Delete would have stopped on a tree parent and on the audit tables.** `NestedSet.on_trash`
  refuses a node with children, so trees are now walked leaf-first
  (`dataset.deletion_order()`); `Data Change Log` and `Data Review Decision` raise from
  `on_trash` by design, so only those two are deleted with `ignore_on_trash=True`
  (declared once, in `dataset.AUDIT_DOCTYPES`). A row that still cannot be removed is
  reported as `skipped` instead of aborting the run.

### Added
- **The controller's cross-field rules are now offline checks** (`coverage.py`):
  scoped trees, `is_group` vs. actual children, ordered date ranges, operation task phases,
  a single score-card subject, criteria-group duplicates and zero weights, casualty totals
  against personnel lines, one default unit, unique abbreviations after normalisation, no
  future date of birth, and **column widths** (`Data`/`Link`/`Select` are `varchar(140)`
  unless the DocType sets `length`; `_validate_length` raises rather than truncating).
- **Trees must be declared parents-first** - `NestedSet.on_update` loads the parent row, so
  a child declared before its parent fails on the site and nowhere else.
- Ten new offline tests (282 total): deletion order covers every record exactly once,
  trees are leaf-first, non-trees keep declaration order, `AUDIT_DOCTYPES` matches the
  controllers that refuse deletion, and six deliberate dataset breakages are caught by
  `check()`.

### Changed
- `docs/EXPERIMENTAL-DATA.md`: the checks table grew the controller rules, the widths, and
  the parents-first rule; *Removing it* now documents the three framework rules delete has
  to satisfy and the `skipped` behaviour.

## 2026-11-28 — bench run 8: the layers get names, the order gets honest

The third attempt on `frappe.com` loaded fifteen DocTypes, then stopped on
`Data Change Log.source_name: unknown sample key '@queue_entity_01'`; the browser,
opened on an `Evaluation Unit`, threw `Unknown column 'tabTarget.evaluation_unit'`.
Both are fixed here, together with everything the second one led to - and the dataset
is now an explicitly separate layer from the data the app ships.

### Added
- **Two data layers, named and enforced.** `evaluation/core_data.py` owns the core
  layer (13 seeded reference tables, derived from `BOOTSTRAP_DOCS`, plus the desk
  surfaces) and offers `ensure_core_data()`, `missing_core()`, `status()`.
  `evaluation/experimental_data/` is the experimental layer - renamed from
  `sample_data`, with `create_experimental_data` / `verify_experimental_data` /
  `delete_experimental_data` as the commands. `evaluation/sample_data` and
  `evaluation.demo_data` remain as shims, so every existing recipe still resolves.
  [`docs/DATA-LAYERS.md`](docs/DATA-LAYERS.md) is the contract; four offline tests
  pin it (core list derived from the seed data, no experimental record able to
  collide with a core row, delete scoped by declaration, old paths still working).
- `Target.evaluation_unit` - the field the *Connections* tab and the row-level scope
  both already assumed. 13 sample targets set it, and `permissions.py` now scopes
  them like every other unit-owned document.
- Two preflight checks: **connections** (`links[]` must filter on a Link field that
  exists on the linked DocType) and **layout** (every field must appear in
  `field_order`, and every `field_order` entry must be a real field). Both would have
  caught this run's failures before the bench.

### Fixed
- **Insertion order ignored references outside Link fields.** `order()` derived
  dependencies from Link fields only, so `Data Change Log` - which stores a docname in
  the plain `Data` field `source_name` - was inserted before the `Data Review Queue`
  rows it names. Every `"@key"` is a dependency now, whatever the field type.
- **Eight connections pointed at fields that do not exist**, each one a 500 on the
  source form: `Intel Report -> Target.source`, `Force Arrangement -> Target.assigned_unit`,
  `Governorate`/`Governorate Directorate`/`Insulation -> Target.*`,
  `Operation Order -> Force Arrangement.force_arrangement`, and `Target -> Target.target_name`
  (a Data field). Repointed where the intended field exists, dropped where nothing does.
- **Ten DocTypes had fields missing from `field_order`** (they never rendered in the
  desk) and `Target` referenced four section breaks it did not have; `Target.operation_order`
  was invisible. Layouts repaired, and the new preflight check keeps them so.

### Changed
- `scripts/sample_data_report.py` -> `scripts/experimental_data_report.py`, and its
  output names both layers; `tests/offline/test_sample_data.py` ->
  `test_experimental_data.py`; `docs/SAMPLE-DATA.md` -> `docs/EXPERIMENTAL-DATA.md`.
- Offline suite: 268 -> 272 tests.

## 2026-11-28 — bench run 7: reading the dataset back, on a site that has none

`7c34efb` pulled and migrated cleanly on `frappe.com` (`Reports: 0 created, 19 updated`,
`Notifications: 0 created, 4 updated`, `Print formats: 0 created, 5 updated`,
`193 tests, OK`). The sample-data commands then failed - the first bench contact the new
code had, and it found two defects that no offline test could have reached.

### Fixed
- **`verify_sample_data` and `delete_sample_data` raised `SampleDataError` on an empty
  site.** A record's business key can contain a link - a Threat Assessment is keyed by its
  sector, a Casualty Report by its force - and the key was resolved against an index that
  only holds documents already found. When the parent is missing the reference cannot
  resolve, and the lookup raised instead of answering *"not on this site"*.
  Resolution is now **strict when writing** (an unknown key is still a declaration error)
  and **lenient when looking up** (an absent parent means the child is absent too).
- **`delete_sample_data` could never delete a link-keyed record**, even on a fully loaded
  site: it reset its index for every DocType, so a child could not see the parent names
  resolved later in the reverse walk. Both `verify` and `delete` now share one read path,
  `survey()`: identities are resolved in insertion order (parents first), then deletion
  runs in reverse.
- **Every documented `--kwargs` example was wrong.** `bench execute` runs `eval()` over the
  string, so `--kwargs '{"full": true}'` is a `NameError`, not a boolean. README, INSTALL,
  TESTING, CONTRIBUTING and EXPERIMENTAL-DATA now use Python literals (`True`), and the docs say
  why.

### Added
- The checker validates `_match`: its fields must exist and its `@references` must point at
  real sample keys, so a business key cannot quietly aim at nothing.
- 3 tests on the lookup contracts (absent parent → `None`, present parent → resolved filter,
  strict resolution still raises). Offline suite: 261 → 264.

### Fixed (same run, second attempt): the GeoJSON fields
`create_sample_data` then loaded four DocTypes and stopped on
`[geo_mosul_west] dict can not be used as parameter`.

- **`Geolocation` fields were given dicts.** Frappe serialises a dict for a `JSON` field
  and for nothing else, so the value reached the driver. `map` and `spread_map` now hold
  GeoJSON **strings**.
- **`Geolocation` fields were also given `"@geo_key"` references** - 32 of them, on
  `Force Arrangement`, `Enemy Order of Battle` and `Intel Report`. Those fields hold
  GeoJSON, not a link, so a reference would have stored a docname in a map column. They now
  hold GeoJSON built from the Geolocation record's own coordinates
  (`records_masters.geojson()`), one source for a point.

### Added (the rules that make that impossible again)
- `_check_value_shapes`: a dict only in a `JSON` field, a list only in a table.
- `_check_value_shapes`: a `"@key"` only in a link field (`Data Change Log.source_name` is
  the documented dynamic-reference exception).
- `_known_docnames` + the literal check, in parent **and** child rows: a link written as
  text must name a seeded row or a sample record whose docname is fixed by a `field:`
  autoname. 361 child-row literals used to be unchecked; a typo in
  `Readiness Line.readiness_metric` would have failed on the site.
- `child_row_count()` now counts `_append` rows, so the report and the public API agree
  (772 rows).
- 4 tests. Offline suite: 264 → 268.

## 2026-11-28 — bench run 3: upgrading a site that was installed the old way

The first install on the owner's bench after the deep clean aborted, and the browser
console showed three more defects. All five are fixed here.

### Fixed
- **Install/migrate aborted with *"Cannot edit a standard report"*.** Records created by an
  older version are stored as *standard* documents and `Report.validate` refuses every save
  of one. `desk_writer.adopt_standard_record()` now clears the flag with a direct write
  before saving, so the specs can take the records over.
- **Every Query Report 500'd on an empty filter** (`KeyError: 'priority_range'` on
  `CARVER Matrix`). The desk sends only the filters that have a value and Frappe hands that
  dict to `frappe.db.sql` unchanged. `evaluation.overrides.EvaluationReport` fills the
  declared filters with `None` first (hooked through `override_doctype_class`).
- **Charts logged `"" is not a valid color`.** The specs declared a colour for every chart
  and `chart_values()` wrote every field except `color`.
- Reports now also write `description`, and `preflight` validates the new
  `override_doctype_class` target.
- `health.run_checks` reports a tree DocType whose rows have no root - the blank tree page
  (`message: Array(0)`) seen in the browser console.

- **Migrate aborted with `CannotChangeConstantError: Value cannot be changed for Chart
  Type`.** `Dashboard Chart.chart_type` and `document_type` (and `Notification.channel`) are
  `set_only_once`; the chart imported from an old fixture has no `chart_type` at all, so
  Frappe refused every save that would set it. `desk_writer.settle_immutable_fields()`
  fills an empty immutable field with a direct write, drops it when it already matches, and
  raises with both values when the spec really conflicts with the stored record.

- **`health.run_checks` reported two failures on a healthy site.** It demanded an
  `Evaluation Unit`, which the app never seeds (units are your data), and it counted tree
  roots with `IN ('', NULL)`, which never matches a NULL row - so `Target Category`, whose
  roots store NULL, looked rootless. The reference list now comes from `BOOTSTRAP_DOCS`, and
  roots are counted as `""` plus `NULL`, exactly like Frappe's own
  `ifnull(parent, '') = ''`.

### Added
- **Sample data for all 79 DocTypes** (`evaluation/experimental_data/`): 234 documents and
  767 child rows describing one northern sector - an evaluation directorate, a task
  force four levels deep, an opposing corps, 10 daily observations, 8 intel reports,
  13 targets, 6 operation orders, 5 situation reports, 5 threat assessments, 6 casualty
  reports, 10 criteria, 5 score cards and a full data-review queue. Every required
  field, every Select option, every child table, every tree level, every workflow state
  and every document status is exercised at least once.
  `scripts/experimental_data_report.py` proves that offline (and gates CI);
  `tests/offline/test_sample_data.py` covers it with 37 cases.
  The old `demo_data.py` dataset (a dozen records, several of them using field names that
  did not exist) is replaced by a compatibility shim over the new loader.
- `scripts/clean_exported_desk_records.py` - deletes the desk-record JSON that an older
  version exported into the checkout, **before** the migrate that adopts the records.
  `docs/INSTALL.md` §6.1 explains the two-step upgrade.
- The loader refuses to write an incomplete dataset (`_check_declarations`) and leaves a
  link to a framework master this site lacks empty instead of aborting the load.
- Offline suite: 194 → 261 tests.

## 2026-11-28 — deep clean

The bench run went green (install, migrate, build, `run-tests`: 193 tests). This pass
cleans up everything that run exposed plus the dead weight around it.

### Changed
- **The desk is no longer exported into the app.** Every builder used to create
  *standard* documents, and with `developer_mode` on Frappe wrote 60+ JSON files into
  `apps/evaluation` on each install and migrate. Records are now created as non-standard
  documents; `evaluation/workspace_builder.py` and friends remain the single source of
  truth, and `docs/WORKSPACE.md` explains why.
- **Every record is filed under its own module.** Charts, cards and dashboards take the
  module of the workspace that declares them; print formats and notifications take the
  module of the DocType they print/watch. Everything used to be `Evaluation`.
- Charts and number cards are built **once per run** (`_ensure_charts_and_cards`), not
  twice.
- `evaluation.health` derives its expected counts from the same specs the installer uses,
  so a spec that changes can no longer drift away from the health check.

### Fixed
- `Observations Today` compared a `Date` column to the string `"Today"`; it now uses the
  `Timespan` operator. It returned 0 for ever.
- `Active Targets` filtered on workflow state `"Active"`, which the Target workflow never
  reaches; it now filters on `LIVE_STATES` (`Validated`, `Approved`). It returned 0 too.
- `Units Under Observation` was an exact duplicate of `Observed Units` and both were on
  the Recon Overview dashboard.
- `README.md` and `docs/INSTALL.md` documented `evaluation.demo_data.clear_demo_data`; the
  function is `delete_demo_data`.

### Fixed (second wave)
- **Reports never wrote their filters or roles.** Every spec declared them and
  `build_reports()` silently dropped both, so all 17 reports opened with a bare table and
  no way to filter. `report_type` was hard-coded to `Query Report` as well.
- **The two Script Reports existed only as fixture JSON** — `Activity Intelligence Report`
  and `Data Review Queue Report` were imported from the tree and unknown to the specs.
  They are specs now (with their filters and roles) and the JSON is gone.
- **`Pending Reviews` dashboard and its chart/card** were the same kind of orphan; they are
  now declared by the dashboard spec, which is what lets a module without a workspace ship
  telemetry at all. The shipped chart was a `Group By` chart with **no group field**, so it
  could only ever render an empty frame; it now groups by `item_type`.
- **`doc_events["*"]` is gone.** `validate_common_rules` ran for every document of every
  app on the site (ERPNext and HRMS included). It is now the first `validate` handler of
  the 79 DocTypes this app ships, read from the tree in `hooks.py`.

### Removed
Dead code, each verified unreferenced: the old spec helpers `_upsert`/`_link`/`_card`,
`has_activity_permission`/`has_intel_permission` (silently shadowed by the generated
permission hooks), `days_between`/`freshness_label`/`is_stale`,
`flag_missing_observations`, `evaluation/data_review_center/dashboard.py`, and the test
helper `seed_documents`.

### Added
- `scripts/workspace_lint.py` now lints the **telemetry**: number-card filters against the
  real field types, Select options and each DocType's workflow states; chart group-by and
  value fields; duplicate cards; and entries no workspace or dashboard renders.
- `docs/API.md` — all 37 whitelisted endpoints, generated by `scripts/api_index.py` and
  checked by `tests/offline/test_api_doc.py`.
- `tests/offline/test_docs_commands.py` — every `bench execute` and `python scripts/…` the
  docs print must resolve.
- `tests/offline/test_framework_contracts.py` gained a hook-target check: every dotted path
  in `hooks.py` must resolve to a callable.
- `ruff format` applied across the repository (63 files) — `TECHNICAL_DEBT` #5 and #10
  closed.
- `tests/offline/test_desk_surfaces_source.py` — no desk record may ship as fixture JSON
  (with a negative control that proves the scan bites), report filters/roles are written,
  Script Report modules exist and define `execute()`, dashboard-level telemetry is built
  once and groups by a real field.
- `tests/offline/test_framework_contracts.py` gained a `doc_events` contract: no wildcard,
  every shipped DocType runs the common rules first, every handler is a list of paths.
- Offline suite: 144 → 194 tests.

## [Unreleased]

### Added
- `docs/PLATFORM-GUIDE.md`: a source-grounded Frappe v15 development and operations guide
  (bench/site/app anatomy, DocType + lifecycle hooks, data access, transactions, permissions,
  HTTP API, background jobs, caching, assets, desk surfaces, translations, testing, fixtures,
  patches, deployment, performance, security, review checklist) plus how this app maps onto it.
- `docs/WORKSPACE.md`: the Workspace feature in depth — document schema, `content` block
  types and the 12-column width mapping, sidebar grouping algorithm, shortcuts, visibility
  and ordering rules, three build methods, design patterns, debugging table.
- `scripts/workspace_lint.py` + `tests/offline/test_workspace_surfaces.py` (19 tests): offline
  validation of desk workspaces against the v15 rules.
- `scripts/register_app_in_bench.py`: repairs `sites/apps.txt` (splits an app name that a
  missing trailing newline merged into the previous line, removes duplicates, keeps
  `frappe` first, writes a `.bak`). Thirteen tests; dry run by default, and it refuses to
  write a file that still names an entry with no app directory rather than "repairing" it
  into a different broken state.
- `scripts/health_gate.py`: turns `evaluation.health.run_checks` into a real gate
  (exits 1 on a red check, 2 when it cannot run) because `bench execute` always exits 0;
  wired into the CI `server` job. Covered by `tests/offline/test_health_gate.py`.
  Takes `--site`, or falls back to `sites/currentsite.txt`.
- `tests/offline/` + `scripts/run_offline_tests.py`: 64 unit tests that run without a
  bench (priority scoring, Arabic name matching, coordinate normalisation, and the
  contract checks themselves), wired into the CI static job.
- `scripts/preflight.py`: field-reference check (Python `self.x` / `doc.get("x")` /
  `self.append("x")` and JS `frm.doc.x` / `set_value` against the DocType JSON),
  record-folder check, `patches.txt` check, seed-data and workflow-role check,
  query-report column/placeholder check.
- `scripts/schema_contract.py` + `docs/schema_contract.json`: the expected schema of all
  79 DocTypes, with a `--check-db` mode that diffs a migrated database against it.
- `docs/AUDIT.md`, `docs/PROJECT_STATUS.md`, `docs/TECHNICAL_DEBT.md`, `docs/TESTING.md`.

### Fixed
- **Install blocker.** Five `CUSTOM_FIELDS` entries re-declared fields that their DocType
  already ships (`Daily Activities.entity_extraction_done`, `extraction_summary`;
  `Personality.normalized_name`, `extraction_confidence`, `verification_status`). Frappe's
  `Custom Field.validate()` rejects those, so `install-app` and every `migrate` aborted after
  the DocTypes had been synced. The specs are gone (the fields live in the DocType JSON, with
  `read_only`/`in_list_view` the Custom Field never had) and `create_custom_fields()` now
  skips any field the target DocType already provides.
- `MasterRecord.on_trash()` called `super().on_trash()`, which does not exist on v15's
  `Document` (only on `NestedSet`): deleting any non-tree master record raised
  `AttributeError`. The parent hook is now called only when a base class provides one.
- `permissions._scope_epoch()` read the epoch through the per-request cache, hiding a bump
  made in the same request; it now reads with `expires=True`.
- Desk builders no longer swallow failures: `evaluation/desk_writer.save_standard_doc()`
  raises with the doctype and name, and `setup.insert_if_missing()` no longer hides
  `ValidationError` (only `DuplicateEntryError`, an idempotency race, is tolerated). A failed
  chart or report now stops the install instead of leaving a "successful" install with empty
  workspace blocks.
- `evaluation/tests/test_core.py::test_priority_score_bands` used a `priority` attribute
  Target does not have and `confidence = "Probable"`, which is not in the Select; the case
  scored 50.0 and failed. Rewritten with valid vocabulary plus exact-composition and
  unrated-sourcing cases.
- `preflight` gained `check_custom_fields`: a Custom Field that duplicates a DocType field is
  now an error before a bench is touched.
- `workspace_values()` never populated the `shortcuts` child table, so every shortcut card
  rendered empty on all six workspaces (a silent, user-visible defect found by the new
  linter). Removed the dead `doc_type` key from link/shortcut rows, which is not a field of
  `Workspace Link` or `Workspace Shortcut`.
- `after_install`/`after_migrate` now build reports, dashboard charts and number cards
  **before** workspaces (explicit `AFTER_INSTALL_STEPS`/`AFTER_MIGRATE_STEPS`), so a workspace
  never references a chart that does not exist yet.
- `docs/INSTALL.md` §9 documents how to resume a half-finished `install-app`: a failed run
  leaves its Module Defs behind, so the retry must use `--force`
  (`add_module_defs(ignore_if_duplicate=True)`), with a table of exactly what the flag changes.
- Both report fixtures stored `filters` - a child table - as a JSON string, which made
  `install-app` import 93% of the DocTypes and then fail with `TypeError: 'str' object
  does not support item assignment`. They now carry a list of rows, and preflight gained
  `check_fixture_shapes` (plus two fixture tests) so a string-encoded child table cannot
  reach a bench again.
- `patches.txt` moved from the repository root to `evaluation/patches.txt`. Bench's
  `is_frappe_app()` globs `<app>/*/patches.txt` one level deep, so the root-level file made
  `bench get-app` clone the app but drop it from `sites/apps.txt`; `bench build` then failed
  with `TypeError: paths[0] must be of type string` and `install-app` refused with "App
  evaluation not in apps.txt". Preflight now errors on both directions (root-level file,
  missing package file). Found by the owner's first real bench run, not by any static check.
- CI `server` job: the bench now points at the CI MariaDB/Redis services
  (`db_host`, `db_port`, `redis_cache`, `redis_queue`, `redis_socketio`) instead of
  assuming local sockets. Still unverified: the workflow has never been executed.
- `Target.LIVE_STATES` contained `Active`, a state the Target workflow never reaches, so
  time-sensitive expiry skipped live targets. Now `Validated`/`Approved`, enforced by a
  test against `setup_data.WORKFLOWS`.
- `expire_targets()` recorded `Administrator` as the actor of an automatic close instead
  of the session user.
- `coordinate_normalizer._make_display_name()` looped forever when every candidate name
  was taken; the scan is now bounded with a hash fallback.
- preflight now checks tree metadata: a DocType with `lft`/`rgt` but without `is_tree`
  (found on the `Army Chief` child table) is reported.

- `scripts/preflight.py` - static verification of encoding, controller class names,
  `NestedSet` inheritance on tree DocTypes, link targets, role rows, hook paths,
  `doctype_js` and bundle assets, translation catalogues and standard-record folders.
  Runs without a bench; wired into CI.
- `docs/INSTALL.md`, `docs/ARCHITECTURE.md`, `docs/PERMISSIONS.md`, `docs/ROADMAP.md`,
  `CONTRIBUTING.md`, this changelog.
- `Geolocation` fields: `latitude`, `longitude`, `mgrs`, `coordinate_system`,
  `verification_status`, `raw_text`, `source_activity`, `source_activities`, plus role
  permissions for the five evaluation roles.
- Row level security for 11 unit-scoped DocTypes (was 3), generated from
  `permissions.UNIT_SCOPED`.
- Whitelisted `target.recompute_all_priorities()` (list view action).
- `Data Review Center` dashboard, chart and number card under their module folders.
- 48 new Arabic translation rows in `translations/ar.csv`.

### Changed
- `Army Chief` promoted from a child table to a document DocType (`Personality`-style
  permissions, `title_field`, dead `lft`/`rgt`/`old_parent` removed), because
  `Evaluation Score Card.subject_type` offers it as an evaluation subject.
  `Force Arrangement.army_chief` is now a **Link** instead of a Table field, and the
  v0.2 patch `promote_army_chief` migrates existing rows without losing data.
- Target the **Frappe v15** framework: `requires-python = ">=3.11,<3.15"` and
  `frappe = ">=15.0.0,<16.0.0"`.
- `Target`: `priority_range`, `workflow_state`, `is_tst` replace the v16-era
  `priority` / `status` / `no_strike` fields; all call sites updated.
- All documentation, docstrings, comments and desk strings are English; Arabic remains
  as a translation catalogue.
- `activity_processing_engine` rewritten: single write path per entity, thresholds
  centralised, no commits inside the engine, failures logged with tracebacks.
- `intel_report.escalate_targets()` writes real `Target` fields and maps Admiralty
  reliability to the `confidence_level` select of `Enemy Order of Battle`.
- `morning_intel_digest` matches `User.evaluation_units` on whole tokens instead of
  `LIKE '%unit%'`.
- Scope cache is generation-based, so `clear_scope_cache()` no longer relies on a Redis
  key scan.
- Reports, dashboards, charts and number cards moved to the folder layout Frappe v15
  scans.

### Fixed
- Tree DocTypes never maintained `lft`/`rgt` (controllers did not call
  `NestedSet.on_update()`).
- `Enemy Order of Battle` controller name did not match Frappe's derivation rule.
- `Daily Activities` link fields pointed at a non-existent `Linked Activities` DocType.
- 28 DocTypes referenced a role (`Evaluation`) that is never created.
- Duplicate detection in `Daily Activities` used `("!=", None)` and never matched.
- `spread_map` (a Geolocation JSON blob) was read as a Link, so coordinates were lost.
- Report and dashboard records were never imported (wrong folder layout).

## [0.1.0]

Initial import of the application: 8 modules, 79 DocTypes, 6 workflows, 17 reports,
4 dashboards, 5 print formats, 4 notifications, the activity processing engine and the
data review centre.
