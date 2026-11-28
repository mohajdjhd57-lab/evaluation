# Experimental data

The **experimental layer**: a complete, coherent dataset for **all 79 DocTypes** of
the app, with every field, every dropdown option, every child table, every tree
level, every workflow state and every document status exercised at least once.

It is not core data. Core data - the reference tables and desk surfaces the app
needs in order to run - ships with the app and is created by `bench migrate`; see
[`DATA-LAYERS.md`](DATA-LAYERS.md) for the boundary and the guarantees behind it.
This dataset is optional, is loaded on demand, and is removed in one command.

It exists for three reasons:

* the desks, dashboards and reports have something to show on a fresh site
* the validators, workflows and scheduled jobs run against realistic input instead of
  one hand-made record
* the data doubles as an acceptance test - if a controller rejects it, the controller
  or the data is wrong, and either way somebody finds out before the customer does

```bash
# offline: what does the dataset cover? (no bench needed)
python3 scripts/experimental_data_report.py

# on a site
bench --site <site> execute evaluation.experimental_data.create_experimental_data
bench --site <site> execute evaluation.experimental_data.verify_experimental_data
bench --site <site> execute evaluation.experimental_data.delete_experimental_data
```

Two older names still resolve, so an existing recipe keeps working:
`evaluation.sample_data.create_sample_data` (the module path before the layer was
named) and `evaluation.demo_data.create_demo_data` (the dataset before this one).

Loading it touches the core layer in exactly one direction: it *creates* missing
reference rows (never modifies or removes one), and it refuses to start if you ask it
not to (`ensure_core=False`).

---

## 1. What the numbers are

| Measure | Value |
|---|---|
| DocTypes covered | **79 / 79** (46 parent DocTypes + 33 child tables) |
| Documents created | **234** |
| Child rows created | **772** |
| Records that rely on seeded reference data | 13 DocTypes (`Division Size`, `Military Rank`, `Combat Posture`, ...) |
| Workflows exercised | **6 / 6** - `Daily Activity Review`, `Intel Report Review`, `Target Approval`, `Operation Order Approval`, `Situation Report Review`, `Threat Assessment Review` |
| Trees with depth | **7 / 7** - Evaluation Unit (3 levels), Force Arrangement (4), Personality (4), Enemy Order of Battle (3), Military Divisions (2), Activity Side (2), Target Category (sub-categories under the seeded groups) |
| Submittable DocTypes | **6 / 6** with drafts, submitted and cancelled documents |
| Select fields with an unused option | **0** |
| Required fields left empty | **0** |

`python3 scripts/experimental_data_report.py --fields` shows, per DocType, how many fields the
dataset uses and which ones it never touches - the honest measure of "fully populated".

---

## 2. The story the data tells

One northern sector, one month, one task force against one opposing corps. Everything
cross-references, so the dashboards reconcile.

```
Northern Evaluation Directorate          (Evaluation Unit, default)
├── Alpha Sector Analysis
│   ├── Alpha Reconnaissance Cell
│   └── Alpha Fires Assessment Cell
└── Bravo Sector Analysis
    └── Bravo Manoeuvre Cell

Northern Task Force                      (Force Arrangement, Division)
├── 3rd Armoured Brigade
│   ├── 12th Mechanized Battalion
│   │   ├── 1st Mechanized Company
│   │   └── 2nd Mechanized Company
│   └── 5th Artillery Regiment
│       └── Alpha Battery 155mm
├── 9th Infantry Battalion
│   ├── 3rd Infantry Company
│   └── 4th Infantry Company
├── 2nd Recon Company
├── Engineer Support Company
├── 4th Air Defence Battery
└── Logistics Support Battalion

OPFOR Northern Corps                     (Enemy Order of Battle)
├── 11th Infantry Division  → 31st / 32nd Infantry Brigades
├── 4th Armoured Division   → 8th Armoured / 9th Mechanized Brigades
├── 12th Border Guard Battalion (destroyed)
└── Northern Support Regiment
```

Around that spine:

* **Reconnaissance** - 10 daily observations (ground patrol, UAV, SIGINT, HUMINT, OSINT,
  border post), three of them submitted so the fan-out raises an intel report and a
  target, one cancelled, one amended
* **Intel** - 8 reports covering all five source types, the full Admiralty reliability
  (A-F) and credibility (1-6) scales, and every review state
* **Targets** - 13 including one amendment: CARVER 1-5 per criterion, BDA in every damage
  state, TSTs, and the whole approval chain
* **Operations** - 6 orders (one per operation type, one per status), 13 phases,
  15 tasks, 11 force assignments, 5 linked targets
* **Reports** - 5 situation reports snapshotting 13 units, 5 threat assessments (one per
  threat level, plus a cancelled one), 6 casualty reports covering KIA/WIA/MIA/POW
* **Scoring** - 10 criteria across all four criterion types and all five subject types,
  5 groups, 5 score cards
* **Data review centre** - 7 queued entities, 5 decisions, 8 change-log rows and
  5 entity-match candidates, including one archive

---

## 3. How the dataset is written

The load is **one transaction in three phases** - this order is not cosmetic:

| Phase | What happens | Why it cannot move |
|---|---|---|
| 1. insert | every DocType in dependency order, as a draft, no workflow | a `@key` can only be resolved when its target exists |
| 2. patch | deferred references (`DEFERRED_LINKS`) and the child rows held back | `Daily Activities.linked_target` needs the `Target` docnames |
| 3. transitions | the declared workflow actions, then `submit()` / `cancel()` | the submit hooks *write documents of their own* (an intel report, a target, review-queue rows) and read fields the patch pass fills in |

Nothing is committed before phase 3 ends. If any phase raises, the run is rolled back
whole: a failed load leaves the site exactly as it was, and the next `create` reports
honest numbers. (Until bench run 10 the loader committed after every DocType, so a
failure left twenty DocTypes behind and the following run called them "already there".)

Plain dictionaries, one module per domain, in `evaluation/experimental_data/`:

| Module | Holds |
|---|---|
| `records_masters.py` | Evaluation Units, geography, geolocations, map layers, activity sides, small vocabularies |
| `records_battlefield.py` | Personalities (reporting chain), Army Chiefs, Force Arrangement, Enemy Order of Battle |
| `records_targeting.py` | Targets, CARVER, BDA, status log |
| `records_recon.py` | Daily Activities and their readiness/spread/task rows |
| `records_operations.py` | Intel, operation orders, situation reports, threat and casualty reports |
| `records_scoring.py` | Criteria, groups, score cards, data review centre |
| `dataset.py` | merges them, owns `RECORDS` and the computed insertion order |
| `coverage.py` | the checks - runs offline, in CI |
| `loader.py` | insert / patch / delete against a real site |
| `meta.py` | reads the DocType JSON directly (so checks need no bench) |

### Record anatomy

```python
{
	"_key": "tgt_ammo_depot",  # symbolic id, unique in the dataset
	"target_name": "Ammunition Depot Alpha",
	"target_category": "Fire Support",  # literal name: seeded, or already on site
	"intel_source": "@intel_imagery_01",  # "@" prefix: another sample record
	"carver_lines": [  # child rows, inline
		{"criterion": "Criticality", "score": 5},
	],
	"_actions": ["Validate", "Approve"],  # real workflow transitions, in order
	"_docstatus": 1,  # or 0/2 (2 = insert, submit, cancel)
	"_match": {"target_name": "..."},  # how to find it again on a re-run
}
```

* **`@key` references** are resolved by the loader to the docname the key ended up with
  (naming-series DocTypes get generated names, so this indirection is required).
* **`_actions`** go through `frappe.model.workflow.apply_workflow`, so the transitions
  are the same ones a user clicks - not a `workflow_state` field written directly.
* **`_docstatus: 2`** is insert → submit → cancel, which is what exercises `on_cancel`.
* **`_match`** defaults to the DocType's autoname field or its first unique/required
  text field; the checker refuses a record that has no stable key, because the loader
  could otherwise create a duplicate on every run.

### Two-way links

Two documents that point at each other cannot both be inserted first. `dataset.py` owns
a `DEFERRED_LINKS` set - for example `Intel Report.linked_target` - and the loader fills
those in a patch pass once everything exists. Child rows that had to wait (operation
order → targets) are appended in the same pass via `_append`.

---

## 4. The checks (what "complete" means)

`python3 scripts/experimental_data_report.py` fails the build when any of these is false:

| Check | Rule |
|---|---|
| DocType coverage | every parent DocType has documents, or is filled by `seed_reference_data` |
| Field names | no field in the dataset is unknown to the DocType |
| Required fields | every `reqd` field is set (or the controller fills it - listed in `AUTO_FILLED`) |
| Select options | **every option of every Select is used at least once**, child tables included |
| Option validity | every Select value is one of the options |
| Links | every `@ref` resolves and targets the right DocType, in child rows as well as parent fields |
| Literals | a link written as text names a document that will exist - a seeded row (`Military Rank` = `Colonel`) or a sample record with a fixed docname (`Gender` = `Male`); anything else must be `"@key"` |
| Reference placement | a `"@key"` only goes into a link field (one documented exception: `Data Change Log.source_name`) |
| Value shapes | a dict only in a `JSON` field, a list only in a table - a `Geolocation` field holds a GeoJSON **string** |
| Idempotency | every record has a business key, and no two share one |
| Child tables | all 33 have rows, and at least one parent carries two or more |
| Trees | every tree DocType has a second level, and a node is declared **after** its parent (Frappe's `NestedSet.on_update` loads the parent row) |
| States | every submittable DocType has drafts and submitted documents; cancelled is covered on five |
| Workflows | every action is legal from the state the record is in |
| Order | the insertion order respects every single link |
| Dates | event dates are in the past (the validators reject the future), personal dates may be old |
| Controller rules | the cross-field rules of `validate*()` that depend only on the dataset: a sub-unit shares its parent's `evaluation_unit`, `is_group` matches the children a node actually has, date ranges are ordered, a score card has one subject, a casualty total matches its personnel lines |
| Master uniqueness | one default `Evaluation Unit` (the controller silently clears the others), unique abbreviations after the controller's upper-case/10-character normalisation, no date of birth in the future |
| Naming | a DocType named from a field (`autoname: "field:<x>"`) has that field set on every record, and no two records would produce the same docname |
| Column widths | no `Data`/`Link`/`Select` value longer than its column - 140 characters unless the DocType sets `length`; `Document._validate_length` raises rather than truncating |
| Voice | no `todo`/`tbd`/`lorem ipsum`-style placeholders |

The *controller rules* row exists because of a bench failure: `Force Arrangement`
refused the tree with *"Sub-units must belong to the same Evaluation Unit as their
parent"* after every offline check had passed.  The rule was in the controller, not in
the DocType metadata, so nothing could see it.  The lesson generalises - **any `validate()`
rule that reads only the declarations has to be re-implemented in
`evaluation/experimental_data/coverage.py`**, or the site is the first place it runs.
`tests/offline` breaks the dataset on purpose (an over-long value, two default units, a
duplicate abbreviation, a future birthday, a child declared before its parent, a
sub-unit with the wrong unit) and expects `check()` to notice.

All of it runs without a database, which is why it runs on every pull request
(`.github/workflows/ci.yml`, step *Sample data coverage*), and as
`tests/offline/test_sample_data.py` (44 tests).  Eleven of those tests cover the loader
contracts rather than the data: every payload resolves without a leftover `@key` (child
rows included), every deferred reference points at the right DocType, no deferred link is
declared without a record to write it, no record smuggles in its own `doctype` field, a
circular dependency fails with a readable message, a lookup is lenient about a parent that
is not on the site while a write stays strict about it, references never land in a
non-link field, dicts and lists only go where Frappe serialises them, every literal link
names a document that will exist, and every GeoJSON value parses.

---

## 5. Loading it on a site

> Layer check: even on an empty site nothing here is required for the app to work,
> and `delete_experimental_data` can only remove documents this dataset declares.

```bash
cd ~/frappe-bench
bench --site <site> migrate                      # schema first
bench --site <site> execute evaluation.experimental_data.create_experimental_data   # must change nothing
bench --site <site> execute evaluation.experimental_data.verify_experimental_data
bench --site <site> execute evaluation.experimental_data.delete_experimental_data   # optional round trip
bench --site <site> clear-cache
```

`bench execute` runs `eval()` over `--kwargs`, so **Python literals, not JSON**:
`--kwargs '{"verbose": True}'`, not `false`/`true`. (*Not* needed for the commands
above - `create_sample_data` and `delete_sample_data` print their summary by default.)

`create_experimental_data` prints one line per DocType and a total:

```
  Evaluation Unit                     6 created,   0 already there
  Force Arrangement                  14 created,   0 already there
  ...
Experimental data: 234 document(s) created, 0 already present
```

The loader checks two things before it writes anything:

* **the declarations** - if the dataset is incomplete it raises instead of leaving half a
  dataset behind, and points at `scripts/experimental_data_report.py` for the details;
* **the naming** - a DocType named from a field gets its docname from the *declaration*,
  not from the site's registry: Frappe builds `field:governorate_name` names out of
  whatever its DocType record says, and on `frappe.com` that record looked for a field
  called `label` (`No Label is required`). Series-named DocTypes still let Frappe count.
* **the site's registry** - every field the dataset writes must exist in `frappe.get_meta`.
  Frappe drops unknown fields silently (it only serialises known ones), so writing a field
  the site does not have fails later and elsewhere: `Governorate` was missing
  `governorate_name` in the registry on `frappe.com`, the autoname had nothing to build a
  name from, and the load stopped with `No Label is required`. The guard now names the
  field and the command that fixes it (`evaluation.health.resync_doctypes`);
  `health.run_checks` reports the same drift as *doctype fields match the code*.  Links to framework masters that a
particular site may not have (a `Currency` that was never enabled, a `Country`) are left
empty with a `!` note rather than failing the whole load.

`verify_experimental_data` returns `{"doctypes": {...}, "missing": [...], "orphans": {...}}` -
an empty `missing` list means the site matches the declarations, and `orphans` lists rows
in the experimental DocTypes that no declaration matches (a failed load from an older
revision, or somebody's own document). Orphans are reported, never deleted: from here a
person's row and a leftover look identical.

Both `verify` and `delete` find a record by the same business key the loader uses, so
they work on an empty site too: a record whose parent is missing is reported *missing*
(and skipped by `delete`) instead of raising. Deletion resolves every identity in
insertion order first, then deletes in reverse - a record keyed by its parent's name
still resolves.

Loading takes a few seconds. The activity submit hook runs for the three submitted
observations, so you will also see the intel report and target it raises - those are
deliberate (they are what the review queue and the target list show).

### Removing it

```bash
bench --site <site> execute evaluation.experimental_data.delete_experimental_data
```

Deletion has to satisfy three framework rules, and only one of them is visible in the
declarations - so `dataset.deletion_order()` and the loader take care of all three:

| Rule | What the loader does |
|---|---|
| `delete_doc` rejects a **submitted** document, and `force=1` does not change that (`PermissionError` unless it is cancelled) | a record the dataset submitted, or approved through a workflow, is cancelled first, then deleted |
| `NestedSet.on_trash` refuses a node that still has children | each tree is walked deepest-first, so `lft`/`rgt` stay consistent without `ignore_on_trash` |
| `Data Change Log` and `Data Review Decision` raise from `on_trash` by design (append-only audit) | only these two get `ignore_on_trash=True` - the rows the dataset wrote must go, or they dangle from activities that no longer exist. The set lives in `dataset.AUDIT_DOCTYPES`, and a test compares it with the controllers |

Master records are reached last, so `MasterRecord.on_trash` (which refuses a record that
is still linked) never fires on the way down. Documents are deleted in reverse dependency
order, and the by-products of the activity engine (auto intel reports, the targets it had
to nominate, review-queue rows, entity-match candidates) go with them. A document that still cannot be removed - typically
a row a human linked to after loading - is reported as `skipped` and the run continues, so
a half-deleted dataset can be cleaned up rather than stranding the site. Use it on a
scratch site: it deletes by business key, so it will also remove records you edited - not
records you created.

---

## 6. Extending the dataset

1. add the record to the matching `records_*.py`, with a unique `_key`
2. reference other sample records as `"@key"`, seeded names as plain strings
3. run `python3 scripts/experimental_data_report.py` - it tells you what is missing
4. run `python3 scripts/run_offline_tests.py --pattern test_sample_data.py`
5. load it on a bench and, if the controller complains, fix the record (that is the test
   doing its job)

Adding a new DocType to the app means adding records for it: the coverage check fails
until you do, which is the point.
