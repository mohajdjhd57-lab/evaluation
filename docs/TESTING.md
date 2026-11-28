# Testing

Three layers, ordered by how much infrastructure they need. The first two run anywhere;
the third needs a bench.

---

## 1. Static contracts — `scripts/preflight.py`

```bash
python scripts/preflight.py            # human readable
python scripts/preflight.py --json     # machine readable
python scripts/preflight.py --quiet    # failures only
```

No bench, no database, ~0.3 s. It verifies what breaks at *install* time:

| Check | What it proves |
|---|---|
| encoding | every `.py/.js/.json/.md/.csv` is valid UTF-8 (a CP1252 dash makes a module unimportable) |
| syntax | every module parses |
| controllers | class name matches Frappe's derivation (`"Enemy Order of Battle"` → `EnemyOrderofBattle`) |
| trees | every `is_tree` controller inherits `NestedSet` (otherwise `lft`/`rgt` freeze) |
| links | every `Link`/`Table` option resolves to a shipped DocType or a known core DocType |
| roles | every permission row names a role the app actually creates |
| hooks | every dotted path in `hooks.py`, `scheduler_events`, `jinja`, `has_permission` resolves; every `doctype_js` asset exists |
| bundles | `app_include_js/css` bundle files ship with the app |
| locales | `ar.csv` / `en.csv` are well formed |
| report SQL | every `alias.column` exists, every `%(placeholder)s` has a filter, `ref_doctype` exists |
| fixture shapes | every shipped fixture encodes child tables as lists, not JSON strings (`install-app` dies with `'str' object does not support item assignment` otherwise) |
| field references | every field touched by Python (`self.x`, `doc.get("x")`, `self.append("x"`) or JS (`frm.doc.x`, `set_value`) exists in the DocType JSON |
| seed data | every key in `setup_data.BOOTSTRAP_DOCS` exists; every workflow state role exists |
| record folders | standard records sit in `<module>/<type>/<scrubbed name>/` |
| patches | `evaluation/patches.txt` sits inside the package - bench only counts an app whose `*/patches.txt` is one level deep, so a root-level file silently drops the app from `sites/apps.txt` - and every entry resolves and defines `execute()` |
| tree metadata | `is_tree` ⇔ `lft`/`rgt` present; child tables must not carry tree columns |
| link/table targets | a `Link` must target a document DocType, a `Table` must target a child table |
| modules | `modules.txt` matches the module folders |

Exit code is non-zero when a check fails, so CI blocks the merge.

## 1b. Experimental data coverage — `scripts/experimental_data_report.py`

```bash
python scripts/experimental_data_report.py            # table + problems
python scripts/experimental_data_report.py --json     # machine readable
python scripts/experimental_data_report.py --fields   # per-DocType field usage
```

Also offline, also a gate. It proves that the sample dataset in
`evaluation/experimental_data/` covers **every DocType, every required field, every Select
option, every child table, every tree level, every workflow action and every
document status** — see [`docs/EXPERIMENTAL-DATA.md`](EXPERIMENTAL-DATA.md) for the rules. Run
`--fields` to see which optional fields a DocType still leaves empty.

Thirty-two of those rules are also individual test cases in
`tests/offline/test_sample_data.py`, so a regression says *which* rule broke.

---

## 1b. Desk surfaces — `scripts/workspace_lint.py`

```bash
python scripts/workspace_lint.py                 # the six shipped workspaces
python scripts/workspace_lint.py --json dump.json
```

Checks block types, `col` widths, sidebar `Card Break` grouping, shortcut targets, that
every `content` reference is declared by the same workspace, that no child-table field is
invented, and that a private page has a `for_user`. Rules come from
`frappe/desk/doctype/workspace/workspace.py` and the block renderers. Two silent defects
were found with it (empty shortcut rows on all six pages; a dead `doc_type` key).

---

## 2. Offline unit tests — `scripts/run_offline_tests.py`

```bash
python scripts/run_offline_tests.py        # 272 tests
python scripts/run_offline_tests.py -v
python scripts/run_offline_tests.py --pattern test_coordinates.py
```

`tests/offline/frappe_stub.py` installs a minimal `frappe` package (`_`, `throw`,
`db`, `utils.flt/cint/getdate/…`, `model.document.Document`) so pure modules can be
imported in a plain interpreter.

| File | Covers |
|---|---|
| `test_scoring_and_matching.py` | weight distribution (sum = 1), score composition (exact expected values), CARVER per-line capping and flooring, unknown vocabulary, band boundaries, TST handling and floor, and that the code's vocabulary (`confidence`, `source_reliability`, `priority_range`, `LIVE_STATES`) **exists in the DocType JSON and workflow** |
| `test_entity_matching.py` | Arabic folding (alef/hamza/ya/ta-marbuta), diacritics, tatweel, Latin punctuation, similarity bounds, containment bonus, candidate sorting/limit/threshold, result shape |
| `test_coordinates.py` | `0` treated as a valid coordinate (the `flt(0)` regression), precision rounding, dedup filters, display-name collisions and the bounded naming loop, source-activity appending |
| `test_preflight_contracts.py` | the whole repository is clean **and** every checker detects a deliberately broken fixture (undeclared field, wrong controller name, tree without `NestedSet`, dangling link, unknown role, JS field reference), plus the CLI exit code |
| `test_army_chief_promotion.py` | `Army Chief` is a document DocType with permissions and no tree columns, every `Link` targets a document and every `Table` a child table, `Force Arrangement.army_chief` is a Link, and the v0.2 patch is registered and data-guarded |
| `test_workspace_telemetry.py` | 27 tests: number-card filters against the real field types and Select options, workflow-state values against each DocType's workflow, chart group-by/value fields, duplicate cards, and entries nothing renders |
| `test_api_doc.py` | 4 tests: `docs/API.md` is generated from the source and current, every endpoint listed, no endpoint is guest-accessible |
| `test_docs_commands.py` | 4 tests: every `bench execute evaluation.…` and `python scripts/…` the docs print actually exists |
| `test_desk_surfaces_source.py` | 21 tests: no report/chart/card/dashboard may ship as fixture JSON (with a negative control), report filters and roles are written, Script Report modules exist with `execute()`, dashboard-level telemetry is built once and groups by a real field, `run_report` dispatches Script Reports to their `execute()` |
| `test_framework_contracts.py` | 26 tests: no Custom Field duplicates a shipped DocType field, every `super().<hook>()` resolves in the MRO (AST scan), builders and seed writers raise instead of logging, `DuplicateEntryError` stays tolerated |
| `test_workspace_surfaces.py` | 19 tests: the six shipped workspaces lint clean, every `content` reference resolves, the shortcut table is populated, sidebar links are grouped, the linter catches each class of breakage, and the installer builds charts/reports before workspaces |
| `test_register_app.py` | `scripts/register_app_in_bench.py` splits an app name merged into the previous line by a missing trailing newline, drops blanks and duplicates, keeps `frappe` first, is idempotent, refuses to write when an entry names no app directory, and only writes with `--write` (leaving a `.bak`) |
| `test_experimental_data.py` | 48 tests: all 79 DocTypes covered, every Select option used, every required field set, every link resolvable, business keys unique and stable, insertion order respects every link, all six workflows exercised with legal actions, every tree deep enough, no placeholder values, no references outside link fields, no dict/list values where Frappe will not serialise them, every literal link names a document that will exist, the loader contracts (payloads resolve, no dead deferred links, a cycle reads as a cycle), and the core/experimental layer boundary |
| `test_health_checks.py` | 8 tests: the tree-root predicate behind `health.run_checks` (an empty tree is fine, rows without a root are not) |
| `test_health_gate.py` | `scripts/health_gate.py` maps a health report to an exit code (0 green, 1 red), fails closed (2) on a malformed report, and resolves the site from `--site` or `sites/currentsite.txt` |
| `test_schema_contract.py` | `docs/schema_contract.json` is current, every link resolves, child tables have parent columns, tree DocTypes have `lft`/`rgt`, every field maps to a column, document DocTypes declare permissions, and every permission role is a role the app creates |

These are the tests that make algorithmic claims verifiable without a database. They run
in the `static` CI job.

---

## 3. Bench tests — `bench --site <site> run-tests --app evaluation`

Needs Frappe v15 + MariaDB + Redis.

```bash
bench --site eval.localhost set-config allow_tests true
bench --site eval.localhost run-tests --app evaluation
bench --site eval.localhost run-tests --module evaluation.tests.test_permissions
```

| Suite | Status | Covers |
|---|---|---|
| `evaluation/**/test_*.py` (54 files) | generated smoke tests, **unverified** | DocType meta loads, controller imports, mandatory fields labelled |
| `evaluation/tests/test_scoring_and_matching.py` | **unverified** | the same invariants as the offline suite, on real Frappe `flt/cint` |
| `evaluation/tests/test_permissions.py` | **unverified** | hook wiring for all 11 scoped DocTypes, path resolution, neutral `has_permission`, cache epoch, admin scope |
| `evaluation/tests/test_preflight.py` | **unverified** | preflight stays green inside a bench |

### Not yet covered (documented, not claimed)

* Cross-unit read/list/report/API denial with a real user.
* Workflow transitions per role.
* Scheduled jobs (`expire_targets`, `refresh_observation_freshness`, `flag_stale_intel`,
  `recompute_priority_scores`) executing end to end.
* Activity Processing Engine on a submitted `Daily Activities` document (extraction →
  link/review queue → audit log).
* Report execution and dashboard rendering.

These are the acceptance tests for the install gate; see `docs/PROJECT_STATUS.md`.

---

## 4. Schema contract (install gate)

```bash
python scripts/schema_contract.py --write     # regenerate docs/schema_contract.json
python scripts/schema_contract.py --check-db  # on a bench: diff the real schema
```

`--check-db` compares `frappe.db.get_table_columns()` with the committed contract and
exits non-zero for a missing or orphaned column, which is how WS-1 proves the migrated
schema matches the JSON. Regenerating the contract is required after any DocType change;
`test_schema_contract.py` fails when it is forgotten.

## 5. Health check

```bash
bench --site eval.localhost execute evaluation.health.run_checks
bench --site eval.localhost execute evaluation.health.run_checks --kwargs '{"full": True}'
```

`full: True` executes every query report and fails the check if one raises.
