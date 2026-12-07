"""Create/update local .env — generate DB_MCP_CREDS_KEY when missing."""

from __future__ import annotations

import re
import socket
from pathlib import Path

from db_mcp.auth.crypto import generate_creds_key
from db_mcp.paths import data_home, ensure_data_home


def upsert_env_value(
    key: str,
    value: str,
    *,
    project_root: Path | None = None,
) -> Path:
    """Set or replace KEY=value in data-home `.env` (creates file if needed)."""
    root = project_root or data_home()
    env_path = root / ".env"
    if not env_path.is_file():
        ensure_env_file(project_root=root)
    text = env_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    key_re = re.compile(rf"^(\s*{re.escape(key)}\s*=\s*)(.*)$")
    found = False
    out: list[str] = []
    for line in lines:
        m = key_re.match(line)
        if m:
            found = True
            out.append(f"{m.group(1)}{value}")
            continue
        out.append(line)
    if not found:
        out.append(f"{key}={value}")
    new_text = "\n".join(out)
    if not new_text.endswith("\n"):
        new_text += "\n"
    env_path.write_text(new_text, encoding="utf-8")
    return env_path


def port_is_free(host: str, port: int) -> bool:
    """True when nothing is accepting on host:port (Windows-safe; no SO_REUSEADDR)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.35)
        try:
            sock.connect((host, port))
        except OSError:
            return True
        return False


def allocate_listen_port(host: str, preferred: int) -> int:
    """Use preferred port when free; otherwise bind :0 and return an ephemeral port."""
    if preferred > 0 and port_is_free(host, preferred):
        return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def ensure_env_file(
    *,
    project_root: Path | None = None,
    preferred_port: int | None = None,
    allocate_port: bool = False,
) -> dict[str, str]:
    """
    Ensure `.env` exists with a real Fernet key and INFRA_SOURCE=db.

    - Copies from `.env.example` when `.env` is missing (checkout only)
    - Generates DB_MCP_CREDS_KEY when blank/missing (never overwrites a set key)
    - Forces DB_MCP_INFRA_SOURCE=db
    - Ensures DB_MCP_HOST / DB_MCP_PORT defaults
    - When allocate_port=True (init), picks a free Admin port if preferred is busy
    """
    root = Path(project_root) if project_root else ensure_data_home()
    root.mkdir(parents=True, exist_ok=True)
    (root / "data").mkdir(parents=True, exist_ok=True)
    env_path = root / ".env"
    example = root / ".env.example"
    # Also try package checkout example when data home is ~/.db-mcp
    if not example.is_file():
        from db_mcp.paths import _package_parent

        alt = _package_parent() / ".env.example"
        if alt.is_file():
            example = alt

    created = False
    key_generated = False
    port_allocated = False

    if not env_path.is_file():
        if example.is_file():
            text = example.read_text(encoding="utf-8")
        else:
            text = (
                "DB_MCP_CREDS_KEY=\n"
                "DB_MCP_INFRA_SOURCE=db\n"
                "DB_MCP_HOST=127.0.0.1\n"
                "DB_MCP_PORT=8000\n"
            )
        env_path.write_text(text, encoding="utf-8")
        created = True

    text = env_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    key_re = re.compile(r"^(\s*DB_MCP_CREDS_KEY\s*=\s*)(.*)$")
    source_re = re.compile(r"^(\s*DB_MCP_INFRA_SOURCE\s*=\s*)(.*)$")
    host_re = re.compile(r"^(\s*DB_MCP_HOST\s*=\s*)(.*)$")
    port_re = re.compile(r"^(\s*DB_MCP_PORT\s*=\s*)(.*)$")

    found_key = False
    found_source = False
    found_host = False
    found_port = False
    host_value = "127.0.0.1"
    port_value = "8000"
    out: list[str] = []
    for line in lines:
        km = key_re.match(line)
        if km:
            found_key = True
            current = km.group(2).strip().strip('"').strip("'")
            if not current:
                line = f"{km.group(1)}{generate_creds_key()}"
                key_generated = True
            out.append(line)
            continue
        sm = source_re.match(line)
        if sm:
            found_source = True
            out.append(f"{sm.group(1)}db")
            continue
        hm = host_re.match(line)
        if hm:
            found_host = True
            current = hm.group(2).strip()
            host_value = current or "127.0.0.1"
            out.append(line if current else f"{hm.group(1)}127.0.0.1")
            continue
        pm = port_re.match(line)
        if pm:
            found_port = True
            current = pm.group(2).strip()
            port_value = current or "8000"
            out.append(line if current else f"{pm.group(1)}8000")
            continue
        out.append(line)

    if not found_key:
        out.append(f"DB_MCP_CREDS_KEY={generate_creds_key()}")
        key_generated = True
    if not found_source:
        out.append("DB_MCP_INFRA_SOURCE=db")
    if not found_host:
        out.append("DB_MCP_HOST=127.0.0.1")
        host_value = "127.0.0.1"
    if not found_port:
        out.append("DB_MCP_PORT=8000")
        port_value = "8000"

    if allocate_port or preferred_port is not None:
        try:
            preferred = int(preferred_port if preferred_port is not None else port_value)
        except ValueError:
            preferred = 8000
        free_port = allocate_listen_port(host_value, preferred)
        rewritten = []
        port_line_done = False
        for line in out:
            pm = port_re.match(line)
            if pm:
                rewritten.append(f"{pm.group(1)}{free_port}")
                port_line_done = True
            else:
                rewritten.append(line)
        if not port_line_done:
            rewritten.append(f"DB_MCP_PORT={free_port}")
        out = rewritten
        if free_port != preferred:
            port_allocated = True
        port_value = str(free_port)

    new_text = "\n".join(out)
    if not new_text.endswith("\n"):
        new_text += "\n"
    env_path.write_text(new_text, encoding="utf-8")

    return {
        "path": str(env_path),
        "created": str(created).lower(),
        "key_generated": str(key_generated).lower(),
        "host": host_value,
        "port": port_value,
        "port_reallocated": str(port_allocated).lower(),
        "data_home": str(root),
    }
