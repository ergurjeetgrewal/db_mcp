# Contributing to multi-dbs-mcp

Thanks for helping improve **multi-dbs-mcp** (Python import package: `db_mcp`).

## Branch model

```text
feature / fork branch  →  PR  →  main-dev  →  PR  →  main
```

- Open pull requests against **`main-dev`**.
- Do **not** open feature PRs directly against `main`.
- `main` only accepts PRs from **`main-dev`** (release gate).

## Setup

Requires Python 3.11+.

```bash
git clone https://github.com/ergurjeetgrewal/db_mcp.git
cd db_mcp
git checkout main-dev
python -m venv .venv
# Windows: .venv\Scripts\python.exe -m pip install -e ".[dev]"
# macOS/Linux:
.venv/bin/python -m pip install -e ".[dev]"
```

On Linux, SQL Server support via `pyodbc` needs system ODBC libraries:

```bash
sudo apt-get install -y unixodbc unixodbc-dev   # Debian/Ubuntu
```

## Making changes

1. Branch from `main-dev`:
   ```bash
   git checkout main-dev
   git pull
   git checkout -b your-feature-name
   ```
2. Make focused commits.
3. Push and open a PR into **`main-dev`**.
4. Fill in the PR template (summary + test plan).

Run tests (when present):

```bash
pytest
```

There is no separate linter config in this repo today.

## Repository layout

```text
db_mcp/                 # Python import package (MCP server + Admin + safety)
npm/                    # Thin Node shim → uvx multi-dbs-mcp (npx UX)
config/policy.yaml      # default policy (no secrets)
examples/               # sample infra seed YAML
server.json             # Official MCP Registry metadata (not published by CI)
glama.json              # Glama listing claim file
Dockerfile              # Glama / container stdio smoke (optional for users)
LICENSE                 # MIT
```

## Naming (public vs internal)

| Layer | Name |
|-------|------|
| GitHub repo | `db_mcp` |
| Python import / module | `db_mcp` |
| Published package (PyPI + npm) | `multi-dbs-mcp` |
| Env / data home | `DB_MCP_*`, `~/.db-mcp` |
| Legacy CLI aliases | `db-mcp`, `db-mcp-admin` (still work; not the install name) |

User-facing docs and errors should say **multi-dbs-mcp**. Do not tell users to install PyPI **`db-mcp`** — that is another project.

If you previously installed **`multi-db-mcp`**, uninstall it before **`multi-dbs-mcp`** in the same environment (both ship the `db_mcp` import).

## Publish (maintainers)

Production publish is automated:

1. Bump version in **`pyproject.toml`**, **`db_mcp/__init__.py`**, **`npm/package.json`**, and **`server.json`** (keep them aligned).
2. Open a PR to **`main-dev`**.
3. After merge, promote **`main-dev` → `main`** (merge commit, not squash).
4. CI publishes to PyPI and npm via Trusted Publishers.

Staging on `main-dev` uses dev version stamps (`*.devN` / `*-dev.*`); production on `main` publishes the exact version. **PyPI and npm versions are immutable** — never reuse a released version.

Optional after a green production publish: `gh release create v<ver>` with release notes.

Local dry-run (emergencies only):

```bash
python -m pip install build twine
python -m build
twine check dist/*
cd npm && npm pack
```

Do **not** publish from a contributor machine unless CI is broken and owners approve.

### Official MCP Registry

After PyPI/npm release **0.1.4+** (ownership strings in README + npm `mcpName`):

```bash
mcp-publisher validate   # from repo root
mcp-publisher login github
mcp-publisher publish
```

Registry name: `io.github.ergurjeetgrewal/multi-dbs-mcp` (matches `server.json` and npm `mcpName`). The `multi-dbs-mcp` suffix is the public product name; the GitHub repo is still `db_mcp` until a rename.

### Glama

1. Merge `glama.json` + `Dockerfile`.
2. Re-run **Claim** on [the Glama listing](https://glama.ai/mcp/servers/ergurjeetgrewal/db_mcp) so metadata syncs.

## Code owners

Changes require review from the code owners listed in [`.github/CODEOWNERS`](.github/CODEOWNERS).

## Security

Do not file public issues for vulnerabilities. See [SECURITY.md](SECURITY.md).