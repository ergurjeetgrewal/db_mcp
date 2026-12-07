from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Literal
Engine = Literal['mysql', 'postgres', 'sqlserver']
ResolverKind = Literal['direct', 'catalog']
AuthMode = Literal['password', 'windows']
Role = Literal['read', 'write']

@dataclass(frozen=True)
class Limits:
    timeout_ms: int = 1800000
    max_rows: int = 100
    server_max_rows: int = 1000
    port: int | None = None

@dataclass(frozen=True)
class CatalogConfig:
    table: str
    id_column: str
    name_column: str
    server_column: str
    database_column: str
    port_column: str | None = None
    ro_server_column: str | None = None
    deleted_column: str | None = None
    active_column: str | None = None
    forbid_columns: tuple[str, ...] = ()
    tenant_auth: str = 'same_as_catalog'

@dataclass(frozen=True)
class Infra:
    id: str
    engine: Engine
    resolver: ResolverKind
    environment: str
    role: Role
    auth: AuthMode
    host: str
    database: str
    user: str | None
    password: str | None
    limits: Limits = field(default_factory=Limits)
    catalog: CatalogConfig | None = None
    host_env: str = ''
    user_env: str = ''
    password_env: str = ''
    database_env: str = ''

    def public_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {'id': self.id, 'engine': self.engine, 'resolver': self.resolver, 'environment': self.environment, 'role': self.role, 'auth': self.auth, 'catalog_host': self.host, 'catalog_database': self.database if self.resolver == 'catalog' else None, 'default_database': self.database if self.resolver == 'direct' else None, 'defaults': {'timeout_ms': self.limits.timeout_ms, 'max_rows': self.limits.max_rows, 'server_max_rows': self.limits.server_max_rows, 'port': self.limits.port}}
        if self.catalog:
            data['catalog'] = {'table': self.catalog.table, 'id_column': self.catalog.id_column, 'name_column': self.catalog.name_column, 'forbid_columns': list(self.catalog.forbid_columns)}
        return data

@dataclass
class ResolvedConnection:
    infra_id: str
    engine: Engine
    host: str
    port: int
    database: str
    auth: AuthMode
    user: str | None
    password: str | None
    role: Role
    environment: str
    target_id: str | None = None
    target_name: str | None = None
    used_ro_server: bool = False
    limits: Limits = field(default_factory=Limits)

    def public_dict(self, connection_ref: str | None=None) -> dict[str, Any]:
        out: dict[str, Any] = {'infra_id': self.infra_id, 'engine': self.engine, 'host': self.host, 'port': self.port, 'database': self.database, 'auth': self.auth, 'role': self.role, 'environment': self.environment, 'target_id': self.target_id, 'target_name': self.target_name, 'used_ro_server': self.used_ro_server}
        if connection_ref:
            out['connection_ref'] = connection_ref
        return out

    def secret_values(self) -> tuple[str, ...]:
        return tuple((v for v in (self.password,) if v))
