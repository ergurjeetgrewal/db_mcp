from db_mcp.resolve.catalog import lookup_catalog_targets, resolve_catalog
from db_mcp.resolve.direct import resolve_direct
from db_mcp.resolve.refs import ConnectionRefStore
from db_mcp.models import Infra, ResolvedConnection
from db_mcp.config import ConfigError

def resolve_infra(infra: Infra, *, target_id=None, use_ro_server: bool = True, database_override: str | None = None) -> ResolvedConnection:
    if infra.resolver == 'direct':
        return resolve_direct(infra, database_override=database_override)
    if infra.resolver == 'catalog':
        if target_id is None or target_id == '':
            raise ConfigError(f"Infra '{infra.id}' is catalog resolver; target_id is required")
        return resolve_catalog(infra, target_id=target_id, use_ro_server=use_ro_server)
    raise ConfigError(f"Unknown resolver '{infra.resolver}' for infra '{infra.id}'")
