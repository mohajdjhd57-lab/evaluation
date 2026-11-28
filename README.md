# Evaluation

**Enemy reconnaissance and force evaluation for Frappe Framework v15** — order of battle,
daily observations, targets, and the operational picture in one app.

[![Frappe](https://img.shields.io/badge/Frappe-v15-0089FF)](https://github.com/frappe/frappe/tree/version-15)
[![Python](https://img.shields.io/badge/Python-3.11%20|%203.12%20|%203.13-3776AB)](https://www.python.org/)
[![Node](https://img.shields.io/badge/Node-18%20|%2020-339933)](https://nodejs.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](license.txt)

---

## Table of contents

1. [What the app does](#1-what-the-app-does)
2. [Requirements](#2-requirements)
3. [Installation](#3-installation)
4. [First run checklist](#4-first-run-checklist)
5. [Architecture](#5-architecture)
6. [The eight modules](#6-the-eight-modules)
7. [Business logic](#7-business-logic)
8. [Security and permissions](#8-security-and-permissions)
9. [Workflows](#9-workflows)
10. [Reports, dashboards, print formats](#10-reports-dashboards-print-formats)
11. [Scheduled jobs](#11-scheduled-jobs)
12. [API](#12-api)
13. [Development](#13-development)
14. [Troubleshooting](#14-troubleshooting)
15. [Documentation map](#15-documentation-map)
16. [License](#16-license)

---

## 1. What the app does

The app turns raw field reporting into a coherent operational picture:

```
Field observation (Daily Activities)
        │  submit
        ▼
Activity Processing Engine ── entity extraction ──┐
        │                                          ├─► Personality (persons)
        │                                          ├─► Geolocation (coordinates)
        │                                          ├─► Force Arrangement (units)
        │                                          └─► Data Review Queue (uncertain matches)
        ▼
Intel Report ──► Target ──► Operation Order ──► Battle Damage Assessment
        │
        └──► Situation Report / Threat Assessment ──► dashboards and reports
```

Everything is traceable: every automated decision (auto-link, pending record, review
verdict) is written to the **Data Change Log** with the source document, the actor and
the confidence that produced it.

---

## 2. Requirements

| Component | Version | Notes |
|---|---|---|
| Frappe Framework | **v15** (`>=15.0.0,<16.0.0`) | declared in `pyproject.toml` under `[tool.bench.frappe-dependencies]` |
| Python | 3.11 – 3.13 | same range as Frappe v15 (`>=3.11,<3.15`) |
| Node | 18 or 20 | only needed to build assets |
| MariaDB | 10.6+ | `utf8mb4` required |
| Redis | 6+ | cache + queue |
| wkhtmltopdf | 0.12.6 | optional, for PDF print formats |

The app has **no third-party Python dependencies**. It installs with the bench's own
virtualenv.

---

## 3. Installation

### 3.1 Standard bench (recommended)

```bash
# 1. a v15 bench
bench init --frappe-branch version-15 frappe-bench
cd frappe-bench

# 2. fetch this app
bench get-app /path/to/evaluation      # local checkout
# or: bench get-app https://github.com/<owner>/evaluation.git

# 3. create and prepare the site
bench new-site eval.localhost --db-root-password <root-password> --admin-password <admin>
bench --site eval.localhost install-app evaluation

# 4. build assets and restart
bench build --app evaluation
bench --site eval.localhost migrate
bench restart
```

Open `http://eval.localhost:8000` and log in as `Administrator`.

### 3.2 What `install-app` does

`evaluation.setup.after_install` runs once and is idempotent:

| Step | Created |
|---|---|
| `create_roles()` | 7 `Evaluation *` roles and their hierarchy |
| `create_custom_fields()` | `User.evaluation_units`, `Target.intel_source`, … |
| `create_workflows()` | 6 workflows on the submittable DocTypes |
| `seed_reference_data()` | units, division sizes/types, postures, ranks, target types, … |
| `create_workspaces()` | 6 desk workspaces with charts and shortcuts |
| `create_reports()` | 17 query reports |
| `create_dashboards()` | 5 dashboards (`Recon Overview`, `Targeting Board`, …) |
| `create_notifications()` | 4 notifications + 2 email templates |
| `create_print_formats()` | 5 print formats |

The same functions are exposed through `bench --site <site> execute evaluation.setup.*`
so a partially failed install can be repaired without rebuilding the site:

```bash
bench --site eval.localhost execute evaluation.setup.after_migrate
bench --site eval.localhost execute evaluation.health.run_checks --kwargs '{"full": True}'
```

### 3.3 Development install

```bash
bench --site eval.localhost set-config developer_mode 1
bench --site eval.localhost clear-cache
bench --site eval.localhost console           # interactive shell
```

With `developer_mode` enabled, DocType JSON changes are exported back to the app
directory, and `bench watch` rebuilds assets on change.

### 3.4 Docker

The app uses only standard Frappe services, so the
[frappe_docker](https://github.com/frappe/frappe_docker) `version-15` images work
unchanged — mount this directory as an app in `apps.json` and add
`"evaluation"` to `$INSTALL_APPS`.

Full walkthrough, including a fully offline install and upgrade notes:
[`docs/INSTALL.md`](docs/INSTALL.md).
Sample data - what it covers and how to extend it:
[`docs/EXPERIMENTAL-DATA.md`](docs/EXPERIMENTAL-DATA.md).  Note the split: the reference
tables and desk surfaces are **core data** (created by `bench migrate`, never removed);
the dataset below is **experimental data** - optional, loadable and removable in one
command.  [`docs/DATA-LAYERS.md`](docs/DATA-LAYERS.md) is the contract between them.

---

## 4. First run checklist

```bash
# 1. is the environment sane? (framework, python, db, tables, reference data, surfaces)
bench --site eval.localhost execute evaluation.health.run_checks --kwargs '{"full": True}'

# 2. optional: the full sample dataset (all 79 DocTypes, every option and state)
bench --site eval.localhost execute evaluation.experimental_data.create_experimental_data
bench --site eval.localhost execute evaluation.experimental_data.verify_experimental_data
bench --site eval.localhost execute evaluation.experimental_data.delete_experimental_data
```

Expected: `0 failed`. Every check prints a readable line, for example

```
  ✔ frappe version 15.x or 16.x                 15.53.1
  ✔ evaluation doctypes installed               79 doctypes
  ✔ all controllers importable                  ok
  ✔ desk surface: Workflows                     6
```

Then create at least one **Evaluation Unit** and one **Force Arrangement** before
entering observations — every other record is scoped to a unit.

---

## 5. Architecture

### 5.1 Repository layout

```
evaluation/
├── activity_processing_engine/   # event driven engine (no DocTypes)
│   ├── __init__.py               # process_activity(), reprocess_activity()
│   ├── entity_extractor.py       # persons, units, places, coordinates from free text
│   ├── entity_matcher.py         # Arabic aware similarity + candidate lookup
│   ├── coordinate_normalizer.py  # decimal degrees / MGRS normalisation
│   ├── personality_integrator.py # person records and links
│   ├── force_integrator.py       # unit links
│   ├── review_center.py          # human-in-the-loop decisions
│   ├── audit_trail.py            # Data Change Log writer (best effort)
│   └── report/activity_intelligence/
├── data_review_center/           # review DocTypes, dashboard, report
├── evaluation/                   # units, criteria, score cards, readiness
├── reconnaissance/               # daily observations, geography, geolocation
├── order_of_battle/              # EOB tree, force arrangement, logistics
├── targeting/                    # targets, CARVER, BDA
├── operations/                   # orders, intel, situation, threat, casualties
├── personnel/                    # persons, ranks, branches, designations
├── public/js/                    # desk form scripts, list views, bundles
├── translations/                 # ar.csv / en.csv catalogues
├── hooks.py
├── setup.py / setup_data.py      # installation, roles, workflows, seed data
├── permissions.py                # row level security
├── health.py                     # environment / schema verification
├── tasks.py                      # scheduled jobs
└── utils.py, mixins.py, boot.py
scripts/preflight.py              # static checks (no bench required)
docs/                             # INSTALL, ARCHITECTURE, PERMISSIONS, PLATFORM-GUIDE,
                                  # WORKSPACE, TESTING, AUDIT, PROJECT_STATUS, ROADMAP
```

Rules that the code base follows:

* **One controller per DocType**, class name derived exactly as Frappe does
  (`"Enemy Order of Battle"` → `EnemyOrderofBattle`; see
  `docs/ARCHITECTURE.md#controller-names`).
* **Business rules live in the DocType controller**; `hooks.py` only wires
  `validate` / `on_submit` to a module level function of that controller.
* **No `frappe.db.commit()`** outside `setup.py`, `experimental_data/loader.py`, `demo_data.py` and the CLI-only
  helpers. Web requests and background jobs stay inside the request transaction.
* **Cross-doc writes go through `frappe.db.set_value(..., update_modified=False)`**
  for submitted documents; a submitted document is never re-saved to add a link.
* **Row level access is enforced in SQL** (`permission_query_conditions`) *and* per
  document (`has_permission`), never only in the UI.

### 5.2 Request flow for an observation

1. **Daily Activities** is created and submitted.
2. `after_submit_activity` calls `activity_processing_engine.process_activity(doc)`.
3. The engine extracts entities, normalises coordinates, scores candidate matches and
   then, per entity:
   * `score ≥ 0.90` → link to the existing record,
   * `score ≥ 0.80` → create and link automatically,
   * otherwise → create a **Data Review Queue** item (never a silent drop).
4. Each step appends a **Data Change Log** row (source, target, action, confidence).
5. Reviewers work the queue; `review_center.decide_review()` applies the verdict and
   writes a **Data Review Decision**.
6. `Daily Activities.create_intel_report()` and `nominate_target()` produce the
   operational documents; targets get a priority score and enter the targeting board.

---

## 6. The eight modules

| Module | DocTypes | Highlights |
|---|---|---|
| **Evaluation** | 7 (1 tree) | Evaluation Unit tree, criteria + groups, score cards with weighted totals, readiness metrics, combat power weights |
| **Reconnaissance** | 9 (1 tree) | Daily Activities (submittable), Geolocation with lat/lon **and** MGRS, activity sides/workers/reporters, governorates |
| **Order Of Battle** | 10 (3 trees) | Enemy Order of Battle, Force Arrangement, Military Divisions, posture/size/type/reinforcement/supply masters |
| **Targeting** | 3 (1 tree) | Target with CARVER + BDA lines, 5-dimension priority model, target categories/types, TST handling |
| **Operations** | 6 | Intel Report, Operation Order, Situation Report (snapshot diff), Threat Assessment, Casualty Report, Situation Layer |
| **Personnel** | 7 (1 tree) | Personality tree, Army Chief (the army commander as a document), ranks, branches, designations, salutations, gender |
| **Activity Processing Engine** | – | The extraction/matching engine and its Activity Intelligence report |
| **Data Review Center** | 4 | Review queue, decisions, change log, entity match candidates, pending-review dashboard |

DocType level map, field-by-field intent and the link graph:
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## 7. Business logic

### 7.1 Target priority

`targeting/doctype/target/target.py`

```text
score = 100 × ( 0.45 × CARVER ratio
              + 0.25 × confidence
              + 0.20 × source reliability
              + 0.10 × freshness )
```

| Band | Score | Meaning |
|---|---|---|
| Critical | ≥ 90 | strike now |
| High | ≥ 70 | next cycle |
| Medium | ≥ 40 | deliberate targeting |
| Low | < 40 | hold |

* Time sensitive targets (`Target Type.is_tst`) are forced to at least **High** and are
  closed automatically after **6 hours** (`expire_targets`).
* Approval requires coordinates **and** an `intel_source`.
* `refresh_priority()` recomputes one target, `recompute_all_priorities()` the whole
  board (whitelisted, role checked).

### 7.2 Entity extraction

`activity_processing_engine/entity_extractor.py` reads the observation text and returns
rank keywords, unit keywords, place names, person names and coordinates. The keyword
lists are intentionally **bilingual** (Arabic + English + transliteration) because the
source reports are Arabic while the desk is used in both languages; they are data, not
documentation.

### 7.3 Matching

`entity_matcher.normalize_arabic_name()` folds alef/hamza/ya/ta-marbuta variants and
strips diacritics and transliteration noise before comparing:

```text
similarity = 0.7 × SequenceMatcher + 0.3 × token overlap (+0.15 containment bonus)
```

Thresholds: auto-link **0.80**, exact person match **0.90**, candidate floor **0.45**.

### 7.4 Coordinates

`coordinate_normalizer.py` accepts decimal degrees or MGRS, rounds to **5 decimals**
(≈1.1 m) for de-duplication, and stores a unique `name1` label per distinct location.
Text-only observations keep a `Geolocation` record with `coordinate_system = "text"` so
the place name is still searchable.

### 7.5 Review centre

`review_center.decide_review(queue_item, decision, notes)` accepts
`Approved`, `Rejected`, `Merged`, `Archived`. A merge never deletes the losing record:
it is set to `Inactive` and annotated in the timeline, so history stays auditable.

---

## 8. Security and permissions

Three independent layers — details in [`docs/PERMISSIONS.md`](docs/PERMISSIONS.md):

1. **Roles** — 7 `Evaluation *` roles with a declared hierarchy
   (`Commander → Manager → User`, plus Intel / Ops / Fires / Logistics officers).
2. **Unit scoping** — a user assigned to an Evaluation Unit only sees that unit and its
   descendants. Enforced by `permission_query_conditions` (SQL) and `has_permission`
   (single document) for all 11 unit-scoped DocTypes.
3. **Classification gating** — `can_view_precise_coordinates()` /
   `scrub_doc_for_user()` blank latitude/longitude/MGRS for users without an intel role.

The scope cache is versioned (`evaluation_unit_scope:<epoch>:<user>`), so a permission
change invalidates every cached scope immediately without a Redis `KEYS` scan.

---

## 9. Workflows

Six workflows ship with the app; they are created by `setup.create_workflows()` from
`setup_data.WORKFLOWS` and exported as fixtures:

| DocType | Workflow | States |
|---|---|---|
| Daily Activities | Daily Activity Review | Draft → Pending Review → Validated → Approved → Rejected / Closed |
| Intel Report | Intel Report Review | Draft → Pending Review → Validated → Approved → Rejected / Closed |
| Situation Report | Situation Report Review | Draft → Pending Review → Validated → Approved → Rejected / Closed |
| Threat Assessment | Threat Assessment Review | Draft → Pending Review → Validated → Approved → Rejected / Closed |
| Target | Target Approval | Draft → Validated → Approved → Rejected / Closed |
| Operation Order | Operation Order Approval | Draft → Pending Review → Approved → Active → Rejected / Closed |

Each state names the role allowed to edit it (`Evaluation User` → `Intel Officer` →
`Manager`/`Commander`), so the desk enforces the approval chain even for a user who has
write permission on the DocType. Workflow transitions are the only supported way to move
a document through its states: every `Target` transition also lands in its
**Target Status Log** (from state, to state, actor, remarks), and every review-centre
verdict lands in the **Data Change Log**.

## 10. Reports, dashboards, print formats

* **17 query reports** across the six business modules (Unit Ranking, Combat Power
  Index, CARVER Matrix, BDA Register, Target Priority Board, Threat Matrix, …) — each with
  its filters and roles — plus two **script reports**, Activity Intelligence and Data
  Review Queue, in their own modules.
* **5 dashboards**: Recon Overview, Targeting Board, Evaluation Overview, Operations
  Overview and the review centre's Pending Reviews, with 12 charts and 19 number cards
  between them.
* **5 print formats**: Target Dossier, Daily Observation Report, Situation Report,
  Intel Report, Force Arrangement Summary.

Reports built with raw SQL apply the unit scope themselves — a report must never show
rows of a unit the user cannot open.

---

## 11. Scheduled jobs

`evaluation/tasks.py`, wired in `hooks.py`:

| Frequency | Job | Purpose |
|---|---|---|
| hourly | `recompute_priority_scores` | refresh the priority of active targets |
| daily | `expire_targets` | close time sensitive targets after 6 h |
| daily | `refresh_observation_freshness` | downgrade stale observations |
| weekly | `flag_stale_intel` | notify owners of intel older than the freshness window |

Available but not scheduled (run from the desk or a cron of your choice):
`rebuild_readiness_snapshots`, `purge_old_status_logs`, `archive_cancelled_docs`,
`morning_intel_digest`.

Every job is idempotent and logs its own traceback; one failing job never blocks the
queue.

---

## 12. API

Whitelisted methods (37 in total). The most useful ones:

| Method | Purpose |
|---|---|
| `evaluation.activity_processing_engine.reprocess_activity(activity)` | re-run extraction on a submitted observation |
| `evaluation.targeting.doctype.target.target.refresh_priority(target)` | recompute one target |
| `evaluation.targeting.doctype.target.target.recompute_all_priorities()` | recompute the board |
| `evaluation.data_review_center...review_center.decide_review(...)` | apply a review verdict |
| `evaluation.utils.get_dashboard_stats(evaluation_unit=None)` | KPI payload for the desk |
| `evaluation.health.run_checks(verbose, full)` | environment / schema verification |

REST works as usual: `GET /api/resource/Target?filters=[["priority_range","=","Critical"]]`
returns only the targets of the caller's units.

---

## 13. Development

```bash
# static checks and unit tests that need no bench
python scripts/preflight.py            # 14 contract checks (encoding, controllers, links,
                                       # hooks, roles, report SQL, field references, ...)
python scripts/run_offline_tests.py    # 64 unit tests (scoring, matching, coordinates)
ruff check .                           # pyflakes + syntax (config in pyproject.toml)

# on a bench
bench --site eval.localhost run-tests --app evaluation
bench --site eval.localhost execute evaluation.health.run_checks
```

`scripts/preflight.py` is the fastest way to catch the mistakes that only surface at
install time: a Windows-1252 dash in a Python file, a controller class with the wrong
capitalisation, a tree DocType without `NestedSet`, a `Link` pointing at a DocType that
does not exist, a permission row for a role that is never created, or a hook path that
does not resolve. CI runs it before touching a database.

Contribution rules, commit style and the review checklist:
[`CONTRIBUTING.md`](CONTRIBUTING.md). Change history: [`CHANGELOG.md`](CHANGELOG.md).

---

## 14. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `ModuleNotFoundError: evaluation` | app installed in a different bench | `bench --site <site> list-apps` |
| DocType pages blank after install | assets not built | `bench build --app evaluation && bench restart` |
| `<doctype>: <class> does not exist in module …` | controller class name mismatch | see `docs/ARCHITECTURE.md#controller-names`, then `python scripts/preflight.py` |
| Tree views show no children | controller does not inherit `NestedSet`, or `lft`/`rgt` are stale | `bench --site <site> execute frappe.utils.nestedset.rebuild_tree --kwargs '{"doctype": "Evaluation Unit"}'` |
| List view shows nothing | unit scope resolved to an empty set | assign the user to a unit or grant `Evaluation Manager` |
| `Unknown column 'priority'` | stale code from the v16 era | run `bench --site <site> migrate`, then `python scripts/preflight.py` |
| Print format renders but the PDF is empty | wkhtmltopdf missing | `apt install wkhtmltopdf` |

More in [`docs/INSTALL.md#troubleshooting`](docs/INSTALL.md#troubleshooting).

---

## 15. Documentation map

| Document | Covers |
|---|---|
| [`docs/INSTALL.md`](docs/INSTALL.md) | fresh bench, existing bench, new site, migration, upgrade, offline, Docker, recovery, troubleshooting |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | layers, controller naming rule, module map, data flow, hooks, builder surfaces |
| [`docs/API.md`](docs/API.md) | every whitelisted endpoint, its arguments and its purpose (generated from the source) |
| [`docs/PERMISSIONS.md`](docs/PERMISSIONS.md) | roles, unit scoping, classification gating, auditing, known limitations |
| [`docs/TESTING.md`](docs/TESTING.md) | the three test layers, what each proves, what is still uncovered |
| [`docs/AUDIT.md`](docs/AUDIT.md) | baseline verification: what was really broken, what was fixed, what is unverified |
| [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) | workstream board, gate definition for installation, open questions |
| [`docs/TECHNICAL_DEBT.md`](docs/TECHNICAL_DEBT.md) | known debt, ordered by risk |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | what is done, what is next, what is out of scope |
| [`docs/PLATFORM-GUIDE.md`](docs/PLATFORM-GUIDE.md) | Frappe v15 in depth: bench/site/app anatomy, DocType + controller lifecycle, data access, permissions, API, jobs, caching, assets, desk surfaces, fixtures, patches, testing, deployment |
| [`docs/WORKSPACE.md`](docs/WORKSPACE.md) | the Workspace feature end to end: schema, content blocks, sidebar grouping, shortcuts, ordering, patterns, linting |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`CHANGELOG.md`](CHANGELOG.md) | conventions · history |

## 16. License

MIT — see [`license.txt`](license.txt).
