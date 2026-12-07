from __future__ import annotations
from typing import Any
from db_mcp.db.adapters import adapter_for
from db_mcp.config import ConfigError
from db_mcp.safety.hygiene import validate_database_name, validate_host, validate_identifier
from db_mcp.models import CatalogConfig, Infra, ResolvedConnection
from db_mcp.resolve.direct import resolve_direct

def _catalog_resolved(infra: Infra) -> ResolvedConnection:
    return resolve_direct(infra)

def _quote_ident(engine: str, name: str) -> str:
    if engine == 'mysql':
        return f'`{name}`'
    if engine == 'sqlserver':
        parts = name.split('.')
        return '.'.join((f'[{p}]' for p in parts))
    return f'"{name}"'


def _active_predicate(engine: str, column_sql: str) -> str:
    """Truthiness filter that works for boolean (Postgres) and tinyint/bit (MySQL/SQL Server)."""
    if engine == 'postgres':
        return f'{column_sql} IS TRUE'
    return f'{column_sql} = 1'


def _not_deleted_predicate(engine: str, column_sql: str) -> str:
    if engine == 'postgres':
        return f'COALESCE({column_sql}, FALSE) IS NOT TRUE'
    return f'COALESCE({column_sql}, 0) = 0'

def _safe_select_columns(cat: CatalogConfig) -> list[str]:
    cols = [cat.id_column, cat.name_column, cat.server_column, cat.database_column]
    if cat.port_column:
        cols.append(cat.port_column)
    if cat.ro_server_column:
        cols.append(cat.ro_server_column)
    if cat.deleted_column:
        cols.append(cat.deleted_column)
    if cat.active_column:
        cols.append(cat.active_column)
    forbid = {c.lower() for c in cat.forbid_columns}
    forbid.update({'username', 'password', 'user', 'pass', 'pwd'})
    out: list[str] = []
    for c in cols:
        if c.lower() in forbid or 'pass' in c.lower():
            raise ConfigError(f"Catalog config tried to select forbidden column '{c}'")
        if c not in out:
            out.append(c)
    return out

def resolve_catalog(infra: Infra, *, target_id: str | int | None, use_ro_server: bool=True) -> ResolvedConnection:
    if target_id is None or str(target_id).strip() == '':
        raise ConfigError(
            f"Infra '{infra.id}' uses catalog resolver; target_id is required "
            "(numeric catalog row id)"
        )
    cat = infra.catalog
    if cat is None:
        raise ConfigError(f"Infra '{infra.id}' missing catalog config")
    tid = str(target_id).strip()
    if not tid.isdigit():
        raise ConfigError('target_id must be numeric for Stage 01 catalog lookup')
    cols = _safe_select_columns(cat)
    select_list = ', '.join((_quote_ident(infra.engine, c) for c in cols))
    table_sql = _quote_ident(infra.engine, cat.table)
    id_sql = _quote_ident(infra.engine, cat.id_column)
    where_extra = ''
    if cat.deleted_column:
        dcol = _quote_ident(infra.engine, cat.deleted_column)
        where_extra += f' AND {_not_deleted_predicate(infra.engine, dcol)}'
    if cat.active_column:
        acol = _quote_ident(infra.engine, cat.active_column)
        where_extra += f' AND {_active_predicate(infra.engine, acol)}'
    if infra.engine == 'sqlserver':
        sql = f'SELECT TOP 1 {select_list} FROM {table_sql} WHERE {id_sql} = %s{where_extra}'
        sql = sql.replace('%s', '?')
    else:
        sql = f'SELECT {select_list} FROM {table_sql} WHERE {id_sql} = %s{where_extra} LIMIT 1'
    catalog_conn = _catalog_resolved(infra)
    adapter = adapter_for(catalog_conn)
    result = adapter.fetch_all(catalog_conn, sql, timeout_ms=infra.limits.timeout_ms, params=[int(tid)], max_rows=1)
    if not result.rows:
        raise ConfigError(f"No active catalog row for infra '{infra.id}' target_id={tid}")
    row = dict(zip(result.columns, result.rows[0], strict=False))
    row_l = {str(k).lower(): v for k, v in row.items()}

    def get_col(name: str) -> Any:
        return row_l.get(name.lower())
    db_name = validate_database_name(str(get_col(cat.database_column) or ''))
    server = str(get_col(cat.server_column) or '').strip()
    used_ro = False
    if use_ro_server and cat.ro_server_column:
        ro = str(get_col(cat.ro_server_column) or '').strip()
        if ro:
            server = ro
            used_ro = True
    host = validate_host(server)
    port = infra.limits.port or (1433 if infra.engine == 'sqlserver' else 3306)
    if cat.port_column and get_col(cat.port_column) is not None:
        port = int(get_col(cat.port_column))
    target_name = str(get_col(cat.name_column) or '')
    return ResolvedConnection(infra_id=infra.id, engine=infra.engine, host=host, port=port, database=db_name, auth=infra.auth, user=infra.user, password=infra.password, role=infra.role, environment=infra.environment, target_id=tid, target_name=target_name or None, used_ro_server=used_ro, limits=infra.limits)

def lookup_catalog_targets(infra: Infra, *, query: str | None=None, target_id: str | int | None=None, limit: int=25) -> dict[str, Any]:
    cat = infra.catalog
    if cat is None:
        raise ConfigError(f"Infra '{infra.id}' is not a catalog infra")
    limit = max(1, min(int(limit), 100))
    cols = _safe_select_columns(cat)
    select_list = ', '.join((_quote_ident(infra.engine, c) for c in cols))
    table_sql = _quote_ident(infra.engine, cat.table)
    where = ['1=1']
    params: list[Any] = []
    if cat.deleted_column:
        where.append(
            _not_deleted_predicate(
                infra.engine, _quote_ident(infra.engine, cat.deleted_column)
            )
        )
    if cat.active_column:
        where.append(
            _active_predicate(
                infra.engine, _quote_ident(infra.engine, cat.active_column)
            )
        )
    if target_id is not None and str(target_id).strip() != '':
        tid = str(target_id).strip()
        if not tid.isdigit():
            raise ConfigError('target_id must be numeric')
        where.append(f"{_quote_ident(infra.engine, cat.id_column)} = {('?' if infra.engine == 'sqlserver' else '%s')}")
        params.append(int(tid))
    elif query:
        q = validate_identifier(query, field='query', max_len=64) if False else str(query).strip()
        if not q:
            raise ConfigError('query must be non-empty')
        if any((ch in q for ch in (';', "'", '"', '`', '\\'))):
            raise ConfigError('query contains forbidden characters')
        placeholder = '?' if infra.engine == 'sqlserver' else '%s'
        where.append(f'{_quote_ident(infra.engine, cat.name_column)} LIKE {placeholder}')
        params.append(f'%{q}%')
    where_sql = ' AND '.join(where)
    if infra.engine == 'sqlserver':
        sql = f'SELECT TOP {limit} {select_list} FROM {table_sql} WHERE {where_sql}'
    else:
        sql = f'SELECT {select_list} FROM {table_sql} WHERE {where_sql} LIMIT {limit}'
    catalog_conn = _catalog_resolved(infra)
    result = adapter_for(catalog_conn).fetch_all(catalog_conn, sql, timeout_ms=infra.limits.timeout_ms, params=params or None, max_rows=limit)
    forbid = {c.lower() for c in cat.forbid_columns} | {'username', 'password'}
    safe_cols = [c for c in result.columns if c.lower() not in forbid]
    idxs = [result.columns.index(c) for c in safe_cols]
    targets = []
    for row in result.rows:
        item = {safe_cols[i]: row[idxs[i]] for i in range(len(safe_cols))}
        targets.append(item)
    return {'infra_id': infra.id, 'count': len(targets), 'targets': targets}
