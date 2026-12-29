---
title: Production Setup
parent: Operations
nav_order: 4
---

# Production Setup

How to set up Bullwheel on a new production host. To release a new version to the existing one, follow
[`bullwheel-build/README.md`](https://github.com/Barries-Development-Team/frappe_docker/blob/main/bullwheel-build/README.md)
in our frappe_docker fork.

Two computers are involved:

- **The build computer** has the fork. It builds the image and renders the compose file.
- **The production host** needs only Docker, `bullwheel.yaml` and `proxy.conf`. It downloads the image from
  Docker Hub.

## 1. Create the settings files

On the build computer, in the `frappe_docker` folder. Skip this if you already have `gitops/`: use the existing
one, because its database password must match the existing data.

```bash
mkdir gitops
git -C gitops init
cp example.env gitops/bullwheel.env
```

`gitops/` holds passwords. The fork ignores it, and it must never be pushed to a public repository.

Set these in `gitops/bullwheel.env`. The first two aren't in the example file, so add them:

| Setting | Value |
|---|---|
| `CUSTOM_IMAGE` | `lukecart/bullwheel`. Without it, production runs the public ERPNext image |
| `CUSTOM_TAG` | `latest` |
| `DB_PASSWORD` | A strong password for the MariaDB `root` user |
| `NGINX_PROXY_HOSTS` | The site's public address |
| `LETSENCRYPT_EMAIL` | The address that receives HTTPS certificate notices |

Then list the apps to install in `gitops/apps.json`. Use a release tag for Bullwheel:

```json
[
  {
    "url": "https://github.com/Barries-Development-Team/Bullwheel.git",
    "branch": "<release-tag>"
  },
  {
    "url": "https://github.com/frappe/offsite_backups.git",
    "branch": "version-16"
  }
]
```

## 2. Build the image and render the compose file

```bash
bullwheel-build/build.sh
bullwheel-build/render-compose.sh
```

Push the image with the commands that `build.sh` prints, and commit the files in `gitops`.

## 3. Start the containers

Copy the two files to the production host, in this layout:

```text
bullwheel.yaml
resources/nginx-proxy/proxy.conf
```

The site's address must already point to this host, and ports 80 and 443 must be reachable from the internet.
The HTTPS certificate can't be issued otherwise. Then, from the folder with `bullwheel.yaml`:

```bash
docker compose -p bullwheel -f bullwheel.yaml up -d
```

## 4. Create the site

Open a shell in the backend container. Stay the default `frappe` user: files created as `root` can't be
changed by Bullwheel.

```bash
docker compose -p bullwheel -f bullwheel.yaml exec backend bash
```

Then run these inside it. The site name must be the same as its public address.

```bash
bench new-site --mariadb-user-host-login-scope=% \
  --db-root-password '<DB_PASSWORD>' \
  --admin-password '<admin-password>' \
  <site-name>

bench --site <site-name> install-app bullwheel offsite_backups
bench --site <site-name> enable-scheduler
bench use <site-name>
```

A new site starts with the scheduler off. Backups and other scheduled jobs don't run until you enable it.

> **Never run `bench build` in production.** The image already contains the built files. Building again changes
> only one container, and the others keep serving the old files.

## 5. Finish in Bullwheel

1. In *System Settings*, turn off *Enable Password Policy* and *Hide Empty Read-Only Fields*.
2. [Connect Bullwheel to Ascend](https://github.com/Barries-Development-Team/Bullwheel#connecting-to-ascends-sql-server).
3. Give each user a [role](ROLES.md).
4. Set up backups in the Google Drive settings.
