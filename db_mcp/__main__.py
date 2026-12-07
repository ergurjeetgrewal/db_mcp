"""python -m db_mcp … — dispatches admin subcommands or starts the MCP server."""

from __future__ import annotations

import sys

_ADMIN_COMMANDS = {
    "init",
    "bootstrap",
    "ensure-env",
    "admin-url",
    "register-mcp",
    "register-cursor-mcp",
    "init-db",
    "list-infras",
    "gen-creds-key",
    "seed-infras",
    "admin",
}


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in _ADMIN_COMMANDS:
        from db_mcp.admin.cli import main as admin_main

        # `multi-dbs-mcp admin init` → strip the admin alias
        if args[0] == "admin":
            raise SystemExit(admin_main(args[1:]))
        raise SystemExit(admin_main(args))

    from db_mcp.server import main as server_main

    server_main(args)


if __name__ == "__main__":
    main()
