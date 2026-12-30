# matomo-bootstrap
[![GitHub Sponsors](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-blue?logo=github)](https://github.com/sponsors/kevinveenbirkenbach) [![Patreon](https://img.shields.io/badge/Support-Patreon-orange?logo=patreon)](https://www.patreon.com/c/kevinveenbirkenbach) [![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20Coffee-Funding-yellow?logo=buymeacoffee)](https://buymeacoffee.com/kevinveenbirkenbach) [![PayPal](https://img.shields.io/badge/Donate-PayPal-blue?logo=paypal)](https://s.veen.world/paypaldonate)


Headless bootstrap tooling for **Matomo**. Automates **first-time installation** and **API token provisioning** for fresh Matomo instances.
---

## Features

- 🚀 **Fully headless Matomo installation**
  - Drives the official Matomo web installer using **Playwright**
  - Automatically skips the installer if Matomo is already installed
- 🔐 **API token provisioning**
  - Creates an **app-specific token** with the login and password of the administrator
  - Works with **Matomo 6 and 5**, see [supported versions](#supported-matomo-versions)
- 🧪 **E2E-tested**
  - Docker-based end-to-end tests included
- ❄️ **First-class Nix support**
  - Flake-based packaging and pinned `flake.lock`
  - Uses `nixpkgs` browsers via `playwright-driver` (no Playwright downloads)
- 🧼 **Token-only stdout contract**
  - **stdout contains only the token** (safe for scripting)
  - Logs go to **stderr**

---

## Supported Matomo versions

| Matomo | Supported | Tested release |
|---|---|---|
| 6 | yes | the one [`stack/docker-compose.yml`](stack/docker-compose.yml) pins |
| 5 | yes | the one [`tests/versions/matomo5/docker-compose.yml`](tests/versions/matomo5/docker-compose.yml) pins |
| 4 and older | no | none |

The end-to-end run installs each of them fresh and then runs a second time on
the installed system. A newer release arrives as a pull request (see
[Updates](#updates)); a new major version turns that run red until it is added
to this table.

---

## Requirements

- A running Matomo instance (e.g. via Docker)
- For fresh installs:
  - Chromium (provided by Playwright or by the Playwright base container image)
- For the shipped `docker-compose.yml`: Docker Compose 2.20 or newer

---

## Installation

### Nix (recommended)

Run directly from the repository:

```bash
nix run github:kevinveenbirkenbach/matomo-bootstrap
```

In Nix mode, browsers are provided via `nixpkgs` (`playwright-driver`) and Playwright downloads are disabled.

---

### Python / pip

Requires **Python ≥ 3.10**:

```bash
pip install matomo-bootstrap
python -m playwright install chromium
```

---

### Docker image (GHCR)

Pull the prebuilt image:

```bash
docker pull ghcr.io/kevinveenbirkenbach/matomo-bootstrap:stable
# or:
docker pull ghcr.io/kevinveenbirkenbach/matomo-bootstrap:latest
```

---

## Usage

### CLI

```bash
matomo-bootstrap \
  --base-url http://127.0.0.1:8080 \
  --admin-user administrator \
  --admin-password 'AdminSecret123!' \
  --admin-email administrator@example.org \
  --token-description my-ci-token
```

On success, the command prints **only the token** to stdout:

```text
6c7a8c2b0e9e4a3c8e1d0c4e8a6b9f21
```

---

### Environment variables

All options can be provided via environment variables:

```bash
export MATOMO_URL=http://127.0.0.1:8080
export MATOMO_ADMIN_USER=administrator
export MATOMO_ADMIN_PASSWORD='AdminSecret123!'
export MATOMO_ADMIN_EMAIL=administrator@example.org
export MATOMO_TOKEN_DESCRIPTION=my-ci-token

matomo-bootstrap
```

---

### Debug mode

Enable verbose logs (**stderr only**):

```bash
matomo-bootstrap --debug
```

---

## Docker Compose integration (one-shot bootstrap)

### Why “one-shot”?

The bootstrap container is meant to:

1. Run once,
2. Print the token to stdout,
3. Exit with code `0`.

You should **not** start it automatically on every `docker compose up`.
Instead, start Matomo normally, then run the bootstrap via `docker compose run`.

The cleanest Compose pattern is to put `bootstrap` behind a **profile**.

---

### Example (recommended: `profiles`)

Take the [`docker-compose.yml`](docker-compose.yml) of this repository together
with the folder `stack` it includes, and add a
`docker-compose.override.yml` beside it, which puts `bootstrap` behind a profile
and uses the published image instead of a local build. Matomo answers on port
8080; `MATOMO_PORT` in the environment or in a `.env` file changes that.

```yaml
services:
  bootstrap:
    profiles: ["bootstrap"]
    build: !reset null
    image: ghcr.io/kevinveenbirkenbach/matomo-bootstrap:stable
```

---

### Commands

Start DB + Matomo **without** bootstrap:

```bash
docker compose up -d db matomo
```

Run bootstrap once (prints token to stdout):

```bash
docker compose --profile bootstrap run --rm bootstrap
```

Re-run bootstrap (creates a new token by default):

```bash
docker compose --profile bootstrap run --rm bootstrap
```

---

## Idempotency / avoiding new tokens on every run

By default, `UsersManager.createAppSpecificTokenAuth` creates a new token each time.

If you want strictly idempotent runs in automation, you can provide an existing token
and make the bootstrap return it instead of creating a new one:

```bash
export MATOMO_BOOTSTRAP_TOKEN_AUTH="<existing token>"
matomo-bootstrap
```

> This is useful for CI re-runs or configuration management tools.

---

## How it works

1. **Reachability check**

   * waits until Matomo responds via HTTP (any status is considered “reachable”)
2. **Installation (if needed)**

   * uses a recorded Playwright flow to complete the Matomo web installer
   * waits until installer controls are interactive before clicking next steps
   * writes screenshot/HTML debug artifacts on installer failure, readable by their owner alone
3. **Token creation**

   * calls `UsersManager.createAppSpecificTokenAuth` with the admin password in the request body, never in the address
4. **Output**

   * prints the token to stdout (token-only contract)

---

## Keep the installer off the network until it is done

A fresh Matomo serves its web installer with no superuser yet, and Matomo makes
the first visitor who submits the superuser form the superuser. Until this tool
has finished, anyone who can reach the Matomo HTTP port can therefore claim the
superuser account, pick their own password, and keep access afterwards.

So the Matomo port must not be reachable from other machines until the
bootstrap run has created the superuser. The shipped `docker-compose.yml`
publishes Matomo on `127.0.0.1` only for this reason, which keeps it off the
network while still letting a local operator browse it; the bootstrap container
reaches Matomo over the Compose network, not that published port. (A loopback
port is still reachable by other local users of the same host during that
window.) When Matomo sits behind a reverse proxy, do not expose its virtual
host publicly until bootstrap has finished.

---

## End-to-end tests

Run the full E2E cycle locally:

```bash
make e2e
```

This will:

1. Start Matomo + MariaDB via Docker
2. Install Matomo headlessly
3. Create an API token
4. Validate the token via the Matomo API
5. Tear everything down again

---

## Pinned sources

The sources this repository builds and tests with have a version and a digest:

- **Python packages**: `requirements/*.txt`, compiled with hashes from the
  `*.in` file beside each. Renew one by hand with
  `pip-compile --upgrade --allow-unsafe --generate-hashes --strip-extras --output-file=runtime.txt runtime.in`
  inside `requirements/`.
- **Images**: `tag@sha256` in the `Dockerfile` and the compose files.
- **GitHub actions**: the commit, with its version behind it.
- **Nix**: `flake.lock`.

Some have no digest of their own: the runner image and Python of the CI jobs
have a version only and are raised by hand, Chromium comes with the pinned
Playwright package, and Nix of the update workflow with the pinned installer
action.

The Playwright package in `requirements/runtime.txt` and the Playwright image in
the `Dockerfile` belong together: the image brings the browser build of exactly
its own version. The lint job fails when they differ.

### Updates

New versions arrive as pull requests, every day and without a waiting time:

| Source | Who proposes it | Pull request |
|---|---|---|
| Python packages and the Playwright image | Dependabot (`pip`, `docker`) | one for both, so the pair moves together |
| Images of the stack, the end-to-end tests and the image build | Dependabot (`docker-compose`) | one |
| Images of the Matomo 5 run | Dependabot (`docker-compose`) | one, never a new major version |
| GitHub actions and the Quality workflow | Dependabot (`github-actions`) | one |
| `flake.lock` | the workflow `cron-update-flake.yml` | one on `update/flake-lock` |

Nothing merges by itself. The job `Gate` in `entry-ci.yml` is green only when
all tests and the Quality check are; a job that merges updates belongs behind it.

---

## Author

**Kevin Veen-Birkenbach**
[https://www.veen.world/](https://www.veen.world/)

---

## License

MIT, see [LICENSE](LICENSE)
