# Contributing

Thanks for helping. This app runs on **Frappe v15**; anything that only works on v16 has
to be translated to the v15 equivalent before it is merged.

---

## 1. Set up

```bash
bench init --frappe-branch version-15 frappe-bench
cd frappe-bench
bench get-app /path/to/evaluation
bench new-site dev.localhost --db-root-password root --admin-password admin
bench --site dev.localhost install-app evaluation
bench --site dev.localhost set-config developer_mode 1
bench --site dev.localhost set-config allow_tests true
```

## 2. Before you write code

```bash
python scripts/preflight.py        # baseline must be clean
ruff check .                       # baseline must be clean
```

Both run in well under a second and need no database. If either fails on a clean
checkout, fix that first — it is a real installation bug.

## 3. While you work

| Layer | Check |
|---|---|
| Python | `ruff check .`, `python -m compileall -q evaluation` |
| DocType JSON | `python scripts/preflight.py` (controller name, links, roles, folders) |
| Desk JS | open the form, check the console, use an English string wrapped in `__()` |
| Behaviour | `bench --site dev.localhost run-tests --app evaluation` |
| Runtime | `bench --site dev.localhost execute evaluation.health.run_checks --kwargs '{"full": True}'` |
| Fresh install | create a throwaway site and run `install-app` once |

## 4. Coding rules

* **English only** in code, comments, docstrings, commit messages and documentation.
  Arabic belongs in `translations/ar.csv` (and in bilingual keyword data where the
  language itself is the payload).
* **Tabs** for indentation, max line length 110, `from __future__ import annotations`
  at the top of new modules.
* **No `frappe.db.commit()`** in controllers, hooks or scheduled jobs. `setup.py`,
  `demo_data.py`, `experimental_data/loader.py` and CLI helpers may commit; web requests and jobs may not.
* **Never re-save a submitted document** to add a link — use
  `frappe.db.set_value(doctype, name, {...}, update_modified=False)` and
  `frappe.get_doc(...).add_comment(...)`.
* **Guard new fields** with `doc.meta.has_field()` / `frappe.db.has_column()` so a
  partially migrated site does not crash.
* **Log, do not swallow**: `frappe.logger("evaluation").warning(..., exc_info=True)`,
  `frappe.log_error(frappe.get_traceback(), "...")`.
* **One write path per fact.** If `validate_target()` writes the status log, there must
  not be an `on_update` handler doing it again.
* Wrap user facing strings in `__(...)` and add the Arabic row to
  `translations/ar.csv` when the string is new.
* Use `frappe.whitelist()` on anything the desk calls, and check roles
  (`frappe.only_for(...)`) inside the method — not only in the JS.

## 5. Adding a DocType

Follow the checklist in [`docs/ARCHITECTURE.md#8-adding-a-doctype-checklist`](docs/ARCHITECTURE.md#8-adding-a-doctype-checklist).
The short version:

1. folder `evaluation/<module>/doctype/<name>/` with `.json`, `.py`, `__init__.py`;
2. class name = DocType name without spaces and hyphens, exactly;
3. permissions only for roles from `setup_data.DEFAULT_ROLES`;
4. if the record belongs to a unit: field `evaluation_unit` + entry in
   `permissions.UNIT_SCOPED` + entry in `hooks._UNIT_SCOPED`;
5. `python scripts/preflight.py && ruff check .`.

## 6. Commits

```
<scope>: <imperative summary>

Why the change is needed, in one or two sentences. Mention the DocType or
module affected, and the v15 behaviour that forced the approach.
```

Scopes in use: `targeting`, `recon`, `oob`, `ops`, `personnel`, `engine`, `review`,
`eval`, `perms`, `setup`, `docs`, `ci`.

Keep refactoring away from behaviour changes in separate commits. A formatting-only
commit must not touch logic.

## 7. Pull requests

- one topic per PR;
- description states **what was broken, how you verified the fix, and which site
  configuration you tested on** (fresh install / migrated site);
- CI must be green: `static` always, `server` on v15;
- if a change alters a DocType, mention the migration impact (`bench migrate` needed?)
  and whether existing data is affected;
- if a threshold, role or workflow state changes, update
  `docs/ARCHITECTURE.md`/`docs/PERMISSIONS.md` in the same PR.

## 8. Reporting bugs

Include:

```
bench --site <site> version
bench --site <site> list-apps
python scripts/preflight.py
bench --site <site> execute evaluation.health.run_checks --kwargs '{"full": True}'
```

and the full traceback (`bench --site <site> console` or
`bench --site <site> request-logs`).
