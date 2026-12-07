from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from db_mcp.auth.settings import AuthSettingsLocal, load_auth_settings
from db_mcp.auth.sqlite_conn import SqliteConnection

logger = logging.getLogger("db_mcp.auth.db")

AUDIT_EVENTS_DDL = """
CREATE TABLE IF NOT EXISTS audit_events (
  id              TEXT PRIMARY KEY,
  ts              TEXT NOT NULL DEFAULT (datetime('now')),
  user_id         TEXT,
  user_email      TEXT,
  action          TEXT NOT NULL,
  ok              INTEGER NOT NULL,
  connection_ref  TEXT,
  infra_id        TEXT,
  environment     TEXT,
  role            TEXT,
  engine          TEXT,
  host            TEXT,
  database_name   TEXT,
  sql_class       TEXT,
  fingerprint     TEXT,
  duration_ms     INTEGER,
  row_count       INTEGER,
  review_id       TEXT,
  error_code      TEXT,
  sql_text        TEXT,
  sql_params      TEXT,
  client_ip       TEXT,
  user_agent      TEXT
)
"""

INFRA_CONNECTIONS_DDL = """
CREATE TABLE IF NOT EXISTS infra_connections (
  id                  TEXT PRIMARY KEY,
  infra_id            TEXT NOT NULL UNIQUE,
  display_name        TEXT,
  engine              TEXT NOT NULL,
  resolver            TEXT NOT NULL,
  environment         TEXT NOT NULL,
  role                TEXT NOT NULL,
  auth_mode           TEXT NOT NULL,
  host                TEXT NOT NULL,
  port                INTEGER,
  database_name       TEXT NOT NULL,
  username            TEXT,
  password_ciphertext TEXT,
  catalog_json        TEXT,
  limits_json         TEXT,
  is_enabled          INTEGER NOT NULL DEFAULT 1,
  created_at          TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at          TEXT NOT NULL DEFAULT (datetime('now')),
  updated_by_admin_id TEXT
)
"""

SCHEMA_SQL = f"""
{AUDIT_EVENTS_DDL};

CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_events(ts DESC);
CREATE INDEX IF NOT EXISTS idx_audit_fingerprint ON audit_events(fingerprint);

{INFRA_CONNECTIONS_DDL};

CREATE INDEX IF NOT EXISTS idx_infra_enabled ON infra_connections(is_enabled);
"""


def _table_sql(cur: Any, table: str) -> str | None:
    cur.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = %s",
        (table,),
    )
    row = cur.fetchone()
    if not row:
        return None
    return str(row.get("sql") or "")


def _rebuild_table_without_fks(cur: Any, table: str, create_ddl: str) -> None:
    """Recreate a table if its CREATE still references dropped identity tables."""
    existing = _table_sql(cur, table)
    if not existing:
        return
    lowered = existing.lower()
    if "references" not in lowered and "users" not in lowered and "admin_accounts" not in lowered:
        return
    tmp = f"{table}__nofk"
    cur.execute(f"DROP TABLE IF EXISTS {tmp}")
    cur.execute(create_ddl.replace(f"CREATE TABLE IF NOT EXISTS {table}", f"CREATE TABLE {tmp}"))
    cur.execute(f"INSERT INTO {tmp} SELECT * FROM {table}")
    cur.execute(f"DROP TABLE {table}")
    cur.execute(f"ALTER TABLE {tmp} RENAME TO {table}")
    logger.info("rebuilt %s without identity FKs", table)


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    if value is None:
        return datetime.now(timezone.utc)
    text = str(value).replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        try:
            return datetime.strptime(str(value), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except ValueError:
            return datetime.now(timezone.utc)


class AuthDatabase:
    def __init__(self, settings: AuthSettingsLocal | None = None) -> None:
        self._settings = settings or load_auth_settings()

    @property
    def settings(self) -> AuthSettingsLocal:
        return self._settings

    def connect(self) -> SqliteConnection:
        return SqliteConnection(self._settings.sqlite_file)

    def migrate_control_db(self) -> None:
        """Idempotent create/migrate for SQLite control-plane DB."""
        with self.connect() as conn:
            with conn.cursor() as cur:
                for stmt in SCHEMA_SQL.split(";"):
                    piece = stmt.strip()
                    if piece:
                        cur.execute(piece)
                # Drop identity tables and rebuild children that still FK them.
                cur.execute("PRAGMA foreign_keys = OFF")
                for obsolete in ("auth_settings", "admin_accounts", "users"):
                    cur.execute(f"DROP TABLE IF EXISTS {obsolete}")
                _rebuild_table_without_fks(cur, "audit_events", AUDIT_EVENTS_DDL)
                _rebuild_table_without_fks(cur, "infra_connections", INFRA_CONNECTIONS_DDL)
                # Re-create indexes after possible rebuild.
                cur.execute(
                    "CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_events(ts DESC)"
                )
                cur.execute(
                    "CREATE INDEX IF NOT EXISTS idx_audit_fingerprint ON audit_events(fingerprint)"
                )
                cur.execute(
                    "CREATE INDEX IF NOT EXISTS idx_infra_enabled ON infra_connections(is_enabled)"
                )
                cur.execute(
                    "UPDATE audit_events SET user_email = %s, user_id = NULL "
                    "WHERE user_email IS NULL OR user_email <> %s OR user_id IS NOT NULL",
                    ("user", "user"),
                )
                cur.execute("PRAGMA foreign_keys = ON")
            conn.commit()
        logger.info(
            "schema migrate ok sqlite=%s (control-plane tables ready)",
            self._settings.sqlite_file,
        )

    def init_schema(self) -> None:
        self.migrate_control_db()

    def insert_audit_event(self, event: dict[str, Any]) -> uuid.UUID:
        event_id = uuid.uuid4()
        sql_params = event.get("sql_params")
        if sql_params is not None and not isinstance(sql_params, str):
            sql_params = json.dumps(sql_params)
        ts = event.get("ts")
        if isinstance(ts, datetime):
            ts = _iso(ts)
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO audit_events (
                      id, ts, user_id, user_email, action, ok,
                      connection_ref, infra_id, environment, role, engine, host,
                      database_name, sql_class, fingerprint, duration_ms, row_count,
                      review_id, error_code, sql_text, sql_params, client_ip, user_agent
                    ) VALUES (
                      %s, COALESCE(%s, datetime('now')), %s, %s, %s, %s,
                      %s, %s, %s, %s, %s, %s,
                      %s, %s, %s, %s, %s,
                      %s, %s, %s, %s, %s, %s
                    )
                    """,
                    (
                        str(event_id),
                        ts,
                        None,
                        "user",
                        event["action"],
                        1 if event.get("ok", False) else 0,
                        event.get("connection_ref"),
                        event.get("infra_id"),
                        event.get("environment"),
                        event.get("role"),
                        event.get("engine"),
                        event.get("host"),
                        event.get("database_name") or event.get("database"),
                        event.get("sql_class"),
                        event.get("fingerprint"),
                        event.get("duration_ms"),
                        event.get("row_count"),
                        event.get("review_id"),
                        event.get("error_code"),
                        event.get("sql_text"),
                        sql_params,
                        event.get("client_ip"),
                        event.get("user_agent"),
                    ),
                )
            conn.commit()
        return event_id

    def get_audit_by_id(self, event_id: uuid.UUID | str) -> dict[str, Any] | None:
        eid = str(uuid.UUID(str(event_id)))
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, ts, user_id, user_email, action, ok, connection_ref, infra_id,
                           environment, role, engine, host, database_name, sql_class, fingerprint,
                           duration_ms, row_count, review_id, error_code,
                           sql_text, sql_params, client_ip, user_agent
                    FROM audit_events WHERE id = %s
                    """,
                    (eid,),
                )
                row = cur.fetchone()
        return _audit_row_to_dict(row, include_sql=True) if row else None

    def search_audit(
        self,
        *,
        fingerprint: str | None = None,
        infra_id: str | None = None,
        action: str | None = None,
        limit: int = 50,
        offset: int = 0,
        include_sql: bool = False,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        where, params = _audit_where(
            fingerprint=fingerprint,
            infra_id=infra_id,
            action=action,
        )
        sql_cols = (
            ", sql_text, sql_params, client_ip, user_agent"
            if include_sql
            else ", client_ip, substr(sql_text, 1, 120) AS sql_preview"
        )
        sql = f"""
            SELECT id, ts, user_id, user_email, action, ok, connection_ref, infra_id,
                   environment, role, engine, host, database_name, sql_class, fingerprint,
                   duration_ms, row_count, review_id, error_code
                   {sql_cols}
            FROM audit_events
            {where}
            ORDER BY ts DESC
            LIMIT %s OFFSET %s
        """
        params.extend([limit, offset])
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
        return [_audit_row_to_dict(row, include_sql=include_sql) for row in rows]

    def count_audit(
        self,
        *,
        fingerprint: str | None = None,
        infra_id: str | None = None,
        action: str | None = None,
    ) -> int:
        where, params = _audit_where(
            fingerprint=fingerprint,
            infra_id=infra_id,
            action=action,
        )
        sql = f"SELECT COUNT(*) AS n FROM audit_events{where}"
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                row = cur.fetchone()
        return int(row["n"]) if row else 0


def _audit_where(
    *,
    fingerprint: str | None = None,
    infra_id: str | None = None,
    action: str | None = None,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if fingerprint:
        clauses.append("fingerprint = %s")
        params.append(fingerprint)
    if infra_id:
        clauses.append("infra_id = %s")
        params.append(infra_id)
    if action:
        clauses.append("action = %s")
        params.append(action)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


def _audit_row_to_dict(row: dict[str, Any], *, include_sql: bool) -> dict[str, Any]:
    item = dict(row)
    if item.get("id") is not None:
        item["id"] = str(item["id"])
    if item.get("user_id") is not None:
        item["user_id"] = str(item["user_id"])
    if item.get("ts") is not None:
        item["ts"] = _parse_dt(item["ts"]).isoformat()
    item["ok"] = bool(item.get("ok"))
    item["user_email"] = "user"
    if item.get("sql_params") and isinstance(item["sql_params"], str):
        try:
            item["sql_params"] = json.loads(item["sql_params"])
        except json.JSONDecodeError:
            pass
    if not include_sql:
        item.pop("sql_text", None)
        item.pop("sql_params", None)
    return item
