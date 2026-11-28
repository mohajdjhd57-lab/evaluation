# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the
project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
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
