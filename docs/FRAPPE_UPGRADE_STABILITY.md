---
title: Frappe Upgrades
parent: Operations
nav_order: 3
---

# Frappe Upgrades

Production runs one pinned Frappe release, and we move to a newer one on purpose. Frappe's minor releases can
change internals that Bullwheel overrides: v16.63.0 changed one method's arguments and stopped every
Warehouse Location from saving.

## What Bullwheel depends on

Review these on every upgrade.

| Kind | Bullwheel | Frappe |
|---|---|---|
| Method override | `WarehouseLocation.get_invalid_links`, `LocationInventory.get_invalid_links` | `Document.get_invalid_links` |
| Method override | `OrderReceipt.validate_workflow` | `Document.validate_workflow` |
| Base class | `WarehouseLocation(NestedSet)` | `frappe.utils.nestedset` |
| Patch | `monkey_patches/virtual_link_title.py` | `Database.get_value`, `Database.get_values` |
| Patch | `monkey_patches/google_oauth_patch.py` | `_DOMAIN_CALLBACK_METHODS` in the Google OAuth module |
| Endpoint override | `overrides/list_permissions.py`, set in `hooks.py` | `get`, `get_list` and `get_count` in `frappe.desk.reportview` |

- **Check the endpoint overrides by hand.** They add a permission check that Frappe skips for virtual
  DocTypes. If Frappe moves or adds an endpoint, nothing fails, but users could list Ascend records
  they have no access to.
- `bullwheel/test_frappe_internals.py` fails when Frappe changes the arguments of the four overridden or
  patched methods. It cannot see a change inside a method, or anything else in the table.
- **When you override another Frappe method,** accept `*args, **kwargs` and pass them on, so that a new argument
  cannot break it. Then add it to this table and to that test file.

See [Frappe Patches and Overrides](MONKEY_PATCH.md) for how the patches work.

## Upgrading Frappe

1. **Choose a release tag**, such as `v16.67.1`. `frappe/build` and `frappe/base` on Docker Hub must both have
   it. `build.sh` checks this.
2. **Read what changed**, from the bench folder. The `fetch` matters: a new bench has no Frappe history, and
   without it `git log` shows a single commit. Use a date a few months before the current release.

   ```bash
   git -C apps/frappe fetch --shallow-since=<date> upstream tag <current-tag> tag <new-tag>
   git -C apps/frappe log --oneline <current-tag>..<new-tag> -- \
     frappe/model/ frappe/database/ frappe/utils/nestedset.py \
     frappe/integrations/ frappe/desk/reportview.py
   ```

3. **Move the dev bench to that tag** and run the tests:

   ```bash
   git -C apps/frappe checkout <new-tag>
   bench setup requirements
   bench build
   bench --site barriesdev.localhost migrate
   bench --site barriesdev.localhost run-tests --app bullwheel
   ```

4. **Set `FRAPPE_VERSION`** in `bullwheel-build/versions.env`, in our
   [frappe_docker fork](https://github.com/Barries-Development-Team/frappe_docker), and push to `main`. It is set nowhere else.
   Bullwheel's GitHub tests read it from there, so run that workflow again.
5. **Build the image** with `bullwheel-build/build.sh`.
6. **Test the migration**: restore a copy of a production backup, and run `bench migrate` on it with the new image.
7. **Push and deploy** as described in `bullwheel-build/README.md`. Push with the commands that `build.sh`
   prints. `build.sh --push` would build again and push an image nobody tested. Note the image tag
   production was using, in case you need to roll back.

### Why the build works this way

- `FRAPPE_VERSION` sets the build image, the base image and the Frappe code together.
- `CACHE_BUST` makes Docker download the apps again. Docker ignores changes to `apps.json`, because it is
  passed as a secret, so without this a build could contain old code.
- Frappe stops rebuilding a release's images once a newer release is out. A pinned image therefore stops
  receiving operating system updates, including nginx.

## Merging upstream frappe_docker

Our fork adds `bullwheel-build/` and otherwise follows `frappe/frappe_docker`.

1. Read the upstream release notes since the last merge.
2. Merge upstream on a branch. Review `compose.yaml`, `overrides/`, `resources/` and `images/layered/`.
3. Run `bullwheel-build/render-compose.sh` and review the change to `gitops/bullwheel.yaml`.
4. Deploy the image and the compose file **together**. They depend on each other. If
   `resources/nginx-proxy/proxy.conf` changed, copy it to the production host too.

To roll back across a merge, restore the earlier `bullwheel.yaml` along with the earlier image.

## Open items

*As of December 29, 2026.*

- [ ] **First pinned release.** Tag the Bullwheel release and set that tag in `gitops/apps.json`, which still
      installs from `main`. Then build, render the compose file and deploy both together. Production's
      compose file is from before the last upstream merge, and live updates between users don't work until
      it is replaced.
- [ ] **Before that deploy:** give every user a [role](ROLES.md), because the 1.3.0 migration removes
      permission overrides made on the site. Also check that no Warehouse Location has a parent that isn't a
      group. Such a location can no longer be saved.
- [ ] **Operating system updates.** Add a package upgrade step to `images/layered/Containerfile`, with its own
      build argument so it can be run on demand.
- [ ] **Rebuild the apps only when they change.** Set `CACHE_BUST` from the contents of `apps.json`. This needs
      every app pinned to a tag, and `offsite_backups` has none yet.
