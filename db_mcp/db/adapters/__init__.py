from db_mcp.db.adapters.base import AdapterResult, DatabaseAdapter
from db_mcp.db.adapters.mysql import MySQLAdapter
from db_mcp.db.adapters.postgres import PostgresAdapter
from db_mcp.db.adapters.sqlserver import SQLServerAdapter
from db_mcp.models import ResolvedConnection

def adapter_for(resolved: ResolvedConnection) -> DatabaseAdapter:
    if resolved.engine == 'mysql':
        return MySQLAdapter()
    if resolved.engine == 'postgres':
        return PostgresAdapter()
    if resolved.engine == 'sqlserver':
        return SQLServerAdapter()
    raise ValueError(f'Unsupported engine: {resolved.engine}')
