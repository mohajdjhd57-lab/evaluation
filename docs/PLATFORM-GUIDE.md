# Frappe v15 — application development & operations guide

A practical, source-grounded guide to building and running apps on Frappe **v15**.
Everything here is checked against the `version-15` branch of `frappe/frappe`; where a
claim depends on a specific file, the path is given so it can be re-checked after an
upgrade. Where this repository learned the hard way, the scar is named.

> Audience: whoever maintains this app next. Read §3–§8 before writing code, §13–§15
> before touching the desk, §16–§19 before shipping.

---

## 1. The four layers

```
bench/                      a directory that owns several apps and sites
├── apps/
│   └── evaluation/         the code (this repository) — one git repo per app
├── env/                    one virtualenv shared by all apps (pip install -e each)
├── sites/
│   ├── apps.txt            which apps this bench *knows about*, one per line
│   ├── common_site_config.json   redis URLs, ports, shared flags
│   ├── apps.json           per-app resolution state (bench ≥ 5.24)
│   └── <site>/             one directory per site
│       ├── site_config.json    db name/user/password, developer_mode, encryption key
│       ├── public/ private/    uploaded files
│       └── site.db?           no — the data lives in MariaDB, this is metadata only
└── config/  logs/  Procfile   supervisor + nginx + worker configs
```

Four rules that explain most “it works on my bench” problems:

| Rule | Consequence |
|---|---|
| An app is only visible to bench if `sites/apps.txt` lists it | `bench get-app` writes that file; a crashed build can leave it out (see §3.1) |
| An app is only visible to a **site** if `tabInstalled Application` lists it | `bench --site <site> install-app <app>` writes that |
| All apps share one virtualenv | dependency conflicts are bench-wide; pin in `pyproject.toml` |
| Migrations run per site, not per bench | `bench --site <site> migrate`, always |

**Request lifecycle, short version**

```
HTTP → nginx → web worker (gunicorn/waitress) → frappe.init(site) → frappe.connect()
     → resolve path to (doctype, docname, view) → get_doc → run controller hooks
     → render (Jinja / desk JS + REST payload) → frappe.db.commit() → response
```

Background: `redis` (cache + queue) → `frappe-short-worker` / `frappe-long-worker`
→ `scheduler` ticks `scheduler_events` from `hooks.py`.

---

## 2. Bench commands worth memorising

```bash
bench --version                     # bench CLI version
bench version                       # frappe + every installed app version

bench init frappe-bench --frappe-branch version-15 --python python3.11
bench new-app my_app                # scaffold a new app inside apps/
bench get-app <git-url|path> [--branch <b>]
bench --site <site> install-app <app> [--force]
bench --site <site> uninstall-app <app> [--no-backup]

bench --site <site> migrate         # schema sync + patches + after_migrate
bench --site <site> migrate --skip-search-index
bench build --app <app>             # esbuild bundles (public/**/*.bundle.*)
bench build --app <app> --watch     # rebuild on save
bench restart                       # supervisor: web + workers + scheduler
bench --site <site> clear-cache
bench --site <site> console         # IPython with frappe.init/connect done
bench --site <site> mariadb         # SQL shell against the site DB
bench --site <site> execute <dotted.path> [--kwargs '<json>']
bench --site <site> run-tests --app <app> [--module ...] [--test ...]
bench --site <site> backup --with-files
bench --site <site> restore <backup.sql.gz>
bench --site <site> set-config <key> <value>
bench --site <site> set-maintenance-mode on|off
bench update                        # pull all apps + migrate every site + build
```

`bench --site <site> execute` **always exits 0**, even when the function raises into a
log — never use it as a gate. Wrap it (this repo: `scripts/health_gate.py`).

---

## 3. Anatomy of an app

```
evaluation/
├── pyproject.toml              name, requires-python, [tool.bench.frappe-dependencies]
├── package.json                yarn + esbuild build/watch scripts
├── evaluation/                 ← the *package*, imported as `evaluation`
│   ├── hooks.py                the app's contract with the framework
│   ├── modules.txt             one module name per line; drives the desk modules
│   ├── patches.txt             ordered migration list  ← must live HERE (§3.1)
│   ├── <module>/doctype/<doctype>/<doctype>.{json,py,js}
│   ├── <module>/report/<report>/<report>.{json,py,js}
│   ├── public/js/*.bundle.js   esbuild entry points
│   ├── templates/  www/
│   └── translations/*.csv      ar.csv, en.csv
└── README.md  license.txt  MANIFEST.in
```

`bench new-app` generates the skeleton; `bench --site <site> install-app` then:

1. `add_module_defs(app)` — creates one `Module Def` per line of `modules.txt`
2. `sync_for(app)` — imports every `*.json` under `<app>/<module>/` (DocTypes, reports,
   dashboards, charts, cards, onboarding) by hash
3. `add_to_installed_apps(app)`
4. `set_all_patches_as_completed(app)` — **patches are recorded, not executed**
5. `after_install()` from `hooks.py`
6. `sync_jobs`, `sync_fixtures`, `sync_customizations`, `sync_dashboards`

### 3.1 The recognition rule that bites (`is_frappe_app`)

`bench.utils.is_frappe_app()` classifies a directory as an app by globbing, one level deep:

```python
paths_in_app = ("hooks.py", "modules.txt", "patches.txt")
glob(os.path.join(directory, "**", folder))  # recursive=False → "**" == one directory
```

So the layout must be `apps/<app>/<app>/{hooks.py,modules.txt,patches.txt}`. A
`patches.txt` at the repository root — where Frappe never looks anyway, because it reads
`<app>/<app>/patches.txt` — makes bench treat the clone as an ordinary directory. Then:

* `bench get-app` clones and pip-installs it but **silently drops it from `apps.txt`**;
* `bench build --app <app>` dies with `TypeError [ERR_INVALID_ARG_TYPE]: paths[0] must be
  of type string` (esbuild cannot resolve a public path for an app it does not know);
* `bench --site <site> install-app <app>` says *“App <app> not in apps.txt”*.

Every real app keeps the file inside the package: `frappe/patches.txt`,
`erpnext/patches.txt`, `hrms/patches.txt`, `helpdesk/patches.txt`. This repository had it
at the root until the first real bench run; `preflight` now fails on both directions.

### 3.2 `sites/apps.txt` is newline-sensitive

```bash
tail -1 sites/apps.txt                 # naidapa_theme   (no trailing newline)
echo evaluation >> sites/apps.txt      # WRONG → "naidapa_themeevaluation"
```

Every `frappe.init()` imports each entry (`setup_module_map → get_module_list`), so one
merged line breaks *every* bench command with `ModuleNotFoundError` while `install-app`
still reports the app as missing. Repair with `scripts/register_app_in_bench.py`.

---

## 4. DocTypes: the data model

A DocType is a JSON file plus an optional controller:

```json
{
  "doctype": "DocType",
  "name": "Target",
  "module": "Targeting",
  "custom": 0,
  "istable": 0,
  "issingle": 0,
  "is_submittable": 1,
  "is_tree": 0,
  "editable_grid": 0,
  "autoname": "naming_series:",
  "title_field": "target_name",
  "search_fields": "target_name,category",
  "sort_field": "modified",
  "track_changes": 1,
  "engine": "InnoDB",
  "fields": [ ... ],
  "permissions": [ {"role": "Evaluation User", "read": 1, "write": 1, "create": 1} ]
}
```

### 4.1 Naming

| `autoname` | Result |
|---|---|
| `hash` | 10-char hash (default) |
| `field:my_field` | the value of `my_field` |
| `naming_series:` | value of the `naming_series` field (needs a `Select` field with options) |
| `format:TGT-{YYYY}-{#####}` | formatted counter |
| `prompt` | asks the user |
| *(controller `autoname()`)* | your code calls `self.name = …` |

`naming_series` options use `PREFIX-.YYYY.-.#####`; a series change on an existing
document is a data migration, not a rename.

### 4.2 Controller class name

`frappe/model/document.py` derives the class name from the DocType by removing **spaces and
hyphens only**:

```
"Enemy Order of Battle" → EnemyOrderofBattle      (note the lower-case "of")
"Evaluation Score Card"  → EvaluationScoreCard
```

The controller must subclass `Document` (or `NestedSet` for trees) and live at
`<module>/doctype/<scrubbed doctype>/<scrubbed doctype>.py`. `preflight` checks every one.

### 4.3 Special flavours

| Flavour | Flags | Notes |
|---|---|---|
| Child table | `istable: 1` | lives only inside a parent; **no permissions**, no `lft/rgt`, cannot be a `Link` target |
| Single | `issingle: 1` | one row in `tabSingles`, key/value; no permissions, no naming |
| Submittable | `is_submittable: 1` | `docstatus` 0/1/2, `on_submit`/`on_cancel`, cancellation instead of deletion |
| Tree | `is_tree: 1` | needs `lft`, `rgt`, `old_parent` **and** a `NestedSet` controller |
| Virtual | `is_virtual: 1` | no table; you implement `load_from_db`, `db_insert`, … yourself |

Child tables are where silent schema mistakes live: a `Link` pointing at an `istable`
DocType can never resolve, and a child table with `lft/rgt` was copied from a tree by
mistake. Both are `preflight` errors in this repo.

### 4.4 Columns

Every field becomes a column (`Data` → `varchar(140)`, `Text` → `text`, `Long Text` →
`longtext`, `Currency`/`Float` → `decimal(21,9)`, `Check` → `int`, `Table` → table name
`tabChild DocType`). `fieldname` must be snake_case and unique per DocType; `fieldtype`
must be one the framework knows — an unknown type aborts migration with
`Unknown column type`.

---

## 5. Document lifecycle (server side)

`Document.insert()` (`frappe/model/document.py`) runs, in this exact order:

```
_set_defaults → set_user_and_timestamp → set_docstatus → check_permission("create")
→ check_if_latest → _validate_links → before_insert → set_new_name()  [autoname]
→ set_parent_in_children → validate_higher_perm_levels
→ before_validate → validate → before_save        (run_before_save_methods)
→ _validate  [mandatory, length, select options]
→ db_insert → children db_insert → after_insert → run_post_save_methods
     on_update, [on_submit] → clear_cache → notify_update → save_version → on_change
```

Two details that surprise people:

* `before_insert` runs **before the name is computed**, so it is the right place to set a
  field the name depends on (and `_validate_links` runs before it, so a bad `Link` value is
  reported first).
* `after_insert` fires **before** `on_update`, and `on_change` fires at the very end of every
  save — after the version row is written. A hook that mutates the document in `on_change`
  writes nothing.

| Method | When | Typical use |
|---|---|---|
| `before_insert` | before naming | defaults that affect the name |
| `autoname` | during naming | custom name logic |
| `before_validate` | before validation | normalise input, fill computed fields |
| `validate` | every save | invariants, totals, `frappe.throw` |
| `before_save` | after validate | last-minute mutation |
| `before_submit` / `before_update_after_submit` | before the action | guards |
| `on_update` | after the row is written | related documents, cache busting |
| `after_insert` | on create, before `on_update` | child rows elsewhere, notifications |
| `on_submit` | submit | posting, locking numbers |
| `on_cancel` | cancel | reversal |
| `on_update_after_submit` | edit of a submitted doc | allowed-field bookkeeping |
| `on_trash` / `after_delete` | delete | guards, cleanup |
| `on_change` | after a save, per request | audit only — nothing is written after this |

The same names are valid keys in `doc_events`, which is how one app hooks another app's
DocTypes:

```python
doc_events = {
	"Target": {"validate": "evaluation.targeting.rules.validate_target"},
	"*": {"validate": "evaluation.utils.validate_common_rules"},
}
```

A `"*"` hook runs for **every** document of every installed app — it must return
immediately unless `doc.meta.module` belongs to you (this app does exactly that, and
`preflight` keeps warning about the cost).

---

## 6. Data access

```python
frappe.db.get_value("Target", name, "priority")  # one field
frappe.db.get_value("Target", {"status": "Open"}, ["name", "priority"], as_dict=True)
frappe.db.exists("Target", {"status": "Open"})  # cheap boolean
frappe.db.count("Target", {"priority": "Critical"})
frappe.get_doc("Target", name)  # controller, hooks, meta
frappe.get_cached_doc("Target", name)  # no hooks, redis-cached
frappe.get_all("Target", filters=..., fields=[...], pluck="name")  # NO permissions
frappe.get_list("Target", filters=..., fields=[...])  # applies permissions
```

* `get_all` / `db.get_value` bypass permissions — only use them where you have already
  established the right to the data.
* `get_list` applies role/user permissions and `permission_query_conditions`; it is the
  only safe default in whitelisted methods.
* `order_by`, `limit_page_length`, `start` are the paging trio; `pluck` returns a flat list
  and is much cheaper than dicts.
* Reports and dashboards that must respect permissions use `frappe.get_list`.

### 6.1 Query builder vs raw SQL

```python
from frappe.query_builder import DocType, Order

T = DocType("Target")
rows = (
	frappe.qb.from_(T)
	.select(T.name, T.priority, T.tst_hours)
	.where((T.status == "Approved") & (T.tst_hours >= 4))
	.orderby(T.modified, order=Order.desc)
	.limit(100)
	.run(as_dict=True)
)
```

Use the builder when the shape is dynamic; use `frappe.db.sql` for analytics with explicit
parameters — **never** string formatting:

```python
frappe.db.sql("select count(*) from `tabTarget` where status = %(status)s", {"status": status}, as_dict=True)
```

Every `%(name)s` placeholder needs a key in the dict; `preflight` checks that the SQL in
shipped reports matches the filters they declare.

### 6.2 Bulk work

```python
frappe.db.bulk_insert("Target", fields=["name", "priority"], values=[(n, p) for n, p in rows])
frappe.db.set_value("Target", name, "priority", value, update_modified=False)  # no hooks
doc.db_set("priority", value)  # no hooks, in-memory
```

`set_value` and `db_set` skip `validate`/`on_update`. `db_set` does not commit — the request
does that. Anything that must fire hooks needs `doc.save()`.

---

## 7. Transactions, concurrency, failure

* One transaction per request; `frappe.db.commit()` is called at the end of a successful
  request. Inside a long loop, **do not commit** — a failure halfway then leaves half the
  work committed and the rest lost.
* Use savepoints for “try this, continue on failure”:

```python
save_point = frappe.db.savepoint("before_import")
try:
	...
except Exception:
	frappe.db.rollback(save_point=save_point)
```

* Deferred work after a successful commit:

```python
frappe.db.after_commit.add(lambda: frappe.enqueue("app.tasks.reindex", queue="long"))
```

* Cross-process exclusion: `frappe.utils.synchronization.filelock("my-job", timeout=1)`.
* Row locking: `frappe.db.get_value(..., for_update=True)` inside a transaction.

---

## 8. Permissions

Three layers, applied in this order:

1. **Role permissions** on the DocType (`permissions` rows; `permlevel` for field-level,
   `if_owner` for “own records only”).
2. **User permissions** (`User Permission` records, e.g. restrict a user to one
   `Evaluation Unit`) — evaluated against link fields.
3. **App logic**: `has_permission`, `permission_query_conditions`, `get_share_permission`.

```python
# hooks.py
has_permission = {"Daily Activities": "evaluation.permissions.daily_activities_query"}
permission_query_conditions = {"Daily Activities": "evaluation.permissions.daily_activities_query"}
```

The `permission_query_conditions` callable returns a SQL fragment that is ANDed into every
`get_list`/report query; **it must fail closed** (`"1=0"` when scope is undetermined, not
`""`). The `has_permission` callable returns a truthy/falsy value for a single document.

In code:

```python
frappe.only_for(("System Manager", "Evaluation Manager"))  # throws unless a role matches
frappe.has_permission("Target", "write", doc=doc, throw=True)
doc.insert(ignore_permissions=True)  # only in installers/migrations, never in request paths
```

`ignore_permissions` in a whitelisted method is a security bug unless the method has
already re-established the check.

---

## 9. HTTP API

Three ways in, all CSRF/session aware:

| Shape | Path | Body |
|---|---|---|
| Whitelisted method | `/api/method/<dotted.path>` | form-encoded or JSON |
| Resource CRUD | `/api/resource/<DocType>[/<name>]` | JSON |
| Report | `/api/method/frappe.desk.query_report.run` | JSON |

```python
@frappe.whitelist(methods=["POST"])
def close_target(name: str, reason: str) -> dict:
	doc = frappe.get_doc("Target", name)
	doc.check_permission("write")
	doc.status = "Closed"
	doc.add_comment("Comment", reason)
	doc.save()
	return {"name": doc.name, "status": doc.status}
```

* `allow_guest=True` = anonymous access; treat it as a public endpoint and validate
  everything.
* Return a dict; frappe wraps it as `{"message": ...}`. Set `frappe.local.response.http_status_code`
  for non-200.
* Auth: session cookie, `token <api_key>:<api_secret>`, or OAuth bearer.
* File upload: `frappe.utils.file_manager.save_file(fname, content, dt, dn)` — never trust
  the client filename.

---

## 10. Background jobs & scheduler

```python
frappe.enqueue(
	"evaluation.tasks.expire_targets",
	queue="long",  # short (default) | long | default
	timeout=600,
	job_name="expire-targets",
	now=False,
	enqueue_after_commit=True,
)
```

```python
scheduler_events = {
	"all": ["evaluation.tasks.tick"],  # every 4 minutes (scheduler tick)
	"hourly": ["evaluation.tasks.expire_targets"],
	"daily": ["evaluation.tasks.recompute_priorities"],
	"cron": {"0 6 * * *": ["evaluation.tasks.morning_brief"]},
}
```

Rules: jobs must be **idempotent** (a worker can die mid-run), must not assume a session
user (`frappe.session.user` is `Administrator` in a worker — this app had a bug where an
automatic close was attributed to `Administrator` instead of the acting user), and must
enqueue only after commit when they read data written in the same request.

---

## 11. Caching

```python
frappe.cache.set_value("key", payload, expires_in_sec=300)
frappe.cache.get_value("key")
frappe.cache.hset("evaluation:scopes", site, value)
frappe.cache.delete_keys("evaluation:scopes")  # expands to "evaluation:scopes*"
```

Decorators (`frappe.utils.caching`):

```python
from frappe.utils.caching import redis_cache, request_cache, site_cache


@redis_cache(ttl=600)
def heavy(argument): ...


@request_cache
def per_request(argument): ...  # free, dies with the request
```

Invalidate from `on_update`/`on_trash`; `frappe.clear_document_cache(doctype, name)` drops
`get_cached_doc` entries. After a code change that alters boot data:
`bench --site <site> clear-cache`.

---

## 12. Front end & assets

* Bundles: any `public/**/*.bundle.{js,css,scss}` is an esbuild entry point; output goes to
  `sites/assets/<app>/dist/`. Register them in `hooks.py`:

```python
app_include_js = "evaluation.bundle.js"
app_include_css = "evaluation.bundle.css"
web_include_js = "evaluation_web.bundle.js"
doctype_js = {"Target": "public/js/target.js"}
doctype_list_js = {"Daily Activities": "public/js/list/daily_activities_list.js"}
```

* Form scripts get `frm` (the document) and `frappe.ui.form.on("Target", {...})` events;
  keep them thin and put rules on the server.
* `frappe.call({method, args})` → whitelisted method; `frappe.db.get_value` on the client
  is a REST call with permissions.
* Build with `bench build --app <app>` (production) or `bench build --app <app> --watch` / `bench watch` (dev). A missing
  bundle fails silently in the browser console and loudly in `assets.json`.

---

## 13. Desk surfaces

| Surface | DocType | What it is for |
|---|---|---|
| **Workspace** | `Workspace` | the page you land on: shortcuts, cards, charts, sidebar — see [`WORKSPACE.md`](WORKSPACE.md) |
| Dashboard | `Dashboard` | a grid of charts + number cards |
| Dashboard Chart | `Dashboard Chart` | Count / Sum / Group By / Custom (`fetch()` returns labels+values) |
| Number Card | `Number Card` | one KPI, optionally clickable via `route` |
| Report | `Report` | `Report Builder`, `Query Report` (SQL + filters), `Script Report` (`execute(filters) → columns, data`) |
| Print Format | `Print Format` | Jinja over the document, `frappe.format` helpers |
| Notification | `Notification` | event / value-change / days-before emails and desk alerts |
| Onboarding | `Module Onboarding` + `Onboarding Step` | the “get started” checklist |
| Quick List | `Workspace Quick List` row | filtered list embedded in a workspace |
| Custom HTML Block | `Custom HTML Block` | a sandboxed HTML/JS panel |
| Views | list / tree / kanban / calendar / gantt | per-DocType, configured in the DocType or `*_list.js` |

Script reports are the workhorse:

```python
def execute(filters=None):
	columns = [
		{
			"fieldname": "unit",
			"label": _("Unit"),
			"fieldtype": "Link",
			"options": "Force Arrangement",
			"width": 200,
		},
		{"fieldname": "score", "label": _("Score"), "fieldtype": "Float", "width": 100},
	]
	data = frappe.get_list("Evaluation Score Card", filters=..., fields=[...])
	return columns, data  # optional 3rd: message, 4th: chart
```

A report's `filters` fixture field is a **child table** (`Report Filter`) — a list of rows,
never a JSON string (see §16.3; this repo shipped that bug and it stopped `install-app`).

---

## 14. Translations & RTL

* `translations/<lang>.csv` with `source,translated[,context]`; ship both `en.csv` and
  `ar.csv` (Arabic desk UI comes from the catalogue, not from the database).
* Wrap user-visible strings in `_()`; use `_("...", context="...")` when the same English
  word needs two translations.
* `bench update-translations` (or `bench --site <site> execute frappe.translate.load_lang`)
  after editing CSVs; clear cache after.
* `frappe.local.lang` decides the language per request; the desk exposes it per user.
  Arabic text fields need the database to be `utf8mb4` — a `utf8` (3-byte) database
  silently truncates.

---

## 15. Testing

```bash
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app evaluation
bench --site <site> run-tests --module evaluation.tests.test_permissions
bench --site <site> run-tests --test evaluation.tests.test_core.TestScoring
```

```python
from frappe.tests.utils import FrappeTestCase

class TestTargetExpiry(FrappeTestCase):
    def test_expired_target_is_closed(self):
        target = frappe.get_doc({"doctype": "Target", "target_name": "T", ...}).insert()
        target.db_set("tst_hours", 99)
        expire_targets()
        self.assertEqual(frappe.db.get_value("Target", target.name, "status"), "Closed")
```

* `FrappeTestCase` rolls back after each test; `IntegrationTestCase` (v15) is for
  multi-transaction flows and must clean up itself.
* `frappe.flags.in_test` is set — skip seeding, shorten waits, avoid emails.
* `freeze_time`, `change_settings`, `mock`, `set_user` are in `frappe.tests.utils`.
* Tests that need no database belong in a plain `unittest` suite (this app: `tests/offline`,
  run by `scripts/run_offline_tests.py` in ~0.5 s, no bench).

---

## 16. Fixtures and standard documents

Any `*.json` under `<app>/<module>/<folder>/<name>/<name>.json` is imported on
`install-app`/`migrate`. The file is the document dict plus `doctype`, `name`, `module`,
`is_standard`.

### 16.1 Idempotency

`sync_for()` compares a **hash of the file** with the stored `modified`; unchanged files are
skipped, changed ones overwrite the document (`ignore_version=True`). That is why fixtures
are the right place for anything that must exist on every site.

### 16.2 Three traps that only show up on an upgraded site

**A standard record cannot be edited, ever.** `Report.validate` throws *"Cannot edit a
standard report"* whenever `frappe.db.get_value("Report", name, "is_standard") == "Yes"` -
including the save that would clear the flag. `Dashboard Chart.validate` is equally strict
outside developer mode. If you take over a record that an earlier version created as
standard, clear the flag with `frappe.db.set_value(doctype, name, "is_standard", 0,
update_modified=False)` **before** `save()`:

```python
def adopt(doctype, name, values):
	if frappe.db.has_column(doctype, "is_standard") and frappe.db.get_value(doctype, name, "is_standard") in (
		1,
		"Yes",
	):
		frappe.db.set_value(doctype, name, "is_standard", 0, update_modified=False)
	doc = frappe.get_doc(doctype, name)
	doc.update(values)
	doc.save(ignore_permissions=True)
```

**A Query Report is handed exactly the filters the user filled in.** `query_report.js`
(`get_filter_values`) drops empty ones, and `execute_query_report` passes that dict straight
to `frappe.db.sql`, so any `%(name)s` placeholder that is missing raises `KeyError` - a 500
on the page, not a friendly "no filter". Either write queries that do not take optional
placeholders, or fill the gaps once for every report:

```python
# hooks.py
override_doctype_class = {"Report": ["myapp.overrides.MyReport"]}


# myapp/overrides.py
class MyReport(Report):
	def execute_query_report(self, filters):
		for row in self.get("filters") or []:
			filters.setdefault(row.fieldname, None)
		return super().execute_query_report(filters)
```

**A `set_only_once` field with no value freezes the record for good.** `Dashboard Chart`
declares `chart_type` and `document_type` as set-only-once, and `Document.validate_set_only_once`
compares the new value with the stored one on **every** save. A record whose stored value is
empty (an imported fixture that never had the field) can therefore never be repaired through
`save()` - the save that would fill it is exactly the save that is refused:

```
CannotChangeConstantError: Value cannot be changed for Chart Type
```

Write it directly before loading the document, and keep it out of the values you save:

```python
for df in frappe.get_meta(doctype).get_set_only_once_fields():
    if df.fieldname in values and not frappe.db.get_value(doctype, name, df.fieldname):
        frappe.db.set_value(doctype, name, df.fieldname, values.pop(df.fieldname),
                            update_modified=False)
```

**A tree DocType with rows but no root renders a blank page.** `treeview.js::get_root` reads
`r.message[0].value`; when the server returns `[]` the browser logs *"Unable to handle
success response {message: Array(0)}"* and no tree appears. Seed a root (`nsm_parent_field`
empty) or check for it in your health command.

### 16.3 Shape rules (two hard-won ones)

| Rule | Failure if broken |
|---|---|
| Child-table fields must be **lists of dicts**, never strings | `import_doc → doc.update → extend → append('[')` → `TypeError: 'str' object does not support item assignment`, install stops mid-way |
| `is_standard` values must match the field's options (`"Yes"`/`"No"` for Report, `1`/`0` elsewhere) | the document is imported as a user document and disappears from `migrate` |

`preflight.check_fixture_shapes()` enforces the first for every fixture this app ships.

### 16.4 Developer mode writes standard documents back into your source tree

`Report.on_update`, `PrintFormat.on_update` and friends call `export_doc()`, which calls
`frappe/modules/export_file.py: write_document_file()`: when the record is standard **and**
`developer_mode = 1`, the JSON is written to `<app>/<module>/<doctype>/<name>/<name>.json`
inside the checkout. On a developer bench that means:

* every `bench migrate` can dirty `apps/<app>` (60+ files in this app's case);
* a record created *programmatically* collides with the fixture you are supposed to edit;
* the next `git pull` shows conflicts in files nobody edited by hand.

Two honest ways out: ship the record as a fixture and never build it at runtime, or build it
at runtime and keep `is_standard = 0`. Do not do both — that is two sources of truth, and the
`Wrote document file for … at …` lines in your migrate output are the tell.
(Removing the file by hand does not help: the record is still in the database and will be
exported again on the next save.)

### 16.5 A `doc_events["*"]` entry is a tax on every app on the site

`Document.run_method` composes `doc_events[doctype][event]` **and** `doc_events["*"][event]`,
so a wildcard handler runs on every insert/save/delete of every DocType of every installed
app. On a site with ERPNext and HRMS that is thousands of calls a day for a rule that can
only ever apply to your own documents. List your DocTypes instead — decided from the tree, no
DB needed in `hooks.py`:

```python
COMMON = "myapp.utils.validate_common_rules"
_DOC_EVENTS = {"My DocType": {"validate": "myapp...validate_mine"}}


def _build_doc_events():
	events = {dt: {"validate": [COMMON]} for dt in _shipped_doctypes()}
	for dt, hooks in _DOC_EVENTS.items():
		for event, handler in hooks.items():
			events.setdefault(dt, {}).setdefault(event, []).append(handler)
	return events


doc_events = _build_doc_events()
```

The value of an event key is a **list** of dotted paths; Frappe composes them in order, so
the common rules can run before the DocType-specific ones. If you need a handler on another
app's DocType (this app clears its scope cache from `User`), add that DocType explicitly.

### 16.6 Patches are skipped on install

`install_app()` calls `set_all_patches_as_completed(app)`, so a fresh site records every
patch in `patches.txt` as done without running it. Patches exist for **existing** sites;
anything a new site needs must also live in `after_install`.

---

## 17. Patches & migrations

```
evaluation/patches.txt          ← inside the package, one dotted module per line
```

```python
# evaluation/patches/v0_2/promote_army_chief.py
def execute(): ...
```

Rules: idempotent (may run twice after a failed migrate), defensive about missing
tables/columns (`frappe.db.has_column`), batched (`frappe.db.commit()` every N rows),
and ordered by the file's line order. `pre_model_sync`/`post_model_sync` sections exist in
`patches.txt` for schema-vs-data timing; ordinary entries run after the model sync.

`bench migrate` order: sync DocTypes → run `pre_model_sync` patches → sync fixtures →
run patches → `after_migrate` → build search index.

**Never** write a patch that assumes its own DocType change already exists in the same
migrate unless it is under `post_model_sync`.

---

## 18. Lifecycle: new app → production

```bash
bench new-app evaluation                 # scaffold
# … code …
bench --site dev.localhost install-app evaluation
bench --site dev.localhost migrate       # patches + after_migrate
bench build --app evaluation
bench restart
```

Upgrades:

```bash
cd apps/evaluation && git pull
cd ../.. && bench --site <site> migrate
bench build --app evaluation
bench --site <site> clear-cache
bench restart
```

Production hygiene: `developer_mode = 0`, `maintenance_mode = 1` during a big migrate,
backup before (`bench --site <site> backup --with-files`), and keep `restart` after builds —
workers cache Python imports and asset maps.

A failed `install-app` leaves Module Defs and a partial schema behind; the retry needs
`--force` (`add_module_defs(ignore_if_duplicate=True)`), see `docs/INSTALL.md` §9.

---

## 19. Performance & scale

| Symptom | Cause | Fix |
|---|---|---|
| List view slow at 100k rows | no index on the filter column | `"search_index": 1` on the field, or `frappe.db.add_index(doctype, ["a","b"])` |
| N+1 queries | `get_value` inside a loop | one `get_all(fields=[...])` + a dict |
| Workspace slow | many number cards, each a query | `Number Card` supports `dynamic`/cached results; fewer cards |
| Migrate slow | thousands of fixtures | batch inserts, `frappe.db.commit()` every 100 |
| Memory | `get_all` without `limit` on a big table | page it; use `pluck` |
| Child table bloat | 10k rows in one document | promote it to its own DocType with a Link |

Profiling: `bench --site <site> --profile run-tests ...`,
`frappe.utils.profiler`, or simply `frappe.db.sql` + `EXPLAIN` in `bench mariadb`.

---

## 20. Security checklist

- Whitelisted methods: check permissions explicitly; `allow_guest` is a decision, not a
  default.
- Never interpolate user input into SQL; use `%(name)s` / the query builder.
- `ignore_permissions=True` only in installers, patches, migrations.
- Escape HTML in generated markup (`frappe.utils.html_utils.escape_html`); `description`
  fields of type `HTML Editor` are stored raw.
- `site_config.json` holds DB and encryption keys — never committed, never in logs.
- `developer_mode` off in production; `allow_tests` off.
- File uploads: validate extension and size, serve through `file_manager`.
- Fail closed in `permission_query_conditions` and in any “no scope ⇒ no rows” logic.

---

## 21. How this repository maps onto the above

| Concept | Where it lives here |
|---|---|
| Recognition rule / `patches.txt` | `evaluation/patches.txt` (moved from root — AUDIT #21) |
| Controllers, trees | `evaluation/targeting/doctype/target/target.py`, `.../evaluation_unit/evaluation_unit.py` (`NestedSet`) |
| Lifecycle + `"*"` hook | `evaluation/utils.py:validate_common_rules` (module-guarded) |
| Permissions | `evaluation/permissions.py`, `docs/PERMISSIONS.md` |
| Background jobs | `evaluation/tasks.py`, `scheduler_events` in `hooks.py` |
| Desk surfaces | `evaluation/workspace_builder.py`, `report_builder.py`, `dashboard_builder.py` |
| Fixtures | `<module>/report/*`, `<module>/dashboard*/**` (shape-checked by preflight) |
| Patches | `evaluation/patches/v0_1`, `v0_2` |
| Offline verification | `scripts/preflight.py`, `scripts/workspace_lint.py`, `tests/offline/` |
| Bench verification | `evaluation/health.py`, `scripts/health_gate.py`, `docs/TESTING.md` |

---

## 22. Review checklist

Before merging anything:

1. `python3 scripts/preflight.py` — 0 errors (it checks controllers, trees, links, roles,
   hooks, SQL, field references, seed data, fixtures, patches, modules).
2. `python3 scripts/run_offline_tests.py` — all green; a new rule needs a test that fails
   without it.
3. `python3 scripts/workspace_lint.py` — desk surfaces hold together.
4. `ruff check --no-cache .` and `python3 -m compileall -q evaluation`.
5. On a bench: `install-app`/`migrate` clean, `health_gate.py --full` green,
   `run-tests --app <app>` green.
6. Docs updated where behaviour changed (`PROJECT_STATUS`, `AUDIT`, `TECHNICAL_DEBT`,
   `CHANGELOG`), and nothing marked *Verified* without a bench log to point at.
