# multi-dbs-mcp

Thin **npx** launcher for the [multi-dbs-mcp](https://pypi.org/project/multi-dbs-mcp/) Python MCP server.

Node does **not** replace Python: this package finds or installs [`uv`](https://docs.astral.sh/uv/), then runs:

```text
uvx multi-dbs-mcp==<same version as this npm package>
```

That pin is resolved from **PyPI**. npm dist-tag `next` is not published from `main-dev` yet (TestPyPI-only Python staging); use `latest` / a release version until staging channels are coordinated.

## Quick start (Cursor / MCP)

```bash
npx -y multi-dbs-mcp init --ide cursor
```

```json
{
  "mcpServers": {
    "multi-dbs-mcp": {
      "command": "npx",
      "args": ["-y", "multi-dbs-mcp"],
      "env": {
        "DB_MCP_HOME": "C:\\Users\\YOU\\.db-mcp"
      }
    }
  }
}
```

## Requirements

- Node.js 18+
- Python 3.11+ (pulled via `uvx` / PyPI)
- SQL Server: ODBC Driver 17/18 when needed

## Windows notes

- Prefer `command: "npx"` in MCP config (clients resolve `npx.cmd`).
- First run may install `uv` under `%USERPROFILE%\.local\bin` — ensure that directory is on `PATH`, or open a new terminal after install.
- Set `DB_MCP_NO_AUTO_INSTALL=1` to disable automatic `uv` install.

## Overrides

| Env | Meaning |
|-----|---------|
| `DB_MCP_CMD` | JSON array command override, e.g. `["python","-m","db_mcp"]` |
| `DB_MCP_PYTHON_PACKAGE` | Alternate uvx spec (default `multi-dbs-mcp==<npm version>`) |
| `DB_MCP_NO_AUTO_INSTALL` | `1` = do not auto-install uv |

## Source

GitHub: [ergurjeetgrewal/db_mcp](https://github.com/ergurjeetgrewal/db_mcp)  
Python import package name remains `db_mcp`; only the distribution name is `multi-dbs-mcp`.
