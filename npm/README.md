# multi-dbs-mcp

Thin **npx** launcher for the [multi-dbs-mcp](https://pypi.org/project/multi-dbs-mcp/) Python MCP server.

Node does **not** replace Python: this package finds or installs [`uv`](https://docs.astral.sh/uv/), then runs:

```text
uvx multi-dbs-mcp==<mapped Python version>
```

## Channels

| npm install | npm version shape | Python index | Python pin |
|-------------|-------------------|--------------|------------|
| `npx -y multi-dbs-mcp@next` | `<ver>-dev.<N>` (from `main-dev`) | TestPyPI | `multi-dbs-mcp==<ver>.dev<N>` |
| `npx -y multi-dbs-mcp` / `@latest` | `<ver>` (from `main` / `v*`) | PyPI | `multi-dbs-mcp==<ver>` |

`<ver>` is the version in `npm/package.json` / `pyproject.toml` (keep in sync with `db_mcp/__init__.py`).

Staging publishes only after the matching TestPyPI wheel is visible; production waits for PyPI the same way.

## Quick start (Cursor / MCP)

Production:

```bash
npx -y multi-dbs-mcp init --ide cursor
```

Staging (TestPyPI Python build):

```bash
npx -y multi-dbs-mcp@next init --ide cursor
```

`init` registers the MCP server from the **same build that ran init** (the uvx/tool interpreter for `@next`, not a different production `multi-dbs-mcp` that happens to be on `PATH`). An editable checkout takes precedence: when the project root contains a `.venv` interpreter (or checkout-local `db_mcp`), `init` registers that interpreter instead.

## Requirements

- Node.js 18+
- Python 3.11+ (pulled via `uvx` / PyPI or TestPyPI)
- SQL Server: ODBC Driver 17/18 when needed

## Windows notes

- Prefer `command: "npx"` in MCP config (clients resolve `npx.cmd`).
- First run may install `uv` under `%USERPROFILE%\.local\bin` — ensure that directory is on `PATH`, or open a new terminal after install.
- Set `DB_MCP_NO_AUTO_INSTALL=1` to disable automatic `uv` install.

## Overrides

| Env | Meaning |
|-----|---------|
| `DB_MCP_CMD` | JSON array command override, e.g. `["python","-m","db_mcp"]` |
| `DB_MCP_PYTHON_PACKAGE` | Alternate uvx spec (default mapped from this npm version) |
| `DB_MCP_PYTHON_INDEX` | Set to `testpypi` to force TestPyPI indexes |
| `DB_MCP_NO_AUTO_INSTALL` | `1` = do not auto-install uv |

## Source

GitHub: [ergurjeetgrewal/multi-dbs-mcp](https://github.com/ergurjeetgrewal/multi-dbs-mcp)  
Python import package name remains `db_mcp`; only the distribution name is `multi-dbs-mcp`.
