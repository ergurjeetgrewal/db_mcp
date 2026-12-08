# multi-dbs-mcp

Local **Database MCP** for AI agents: resolve a connection across MySQL / Postgres / SQL Server, then run SQL with safety policy, optional human write approval, and a small Admin UI for credentials.

No Docker. No cloud account. Your machines, your databases.

> **Naming note:** GitHub repo and Python import are **`db_mcp`**; the published distribution is **`multi-dbs-mcp`** (PyPI + npm). Env vars and the default data home stay `DB_MCP_*` / `~/.db-mcp` for compatibility.
>
> If you previously installed a local/pre-release build named `multi-db-mcp`, uninstall it first before installing `multi-dbs-mcp` in the same environment — both ship the `db_mcp` import package:
> `pip uninstall multi-db-mcp`, `pipx uninstall multi-db-mcp`, `uv tool uninstall multi-db-mcp`, and/or `npm uninstall -g multi-db-mcp`.

---

## Install (one-time)

Requires **Python 3.11+**. The npm path still needs Python (it launches the PyPI package via `uvx`).

**Primary (MCP clients / Cursor):**

```bash
npx -y multi-dbs-mcp init --ide cursor
# staging (main-dev → npm @next + TestPyPI Python):
# npx -y multi-dbs-mcp@next init --ide cursor
# (registers the env that ran init; editable checkout .venv still wins if present)
# or after pip/uv install:
# multi-dbs-mcp init --ide cursor
```

`init` writes your IDE MCP config (`~/.cursor/mcp.json`, etc.) from whatever is installed — pip/uv console script, `python -m db_mcp`, or `npx -y multi-dbs-mcp`. Do not commit a project `.cursor/mcp.json`; registration is user-level.

**Python-native:**

```bash
# requires uv: https://docs.astral.sh/uv/getting-started/installation/
uv tool install multi-dbs-mcp
# installs multi-dbs-mcp / multi-dbs-mcp-admin into uv's tool bin directory
# if uv warns that this directory is not on PATH, run:  uv tool update-shell
# then open a new shell
# ephemeral (no PATH install):  uvx multi-dbs-mcp
# or (no uv needed):  pipx install multi-dbs-mcp
# or:  pip install multi-dbs-mcp
```

From a clone (editable):

```bash
python -m venv .venv
# Windows: .venv\Scripts\python.exe -m pip install -e .
# macOS/Linux:
.venv/bin/python -m pip install -e .
```

Legacy console scripts `db-mcp` / `db-mcp-admin` remain as aliases of `multi-dbs-mcp` / `multi-dbs-mcp-admin`.

---

## Init (wires your IDE)

```bash
multi-dbs-mcp init --ide cursor
# or: npx -y multi-dbs-mcp init --ide cursor
```

What it does for you:

1. Creates a data home (repo root when developing, otherwise `~/.db-mcp`)
2. Writes `.env`, generates `DB_MCP_CREDS_KEY` if blank
3. Picks a free Admin port (default prefer **8000**) and stores `DB_MCP_PORT`
4. Initializes the local SQLite control DB
5. Registers the **multi-dbs-mcp** MCP server in the IDE you chose

| Flag | Meaning |
|------|---------|
| `--ide cursor` | Cursor user config `~/.cursor/mcp.json` |
| `--ide claude` | Claude Desktop config |
| `--ide vscode` | VS Code user `mcp.json` |
| `--ide all` | All of the above |
| `--ide cursor,claude` | Comma-separated list |
| `--port 8000` | Preferred Admin port (auto-falls back if busy) |
| `--seed path.yaml` | Optional infra shells (see examples) |

Then **reload MCP** in the IDE (that starts Admin). Init prints the final Admin URL; later you can rediscover it anytime:

```bash
multi-dbs-mcp-admin admin-url          # print URL + up/down (pip/uv install)
multi-dbs-mcp-admin admin-url --open   # open in browser
npx -y multi-dbs-mcp admin-url         # same via npx (no PATH scripts needed)
npx -y multi-dbs-mcp admin-url --open
```

The same URL is written to `<data-home>/admin.url`, and agents can call the `get_admin_url` MCP tool.

Add your database hosts and credentials under **Infras**. Passwords stay encrypted locally — never commit `.env`, `admin.url`, or `data/*.sqlite`.

Same entrypoints:

```bash
multi-dbs-mcp-admin init --ide all
python -m db_mcp init --ide vscode
```

---

## Day-to-day agent flow

1. `list_infras` → see configured engines / roles  
2. `resolve_connection` → get a `connection_ref` (direct: `infra_id` only; catalog: + `target_id`)  
3. Reads: `execute_sql`  
4. Writes: `submit_sql_for_review` → `approve_review` → `execute_approved_sql` (human popups)

---

## Example seed (optional)

Init does **not** load any company data. Copy the example and adapt:

```bash
multi-dbs-mcp-admin seed-infras --config examples/infras.seed.example.yaml
```

See [`examples/infras.seed.example.yaml`](examples/infras.seed.example.yaml) for direct MySQL/Postgres, catalog tenants, and SQL Server Windows-auth shapes.

Policy defaults live in [`config/policy.yaml`](config/policy.yaml).

---

## Config cheat sheet

| | |
|---|---|
| Data home | `DB_MCP_HOME` or `~/.db-mcp` (checkout uses repo root) |
| Control DB | `data/control.sqlite` under data home |
| Env file | `<data-home>/.env` |
| Admin | `multi-dbs-mcp-admin admin-url` → `http://127.0.0.1:$DB_MCP_PORT/admin` |
| MCP server name | `multi-dbs-mcp` |
| PyPI / npm | `multi-dbs-mcp` |
| Python import | `db_mcp` |

---

## Requirements

- Python ≥ 3.11  
- For SQL Server: ODBC Driver 17/18 (Windows auth uses your OS login)  
- Network reachability to the databases you configure  
- For `npx` installs: Node 18+ and network access so `uv`/`uvx` can fetch the PyPI package  

---

## Layout

```text
db_mcp/                 # Python import package (MCP server + Admin + safety)
npm/                    # Thin Node shim → uvx multi-dbs-mcp (npx UX)
config/policy.yaml      # defaults (no secrets)
examples/               # sample seed YAML only
LICENSE                 # MIT
```

---

## Publish (maintainers)

Production publish is automated: bump version → PR to `main-dev` → promote `main-dev` → `main` (merge commit). CI publishes to PyPI + npm via Trusted Publishers. Optional human changelog: `gh release create v<ver>` after a green production run.

```bash
# Local build + check (Python)
python -m pip install build twine
python -m build
twine check dist/*

# Local npm shim dry-run (version must match pyproject)
cd npm && npm pack
# Prefer CI publish; local `npm publish` / `twine upload` only for emergencies
```

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| Tools missing in IDE | Re-run `multi-dbs-mcp init --ide <ide>`; reload MCP |
| Admin port busy | Init / sidecar auto-picks a free port and updates `DB_MCP_PORT` |
| Decrypt / missing key | `multi-dbs-mcp-admin ensure-env` or `multi-dbs-mcp init` |
| Resolve / login failed | Admin → Infras → set username/password |
| SQL Server Windows auth | Run the IDE as the domain user that can reach the server |
| `npx` / `uvx` first run slow | Expected: downloads `uv` + PyPI wheel once; later starts use cache |

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). PRs should target **`main-dev`**.

## Security

See [SECURITY.md](SECURITY.md) for private vulnerability reporting.
