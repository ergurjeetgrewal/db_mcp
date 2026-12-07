from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, cast

from db_mcp.auth.crypto import decrypt_secret, encrypt_secret
from db_mcp.auth.db import AuthDatabase
from db_mcp.auth.settings import AuthSettingsLocal, load_auth_settings
from db_mcp.config.loader import ConfigError, _merge_limits, _parse_catalog
from db_mcp.models import AuthMode, Engine, Infra, Limits, ResolverKind, Role

logger = logging.getLogger("db_mcp.admin.infra_store")


@dataclass(frozen=True)
class InfraRow:
    id: uuid.UUID
    infra_id: str
    display_name: str | None
    engine: str
    resolver: str
    environment: str
    role: str
    auth_mode: str
    host: str
    port: int | None
    database_name: str
    username: str | None
    password_set: bool
    catalog_json: dict[str, Any] | None
    limits_json: dict[str, Any] | None
    is_enabled: bool
    created_at: datetime
    updated_at: datetime

    def public_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "infra_id": self.infra_id,
            "display_name": self.display_name,
            "engine": self.engine,
            "resolver": self.resolver,
            "environment": self.environment,
            "role": self.role,
            "auth_mode": self.auth_mode,
            "host": self.host,
            "port": self.port,
            "database_name": self.database_name,
            "username": self.username,
            "password_set": self.password_set,
            "catalog": self.catalog_json,
            "limits": self.limits_json,
            "is_enabled": self.is_enabled,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class InfraStore:
    def __init__(
        self,
        auth_db: AuthDatabase | None = None,
        settings: AuthSettingsLocal | None = None,
    ) -> None:
        self._auth_db = auth_db or AuthDatabase(settings)
        self._settings = settings or self._auth_db.settings

    def list_rows(self, *, enabled_only: bool = False) -> list[InfraRow]:
        sql = """
            SELECT id, infra_id, display_name, engine, resolver, environment, role, auth_mode,
                   host, port, database_name, username, password_ciphertext, catalog_json,
                   limits_json, is_enabled, created_at, updated_at
            FROM infra_connections
        """
        if enabled_only:
            sql += " WHERE is_enabled = TRUE"
        sql += " ORDER BY infra_id"
        with self._auth_db.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                rows = cur.fetchall()
        return [_row_from_db(r) for r in rows]

    def get_by_infra_id(self, infra_id: str) -> InfraRow | None:
        with self._auth_db.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, infra_id, display_name, engine, resolver, environment, role, auth_mode,
                           host, port, database_name, username, password_ciphertext, catalog_json,
                           limits_json, is_enabled, created_at, updated_at
                    FROM infra_connections WHERE infra_id = %s
                    """,
                    (infra_id,),
                )
                row = cur.fetchone()
        return _row_from_db(row) if row else None

    def get_by_id(self, row_id: uuid.UUID | str) -> InfraRow | None:
        uid = str(uuid.UUID(str(row_id)))
        with self._auth_db.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, infra_id, display_name, engine, resolver, environment, role, auth_mode,
                           host, port, database_name, username, password_ciphertext, catalog_json,
                           limits_json, is_enabled, created_at, updated_at
                    FROM infra_connections WHERE id = %s
                    """,
                    (uid,),
                )
                row = cur.fetchone()
        return _row_from_db(row) if row else None

    def upsert(
        self,
        *,
        infra_id: str,
        engine: str,
        resolver: str,
        environment: str,
        role: str,
        auth_mode: str,
        host: str,
        database_name: str,
        port: int | None = None,
        username: str | None = None,
        password: str | None = None,
        display_name: str | None = None,
        catalog: dict[str, Any] | None = None,
        limits: dict[str, Any] | None = None,
        is_enabled: bool = True,
        updated_by_admin_id: uuid.UUID | None = None,
        keep_password_if_blank: bool = True,
        allow_incomplete_credentials: bool = False,
    ) -> InfraRow:
        infra_id = infra_id.strip()
        if not infra_id:
            raise ValueError("infra_id required")
        engine = engine.lower().strip()
        resolver = resolver.lower().strip()
        role = role.lower().strip()
        auth_mode = auth_mode.lower().strip()
        if engine not in ("mysql", "postgres", "sqlserver"):
            raise ValueError("engine must be mysql|postgres|sqlserver")
        if resolver not in ("direct", "catalog"):
            raise ValueError("resolver must be direct|catalog")
        if role not in ("read", "write"):
            raise ValueError("role must be read|write")
        if auth_mode not in ("password", "windows"):
            raise ValueError("auth_mode must be password|windows")
        if not host or not database_name:
            raise ValueError("host and database_name required")
        if auth_mode == "password" and not username and not allow_incomplete_credentials:
            raise ValueError("username required for auth_mode=password")

        existing = self.get_by_infra_id(infra_id)
        ciphertext: str | None = None
        if password:
            self._settings.require_creds_key()
            ciphertext = encrypt_secret(password, self._settings.creds_key)
        elif existing and keep_password_if_blank:
            # fetch ciphertext from DB
            with self._auth_db.connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT password_ciphertext FROM infra_connections WHERE infra_id = %s",
                        (infra_id,),
                    )
                    r = cur.fetchone()
                    ciphertext = r["password_ciphertext"] if r else None
        elif (
            auth_mode == "password"
            and not existing
            and not allow_incomplete_credentials
        ):
            raise ValueError("password required for new password auth infra")

        now = datetime.now(timezone.utc)
        catalog_json = json.dumps(catalog) if catalog is not None else None
        limits_json = json.dumps(limits) if limits is not None else None
        row_id = existing.id if existing else uuid.uuid4()
        created_at = existing.created_at if existing else now
        if isinstance(created_at, datetime):
            created_at_s = created_at.isoformat()
        else:
            created_at_s = str(created_at)
        admin_id_s = str(updated_by_admin_id) if updated_by_admin_id else None

        with self._auth_db.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO infra_connections (
                      id, infra_id, display_name, engine, resolver, environment, role, auth_mode,
                      host, port, database_name, username, password_ciphertext, catalog_json,
                      limits_json, is_enabled, created_at, updated_at, updated_by_admin_id
                    ) VALUES (
                      %s, %s, %s, %s, %s, %s, %s, %s,
                      %s, %s, %s, %s, %s, %s,
                      %s, %s, %s, %s, %s
                    )
                    ON CONFLICT (infra_id) DO UPDATE SET
                      display_name = EXCLUDED.display_name,
                      engine = EXCLUDED.engine,
                      resolver = EXCLUDED.resolver,
                      environment = EXCLUDED.environment,
                      role = EXCLUDED.role,
                      auth_mode = EXCLUDED.auth_mode,
                      host = EXCLUDED.host,
                      port = EXCLUDED.port,
                      database_name = EXCLUDED.database_name,
                      username = EXCLUDED.username,
                      password_ciphertext = COALESCE(EXCLUDED.password_ciphertext, infra_connections.password_ciphertext),
                      catalog_json = EXCLUDED.catalog_json,
                      limits_json = EXCLUDED.limits_json,
                      is_enabled = EXCLUDED.is_enabled,
                      updated_at = EXCLUDED.updated_at,
                      updated_by_admin_id = EXCLUDED.updated_by_admin_id
                    RETURNING id, infra_id, display_name, engine, resolver, environment, role, auth_mode,
                              host, port, database_name, username, password_ciphertext, catalog_json,
                              limits_json, is_enabled, created_at, updated_at
                    """,
                    (
                        str(row_id),
                        infra_id,
                        display_name,
                        engine,
                        resolver,
                        environment,
                        role,
                        auth_mode,
                        host,
                        port,
                        database_name,
                        username,
                        ciphertext,
                        catalog_json,
                        limits_json,
                        1 if is_enabled else 0,
                        created_at_s,
                        now.isoformat(),
                        admin_id_s,
                    ),
                )
                row = cur.fetchone()
            conn.commit()
        assert row is not None
        return _row_from_db(row)

    def set_enabled(
        self, infra_id: str, enabled: bool, *, updated_by_admin_id: uuid.UUID | None = None
    ) -> InfraRow:
        with self._auth_db.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE infra_connections
                    SET is_enabled = %s, updated_at = datetime('now'), updated_by_admin_id = %s
                    WHERE infra_id = %s
                    RETURNING id, infra_id, display_name, engine, resolver, environment, role, auth_mode,
                              host, port, database_name, username, password_ciphertext, catalog_json,
                              limits_json, is_enabled, created_at, updated_at
                    """,
                    (
                        1 if enabled else 0,
                        str(updated_by_admin_id) if updated_by_admin_id else None,
                        infra_id,
                    ),
                )
                row = cur.fetchone()
            conn.commit()
        if row is None:
            raise ValueError(f"Unknown infra_id: {infra_id}")
        return _row_from_db(row)

    def load_infras(self, *, global_defaults: dict[str, Any] | None = None) -> dict[str, Infra]:
        """Decrypt enabled rows into runtime Infra objects."""
        global_defaults = global_defaults or {}
        out: dict[str, Infra] = {}
        with self._auth_db.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT infra_id, engine, resolver, environment, role, auth_mode,
                           host, port, database_name, username, password_ciphertext,
                           catalog_json, limits_json
                    FROM infra_connections WHERE is_enabled = TRUE
                    """
                )
                rows = cur.fetchall()
        if any(r.get("password_ciphertext") for r in rows):
            self._settings.require_creds_key()
        for row in rows:
            password: str | None = None
            if row["password_ciphertext"]:
                try:
                    password = decrypt_secret(row["password_ciphertext"], self._settings.creds_key)
                except ValueError as exc:
                    raise ConfigError(
                        f"Failed to decrypt password for infra_id={row['infra_id']}. "
                        "Wrong DB_MCP_CREDS_KEY, or row encrypted with an old key "
                        "(re-save password in Admin UI, or delete the row)."
                    ) from exc
            catalog_raw = row["catalog_json"]
            if isinstance(catalog_raw, str):
                catalog_raw = json.loads(catalog_raw)
            catalog = _parse_catalog(catalog_raw) if catalog_raw else None
            limits_raw = row["limits_json"]
            if isinstance(limits_raw, str):
                limits_raw = json.loads(limits_raw)
            limits = _merge_limits(global_defaults, limits_raw, str(row["engine"]))
            if row["port"] is not None:
                limits = Limits(
                    timeout_ms=limits.timeout_ms,
                    max_rows=limits.max_rows,
                    server_max_rows=limits.server_max_rows,
                    port=int(row["port"]),
                )
            infra_id = str(row["infra_id"])
            out[infra_id] = Infra(
                id=infra_id,
                engine=cast(Engine, str(row["engine"])),
                resolver=cast(ResolverKind, str(row["resolver"])),
                environment=str(row["environment"]),
                role=cast(Role, str(row["role"])),
                auth=cast(AuthMode, str(row["auth_mode"])),
                host=str(row["host"]),
                database=str(row["database_name"]),
                user=row["username"],
                password=password,
                limits=limits,
                catalog=catalog,
            )
        if not out:
            logger.warning(
                "DB_MCP_INFRA_SOURCE=db but no enabled infra_connections rows yet. "
                "Add infras in Admin UI, or: multi-dbs-mcp-admin seed-infras --config <yaml>. "
                "MCP will start with an empty infra list."
            )
        return out


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    text = str(value or "").replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        try:
            return datetime.strptime(str(value), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except ValueError:
            return datetime.now(timezone.utc)


def _row_from_db(row: dict[str, Any]) -> InfraRow:
    catalog = row.get("catalog_json")
    if isinstance(catalog, str):
        catalog = json.loads(catalog)
    limits = row.get("limits_json")
    if isinstance(limits, str):
        limits = json.loads(limits)
    return InfraRow(
        id=row["id"] if isinstance(row["id"], uuid.UUID) else uuid.UUID(str(row["id"])),
        infra_id=str(row["infra_id"]),
        display_name=row.get("display_name"),
        engine=str(row["engine"]),
        resolver=str(row["resolver"]),
        environment=str(row["environment"]),
        role=str(row["role"]),
        auth_mode=str(row["auth_mode"]),
        host=str(row["host"]),
        port=int(row["port"]) if row.get("port") is not None else None,
        database_name=str(row["database_name"]),
        username=row.get("username"),
        password_set=bool(row.get("password_ciphertext")),
        catalog_json=catalog,
        limits_json=limits,
        is_enabled=bool(row["is_enabled"]),
        created_at=_parse_dt(row["created_at"]),
        updated_at=_parse_dt(row["updated_at"]),
    )


def load_auth_settings_for_store() -> AuthSettingsLocal:
    return load_auth_settings()
