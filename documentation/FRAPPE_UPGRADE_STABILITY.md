# Frappe Upgrade Stability

*Last updated: December 22, 2026*

Findings and action items from reviewing why a Frappe v16 minor release broke Bullwheel, and how
to stop Frappe updates from reaching production untested.

## Summary

- Frappe **v16.63.0** changed the signature of `Document.get_invalid_links`. Bullwheel's two
  overrides of that method did not accept the new argument, so **every Warehouse Location save
  raised a `TypeError`**. This is fixed in Bullwheel **1.2.10** (commit `83649e6`).
- The production image build always used the newest commit on Frappe's `version-16` branch.
  Any minor release could therefore reach production with no review or test run.
- The fix is to pin Frappe to a release tag and upgrade on purpose. OS security patches (nginx)
  must then be applied by Bullwheel's own build, because Frappe never rebuilds an existing
  release tag.

## Findings

### 1. `get_invalid_links` signature change (fixed)

Frappe commit `0e9716b952` ("perf: read link values of all child rows in one query per
doctype", first released in v16.63.0) changed `Document._validate_links`. It now reads link
values for the document and all its child rows up front, then calls:

```python
self.get_invalid_links(prefetched=prefetched)                                 # parent
d.get_invalid_links(is_submittable=self.meta.is_submittable, prefetched=prefetched)  # each child row
```

`WarehouseLocation.get_invalid_links` and `LocationInventory.get_invalid_links` were both
declared as `(self, is_submittable=False)`, so both calls raised `TypeError`.

**Patch or replace?** Patch. Frappe's new prefetch skips **Dynamic Link** fields and links to
**virtual DocTypes** (`_get_link_names_to_prefetch`). `Location Inventory.product` is both: it is
a Dynamic Link, and `Ascend Product` is virtual. So Frappe's optimization does nothing for that
field. Bullwheel's bulk check (`find_invalid_inventory_products`) is still needed. It also does
two things Frappe's check does not: it skips rows whose product has not changed, and it resolves
products entered by UPC or vendor part number.

**Fix:** both overrides now accept `prefetched=None`. `WarehouseLocation` passes it to `super()`,
so the location's own links still benefit from Frappe's prefetch.

### 2. `validate_parent_is_group` never ran (fixed)

`WarehouseLocation.validate` referenced `self.validate_parent_is_group` without calling it, so a
location could be saved under a parent that is not a group. The call is now made. On the dev
site, no existing location has a non-group parent, so the check does not block any existing data
there. Production data has not been checked.

### 3. The tests could not have caught the break

`test_location_inventory` calls `LocationInventory.get_invalid_links` directly, and
`test_warehouse_location.py` contains no tests. Nothing exercised the real save path
(`doc.save()` → `_validate_links`), which is where the `TypeError` happened. Bullwheel has no
CI, so no test runs when Frappe changes.

### 4. The build followed Frappe's branch, not a release

The production image is built with `images/layered/Containerfile` in the `frappe_docker` fork,
using `--build-arg=FRAPPE_BRANCH=version-16`. That one argument controls three things:

| Containerfile line | Use | With `version-16` | With `v16.67.1` |
|---|---|---|---|
| 6 | `FROM frappe/build:${FRAPPE_BRANCH}` | Moves on every release; `--pull` fetches the newest | Fixed image |
| 22 | `bench init --frappe-branch=${FRAPPE_BRANCH}` | Newest commit on the branch | The release's commit |
| 34 | `FROM frappe/base:${FRAPPE_BRANCH}` | Moves on every release | Fixed image |

Frappe publishes `frappe/build` and `frappe/base` under each release tag (confirmed for
`v16.67.1` on Docker Hub), so a release tag can go straight into `FRAPPE_BRANCH`.

`gitops/apps.json` also floats: Bullwheel installs from `main` and `offsite_backups` from
`version-16`. The image is tagged only `lukecart/bullwheel:latest`, so each build overwrites the
last one and there is nothing to roll back to.

### 5. nginx updates come from `--pull`, not `CACHE_BUST`

- nginx is installed with apt in Frappe's `base` image. The layered build never installs or
  upgrades OS packages.
- `--pull` is what brought in newer nginx, because `version-16` points to a new base image on
  each Frappe release.
- `CACHE_BUST` is used only by the `bench init` step. It re-clones the apps and has no effect on
  OS packages.
- **Frappe builds each release tag once and does not rebuild it.** For example,
  `frappe/base:v16.50.0` was last pushed on its release day, 2026-10-07. Once Frappe is pinned,
  `--pull` stops delivering nginx fixes. OS patches need their own step (action item B2).

### 6. `CACHE_BUST` is still needed for the apps

Docker does not include the contents of a `--secret` file in its cache key. Without a cache bust,
a change to `gitops/apps.json` or a new push to Bullwheel's `main` can reuse the old `bench init`
layer and ship stale code.

### 7. Where Bullwheel depends on Frappe internals

These are the places a Frappe minor release can break Bullwheel without warning. Review them on
every upgrade.

| Kind | Location | Frappe internal |
|---|---|---|
| Method override | `WarehouseLocation.get_invalid_links` | `Document.get_invalid_links` |
| Method override | `LocationInventory.get_invalid_links` | `Document.get_invalid_links` |
| Method override | `OrderReceipt` (`super().validate_workflow`) | `Document.validate_workflow` |
| Base class | `WarehouseLocation(NestedSet)` | `frappe.utils.nestedset` |
| Monkey patch | `monkey_patches/virtual_link_title.py` | `Database.get_value`, `Database.get_values` |
| Monkey patch | `monkey_patches/google_oauth_patch.py` | `_DOMAIN_CALLBACK_METHODS` in Frappe's Google OAuth module |

`Database.get_values` is the method Frappe's new link prefetch calls. The patch passes through
every case it does not handle, and the prefetch skips virtual DocTypes. No conflict was found, but
this patch deserves attention on every upgrade. See `MONKEY_PATCH.md` for how the patches work.

## Action items

| # | Item | Where | Status |
|---|---|---|---|
| A1 | Accept `prefetched` in both `get_invalid_links` overrides | Bullwheel | **Done**: 1.2.10 |
| A2 | Call `validate_parent_is_group()` in `WarehouseLocation.validate` | Bullwheel | **Done**: 1.2.10 |
| A3 | Confirm production runs Bullwheel 1.2.10, and check production for locations under non-group parents | Production | Open |
| B1 | Pin Frappe: build with `--build-arg=FRAPPE_BRANCH=v16.67.1` | Build command | Open |
| B2 | Add an `apt-get upgrade` step, with its own cache bust, to the final stage of the layered Containerfile so OS patches (nginx) don't depend on Frappe releases | `frappe_docker` fork | Open |
| B3 | Tag Bullwheel releases, and install a tag instead of `main` in `gitops/apps.json`. Do the same for `offsite_backups` if it publishes tags. | `gitops/apps.json` | Open |
| B4 | Once B3 is done, set `CACHE_BUST` from a hash of `apps.json` instead of the time | Build command | Open |
| B5 | Give each image a unique tag (e.g. `v1.2.10-f16.67.1`) in addition to `latest`, so a deploy can be rolled back | Build command | Open |
| B6 | Save the build command as a script in `gitops/` so the pinned versions are tracked in git | `frappe_docker` fork | Open |
| C1 | Add a Warehouse Location integration test that saves a location with inventory rows through `doc.save()` | Bullwheel | Open |
| C2 | Declare overrides of Frappe internals as `(self, *args, **kwargs)` and pass the arguments through, so a new keyword argument flows through instead of crashing | Bullwheel | Open |
| C3 | Add a test per overridden internal that compares `inspect.signature(...)` with the last-reviewed signature, so CI fails when Frappe changes it | Bullwheel | Open |
| C4 | Add GitHub Actions CI: tests on every push against the pinned Frappe tag, plus a nightly run against `version-16` as an early warning | Bullwheel | Open |

C2 stops the crash and C3 still flags the change for review. Use them together.

### B2: OS patch step

Add this to the final stage of `images/layered/Containerfile`, after the existing `USER root`:

```dockerfile
ARG OS_PATCH_BUST=""
RUN : "${OS_PATCH_BUST}" \
  && apt-get update \
  && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y --no-install-recommends \
  && rm -rf /var/lib/apt/lists/*
```

The step needs its cache bust. Without one, Docker would reuse the cached layer and apply no new
patches.

### Target build command (after B1, B2, B4, B5)

```bash
docker build \
      --pull \
      --build-arg=FRAPPE_PATH=https://github.com/frappe/frappe \
      --build-arg=FRAPPE_BRANCH=v16.67.1 \
      --build-arg=CACHE_BUST="$(sha256sum gitops/apps.json | cut -c1-12)" \
      --build-arg=OS_PATCH_BUST="$(date +%s)" \
      --secret=id=apps_json,src=./gitops/apps.json \
      --tag=lukecart/bullwheel:latest \
      --tag=lukecart/bullwheel:v1.2.10-f16.67.1 \
      --file=images/layered/Containerfile .
```

Until B3 is done and `apps.json` still installs Bullwheel from `main`, keep
`CACHE_BUST="$(date +%s)"`.

## Frappe upgrade procedure

1. Choose the new Frappe release tag. Check that `frappe/build:<tag>` and `frappe/base:<tag>`
   exist on Docker Hub.
2. Review what changed in the internals listed in finding 7:
   ```bash
   git -C apps/frappe log v16.67.1..<new-tag> -- frappe/model/ frappe/database/ frappe/utils/nestedset.py frappe/integrations/
   ```
3. Move the dev bench to the new tag and run the Bullwheel test suite.
4. Run `bench migrate` against a restored copy of a production backup.
5. Update `FRAPPE_BRANCH` in the build script, build, and check the installed versions with
   `bench version` and `nginx -v` inside the image.
6. Deploy the new image tag, keeping the previous tag available for rollback.
