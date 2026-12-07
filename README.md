# db-mcp

Local **Database MCP** for AI agents: resolve a connection across MySQL / Postgres / SQL Server, then run SQL with safety policy, optional human write approval, and a small Admin UI for credentials.

No Docker. No cloud account. Your machines, your databases.

---

## Install (one-time)

Requires **Python 3.11+**.

```bash
pipx install db-mcp
# or:  pip install db-mcp
# or:  uv tool install db-mcp
```

From a clone (editable):

```bash
python -m venv .venv
# Windows: .venv\Scripts\python.exe -m pip install -e .
# macOS/Linux:
.venv/bin/python -m pip install -e .
```

---

## Init (wires your IDE)

```bash
db-mcp init --ide cursor
```

What it does for you:

1. Creates a data home (repo root when developing, otherwise `~/.db-mcp`)
2. Writes `.env`, generates `DB_MCP_CREDS_KEY` if blank
3. Picks a free Admin port (default prefer **8000**) and stores `DB_MCP_PORT`
4. Initializes the local SQLite control DB
5. Registers the **db-mcp** MCP server in the IDE you chose

| Flag | Meaning |
|------|---------|
| `--ide cursor` | Cursor user config `~/.cursor/mcp.json` |
| `--ide claude` | Claude Desktop config |
| `--ide vscode` | VS Code user `mcp.json` |
| `--ide all` | All of the above |
| `--ide cursor,claude` | Comma-separated list |
| `--port 8000` | Preferred Admin port (auto-falls back if busy) |
| `--seed path.yaml` | Optional infra shells (see examples) |

Then **reload MCP** in the IDE and open Admin:

```text
http://127.0.0.1:<DB_MCP_PORT>/admin
```

Add your database hosts and credentials under **Infras**. Passwords stay encrypted locally — never commit `.env` or `data/*.sqlite`.

Same entrypoints:

```bash
db-mcp-admin init --ide all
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
db-mcp-admin seed-infras --config examples/infras.seed.example.yaml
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
| Admin | `http://127.0.0.1:$DB_MCP_PORT/admin` |
| MCP server name | `db-mcp` |

---

## Requirements

- Python ≥ 3.11  
- For SQL Server: ODBC Driver 17/18 (Windows auth uses your OS login)  
- Network reachability to the databases you configure  

---

## Layout

```text
db_mcp/                 # package (MCP server + Admin + safety)
config/policy.yaml      # defaults (no secrets)
examples/               # sample seed YAML only
LICENSE                 # MIT
```

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| Tools missing in IDE | Re-run `db-mcp init --ide <ide>`; reload MCP |
| Admin port busy | Init / sidecar auto-picks a free port and updates `DB_MCP_PORT` |
| Decrypt / missing key | `db-mcp-admin ensure-env` or `db-mcp init` |
| Resolve / login failed | Admin → Infras → set username/password |
| SQL Server Windows auth | Run the IDE as the domain user that can reach the server |

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). PRs should target **`main-dev`**.

## Security

See [SECURITY.md](SECURITY.md) for private vulnerability reporting.
