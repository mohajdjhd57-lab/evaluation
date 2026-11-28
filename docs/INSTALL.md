# Installation guide (Frappe v15)

This guide covers a production-style install, a development install, a fully offline
install, and the repairs you may need if a step fails. Every command is written for
Frappe **v15**; commands that differ on v16 are called out explicitly.

---

## 1. Prerequisites

| Component | Minimum | Check |
|---|---|---|
| Frappe bench | 5.x | `bench --version` |
| Frappe Framework | 15.x | `bench --site <site> version` |
| Python | 3.11 | `python3 --version` |
| Node / Yarn | 18 / 1.22 | `node --version`, `yarn --version` |
| MariaDB | 10.6 | `mariadb --version` |
| Redis | 6 | `redis-server --version` |
| wkhtmltopdf | 0.12.6 (patched Qt) | `wkhtmltopdf --version` |

The app declares its own constraints, so a mismatched bench fails fast:

```toml
# pyproject.toml
requires-python = ">=3.11,<3.15"

[tool.bench.frappe-dependencies]
frappe = ">=15.0.0,<16.0.0"
```

> **Note on Frappe v16:** the app is written against v15 APIs. It is *not* installed on a
> v16 bench by accident: `bench get-app` warns and `install-app` refuses.

---

## 2. Fresh bench, step by step

```bash
# 2.1 create the bench with the v15 branch of Frappe
bench init --frappe-branch version-15 --python python3.11 frappe-bench
cd frappe-bench

# 2.2 get the app (local path, git URL, or a tarball)
bench get-app /srv/code/evaluation
# bench get-app https://github.com/<owner>/evaluation.git --branch <branch>
# bench get-app https://github.com/<owner>/evaluation/archive/refs/tags/v0.1.0.tar.gz

# 2.2a verify bench registered it - and repair the file if it did not
#      (the script ships with the app, so it only exists after get-app/pull)
python3 apps/evaluation/scripts/register_app_in_bench.py --bench .          # dry run
python3 apps/evaluation/scripts/register_app_in_bench.py --bench . --write  # apply

# 2.3 database + site
bench new-site eval.example.com \
  --db-root-password '<root-password>' \
  --admin-password '<strong-admin-password>' \
  --mariadb-user-host-login-scope='%'

# 2.4 install
bench --site eval.example.com install-app evaluation

# 2.5 assets
bench build --app evaluation
bench --site eval.example.com clear-cache
bench restart
```

> **If step 2.2a prints NOT REGISTERED.** Bench only treats a directory as an app when it
> finds `<app>/*/hooks.py`, `<app>/*/modules.txt` and `<app>/*/patches.txt` one level deep
> (`bench.utils.is_frappe_app`). A `patches.txt` at the repository root makes the clone an
> ordinary directory: `bench build` then dies with `TypeError: paths[0] must be of type
> string` and `install-app` says *"App evaluation not in apps.txt"*. Keep the file at
> `evaluation/patches.txt`; `scripts/preflight.py` fails the build if it moves.
>
> To repair a bench that is already in that state:
>
> ```bash
> python3 apps/evaluation/scripts/register_app_in_bench.py --bench . --write
> bench --site <site> install-app evaluation
> bench build --app evaluation
> ```
>
> **Never `echo evaluation >> sites/apps.txt` blindly.** If the last line has no
> trailing newline, the append *merges* into it - `naidapa_theme` + `evaluation` becomes
> `naidapa_themeevaluation` - and every frappe command afterwards dies with
> `ModuleNotFoundError: No module named 'naidapa_themeevaluation'` while `install-app` keeps
> saying "App evaluation not in apps.txt". The helper script above splits such a line,
> removes duplicates, keeps `frappe` first and writes a trailing newline.

`bench install-app` runs `evaluation.setup.after_install`, which creates roles, custom
fields, workflows, reference data, workspaces, reports, dashboards, notifications and
print formats. It is **idempotent**: running it twice changes nothing.

### 2.1 Site settings that matter

```bash
# Arabic data + Arabic desk UI both need utf8mb4
bench --site eval.example.com set-config -p
# in common_site_config / site_config:
#   "db_collation": "utf8mb4_unicode_ci"
```

```bash
# timezone: observations are timestamped in unit-local time
bench --site eval.example.com set-config time_zone "Asia/Riyadh"

# enable the desk scheduler (target expiry, freshness, priority refresh)
bench --site eval.example.com enable-scheduler
```

### 2.2 Verify

```bash
bench --site eval.example.com execute evaluation.health.run_checks
bench --site eval.example.com execute evaluation.health.run_checks --kwargs '{"full": True}'
```

`full: True` also executes every shipped report. A healthy install prints `0 failed`.
(`bench execute` runs `eval()` over `--kwargs`: use Python literals such as `True`, not
JSON's `true` - the latter fails with `NameError: name 'true' is not defined`.)
`bench execute` always exits 0, so for a pipeline gate use
./env/bin/python apps/evaluation/scripts/health_gate.py --site <site> --full`
(exit 0 green, 1 red, 2 could not run; `--site` defaults to `sites/currentsite.txt`).

---

## 3. Development install

```bash
bench --site eval.example.com set-config developer_mode 1
bench --site eval.example.com set-config allow_tests true
bench --site eval.example.com clear-cache

# rebuild assets on change (two terminals)
bench watch                       # esbuild watch for all apps
bench --site eval.example.com console
```

Useful during development:

```bash
python scripts/preflight.py        # 0.3 s, no bench needed
ruff check .                       # configured in pyproject.toml
bench --site eval.example.com run-tests --app evaluation
bench --site eval.example.com execute evaluation.experimental_data.create_experimental_data
bench --site eval.example.com execute evaluation.experimental_data.verify_experimental_data
bench --site eval.example.com execute evaluation.experimental_data.delete_experimental_data
```

Demo data is namespaced (every record is prefixed `DEMO-`) and can be deleted again
without touching real records.

---

## 4. Offline / air-gapped install

```bash
# on a machine with internet
bench get-app https://github.com/<owner>/evaluation.git
pip download --dest wheels $(bench pip freeze | cut -d= -f1)   # or reuse the bench venv

# on the target
bench get-app /media/usb/evaluation-0.1.0.tar.gz
bench --site eval.example.com install-app evaluation
bench build --app evaluation
```

The app itself has no third-party Python dependency, so only the bench dependencies need
to be transported.

---

## 5. Docker

With [frappe_docker](https://github.com/frappe/frappe_docker) (`version-15` images):

1. put this directory (or a git URL) in `apps.json`:

   ```json
   [
     { "url": "https://github.com/<owner>/evaluation.git", "branch": "main" }
   ]
   ```

2. add the app to the install list:

   ```yaml
   environment:
     INSTALL_APPS: "frappe,evaluation"
   ```

3. `docker compose up -d` — the `create-site` job builds assets and runs `after_install`.

`SITES_RULE`/`SITE_NAME` behaviour is unchanged; the app does not require a custom image
beyond the standard benches.

---

## 6. Upgrading

```bash
cd frappe-bench
bench get-app evaluation --branch main        # or: cd apps/evaluation && git pull
bench --site eval.example.com migrate
bench build --app evaluation
bench --site eval.example.com clear-cache
bench restart
```

`after_migrate` re-syncs the generated surface (workspaces, reports, dashboards,
notifications, print formats, workflows) so a release that adds a report or a workflow
state does not need a manual import.

### 6.1 Upgrading from a version that exported standard documents

Up to commit `803ff94` this app created its desk records as **standard** documents, and
Frappe's developer mode wrote each of them back into the checkout
(`evaluation/<module>/report/<name>/<name>.json`, …). Two consequences you have to clear
once, when upgrading a site installed from such a version:

```bash
cd ~/frappe-bench/apps/evaluation
git pull
python3 scripts/clean_exported_desk_records.py           # list the stale exports
python3 scripts/clean_exported_desk_records.py --write   # delete them
cd ~/frappe-bench
bench --site <site> migrate                              # the builders take the records over
```

What each half does:

| Step | Why |
|---|---|
| delete the JSON | Frappe re-imports `report/`, `notification/` and `print_format/` files on **every** migrate (`IMPORTABLE_DOCTYPES` in `frappe/model/sync.py`) and re-creates the records as standard ones, overwriting what the specs built |
| `migrate` | `evaluation.desk_writer.adopt_standard_record()` clears the `is_standard` flag on the existing database records with a direct write, because `Report.validate` refuses *any* save while it is set ("Cannot edit a standard report") |

Without the first step the second fails; without the second the records stay standard and
keep being exported. After both, `bench migrate` is silent and the specs are the only
source of truth.

Before a production upgrade: take a database backup
(`bench --site eval.example.com backup --with-files`) and run
`python scripts/preflight.py` on the new checkout.

---

## 7. Migrating from the v16-era export

Earlier revisions of this repository declared `frappe >=16` and carried v16-only field
metadata. The v15 port changed:

* `pyproject.toml`: Python `>=3.11,<3.15`, Frappe `>=15.0.0,<16.0.0`;
* DocType JSONs: removed v16-only keys, translated every label to English (Arabic kept
  as the translation catalogue);
* `Target`: the v16 placeholder fields (`priority`, `status`, `no_strike`) were replaced
  by `priority_range`, `workflow_state` and `is_tst`;
* reports, dashboards, number cards and charts moved under the folder layout Frappe v15
  actually scans (`<module>/report|dashboard|dashboard_chart|number_card/<name>/`);
* row level permissions were extended from 3 DocTypes to all 11 unit-scoped DocTypes.

If you have data from an old site:

```bash
bench --site oldsite backup --with-files
bench --site newsite restore oldsite-<timestamp>-database.sql.gz --with-public-files ... 
bench --site newsite migrate
bench --site newsite execute evaluation.setup.after_migrate
```

Then run the preflight and health check and reconcile
`Data Review Queue` — matching thresholds changed, so previously auto-linked records may
now appear as candidates.

---

## 8. Uninstall

```bash
bench --site eval.example.com uninstall-app evaluation
```

`evaluation.setup.before_uninstall` removes the custom fields it created on `User` and
the seeded reference data it owns; business records are **not** deleted.

---

## 9. Troubleshooting

### `install-app` failed halfway - how to resume

A failed `install-app` leaves the site in a partial state: Module Defs created, some or all
DocTypes imported, the app **not** in `installed_apps`. Re-running the plain command can then
die on the Module Defs it already made:

```
DuplicateEntryError: ('Module Def', 'Reconnaissance', IntegrityError(1062, "Duplicate entry ..."))
```

Resume with `--force`; nothing is dropped, it only changes how the rerun treats what exists:

```bash
bench --site <site> install-app <app> --force
```

### `Cannot edit a standard report` during install or migrate

```
frappe.exceptions.ValidationError: Could not write Report <b>Unit Ranking</b>:
Cannot edit a standard report. Please duplicate and create a new report
```

The record exists in the database with `is_standard = "Yes"` - an older version of this app
created it as a standard document. `Report.validate` refuses **every** save of a standard
report, so the flag has to be cleared outside `save()`. That is what
`evaluation.desk_writer.adopt_standard_record()` does on the next migrate; if the error is
still coming from an older checkout, delete the exported JSON first
(§6.1) and pull this branch.

### `CannotChangeConstantError: Value cannot be changed for Chart Type`

```
frappe.exceptions.ValidationError: Could not write Dashboard Chart <b>Pending Reviews Count</b>:
Value cannot be changed for Chart Type
```

`Dashboard Chart.chart_type` (and `document_type`) are flagged **set only once**, so
`Document.validate_set_only_once` refuses any save that changes them - and a chart imported
from an older fixture has no `chart_type` written at all, which makes every later save
impossible. `desk_writer.settle_immutable_fields()` writes such a field directly when the
stored value is empty and drops it from the save otherwise. Pull this branch and re-run
`bench --site <site> migrate`; no manual step is needed.

If the message instead names two different non-empty values, the stored record genuinely
disagrees with the spec: delete that one record (`Dashboard Chart`, `Notification`, …) and
re-run the builder - the specs recreate it.

### A report page returns 500 with `KeyError: '<filter>'`

```
KeyError: 'priority_range'    (frappe/core/doctype/report/report.py: execute_query_report)
```

The report ran with a filter the user never filled in. The desk only sends filters that have
a value, and `frappe.db.sql(self.query, filters)` turns a missing key into a `KeyError`, so
`evaluation.overrides.EvaluationReport` fills every *declared* filter with `None` before the
query runs. If you see this on your site the override is not loaded: check
`bench --site <site> console` -> `frappe.get_hooks("override_doctype_class")` and clear the
cache (`bench --site <site> clear-cache && bench restart`).

### A tree page stays blank and the console says `message: Array(0)`

An empty tree DocType (`Evaluation Unit`, `Personality`, `Force Arrangement`, …) renders no
root, `treeview.js` reads `message[0].value` and the page never paints. Create a root record
(parent field empty) or load the sample data (`evaluation.experimental_data.create_experimental_data`);
`bench --site <site> execute evaluation.health.run_checks` reports trees that have rows but
no root.

### Charts log `"" is not a valid color`

`chart_widget.js` builds `colors = [chart.color || []]` for line and bar charts. The builder
now always writes a colour (`DEFAULT_CHART_COLOR` when the spec has none), so this only
appears on records created by an older version - re-run the builders
(`bench --site <site> execute evaluation.setup.create_dashboards`).

| flag | effect in `frappe/installer.py` |
|---|---|
| (none) | `add_module_defs(app, ignore_if_duplicate=False)` → duplicate Module Def aborts |
| `--force` | `add_module_defs(app, ignore_if_duplicate=True)` and `sync_for(app, force=True)`, i.e. every fixture is re-imported even if the hash matches |

`--force` does not delete documents, does not touch other apps, and `after_install` is
idempotent by design. On a brand-new install Frappe also calls
`set_all_patches_as_completed()`, so shipped patches are recorded as done rather than
executed - that is expected, and why `v0_2/promote_army_chief` never runs on a fresh site.

### `No module named evaluation`

The app is installed in another bench, or the bench virtualenv is stale:

```bash
bench --site <site> list-apps
bench setup requirements
bench --site <site> clear-cache
```

### Blank desk pages / no styling after install

```bash
bench build --app evaluation
bench --site <site> clear-cache
bench restart
```

Check `sites/assets/assets.json` contains `evaluation.bundle.js`.

### `<DocType>: <Class> does not exist in module …`

Frappe derives the controller class name from the DocType by stripping spaces and
hyphens only. `python scripts/preflight.py` lists every mismatch at once; the fix is in
[`ARCHITECTURE.md#controller-names`](ARCHITECTURE.md#controller-names).

### Tree DocTypes have no children

Either the controller does not inherit `NestedSet`, or `lft`/`rgt` are stale:

```bash
bench --site <site> execute frappe.utils.nestedset.rebuild_tree --kwargs '{"doctype": "Evaluation Unit"}'
bench --site <site> mariadb
# MariaDB [db]: select name, lft, rgt from `tabEvaluation Unit` limit 5;
```

### `Character set 'utf8mb4' is not supported` / `Unknown column`

The site database must be `utf8mb4` and the schema must be migrated:

```bash
bench --site <site> migrate
```

### Nothing in a list view although records exist

Row level security resolved the caller's unit scope to an empty list. Assign the user:

```bash
bench --site <site> execute evaluation.permissions.get_user_units --kwargs '{"user":"a@b.c"}'
```

If it returns `[]`, the user has no unit assignment and no `Evaluation Manager` role —
expected behaviour, not a bug. See [`PERMISSIONS.md`](PERMISSIONS.md).

### Scheduled jobs do not run

```bash
bench --site <site> scheduler status     # or: bench doctor
bench --site <site> enable-scheduler
```

Jobs are also safe to run manually:

```bash
bench --site <site> execute evaluation.tasks.expire_targets
```
