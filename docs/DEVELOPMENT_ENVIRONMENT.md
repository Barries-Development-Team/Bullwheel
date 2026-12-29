---
title: Development Environment
parent: Developing
nav_order: 0
---

# Development Environment

Bullwheel is developed in a VS Code dev container from our
[frappe_docker fork](https://github.com/Barries-Development-Team/frappe_docker). The container runs Frappe,
MariaDB and Redis, so none of them needs installing on your computer.

## Before you start

- **Windows:** use WSL2, and run every command below in WSL. Clone into your WSL home folder, not under `/mnt/c`.
- **Docker**, running. With Docker Desktop, turn on its WSL integration.
- **VS Code** with the *Dev Containers* extension.
- **A `~/.ssh` folder**, even an empty one (`mkdir -p ~/.ssh`). The container uses your keys and won't start
  without the folder.

## Set up

1. **Run the setup script** from the folder that should hold `frappe_docker`, such as your home folder:

   ```bash
   curl -fsSL https://raw.githubusercontent.com/Barries-Development-Team/frappe_docker/main/setup-dev.sh | bash
   ```

   It downloads our fork, copies the dev container settings and opens VS Code.

2. **Start the container.** In VS Code, wait a few seconds for the *Reopen in Container* prompt and press it, or
   run **Dev Containers: Reopen in Container** from the Command Palette.

   The first start takes several minutes. It installs Bullwheel and the Frappe release that production uses,
   and creates the site `barriesdev.localhost`. Wait for *Bootstrap complete* in the log.

3. **Connect the Bullwheel checkout to GitHub.** The installer downloads only the latest commit of `main`.
   In a VS Code terminal, which opens in `/workspace/development`:

   ```bash
   cd frappe-bench/apps/bullwheel
   git remote rename upstream origin
   git remote set-branches origin '*'
   git fetch --unshallow
   pre-commit install
   ```

4. **Start Bullwheel** from `/workspace/development/frappe-bench`:

   ```bash
   bench start
   ```

   Open <http://barriesdev.localhost:8000> and sign in as `Administrator` with the password `admin`.

5. **Change two settings** in *System Settings*, to match production: turn off *Enable Password Policy* and
   *Hide Empty Read-Only Fields*.

To use Ascend data, [add a SQL Server record](MSSQLDatabase.md#configuring-a-connection).

## Everyday commands

Run these inside the container, from `/workspace/development/frappe-bench`.

| After you… | Do this |
|---|---|
| Change Python code | Nothing: the web server reloads itself. For background jobs, stop and restart `bench start` |
| Change a file in `public/` | Nothing while `bench start` is running. Otherwise, `bench build --app bullwheel` |
| Change a DocType, or pull changes | `bench --site barriesdev.localhost migrate` |
| Want to run the tests | `bench --site barriesdev.localhost run-tests --app bullwheel` |

- **Before the first test run,** allow tests: `bench --site barriesdev.localhost set-config allow_tests true`.
- **Migrate before editing fixtures.** Otherwise, the old records in your database can overwrite the ones you
  just pulled.

## Starting over

Commit and push your work first: this deletes the bench, including your Bullwheel checkout and the site's
files. From `/workspace/development`:

```bash
rm -rf frappe-bench
source ../bullwheel-build/versions.env
python installer.py -t "$FRAPPE_VERSION"
```

Then repeat steps 3 to 5. To move an existing bench to another Frappe release instead, see
[Frappe Upgrades](FRAPPE_UPGRADE_STABILITY.md#upgrading-frappe).
