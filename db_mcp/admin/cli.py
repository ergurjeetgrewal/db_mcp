from __future__ import annotations

import argparse
import os
import sys
import webbrowser
from pathlib import Path

from dotenv import load_dotenv

from db_mcp.admin.env_setup import (
    admin_ui_url,
    ensure_env_file,
    persist_admin_url,
    read_admin_url,
)
from db_mcp.admin.ide_mcp import (
    SUPPORTED_IDES,
    IdeName,
    register_ide_mcp,
    register_ides,
)
from db_mcp.admin.infra_store import InfraStore
from db_mcp.admin.seed import default_seed_path, seed_infras
from db_mcp.auth.crypto import generate_creds_key
from db_mcp.auth.db import AuthDatabase
from db_mcp.auth.settings import load_auth_settings, load_dotenv_auth
from db_mcp.paths import data_home, ensure_data_home, example_seed_path


def _print_admin_url_block(
    *,
    host: str,
    port: str | int,
    admin_url_path: str | None = None,
    note: str | None = None,
    persist: bool = False,
) -> None:
    # Default: do not overwrite runtime discovery (admin.url from a live server).
    if persist:
        path = persist_admin_url(host, port, overwrite=True)
        admin_url_path = admin_url_path or str(path)
        url = admin_ui_url(host, port)
    else:
        info = read_admin_url()
        url = info["url"] if info.get("url") else admin_ui_url(host, port)
        admin_url_path = admin_url_path or info.get("path")
    print("")
    print("Admin UI")
    print(f"  {url}")
    if note:
        print(f"  {note}")
    if admin_url_path:
        print(f"  saved: {admin_url_path}")
    print("  later: multi-dbs-mcp-admin admin-url [--open]")
    print("         npx -y multi-dbs-mcp admin-url [--open]")
    print("")


def _parse_ides(raw: str) -> list[IdeName]:
    value = (raw or "cursor").strip().lower()
    if value in ("all", "*"):
        return list(SUPPORTED_IDES)
    parts = [p.strip() for p in value.split(",") if p.strip()]
    out: list[IdeName] = []
    for part in parts:
        if part not in SUPPORTED_IDES:
            raise SystemExit(
                f"Unknown IDE '{part}'. Choose: {', '.join(SUPPORTED_IDES)}, or all"
            )
        out.append(part)  # type: ignore[arg-type]
    if not out:
        raise SystemExit("Pass at least one --ide value")
    return out


def _run_init(*, ide: str, seed: Path | None, preferred_port: int | None) -> int:
    """One-shot: data home, .env+key+port, schema, optional seed, IDE MCP registration."""
    home = ensure_data_home()
    status = ensure_env_file(
        project_root=home,
        preferred_port=preferred_port,
        allocate_port=True,
    )
    print(
        f"OK: data home={status['data_home']}\n"
        f"    .env path={status['path']} created={status['created']} "
        f"key_generated={status['key_generated']}\n"
        f"    Admin bind={status['host']}:{status['port']}"
        + (
            " (preferred port was busy — allocated a free one)"
            if status.get("port_reallocated") == "true"
            else ""
        )
    )

    load_dotenv(home / ".env", override=True)
    os.environ.setdefault("DB_MCP_HOME", str(home))
    settings = load_auth_settings()
    settings.require_creds_key()
    db = AuthDatabase(settings)
    db.init_schema()
    print(f"OK: schema ready at {settings.sqlite_file}")

    if seed is not None:
        seeded = seed_infras(auth_db=db, settings=settings, seed_path=seed)
        print(f"OK: seeded {len(seeded)} infra(s) from {seed}")
        for infra_id in seeded:
            print(f"  - {infra_id}")
    else:
        print(
            "OK: no infras seeded (add them in Admin UI, or: "
            f"multi-dbs-mcp-admin seed-infras --config {example_seed_path()})"
        )

    ides = _parse_ides(ide)
    results = register_ides(ides, project_root=home)
    for mcp in results:
        print(f"OK: registered {mcp['ide']} → {mcp['path']} (server={mcp['server']})")
        if mcp.get("removed_legacy"):
            print(f"    removed legacy entries: {mcp['removed_legacy']}")

    port = status["port"]
    host = status["host"]
    print("OK: init complete")
    print("    1) Reload MCP / restart the IDE agent panel (starts Admin)")
    print("    2) Open the Admin URL below and add credentials under Infras")
    _print_admin_url_block(
        host=host,
        port=port,
        admin_url_path=status.get("admin_url_path"),
        note="Admin is served by the MCP process after reload (not during init).",
    )
    return 0


def _run_bootstrap() -> int:
    """Deprecated alias for `init --ide cursor` (kept for older docs/scripts)."""
    print("NOTE: `bootstrap` is deprecated; use `multi-dbs-mcp init --ide cursor`")
    return _run_init(ide="cursor", seed=None, preferred_port=None)


def main(argv: list[str] | None = None) -> int:
    load_dotenv_auth()
    parser = argparse.ArgumentParser(
        prog="multi-dbs-mcp-admin",
        description="multi-dbs-mcp admin: local control plane, encrypted credentials, IDE MCP install",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    init_p = sub.add_parser(
        "init",
        help="One-shot setup: .env+key+port, SQLite, register MCP in your IDE(s)",
    )
    init_p.add_argument(
        "--ide",
        default="cursor",
        help="IDE to configure: cursor, claude, vscode, all (or comma-separated). Default: cursor",
    )
    init_p.add_argument(
        "--port",
        type=int,
        default=None,
        help="Preferred Admin UI port (default 8000; auto-picks a free port if busy)",
    )
    init_p.add_argument(
        "--seed",
        default=None,
        help="Optional YAML to seed infra shells (see examples/infras.seed.example.yaml)",
    )

    sub.add_parser(
        "bootstrap",
        help="Deprecated alias for: init --ide cursor",
    )
    sub.add_parser(
        "ensure-env",
        help="Create .env if missing; generate DB_MCP_CREDS_KEY when blank (never overwrite)",
    )
    url_p = sub.add_parser(
        "admin-url",
        help="Print the final Admin UI URL (from admin.url / .env) and whether it is up",
    )
    url_p.add_argument(
        "--open",
        action="store_true",
        help="Open the Admin URL in your default browser",
    )
    reg = sub.add_parser(
        "register-mcp",
        help="Upsert multi-dbs-mcp into an IDE user MCP config",
    )
    reg.add_argument(
        "--ide",
        default="cursor",
        help="cursor, claude, vscode, or all",
    )
    sub.add_parser(
        "register-cursor-mcp",
        help="Deprecated alias for: register-mcp --ide cursor",
    )
    sub.add_parser("init-db", help="Ensure SQLite control-plane schema")
    sub.add_parser("list-infras", help="List infra_connections (no passwords)")
    sub.add_parser("gen-creds-key", help="Print a new DB_MCP_CREDS_KEY value")

    seed = sub.add_parser(
        "seed-infras",
        help="Upsert infra shells from a YAML file (no usernames/passwords)",
    )
    seed.add_argument(
        "--config",
        default=None,
        help=f"Seed YAML path (default: {default_seed_path()})",
    )

    args = parser.parse_args(argv)

    try:
        if args.cmd == "init":
            seed_path = Path(args.seed) if args.seed else None
            return _run_init(ide=args.ide, seed=seed_path, preferred_port=args.port)
        if args.cmd == "bootstrap":
            return _run_bootstrap()
        if args.cmd == "ensure-env":
            status = ensure_env_file(project_root=ensure_data_home())
            print(
                f"OK: .env ready path={status['path']} "
                f"created={status['created']} key_generated={status['key_generated']} "
                f"port={status['port']}"
            )
            _print_admin_url_block(
                host=status["host"],
                port=status["port"],
                admin_url_path=status.get("admin_url_path"),
            )
            return 0
        if args.cmd == "admin-url":
            info = read_admin_url(project_root=data_home())
            up = info["reachable"] == "true"
            print(info["url"])
            print(
                f"status={'up' if up else 'down'} "
                f"source={info['source']} port={info['port']}"
            )
            if not up:
                print(
                    "hint: reload MCP in your IDE so the Admin sidecar starts, "
                    "then re-run admin-url",
                    file=sys.stderr,
                )
            if args.open:
                webbrowser.open(info["url"])
                print("opened in browser")
            return 0 if up else 2
        if args.cmd == "register-mcp":
            home = data_home()
            results = register_ides(_parse_ides(args.ide), project_root=home)
            for mcp in results:
                print(f"OK: wrote {mcp['ide']} → {mcp['path']}")
                print(f"    server={mcp['server']} command={mcp['command']}")
                if mcp.get("removed_legacy"):
                    print(f"    removed legacy: {mcp['removed_legacy']}")
            info = read_admin_url(project_root=home)
            _print_admin_url_block(host=info["host"], port=info["port"])
            return 0
        if args.cmd == "register-cursor-mcp":
            mcp = register_ide_mcp("cursor", project_root=data_home())
            print(f"OK: wrote {mcp['path']}")
            print(f"    server={mcp['server']} command={mcp['command']}")
            info = read_admin_url()
            _print_admin_url_block(host=info["host"], port=info["port"])
            return 0
        if args.cmd == "gen-creds-key":
            print(generate_creds_key())
            return 0

        settings = load_auth_settings()
        db = AuthDatabase(settings)

        if args.cmd == "init-db":
            db.init_schema()
            print(f"OK: schema ready at {settings.sqlite_file}")
            return 0
        if args.cmd == "list-infras":
            db.init_schema()
            store = InfraStore(db, settings)
            rows = store.list_rows()
            if not rows:
                print("(no infra_connections)")
                return 0
            for r in rows:
                user = f"user={r.username}" if r.username else "user=—"
                pwd = "password=set" if r.password_set else "password=none"
                en = "on" if r.is_enabled else "off"
                print(
                    f"{r.infra_id}\t{r.engine}/{r.resolver}\t{r.role}\t"
                    f"{r.host}/{r.database_name}\t{user}\t{pwd}\t{en}"
                )
            return 0
        if args.cmd == "seed-infras":
            db.init_schema()
            path = Path(args.config) if args.config else default_seed_path()
            seeded = seed_infras(
                auth_db=db,
                settings=settings,
                seed_path=path,
            )
            print(f"OK: seeded {len(seeded)} infra(s) from {path}")
            for infra_id in seeded:
                print(f"  - {infra_id}")
            return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
