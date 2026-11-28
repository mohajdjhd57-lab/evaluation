# Permissions and row level security

Three independent layers. A user only sees a document when **all three** allow it: the
role must permit the DocType, the document must belong to the user's unit scope, and the
fields the user may read are filtered by classification.

---

## 1. Roles

Created by `setup.create_roles()` from `setup_data.DEFAULT_ROLES`:

| Role | Intended use | Desk scope |
|---|---|---|
| `Evaluation User` | reconnaissance operator | read/create observations of assigned units |
| `Evaluation Intel Officer` | intel cell | intel reports, sources, targets, precise coordinates |
| `Evaluation Ops Officer` | operations cell | operation orders, phases, tasks |
| `Evaluation Fires Officer` | fires cell | fire support units, target nominations |
| `Evaluation Logistics Officer` | logistics cell | supply classes, ammunition, readiness |
| `Evaluation Manager` | unit lead | full control **of all units**, scope-exempt |
| `Evaluation Commander` | command | approves operations, targets, score cards |

Hierarchy (`hooks.ROLE_HIERARCHY`, applied by `setup.create_roles()`):

```
Evaluation Commander ──► Evaluation Manager ──► Evaluation User
Evaluation Intel / Ops / Fires / Logistics Officer ──► Evaluation User
```

`System Manager` and `Administrator` are always scope-exempt and always see precise
coordinates (`permissions.SCOPE_EXEMPT_ROLES`, `permissions.INTEL_ROLES`).

DocType level permissions are declared per DocType in JSON (`permissions`), so they are
visible in the desk under *Role Permissions Manager* and versioned with the code.
`scripts/preflight.py` fails if a permission row names a role this app never creates — a
row like that silently grants nothing.

---

## 2. Unit scoping (row level security)

### Assignment

A user is assigned to one or more **Evaluation Units** through the custom field
`User.evaluation_units` (comma separated, created by `setup.create_custom_fields()`).

`permissions.get_user_units(user)`:

1. `System Manager` / `Administrator` / `Evaluation Manager` → **no restriction**
   (returns `[]`, which every helper reads as "all units").
2. `User.evaluation_units` → the listed units **plus all descendants** in the
   `Evaluation Unit` tree (lft/rgt interval query).
3. Fallback: the unit of the `Personality` record linked to the user, if such a field
   exists on the site.

### Enforcement

Both directions are enforced; a list filter alone is not security.

```python
# hooks.py
permission_query_conditions = {doctype: f"evaluation.permissions.{slug}_query" ...}
has_permission             = {doctype: f"evaluation.permissions.has_{slug}_permission" ...}
```

| Layer | Function | Applies to |
|---|---|---|
| SQL filter on list views, reports, link fields, search | `<slug>_query` | the 11 DocTypes in `UNIT_SCOPED` |
| single document check | `has_<slug>_permission` | same |

Unit-scoped DocTypes: `Daily Activities`, `Evaluation Score Card`, `Casualty Report`,
`Intel Report`, `Operation Order`, `Situation Report`, `Threat Assessment`,
`Enemy Order of Battle`, `Force Arrangement`, `Personality`, `Target`.

Functions are generated from `permissions.UNIT_SCOPED` (single source of truth) and
return `None` for DocTypes without an `evaluation_unit` column, which means "no opinion,
fall through to role permissions" — never "allow everything by accident" and never an
`Unknown column` crash.

### Cache

Resolved scopes are cached as `evaluation_unit_scope:<epoch>:<user>` for one hour.
`permissions.clear_scope_cache()` (hooked on `User.on_update`, `User.after_delete`,
`Evaluation Unit.on_update`, `Evaluation Unit.on_trash`) bumps a generation counter
instead of deleting keys, so revocation is immediate without a Redis `KEYS` scan.

---

## 3. Classification gating

```python
from evaluation.permissions import can_view_precise_coordinates, scrub_doc_for_user, require_role

if not can_view_precise_coordinates():
    scrub_doc_for_user(doc)        # blanks latitude / longitude / mgrs in place
```

* `INTEL_ROLES` may read precise coordinates: `System Manager`, `Administrator`,
  `Evaluation Manager`, `Evaluation Commander`, `Evaluation Intel Officer`.
* `utils.mask_coordinates` is the Jinja filter used by print formats; it masks to the
  first decimal (°) so a printed dossier cannot leak a precise position.
* Whitelisted endpoints that mutate master data or trigger bulk work are wrapped with
  `permissions.require_role(...)` or call `frappe.only_for(...)`.

---

## 4. Granting access — worked example

Give an intel officer access to the units *Northern Corps* and its children:

```bash
bench --site <site> console
```

```python
user = "officer@example.com"
frappe.db.set_value("User", user, "evaluation_units", "Northern Corps")
frappe.get_doc("User", user).add_roles("Evaluation Intel Officer", "Evaluation User")
frappe.get_doc("User", user).save()          # triggers clear_scope_cache()
```

Verify:

```python
from evaluation.permissions import get_user_units
get_user_units(user)      # ['Northern Corps', 'Northern Corps / 12th Brigade', ...]
```

In the desk: open `Daily Activities` — only that unit's observations appear, and opening
another unit's record URL returns *Not permitted*.

---

## 5. Auditing

| Question | Command |
|---|---|
| Which units does a user see? | `bench --site <site> execute evaluation.permissions.get_user_units --kwargs '{"user":"a@b.c"}'` |
| Can a user open one document? | `frappe.has_permission("Target", "read", "TGT-0001")` in `bench console` - this goes through the `has_permission` hook |
| Which roles does the app create? | *Role List* filtered `Evaluation%`, or `setup_data.DEFAULT_ROLES` |
| Who changed a record? | *Data Change Log* filtered by `document_name` |

The **Data Change Log** is append only (`DataChangeLog.on_trash` raises
`frappe.PermissionError`), so an automated link, a review verdict or a workflow
transition can always be traced back.

---

## 6. Known limitations

* Scope is stored as a comma separated field on `User`, not a child table. Simple to
  administer, but it cannot carry per-unit roles. A `User Evaluation Unit` child table is
  the natural next step (see [`ROADMAP.md`](ROADMAP.md)).
* `Target` is unit-scoped only when a site adds `evaluation_unit` to it; by design the
  targeting board is global for users without a unit scope.
* There is no field level permission for the desk form; masking is applied in print
  formats and in the report/print paths, not in the browser. Use
  `frappe.has_permission`-aware custom scripts if a field must be hidden from a role.
