"""Back-compat re-exports — prefer db_mcp.admin.ide_mcp."""

from db_mcp.admin.ide_mcp import (  # noqa: F401
    build_mcp_entry as build_db_mcp_entry,
    register_user_mcp,
    user_mcp_path,
)
