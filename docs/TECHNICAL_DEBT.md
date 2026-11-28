# Technical debt register

Last updated: 2026-11-28. Ordered by risk, not by effort.

| # | Item | Type | Risk | Why it is still open | Intended fix |
|---|---|---|---|---|---|
| 1 | ~~No bench run of install/migrate/tests~~ **closed 2026-11-28**: install, migrate, build and `run-tests` all green (193 tests) | verification | Low | the deep clean that followed is not yet re-verified on the bench | re-run §9 of `docs/INSTALL.md` once after this branch lands |
| 2 | Row-level security verified only statically | security | **High** | needs real users and documents | security test suite: cross-unit list/report/API denial (`docs/TESTING.md` §3) |
| 3 | Classification gating not applied to form data | security | **High** | `scrub_doc_for_user()` is only used by print/report paths | call it from `Daily Activities`/`Intel Report` on load, or move masking into a `has_permission`-aware serializer |
| 4 | 54 generated smoke tests | test quality | Medium | they assert meta loads, not behaviour | replace with behaviour tests per module as features are verified |
| 5 | ~~No `ruff format` baseline~~ **closed**: one formatting-only commit (63 files), `ruff format` is now the baseline | hygiene | Low | add `ruff format --check` to CI | `docs/TESTING.md` §1 |
| 6 | `hooks.py` registers `validate_common_rules` on `"*"` | architecture | Medium | it is the only whitespace/date-order normaliser and it is module-guarded | either enumerate the app's DocTypes in `hooks.py` (preflight can enforce the list) or move it into the mixin `validate()` chain |
| 7 | `User.evaluation_units` is a comma separated field | data model | Medium | changing it is a migration | `User Evaluation Unit` child table with per-unit roles |
| 8 | ~~`Army Chief` is a child table~~ **closed**: promoted to a document DocType (v0.2 patch), `Force Arrangement.army_chief` is a Link, dead `lft`/`rgt` dropped when empty | data model | Low | residual: the DocType still carries Employee-derived fields (bank details, exit interview) that make no sense for a commander | review existing data, then trim the field list in a follow-up patch |
| 9 | Two module reports have no `.js` filter UI | UX | Low | filters are declared in JSON | add `*.js` filter definitions for the desk |
| 10 | ~~`entity_extractor` uses spaces~~ **closed** by the `ruff format` pass | hygiene | Low | - | - |
| 11 | Docs missing: `DATABASE.md`, `MODULES.md`, `DEPLOYMENT.md`, `TROUBLESHOOTING.md`, `MAINTENANCE.md`, `SECURITY.md` (`API.md` added 2026-11-28, generated from source) | documentation | Medium | must reflect verified behaviour, not intentions | write each after the corresponding workstream is verified |
| 12 | No performance baseline | operations | Low | needs a seeded site | measure list views and reports on a site with ~50k observations |
| 14 | ~~`setup.insert_if_missing()` swallows `ValidationError`~~ **closed**: a rejected seed row now logs and re-raises; `DuplicateEntryError` is still tolerated as an idempotency race | robustness | Low | - | - |
| 13 | Portuguese/other locale catalogues absent | i18n | Low | only English + Arabic required today | add when a third locale is requested |
