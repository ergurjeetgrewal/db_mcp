from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from db_mcp.paths import data_home, ensure_data_home


def load_dotenv_auth() -> None:
    """Load data-home `.env` into os.environ (does not override existing vars)."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    env_path = data_home() / ".env"
    if env_path.is_file():
        load_dotenv(env_path, override=False)


def default_sqlite_path() -> Path:
    return data_home() / "data" / "control.sqlite"


@dataclass(frozen=True)
class AuthSettingsLocal:
    """Control-plane settings. Control DB is SQLite; target DBs are separate."""

    creds_key: str = ""
    infra_source: str = "db"  # db | env
    sqlite_path: str = ""
    # Legacy PG fields (unused by the default SQLite control plane)
    pg_host: str = "localhost"
    pg_port: int = 5432
    pg_database: str = "postgres"
    pg_user: str = "postgres"
    pg_password: str = ""
    database_url: str | None = None

    @property
    def sqlite_file(self) -> Path:
        raw = (self.sqlite_path or "").strip()
        path = Path(raw) if raw else default_sqlite_path()
        if not path.is_absolute():
            path = data_home() / path
        return path

    def require_creds_key(self) -> None:
        if not self.creds_key.strip():
            raise ValueError(
                "DB_MCP_CREDS_KEY must be set (run `multi-dbs-mcp init` or `multi-dbs-mcp-admin ensure-env`)"
            )


def load_auth_settings() -> AuthSettingsLocal:
    ensure_data_home()
    load_dotenv_auth()
    url = os.environ.get("DB_MCP_AUTH_DATABASE_URL") or None
    source = os.environ.get("DB_MCP_INFRA_SOURCE", "db").strip().lower()
    if source not in ("env", "db"):
        source = "db"
    return AuthSettingsLocal(
        creds_key=os.environ.get("DB_MCP_CREDS_KEY", "").strip(),
        infra_source=source,
        sqlite_path=os.environ.get("DB_MCP_SQLITE_PATH", "").strip(),
        pg_host=os.environ.get("DB_MCP_PG_HOST", "localhost").strip(),
        pg_port=int(os.environ.get("DB_MCP_PG_PORT", "5432")),
        pg_database=os.environ.get("DB_MCP_PG_DATABASE", "postgres").strip(),
        pg_user=os.environ.get("DB_MCP_PG_USER", "postgres").strip(),
        pg_password=os.environ.get("DB_MCP_PG_PASSWORD", ""),
        database_url=url.strip() if url else None,
    )
