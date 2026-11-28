# Roadmap and status

The repository was audited against Frappe v15 and then ported. This page records what is
finished, what is intentionally deferred, and in which order the remaining work should
happen.

---

## Done: v15 port (this pass)

**Framework and packaging**

- `pyproject.toml`: Python `>=3.11,<3.15`, `frappe >=15.0.0,<16.0.0`, ruff config,
  declared `flutter`/flit module name.
- `package.json` build/watch scripts verified against the v15 `esbuild.js` CLI
  (`--apps`, `--production`, `--watch`, recursive `*.bundle.*` discovery under
  `public/`).
- `.github/workflows/ci.yml`: static job (ruff, byte-compile, preflight) plus a real
  install job on MariaDB 10.6 + Redis 7, for v15 (primary) and v16 (allowed to fail).

**Structural fixes**

- Reports, dashboards, dashboard charts and number cards moved to the folders Frappe v15
  actually scans: `evaluation/<module>/report/<name>/`,
  `evaluation/<module>/dashboard/<name>/`, `.../dashboard_chart/<name>/`,
  `.../number_card/<name>/`. Two reports and one dashboard were previously invisible to
  the sync.
- Every controller class name verified against Frappe's
  `doctype.replace(" ", "").replace("-", "")` rule; `Enemy Order of Battle` now exposes
  the alias Frappe looks for.
- Seven tree DocTypes call `super().on_update()` so `NestedSet` maintains `lft`/`rgt`.
- Empty `install.py` / `uninstall.py` removed in favour of the documented
  `setup.after_install` / `setup.before_uninstall` hooks.

**Schema and code correctness**

- `Target` rewritten: `priority_range` / `workflow_state` / `is_tst` replace the
  v16-era `priority` / `status` / `no_strike`; every reference in utils, builders, demo
  data, print formats, notifications and the list view updated.
- `Linked Activities` link options pointed at a DocType that does not exist — retargeted
  to `Daily Activities`.
- 28 DocTypes carried a permission row for a role named `Evaluation` that the app never
  creates (grants nothing): mapped to `Evaluation User` or dropped when a real row
  existed.
- `Geolocation` extended with latitude/longitude/MGRS/coordinate system/verification/
  provenance fields plus role permissions.
- `activity_processing_engine` rewritten end to end: no `frappe.db.commit()`, no
  swallow-and-continue, matching thresholds in one place per concept.
- `intel_report.escalate_targets()` writes real `Target` fields (and maps Admiralty
  reliability to the `Confirmed`/`Probable`/`Doubtful` select).
- Follow-up jobs: whole-token matching on `User.evaluation_units` (a `LIKE '%Unit A%'`
  used to mail the users of `Unit A2`).

**Security**

- Row level security extended from 3 to 11 unit-scoped DocTypes, generated from
  `permissions.UNIT_SCOPED`, with schema guards so a missing column can never crash a
  permission check.
- Scope cache made generation-based (`evaluation_unit_scope:<epoch>:<user>`) so
  revocation is immediate and no Redis `KEYS` scan is needed.
- Reports built on raw SQL apply the caller's unit scope themselves.

**Documentation and tooling**

- `README.md` rewritten in English, aimed at v15.
- `docs/INSTALL.md`, `docs/ARCHITECTURE.md`, `docs/PERMISSIONS.md`, this roadmap,
  `CHANGELOG.md`, `CONTRIBUTING.md`.
- `scripts/preflight.py`: encoding, syntax, controller names, `NestedSet` on trees, link
  targets, role rows, hook paths, `doctype_js` assets, bundle assets, locale catalogues,
  standard-record folder layout.
- All Arabic docstrings, comments and user-facing strings in Python/JS translated to
  English; 48 new `ar.csv` rows keep the Arabic UI intact. Bilingual keyword lists and
  transliteration tables stay bilingual on purpose — they are data.

---

## Next, in order

1. **Tests with real coverage.** The suite still consists mostly of generated stubs.
   Priority: target scoring bands and TST expiry, entity matcher similarity (Arabic
   folding), review centre decisions, unit scope SQL, workflow transitions.
2. **`ruff format` pass.** Formatting is configured (tabs, double quotes) but the code
   base has not been reformatted; do it in one formatting-only commit so review stays
   readable.
3. **`User Evaluation Unit` child table** to replace the comma separated
   `User.evaluation_units` field (per-unit roles, referential integrity).
4. **Field level masking in the desk.** Masking works in print formats and reports; a
   `scrub_doc_for_user` call in `Daily Activities`/`Intel Report` form data is the next
   step.
5. **Additional scheduler jobs** (`rebuild_readiness_snapshots`, `morning_intel_digest`)
   registered once the notification recipients are validated per site.
6. **Frappe v16 branch.** The code is v15-clean and v16-compatible in most places; a
   separate branch with Python 3.14 and the v16 metadata additions is the clean way to
   support both rather than pinning one.
7. **Arabic translation completeness.** New strings added in this pass are in `ar.csv`;
   a `bench --site <site> execute frappe.translate.get_all_translations` sweep should be
   run before tagging a release.

---

## Known gaps

- `Army Chief` is now a document DocType, but it still carries the Employee-derived field
  set (bank details, exit interview, contract dates). Trim it once existing data has been
  reviewed on a site.

## Explicitly out of scope for now

- Deleting or renaming shipped DocTypes, translations or existing records.
- A separate mobile/PWA client.
- Replacing the desk UI with a custom front end.
