from __future__ import annotations
from db_mcp.config import ConfigError
from db_mcp.safety.hygiene import validate_database_name, validate_host
from db_mcp.models import Infra, ResolvedConnection

def resolve_direct(infra: Infra, *, database_override: str | None=None) -> ResolvedConnection:
    host = validate_host(infra.host)
    database = validate_database_name(database_override or infra.database)
    port = infra.limits.port or 3306
    if infra.engine == 'postgres':
        port = infra.limits.port or 5432
    elif infra.engine == 'sqlserver':
        port = infra.limits.port or 1433
    if infra.auth == 'password' and (not infra.user or infra.password is None):
        raise ConfigError(f"Infra '{infra.id}' missing password credentials")
    return ResolvedConnection(infra_id=infra.id, engine=infra.engine, host=host, port=int(port), database=database, auth=infra.auth, user=infra.user, password=infra.password, role=infra.role, environment=infra.environment, limits=infra.limits)
