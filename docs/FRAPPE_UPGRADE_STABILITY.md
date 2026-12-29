---
title: Frappe Upgrade Stability
parent: Operations
nav_order: 2
---

# Frappe Upgrade Stability

*Last updated: December 29, 2026*

Findings and action items from reviewing why a Frappe v16 minor release broke Bullwheel, and how
to stop Frappe updates from reaching production untested.

## Summary

- Frappe **v16.63.0** changed the signature of `Document.get_invalid_links`. Bullwheel's two
  overrides of that method did not accept the new argument, so **every Warehouse Location save
  raised a `TypeError`**. This is fixed in Bullwheel **1.2.10** (commit `83649e6`).
- The production image build always used the newest commit on Frappe's `version-16` branch.
  Any minor release could therefore reach production with no review or test run.
- The fix is to pin Frappe to a release tag and upgrade on purpose. OS security patches (nginx)
  must then be applied by Bullwheel's own build, because Frappe stops rebuilding a release tag
  once a newer release is out.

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

### 3. The tests could not have caught the break (fixed)

`test_location_inventory` calls `LocationInventory.get_invalid_links` directly, and
`test_warehouse_location.py` contained no tests. Nothing exercised the real save path
(`doc.save()` → `_validate_links`), which is where the `TypeError` happened. Bullwheel had no
CI, so no test ran when Frappe changed.

Action items C1 to C4 fix this. With the old overrides put back, the new Warehouse Location tests
fail with the same `TypeError`.

### 4. The build followed Frappe's branch, not a release

The production image is built with `images/layered/Containerfile` in the `frappe_docker` fork,
using `--build-arg=FRAPPE_BRANCH=version-16`. That one argument controls three things:

| Containerfile line | Use | With `version-16` | With `v16.67.1` |
|---|---|---|---|
| 6 | `FROM frappe/build:${FRAPPE_BRANCH}` | Moves on every release; `--pull` fetches the newest | That release's image |
| 22 | `bench init --frappe-branch=${FRAPPE_BRANCH}` | Newest commit on the branch | The release's commit |
| 34 | `FROM frappe/base:${FRAPPE_BRANCH}` | Moves on every release | That release's image |

Frappe publishes `frappe/build` and `frappe/base` under each release tag (confirmed for
`v16.67.1` on Docker Hub), so a release tag can go straight into `FRAPPE_BRANCH`. The Frappe code is then fixed by the git tag.
The base images are nearly fixed: Frappe can re-push a release tag while it is still the newest
release (see finding 5).

`gitops/apps.json` also floats: Bullwheel installs from `main` and `offsite_backups` from
`version-16`.

Each image is built as `lukecart/bullwheel:latest` and then retagged by hand with its version.
Two gaps remain:
- The version tag is applied by hand, so it can be forgotten or mistyped. For example, `1.2.10`
  was never pushed to Docker Hub as a version tag; that image is there only as `latest`.
- A rebuild of the same version overwrites the earlier image's tag, so that tag is not a fixed
  rollback point.

Production runs `:latest` with `pull_policy: always` (`gitops/bullwheel.yaml`, rendered by
`docker compose config`), so every `docker compose up` pulls whatever was pushed last.

### 5. nginx updates come from `--pull`, not `CACHE_BUST`

- nginx is installed with apt in Frappe's `base` image. The layered build never installs or
  upgrades OS packages.
- `--pull` is what brought in newer nginx, because `version-16` points to a new base image on
  each Frappe release.
- `CACHE_BUST` is used only by the `bench init` step. It re-clones the apps and has no effect on
  OS packages.
- **Frappe stops rebuilding a release tag once a newer release is out.** Its workflow can re-push
  the newest release's tag, but older tags are left alone. For example, `frappe/base:v16.50.0` was
  last pushed on 2026-10-07 and `frappe/build:v16.50.0` on 2026-10-14. Once Frappe is pinned,
  `--pull` can't be relied on for nginx fixes. OS patches need their own step (action item B2).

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
| Endpoint override | `overrides/list_permissions.py`, set in `hooks.py` | `get`, `get_list` and `get_count` in `frappe.desk.reportview` |

`Database.get_values` is the method Frappe's new link prefetch calls. The patch passes through
every case it does not handle, and the prefetch skips virtual DocTypes. No conflict was found, but
this patch deserves attention on every upgrade. See `MONKEY_PATCH.md` for how the patches work.

The endpoint overrides add the permission check that Frappe skips when it lists a virtual DocType. If
Frappe moves one of these endpoints or adds another, nothing crashes, but the check may be skipped and
users could list Ascend records they have no access to. Check `reportview.py` for this on every upgrade.

`bullwheel/test_frappe_internals.py` holds the last-reviewed signature of the four methods above, and
fails when Frappe changes one. It compares signatures only: a change inside a method, in `NestedSet`
or in the Google OAuth module still has to be found by review. When you override another Frappe
method, declare it as `(self, *args, **kwargs)`, then add it to this table and to that file.

### 8. The image and the compose file must match

`frappe_docker` v5.0.0 (2026-12-16) is a security update for Socket.IO, which carries Frappe's
realtime updates. Its release notes say to update the compose files and the images together. On
2026-12-28 the fork was 127 commits behind and did not include it.

Tested on 2026-12-28 with image 1.2.10 and a simulated merged image:

| Image | Compose file | Result |
|---|---|---|
| 1.2.10 | Rendered after the merge | The configurator fails (`check-backend.js` is not in the image), so the services that depend on it don't start |
| Merged | Rendered before the merge | The websocket service exits, because `webserver_host` and `webserver_port` are not set |
| Merged | Rendered after the merge | The configurator and the realtime check both pass |

Image 1.2.10 already has part of this update. Its nginx template came from Frappe's base image, and
it returns 403 for Socket.IO requests over HTTPS unless `TRUST_UPSTREAM_FORWARDED_PROTO` is `on`.
Production's compose file doesn't set it, and a Socket.IO request to production on 2026-12-28 did
return 403, so realtime updates are broken there until B7 is done.

After the merge, the layered Containerfile copies the nginx files from the fork, so they no longer
depend on which base image is used.

## Action items

| # | Item | Where | Status |
|---|---|---|---|
| A1 | Accept `prefetched` in both `get_invalid_links` overrides | Bullwheel | **Done**: 1.2.10 |
| A2 | Call `validate_parent_is_group()` in `WarehouseLocation.validate` | Bullwheel | **Done**: 1.2.10 |
| A3 | Confirm production runs Bullwheel 1.2.10 or later, and check production for locations under non-group parents | Production | Open |
| B1 | Pin Frappe: build with `--build-arg=FRAPPE_BRANCH=v16.67.1`, set from `bullwheel-build/versions.env` | `frappe_docker` fork | Ready: used from the first `build.sh` build |
| B2 | Add an `apt-get upgrade` step, with its own cache bust, to the final stage of the layered Containerfile so OS patches (nginx) don't depend on Frappe releases | `frappe_docker` fork | Open |
| B3 | Tag Bullwheel releases, and install a tag instead of `main` in `gitops/apps.json`. Do the same for `offsite_backups` if it publishes tags. | `gitops/apps.json` | Bullwheel: `v1.3.0`, stage 1. `offsite_backups` publishes no tags |
| B4 | Set `CACHE_BUST` from a hash of `apps.json` instead of the time | `bullwheel-build/build.sh` | Blocked: `offsite_backups` still follows a branch |
| B5 | Automate the retag after each build: a unique tag that is never reused (e.g. `1.3.0-f16.67.1-20261228`) in addition to `latest`. Production stays on `latest`; the unique tags are for rollback | `bullwheel-build/build.sh` | Script written |
| B6 | Save the build command as a script, with the pinned versions, in a tracked folder `bullwheel-build/`. Not in `gitops/`: that folder is gitignored because it holds secrets | `frappe_docker` fork | Scripts written |
| B7 | Re-render production's compose file | `gitops/` | Planned: stage 1 |
| B8 | Merge upstream `frappe_docker` (v5.0.0+f16 and later) | `frappe_docker` fork | Merged on branch `upstream-merge-2026-12` |
| B9 | Deploy the first merged image together with the new compose file | Production | Planned: stage 1 |
| C1 | Add a Warehouse Location integration test that saves a location with inventory rows through `doc.save()` | Bullwheel | **Done**: `test_warehouse_location.py` |
| C2 | Declare overrides of Frappe internals as `(self, *args, **kwargs)` and pass the arguments through, so a new keyword argument flows through instead of crashing | Bullwheel | **Done** |
| C3 | Add a test per overridden internal that compares `inspect.signature(...)` with the last-reviewed signature, so CI fails when Frappe changes it | Bullwheel | **Done**: `test_frappe_internals.py` |
| C4 | Add GitHub Actions CI: tests on every push against the pinned Frappe tag, read from `bullwheel-build/versions.env` in the `frappe_docker` fork | Bullwheel | **Done**: `.github/workflows/tests.yml`. First passed on GitHub on 2026-12-29 |

C2 stops the crash and C3 still flags the change for review. Use them together.

### Stages

The open items are done in this order:

| Stage | Items | Why this order |
|---|---|---|
| 1 | B1, B3 (Bullwheel), B5 to B9 | Stops untested Frappe releases from reaching production, and makes rollback possible |
| 2 | B2 | Once Frappe is pinned, nginx can't rely on `--pull` for security fixes |
| 3 | C1, C2, C3 | Small changes, all inside Bullwheel |
| 4 | B4, and B3 for `offsite_backups` | `offsite_backups` publishes no tags, so it can't be pinned without a fork |
| 5 | C4 | Written together with stage 3, because every test already ran without reaching Ascend |

A3 is a check on production, outside the stages.

### Stage 1: one combined deploy

The build scripts are in `bullwheel-build/` in the `frappe_docker` fork. Its `README.md` is the
runbook for building, deploying and rolling back. This section covers what is special about the
first deploy.

One deploy ships all of these together:
- an image built from the merged fork, with Frappe pinned to v16.67.1
- a newly rendered compose file
- Bullwheel 1.3.0, which includes the permissions overhaul

**The image and the compose file must go out together** (finding 8).

**The deploy needs `bench migrate`.** The patch `reset_role_permission_overrides` permanently deletes
the permissions customized in Role Permissions Manager for Bullwheel DocTypes. Every warehouse user
then needs the Warehouse Staff or Warehouse Manager role (see `ROLES.md`).

**Compose file changes:**

| Service | Change |
|---|---|
| `db` | Adds `--innodb-snapshot-isolation=OFF`, a workaround for Frappe concurrency errors. The container is recreated and its volume is kept |
| `configurator` | Checks the backend settings, sets `webserver_host` and `webserver_port`, uses the real Chromium path, and stops after five failed attempts |
| `frontend`, `backend` | Trust the HTTPS information from nginx-proxy, which fixes realtime updates |
| `frontend` | Shuts down gracefully (`SIGQUIT`, 10-second grace period) |
| `nginx-proxy` | Mounts `resources/nginx-proxy/proxy.conf`, and won't start without it |
| `nginx-proxy`, `acme-companion` | Follow `1.11-alpine` and `2.8` instead of `alpine` and `latest`, so only patch releases arrive automatically |

Production has no copy of the fork. It needs `bullwheel.yaml`, with `resources/nginx-proxy/proxy.conf`
in the same folder.

**Before the deploy:**
1. Record the customized role permissions, and decide which role each warehouse user gets.
2. Find locations under non-group parents (A3).
3. Rehearse the migration and the rollback on a copy of a production backup.

**Rollback** needs three things, because this deploy changes all of them:
1. the old compose file
2. image `1.2.10`, set as the tag in that file, because `latest` is the new image
3. the database backup taken before the migration, if the migration ran

Once stage 1 ships, mark A3, B1 and B5 to B9 **Done** in the table above.

### B2: OS patch step

Add this to the final stage of `images/layered/Containerfile`, after the existing `USER root`:

```dockerfile
ARG OS_PATCH_BUST=""
RUN : "${OS_PATCH_BUST}" \
  && apt-get update \
  && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y --no-install-recommends \
    -o Dpkg::Options::=--force-confold \
  && rm -rf /var/lib/apt/lists/*
```

The step needs its cache bust. Without one, Docker would reuse the cached layer and apply no new
patches.

`--force-confold` keeps the existing config files. Frappe's base image edits `nginx.conf`, so
without this option an nginx update that also changes that file could fail the build with a prompt.

Tested on 2026-12-28, without `--force-confold`, on a `frappe/base:version-16` image from November:
the step upgraded nginx from `deb13u11` to `deb13u12`, and nginx still started as the `frappe` user.

### Build command

The build command lives in `bullwheel-build/build.sh` in the `frappe_docker` fork. Later stages
change it there:
- **Stage 2 (B2):** add `--build-arg=OS_PATCH_BUST="$(date +%s)"`.
- **Stage 4 (B4):** once every app in `apps.json` is installed from a tag, change `CACHE_BUST` to
  `"$(sha256sum gitops/apps.json | cut -c1-12)"`.

## Frappe upgrade procedure

1. Choose the new Frappe release tag. `build.sh` checks that `frappe/build:<tag>` and
   `frappe/base:<tag>` exist on Docker Hub before it builds.
2. Review what changed in the internals listed in finding 7:
   ```bash
   git -C apps/frappe log v16.67.1..<new-tag> -- frappe/model/ frappe/database/ frappe/utils/nestedset.py frappe/integrations/ frappe/desk/reportview.py
   ```
3. Move the dev bench to the new tag and run the Bullwheel test suite. If a signature test fails,
   review the code it names before updating the signature.
4. Run `bench migrate` against a restored copy of a production backup, using the new image.
5. Set `FRAPPE_VERSION` in `bullwheel-build/versions.env`, and push it to the fork's `main`. This is
   the only place the version is set: Bullwheel's GitHub tests read it from there. Start them with
   "Run workflow" on the Actions page, and wait for them to pass. Then run
   `bullwheel-build/build.sh`. It stops if the image's Frappe version doesn't match. Check
   `nginx -v` inside the image, then run the push commands it printed. Don't run `build.sh --push`
   at this point: it would build again and push an image you haven't checked.
6. Deploy as described in `bullwheel-build/README.md`. Note the previous unique tag in case you need
   to roll back.

## Merging upstream `frappe_docker`

Treat an upstream merge like a Frappe upgrade, because it can change the image and the compose file
at the same time:
1. Run `git fetch upstream`. Read the
   [release notes](https://github.com/frappe/frappe_docker/releases) for the `+f16` tags since the
   last merge.
2. Merge on a branch. Review the changes to `compose.yaml`, `overrides/`, `resources/` and
   `images/layered/`.
3. Run `bullwheel-build/render-compose.sh`. If the file changes, deploy it together with an image
   built from the same commit. Copy `resources/nginx-proxy/proxy.conf` to production again if it
   changed.
4. For a rollback across the merge, restore the matching `bullwheel.yaml` as well as the image tag.
