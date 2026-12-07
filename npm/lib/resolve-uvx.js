"use strict";

const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const isWin = process.platform === "win32";

function unique(items) {
  return [...new Set(items.filter(Boolean))];
}

function candidateUvPaths() {
  const home = os.homedir();
  const localAppData = process.env.LOCALAPPDATA || path.join(home, "AppData", "Local");
  const names = isWin ? ["uv.exe", "uvx.exe", "uv.cmd", "uvx.cmd"] : ["uv", "uvx"];
  const dirs = unique([
    path.join(home, ".local", "bin"),
    path.join(home, ".cargo", "bin"),
    isWin ? path.join(localAppData, "Programs", "uv") : null,
    isWin ? path.join(localAppData, "uv") : null,
  ]);

  const out = [];
  for (const dir of dirs) {
    for (const name of names) {
      out.push(path.join(dir, name));
    }
  }
  return out;
}

function whichAll(cmd) {
  const finder = isWin ? "where" : "which";
  const result = spawnSync(finder, [cmd], {
    encoding: "utf8",
    shell: false,
    windowsHide: true,
  });
  if (result.status !== 0) return [];
  return String(result.stdout || "")
    .split(/\r?\n/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function which(cmd) {
  return whichAll(cmd)[0] || null;
}

function canRunPython(command) {
  const probe = spawnSync(command, ["-c", ""], {
    shell: false,
    windowsHide: true,
    stdio: "ignore",
  });
  return probe.status === 0;
}

function isExecutable(filePath) {
  try {
    if (!fs.existsSync(filePath)) return false;
    fs.accessSync(filePath, fs.constants.X_OK);
    return true;
  } catch {
    // On Windows, X_OK may be unreliable; existence is enough for .exe/.cmd
    return isWin && fs.existsSync(filePath);
  }
}

/**
 * Resolve a uv / uvx binary path.
 * @param {"uv"|"uvx"} kind
 * @returns {string|null}
 */
function isBatchShim(filePath) {
  return /\.(cmd|bat)$/i.test(filePath);
}

function findUvBinary(kind) {
  // Prefer native executables for shell-free spawn (Node rejects .cmd/.bat with shell:false).
  const preferredNames = isWin
    ? kind === "uvx"
      ? ["uvx.exe", "uvx"]
      : ["uv.exe", "uv"]
    : [kind];

  for (const name of preferredNames) {
    const hit = which(name);
    if (hit && isExecutable(hit) && !(kind === "uvx" && isBatchShim(hit))) return hit;
  }

  for (const candidate of candidateUvPaths()) {
    const base = path.basename(candidate).toLowerCase();
    if (kind === "uvx" && !base.startsWith("uvx")) continue;
    if (kind === "uv" && !(base === "uv" || base.startsWith("uv.") || base === "uv.exe")) {
      continue;
    }
    if (kind === "uvx" && isBatchShim(candidate)) continue;
    if (isExecutable(candidate)) return candidate;
  }
  return null;
}

function installUv() {
  if (process.env.DB_MCP_NO_AUTO_INSTALL === "1") {
    return { ok: false, reason: "DB_MCP_NO_AUTO_INSTALL=1" };
  }

  // Keep installer chatter off stdout — MCP stdio clients treat stdout as protocol.
  const installStdio = ["ignore", process.stderr, process.stderr];

  if (isWin) {
    const ps = spawnSync(
      "powershell.exe",
      [
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        "irm https://astral.sh/uv/install.ps1 | iex",
      ],
      { stdio: installStdio, shell: false, windowsHide: true }
    );
    return { ok: ps.status === 0, reason: ps.status === 0 ? null : `powershell exit ${ps.status}` };
  }

  const sh = spawnSync(
    "sh",
    ["-c", "curl -LsSf https://astral.sh/uv/install.sh | sh"],
    { stdio: installStdio, shell: false }
  );
  return { ok: sh.status === 0, reason: sh.status === 0 ? null : `sh exit ${sh.status}` };
}

/**
 * Ensure uvx is available, optionally auto-installing uv.
 * @returns {{ uvx: string|null, error?: string }}
 */
function resolveUvx() {
  let uvx = findUvBinary("uvx");
  if (uvx) return { uvx };

  const uv = findUvBinary("uv");
  if (uv) {
    // `uvx` may be invoked as `uv tool run` / sibling; prefer re-scan after noting uv exists
    const sibling = path.join(path.dirname(uv), isWin ? "uvx.exe" : "uvx");
    if (isExecutable(sibling)) return { uvx: sibling };
  }

  process.stderr.write(
    "[multi-dbs-mcp] uv/uvx not found; attempting official Astral install…\n"
  );
  const installed = installUv();
  if (!installed.ok) {
    return {
      uvx: null,
      error:
        `Could not install uv (${installed.reason || "unknown"}). ` +
        "Install manually: https://docs.astral.sh/uv/getting-started/installation/ " +
        "or set DB_MCP_NO_AUTO_INSTALL=1 and provide Python with `pip install multi-dbs-mcp`.",
    };
  }

  uvx = findUvBinary("uvx");
  if (uvx) return { uvx };

  return {
    uvx: null,
    error:
      "uv installed but uvx still not on PATH. Open a new shell, or add ~/.local/bin " +
      "(or %USERPROFILE%\\.local\\bin) to PATH.",
  };
}

function findPython() {
  // Prefer an activated virtualenv so editable / env-local db_mcp is found.
  const venv = (process.env.VIRTUAL_ENV || "").trim();
  if (venv) {
    const venvPy = isWin
      ? path.join(venv, "Scripts", "python.exe")
      : path.join(venv, "bin", "python");
    if (isExecutable(venvPy)) {
      return { command: venvPy, prefixArgs: ["-m", "db_mcp"] };
    }
  }

  // Prefer `python` before the Windows py launcher so PATH/venv wins over a global runtime.
  const candidates = isWin ? ["python", "python3", "py"] : ["python3", "python"];
  for (const name of candidates) {
    // Batch shims need shell-aware spawn; App Installer aliases may fail to run.
    // Skip both and keep searching so a usable py.exe can still win.
    const hit = whichAll(name).find((p) => !isBatchShim(p) && canRunPython(p));
    if (!hit) continue;
    // Avoid `py -3`, which forces a global interpreter and skips the active env.
    return { command: hit, prefixArgs: ["-m", "db_mcp"] };
  }
  return null;
}

module.exports = {
  findPython,
  findUvBinary,
  resolveUvx,
};
