# Data layers

The app has exactly two layers of data. They are created by different code, they
are needed for different reasons, and only one of them is ever removed.

| | **Core data** | **Experimental data** |
|---|---|---|
| What it is | the reference tables the doctypes depend on (Division Size, Military Rank, Target Category, ...) and the desk surfaces built on them (workspaces, reports, charts, cards, dashboards, print formats, notifications, workflows, roles) | one northern sector for one month: 234 documents and 772 child rows that exercise every doctype, option, tree level, workflow and document state |
| Where it lives | `evaluation/core_data.py` + `evaluation/setup.py` (`seed_reference_data`) + the builders | `evaluation/experimental_data/` |
| Created by | `bench install-app`, `bench migrate` (`after_install`, `after_migrate`) | `bench --site <site> execute evaluation.experimental_data.create_experimental_data` |
| Needed by the app | **yes** - a site without it is broken (dropdowns empty, reports fail) | **no** - a site without it is simply empty |
| Rows | 13 seeded tables, 146 rows | 234 documents |
| Removed by | nothing in this app (only a site drop or an explicit admin action) | `delete_experimental_data` |
| Verified by | `health.run_checks` ("reference data: ...", "desk surface: ...") | `experimental_data_report.py` offline, `verify_experimental_data` on a site |

## The boundary in code

```python
from evaluation.core_data import CORE_DOCTYPES, ensure_core_data, missing_core, status

ensure_core_data()  # creates missing reference rows; never deletes, never updates
missing_core()  # [] when the core layer is present
status()  # {"core_doctypes": 13, "core_rows": 146, "missing": [], "ok": True}
```

`CORE_DOCTYPES` is derived from `evaluation.setup_data.BOOTSTRAP_DOCS`, so the list
of core DocTypes cannot drift away from the data that actually creates them.

```python
from evaluation.experimental_data import (
	create_experimental_data,  # ensure_core=True by default
	verify_experimental_data,  # compare the site with the declarations
	delete_experimental_data,  # remove exactly what the dataset declares
)
```

## Three rules that keep the layers apart

1. **Core is written by one module.** Only `core_data.ensure_core_data()` (through
   `setup.seed_reference_data`) creates core rows, and it only ever inserts what is
   missing - an existing row is left exactly as the administrator configured it.
2. **The experimental layer may add core rows, never change or remove them.**
   The dataset declares four extra `Target Category` rows (sub-categories under the
   seeded groups) because tree depth has to be exercised somewhere. Their business
   keys are new, so `delete_experimental_data` removes those four and nothing else;
   the ten seeded categories are not candidates for deletion at all.
3. **Deletion is scoped by declaration.** `delete_experimental_data` walks the
   dataset, resolves each record's business key, and deletes only documents whose
   key it knows. A row you created by hand, or a reference row the app seeded, has
   no entry in the dataset and is therefore untouchable by it.

There is a test for rule 2 (`test_experimental_records_never_reuse_a_core_name`) and
for rule 3's precondition (every record's business key is unique), both offline.

## What "present" means

`health.run_checks` prints one line per seeded DocType. After loading the
experimental layer, `Target Category` reports **14** rows rather than 10 - the four
experimental sub-categories sit in a core table, which is allowed and visible. That
is the one place where the layers touch, and it is the reason this document exists:
a count is not a layer.

`core_data.status()["core_rows"]` counts each core table whole, because it has no
way to tell an experimental row from a seeded one - business keys are the only
marker, and the *experimental* side is the one that knows them. If you need the
seeded-only number, it is `len(BOOTSTRAP_DOCS[doctype])`.

## Ordering of a fresh site

```text
bench new-site / install-app   →  core: tables, roles, workflows, desk surfaces
bench migrate                  →  core: re-seeds anything missing, rebuilds surfaces
create_experimental_data       →  core check (seed if needed) → experimental rows
delete_experimental_data       →  experimental rows only → core untouched
```

Nothing in the experimental layer is needed to pass `bench --site <site> run-tests`,
and nothing in the core layer is needed to read the declarations offline.
