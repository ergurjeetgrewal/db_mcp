"""Seed infra shells from a user-supplied YAML (hosts/databases only — no passwords)."""

from __future__ import annotations

import logging
from pathlib import Path

import yaml

from db_mcp.admin.infra_store import InfraStore
from db_mcp.auth.db import AuthDatabase
from db_mcp.auth.settings import AuthSettingsLocal
from db_mcp.config.loader import ConfigError
from db_mcp.paths import example_seed_path

logger = logging.getLogger("db_mcp.admin.seed")


def default_seed_path() -> Path:
    """Example seed path for docs / optional `seed-infras` without --config."""
    return example_seed_path()


def seed_infras(
    *,
    auth_db: AuthDatabase,
    settings: AuthSettingsLocal,
    seed_path: Path | None = None,
    overwrite_hosts: bool = True,
) -> list[str]:
    """
    Upsert infra rows from the seed YAML without usernames/passwords.

    Existing passwords/usernames are preserved (never cleared by seed).
    Host/database/catalog metadata is refreshed when overwrite_hosts is True.
    """
    path = seed_path or default_seed_path()
    if not path.is_file():
        raise ConfigError(
            f"Seed file not found: {path}. "
            "Copy examples/infras.seed.example.yaml and pass --config, "
            "or add infras in the Admin UI."
        )

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ConfigError("Seed root must be a mapping")
    infras_raw = raw.get("infras") or {}
    if not isinstance(infras_raw, dict) or not infras_raw:
        raise ConfigError(f"No infras: block in {path}")

    store = InfraStore(auth_db, settings)
    seeded: list[str] = []
    for infra_id, entry in infras_raw.items():
        if not isinstance(entry, dict):
            raise ConfigError(f"Infra '{infra_id}' must be a mapping")
        existing = store.get_by_infra_id(str(infra_id))
        engine = str(entry.get("engine") or (existing.engine if existing else "")).lower()
        resolver = str(entry.get("resolver") or (existing.resolver if existing else "")).lower()
        role = str(entry.get("role") or (existing.role if existing else "read")).lower()
        auth_mode = str(entry.get("auth") or (existing.auth_mode if existing else "password")).lower()
        host = str(entry.get("host") or "").strip()
        database = str(entry.get("database") or entry.get("database_name") or "").strip()
        port = entry.get("port")
        catalog = entry.get("catalog")
        if existing and not overwrite_hosts:
            host = existing.host
            database = existing.database_name
            port = existing.port
            catalog = existing.catalog_json
        if not host or not database:
            raise ConfigError(f"Infra '{infra_id}' needs host and database in seed")

        username = existing.username if existing else None
        keep_password = True

        store.upsert(
            infra_id=str(infra_id),
            engine=engine,
            resolver=resolver,
            environment=str(
                entry.get("environment")
                or (existing.environment if existing else "dev")
            ),
            role=role,
            auth_mode=auth_mode,
            host=host,
            database_name=database,
            port=int(port) if port is not None else None,
            username=username,
            password=None,
            display_name=str(entry.get("display_name") or infra_id),
            catalog=catalog if isinstance(catalog, dict) else None,
            limits=None,
            is_enabled=True,
            keep_password_if_blank=keep_password,
            allow_incomplete_credentials=True,
        )
        seeded.append(str(infra_id))
        logger.info("seeded infra_id=%s (credentials left for local user)", infra_id)
    return seeded
