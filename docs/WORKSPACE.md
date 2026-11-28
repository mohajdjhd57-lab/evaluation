# Workspaces — the desk, in depth (Frappe v15)

A **Workspace** is a single document that renders as a page in the desk and, at the same
time, supplies the groups in the left sidebar. It is the first thing a user sees after
login, so it is part of the product, not decoration.

This document describes the v15 implementation exactly:
`frappe/desk/doctype/workspace/workspace.json` (schema),
`frappe/desk/doctype/workspace/workspace.py` (validation, sidebar grouping),
`frappe/public/js/frappe/views/workspace/workspace.js` and
`.../workspace/blocks/*.js` (the block renderers).

---

## 1. The document

| Field | Type | Meaning |
|---|---|---|
| `label` | Data | the workspace's *name* in the sidebar; also the URL (`/app/<scrub(label)>`) |
| `title` | Data | heading shown on the page (`strip_html` applied on save) |
| `module` | Link → Module Def | groups the page under a module |
| `icon` | Icon | sidebar/heading icon (`target`, `organization`, `evaluation` …) |
| `indicator_color` | Select | `green cyan blue orange yellow gray grey` (default `gray`) |
| `sequence_id` | Float | order among sibling pages |
| `parent_page` | Data | nest this page under another workspace (hub → spoke) |
| `public` | Check | visible to everyone with a role; writing it needs **Workspace Manager** |
| `for_user` | Data | owner of a private page (`public = 0`) |
| `is_hidden` | Check | keep the page reachable by URL but out of the sidebar |
| `restrict_to_domain` | Link → Domain | hide unless the site's domain matches |
| `roles` | Table → Has Role | role list that may see it |
| `content` | Long Text | EditorJS JSON — the grid of blocks (see §2) |
| `links` | Table → Workspace Link | **the sidebar** (see §3) |
| `shortcuts` | Table → Workspace Shortcut | the shortcut row (see §4) |
| `charts` | Table → Workspace Chart | charts available on the page |
| `number_cards` | Table → Workspace Number Card | KPI cards available on the page |
| `quick_lists` | Table → Workspace Quick List | embedded filtered lists |
| `custom_blocks` | Table → Workspace Custom Block | HTML/JS panels |
| `hide_custom` | Check | hide user-added blocks |

The four *table* fields on the right (`charts`, `number_cards`, `quick_lists`,
`custom_blocks`) are **catalogues**: they register what the page may render. The page
itself only renders what `content` says.

---

## 2. `content`: the block grid

`content` is a JSON array of EditorJS blocks, stored as text and validated on save:

```python
# workspace.py, validate()
try:
	if not isinstance(loads(self.content), list):
		raise
except Exception:
	frappe.throw(_("Content data shoud be a list"))
```

Each block:

```json
{"id": "blk001", "type": "chart", "data": {"chart_name": "Targets by Priority", "col": 6}}
```

| `type` | `data` keys the renderer reads | Notes |
|---|---|---|
| `header` | `text` (HTML allowed), `col` | section heading |
| `paragraph` | `text`, `col` | inline text |
| `shortcut` | `shortcut_name`, `col` | must match a `label` in `shortcuts` |
| `card` | `card_name`, `col` | must match a `Card Break` label in `links` |
| `chart` | `chart_name`, `col` | must be a `Dashboard Chart` **and** a row in `charts` |
| `number_card` | `number_card_name`, `col` | must be a `Number Card` **and** a row in `number_cards` |
| `quick_list` | `quick_list_name`, `col` | row in `quick_lists` |
| `custom_block` | `custom_block_name`, `col` | `Custom HTML Block` doc |
| `onboarding` | `onboarding_name`, `col` | `Module Onboarding` doc |
| `spacer` | `col` | vertical rhythm |

### Widths

The grid is 12 columns. `set_col_class()` in `blocks/block.js` maps `col` to breakpoints:

| `col` | Classes | Behaviour |
|---|---|---|
| 12 | `col-xs-12` | full row |
| 7–11 | `col-xs-N` | wide, full width on phones |
| 5–6 | `col-xs-12 col-sm-N` | half row from small screens |
| 4 | `col-xs-12 col-sm-6 col-md-4` | third on desktop |
| 2–3 | `col-xs-12 col-sm-6 col-md-4 col-lg-N` | quarter on wide screens |

Anything outside 2–12 falls back to a full row **silently**; `scripts/workspace_lint.py`
rejects it.

---

## 3. `links`: the sidebar, and how groups are formed

`links` is a flat, ordered list. A row of `type = "Card Break"` opens a group; the
`Link` rows that follow belong to it. `Workspace.get_link_groups()` builds it:

```python
for link in self.links:
	if link.type == "Card Break":
		if card_links and (not current_card.only_for or current_card.only_for == country):
			current_card["links"] = card_links
			cards.append(current_card)
		current_card = link
		card_links = []
	elif not link.only_for or link.only_for == country:
		card_links.append(link)
```

Consequences worth designing around:

* A `Card Break` with no following `Link` renders an empty group — the lint calls it an error.
* Links **before** the first `Card Break` go into an implicit group labelled `Link`. (This
  app uses that deliberately: the shortcut targets also appear as a sidebar group.)
* `only_for` holds a **Country**; a group or link is dropped when it does not match
  `System Settings.country`.
* `link_count` is a display counter, not a computed value — set it to the number of links
  the card contains or the badge is wrong.
* `hidden` rows still count for grouping but are not displayed.

`Workspace Link` fields: `type` (`Link`/`Card Break`), `label`, `icon`, `link_type`
(`DocType`/`Page`/`Report`), `link_to` (Dynamic Link), `dependencies`, `only_for`,
`onboard`, `is_query_report`, `link_count`, `description`, `report_ref_doctype`.

`report_ref_doctype` is filled automatically on save for report links — do not set it by hand.

---

## 4. `shortcuts`: the icon row

`Workspace Shortcut` fields: `type` (`DocType`/`Report`/`Page`/`Dashboard`/`URL`), `link_to`,
`doc_view`, `label`, `icon`, `color`, `stats_filter`, `format`, `url`, `kanban_board`,
`restrict_to_domain`, `report_ref_doctype`.

```json
{"type": "DocType", "link_to": "Evaluation Unit", "label": "Evaluation Unit",
 "color": "Blue", "stats_filter": "{\"is_group\": 0}"}
```

`doc_view` picks the target view (`List`, `Report Builder`, `Dashboard`, `Tree`, `New`,
`Calendar`, `Kanban`); `stats_filter` is a JSON string used for the count badge.

**The trap this app hit:** building the `content` blocks and the sidebar but forgetting the
`shortcuts` child rows. The documents were valid, the desk rendered, and every shortcut
card was empty — a silent, user-visible defect that only a real browser would show. It was
found offline by the linter (§8), which now runs in the test suite.

---

## 5. Charts, cards, quick lists, custom blocks

All four are *references*: the target documents must exist first.

| Row | Fields | Target document |
|---|---|---|
| `Workspace Chart` | `chart_name`, `label` | `Dashboard Chart` |
| `Workspace Number Card` | `number_card_name`, `label` | `Number Card` |
| `Workspace Quick List` | `document_type`, `label`, `quick_list_filter` (JSON) | any DocType |
| `Workspace Custom Block` | `custom_block_name`, `label` | `Custom HTML Block` |

Ordering therefore matters inside an installer: create charts and cards **before**
workspaces. This repository makes that explicit in `evaluation/setup.py`
(`AFTER_INSTALL_STEPS`, asserted by `tests/offline/test_workspace_surfaces.py`).

---

## 6. Visibility, ordering, ownership

| Situation | Rule |
|---|---|
| `public = 1` | visible to roles in `roles` (or everyone with desk access when `roles` is empty); **creating or editing one requires the `Workspace Manager` role** |
| `public = 0` | private page; `for_user` must be set, and only that user (or a Workspace Manager) may write it |
| `parent_page` | nests the page under another workspace; used for hub → module pages |
| `sequence_id` | float ordering among siblings; `last_sequence_id(doc) + 1` when created from the desk |
| `is_hidden` | page exists (URL works, links work) but is not listed |
| `title` change | validated against route conflicts (`validate_route_conflict`) |
| cache | `on_update` clears `bootinfo` for `for_user` and rebuilds page data |

---

## 7. Three ways to create one

### 7.1 The desk

*Workspaces → New*, or **Edit** on any page. Blocks are edited inline; the editor is
EditorJS with the block tools listed above.

### 7.2 A standard fixture

```
evaluation/evaluation/workspace/evaluation/evaluation.json
```

```json
{
  "doctype": "Workspace",
  "name": "Evaluation",
  "label": "Evaluation",
  "title": "Evaluation",
  "module": "Evaluation",
  "public": 1,
  "sequence_id": 1.0,
  "icon": "evaluation",
  "indicator_color": "blue",
  "content": "[{\"type\":\"shortcut\",\"data\":{\"shortcut_name\":\"Evaluation Unit\",\"col\":3}}]",
  "links": [
    {"type": "Card Break", "label": "Evaluation Setup", "link_count": 3},
    {"type": "Link", "label": "Evaluation Unit", "link_type": "DocType", "link_to": "Evaluation Unit"}
  ],
  "shortcuts": [{"type": "DocType", "link_to": "Evaluation Unit", "label": "Evaluation Unit"}]
}
```

Shipped fixtures are imported by `sync_for()` on install and on every `migrate`
(hash-compared). `content` may be a JSON **string** here — it is a `Long Text` field — but
the child tables (`links`, `shortcuts`, `charts`, …) must be **lists of dicts**. A string
there stops `install-app` with `'str' object does not support item assignment`.

### 7.3 Programmatically

The pattern this repository uses (`evaluation/workspace_builder.py`) separates the pure
part from the database part, which is what makes offline linting possible:

```python
def workspace_values(spec: dict) -> dict:
	"""spec -> Workspace document, no database access."""
	return {
		"doctype": "Workspace",
		"label": spec["label"],
		"title": spec["title"],
		"module": spec["module"],
		"icon": spec["icon"],
		"indicator_color": spec["indicator_color"],
		"sequence_id": spec["sequence_id"],
		"public": 1,
		"content": _content(blocks),  # JSON string
		"links": links,  # list of rows
		"shortcuts": shortcuts,  # list of rows
		"charts": [{"chart_name": c["chart_name"], "label": c["chart_name"]} for c in charts],
		"number_cards": [{"number_card_name": n["label"], "label": n["label"]} for n in cards],
	}


def _build_workspace(spec):
	doc = frappe.get_doc(workspace_values(spec))
	doc.flags.ignore_permissions = True
	doc.flags.ignore_links = True  # charts may be created later in the same run
	doc.insert(ignore_permissions=True, ignore_if_duplicate=True, set_name=spec["label"])
```

Re-running is safe: the app deletes and rebuilds its own workspaces
(`frappe.delete_doc("Workspace", name, force=1)`), because `content` changes are not
something `doc.save()` merges cleanly.

---

## 7.4 Why the shipped desk records are *not* standard documents

`Report`, `Dashboard Chart`, `Number Card`, `Dashboard`, `Notification` and `Print Format`
each export themselves when `is_standard` is set and the site runs with
`developer_mode = 1` (`frappe/modules/export_file.py: write_document_file`). A builder that
creates standard records therefore rewrites the app's own source tree on every install and
every migrate: this app produced 60+ files per run, dirtied the checkout, and created a
second source of truth next to the Python specs.

The builders therefore create **non-standard** records and keep `module` for desk grouping.
Consequences worth knowing:

| Effect | Detail |
|---|---|
| No export | nothing is written into `apps/<app>` by a migrate |
| Still visible | non-standard dashboards/charts/cards/reports appear in the desk for users with read permission |
| Rebuild is the migration | `after_migrate` re-runs the builders, so a spec change reaches existing sites without a patch |
| Fixtures | the app ships no JSON for these records, so `bench export-fixtures` has nothing to collect |
| Dashboards | `DASHBOARD_SPECS[*].chart_defs` / `card_defs` let a module *without* a workspace (Data Review Center) ship telemetry; `iter_chart_specs()` / `iter_card_specs()` read both sources, so nothing is built twice |

If a future version wants real fixtures, the switch is one flag per builder — but then the
Python specs must go, not coexist.

## 8. Verifying without a browser

```bash
python3 scripts/workspace_lint.py                 # this app's six workspaces
python3 scripts/workspace_lint.py --json dump.json
```

It checks, from the same rules the framework applies:

* `content` parses to a list, every block is a known type, carries its name key and a
  `col` inside 2–12;
* each `Card Break` is followed by at least one link; link/shortcut `type` values are the
  ones the sidebar and the router understand;
* URL shortcuts carry a `url`; DocType/Report/Page shortcuts carry `link_to`;
* every block reference (`chart_name`, `card_name`, `shortcut_name`) is declared by the
  same workspace;
* no invented child-table fields (a key the DocType does not have is dead data — this is
  how the `doc_type` key was found);
* a private workspace has a `for_user`.

It also lints the **telemetry** the workspace depends on, across all workspaces:

| Rule | Why |
|---|---|
| number-card filters name a field that exists on the card's DocType | a typo silently counts nothing |
| a `Select` filter value is one of the field's options | `priority_range = "Urgent"` is a valid string and an impossible match |
| a `Date`/`Datetime` filter is a real date or uses `Timespan` | `start_of_event = "Today"` never matches |
| a `workflow_state` filter names a state that DocType's workflow reaches | `workflow_state = "Active"` on Target never matches |
| `Sum`/`Average`/`Minimum`/`Maximum` aggregate a numeric field | otherwise Frappe sums text |
| `Group By` charts carry `group_by_based_on`; `Sum`/`Average` carry `value_based_on` | an incomplete chart renders an empty frame |
| no two cards share DocType + function + field + filters | the same number shown twice under two names |
| every declared chart/card is rendered by a workspace or listed on a dashboard | dead catalogues |
| every dashboard entry is backed by a spec | a dashboard pointing at a chart that is never built |
| a Line/Bar chart carries a colour | `chart_widget.js` builds `colors = [chart.color \|\| []]`, so an empty colour is a palette entry of `""` and the browser logs `"" is not a valid color` |

Run the whole thing on the previous commit and it reports exactly the three defects this
pass fixed; run it on this one and it reports none.

Two real defects came out of writing it:

| Defect | Effect in the desk |
|---|---|
| `shortcuts` table never populated | every shortcut card rendered empty on all six pages |
| `doc_type` written into link/shortcut rows | dead key; looked like configuration nobody honoured |

---

## 9. Design patterns that age well

1. **Hub and spoke.** One `parent_page`-style hub per module with `card` blocks; each card
   is a `Card Break` group in the sidebar. Deep links stay stable.
2. **Operator console.** Shortcut row = the five things used hourly; below it, one
   `number_card` per queue (col 3), then a wide `chart` (col 6–8) for trend; quick lists for
   “assigned to me”.
3. **Analysis page.** `header` + `chart` at col 6 pairs; keep number cards off it — they
   belong on the console.
4. **Onboarding first.** An `onboarding` block while a site is young; remove it from
   `content` when the checklist is habitual (the block disappears, `Module Onboarding`
   stays).
5. **Arabic first.** Labels come from `_()` and `ar.csv`; keep `icon` values
   direction-neutral, avoid embedded Latin abbreviations inside block `text`, and prefer
   `col` 12 for anything with long translated labels.

---

## 10. Debugging checklist

| Symptom | Cause | Check |
|---|---|---|
| Page renders but is blank | `content` empty or not a list | `validate()` throws on non-list; empty passes silently → lint |
| Shortcut row empty | `shortcuts` table empty | lint: “shortcuts: empty” |
| A chart block missing | chart document absent or not in `charts` | `bench --site <site> execute frappe.db.exists --kwargs '{"doctype":"Dashboard Chart","name":"…"}'` |
| Sidebar group empty | `Card Break` with no links after it | lint: “has no links” |
| Workspace not in sidebar | `public=0` without `for_user`, `is_hidden=1`, role mismatch, `restrict_to_domain` | DocType fields |
| Changes not visible | boot cache | `bench --site <site> clear-cache`, then reload |
| Route conflict on save | two pages, same `label` | rename one; `validate_route_conflict` throws |
| Block full-width although `col: 8` | value outside the mapping | lint rejects outside 2–12 |

---

## 11. Minimal complete example

```json
{
  "doctype": "Workspace",
  "name": "Targeting",
  "label": "Targeting",
  "title": "Targeting",
  "module": "Targeting",
  "icon": "target",
  "indicator_color": "orange",
  "sequence_id": 4.0,
  "public": 1,
  "is_hidden": 0,
  "content": "[{\"id\":\"b0\",\"type\":\"shortcut\",\"data\":{\"shortcut_name\":\"Targets\",\"col\":3}},{\"id\":\"b1\",\"type\":\"spacer\",\"data\":{\"col\":12}},{\"id\":\"b2\",\"type\":\"card\",\"data\":{\"card_name\":\"Targeting\",\"col\":4}},{\"id\":\"b3\",\"type\":\"header\",\"data\":{\"text\":\"Analysis\",\"col\":12}},{\"id\":\"b4\",\"type\":\"chart\",\"data\":{\"chart_name\":\"Targets by Priority\",\"col\":6}}]",
  "links": [
    {"type": "Link", "label": "Targets", "link_type": "DocType", "link_to": "Target"},
    {"type": "Card Break", "label": "Targeting", "link_count": 2},
    {"type": "Link", "label": "Target", "link_type": "DocType", "link_to": "Target"},
    {"type": "Link", "label": "Target Category", "link_type": "DocType", "link_to": "Target Category"}
  ],
  "shortcuts": [
    {"type": "DocType", "link_to": "Target", "label": "Targets", "color": "Red"}
  ],
  "charts": [{"chart_name": "Targets by Priority", "label": "Targets by Priority"}]
}
```

`python3 scripts/workspace_lint.py --json <this file>` should print `0 problem(s)`.
