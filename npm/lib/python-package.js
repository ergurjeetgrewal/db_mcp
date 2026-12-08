"use strict";

/**
 * Map this npm package version to the uvx Python package spec + index URLs.
 *
 * Staging convention (matches publish-python.yml / publish-npm.yml):
 *   npm    0.1.0-dev.<N>  →  multi-dbs-mcp==0.1.0.dev<N> on TestPyPI
 * Production:
 *   npm    0.1.0          →  multi-dbs-mcp==0.1.0 on PyPI
 *
 * Staging installs the TestPyPI *wheel URL* via `uvx --from <url>` so only
 * multi-dbs-mcp comes from TestPyPI; transitive deps resolve from default PyPI.
 */

const { spawnSync } = require("node:child_process");

const TEST_PYPI_SIMPLE = "https://test.pypi.org/simple/";
const PYPI_SIMPLE = "https://pypi.org/simple/";
const TEST_PYPI_JSON = "https://test.pypi.org/pypi/multi-dbs-mcp";
const ARTIFACT_LOOKUP_TIMEOUT_MS = 15_000;

/**
 * Resolve a TestPyPI wheel/sdist URL for an exact Python version (sync).
 * @param {string} pythonVersion e.g. 0.1.0.dev25054394
 * @returns {string|null}
 */
function resolveTestPyPIArtifactUrl(pythonVersion) {
  const apiUrl = `${TEST_PYPI_JSON}/${encodeURIComponent(pythonVersion)}/json`;
  const timeoutMs = ARTIFACT_LOOKUP_TIMEOUT_MS;
  const script = `
const https = require("https");
const req = https.get(${JSON.stringify(apiUrl)}, (res) => {
  if (res.statusCode && res.statusCode >= 400) { process.exit(2); return; }
  let raw = "";
  res.on("data", (c) => { raw += c; });
  res.on("end", () => {
    try {
      const data = JSON.parse(raw);
      const urls = Array.isArray(data.urls) ? data.urls : [];
      const wheel = urls.find((u) => u && u.packagetype === "bdist_wheel" && u.url);
      const any = wheel || urls.find((u) => u && u.url);
      if (!any) { process.exit(3); return; }
      process.stdout.write(String(any.url));
    } catch {
      process.exit(1);
    }
  });
});
req.setTimeout(${timeoutMs}, () => { req.destroy(); process.exit(4); });
req.on("error", () => process.exit(1));
`;
  const result = spawnSync(process.execPath, ["-e", script], {
    encoding: "utf8",
    windowsHide: true,
    timeout: ARTIFACT_LOOKUP_TIMEOUT_MS + 1000,
  });
  if (result.status !== 0 || result.error) return null;
  const url = String(result.stdout || "").trim();
  return url || null;
}

/**
 * @param {string} npmVersion
 * @param {{ fetchArtifact?: boolean }} [options]
 *   fetchArtifact: when true (uvx path), resolve the TestPyPI wheel URL.
 *   Leave false for metadata-only so Python fallback does not need TestPyPI.
 * @returns {{
 *   spec: string,
 *   pythonVersion: string,
 *   staging: boolean,
 *   indexUrl: string|null,
 *   extraIndexUrl: string|null,
 *   uvxFrom: string|null,
 *   uvxIndexArgs: string[],
 *   error: string|null,
 * }}
 */
function resolvePythonPackage(npmVersion, options = {}) {
  const fetchArtifact = Boolean(options.fetchArtifact);
  const override = (process.env.DB_MCP_PYTHON_PACKAGE || "").trim();
  const forceIndex = (process.env.DB_MCP_PYTHON_INDEX || "").trim().toLowerCase();

  const stagingMatch = /^(\d+\.\d+\.\d+)-dev\.(\d+)$/.exec(String(npmVersion || "").trim());
  const staging = Boolean(stagingMatch) || forceIndex === "testpypi";

  let pythonVersion;
  if (stagingMatch) {
    pythonVersion = `${stagingMatch[1]}.dev${stagingMatch[2]}`;
  } else {
    pythonVersion = String(npmVersion || "0.1.0").trim() || "0.1.0";
  }

  if (override) {
    return {
      spec: override,
      pythonVersion,
      staging,
      indexUrl: null,
      extraIndexUrl: null,
      uvxFrom: null,
      uvxIndexArgs: [],
      error: null,
    };
  }

  const spec = `multi-dbs-mcp==${pythonVersion}`;

  if (!staging) {
    return {
      spec,
      pythonVersion,
      staging: false,
      indexUrl: null,
      extraIndexUrl: null,
      uvxFrom: null,
      uvxIndexArgs: [],
      error: null,
    };
  }

  const base = {
    spec,
    pythonVersion,
    staging: true,
    indexUrl: TEST_PYPI_SIMPLE,
    extraIndexUrl: PYPI_SIMPLE,
    uvxFrom: null,
    uvxIndexArgs: [],
    error: null,
  };

  if (!fetchArtifact) {
    return base;
  }

  // Pin only multi-dbs-mcp to TestPyPI via a direct artifact URL. Do not add
  // TestPyPI as a general index — that would let transitive deps resolve there.
  const artifactUrl = resolveTestPyPIArtifactUrl(pythonVersion);
  if (!artifactUrl) {
    return {
      ...base,
      error:
        `Could not resolve TestPyPI artifact for ${spec}. ` +
        "Confirm Publish Python succeeded for this stamp, then retry.",
    };
  }

  return {
    ...base,
    uvxFrom: artifactUrl,
  };
}

/**
 * Stamp npm/package.json for TestPyPI-aligned staging (main-dev).
 * Uses the same GITHUB_SHA[:7] → int hex scheme as publish-python.yml.
 * @param {string} packageJsonPath
 * @param {string} githubSha
 * @returns {string} stamped npm version
 */
function stampStagingVersion(packageJsonPath, githubSha) {
  const fs = require("node:fs");
  const pkg = JSON.parse(fs.readFileSync(packageJsonPath, "utf8"));
  const base = String(pkg.version || "0.1.0")
    .split("-")[0]
    .split("+")[0];
  const sha = String(githubSha || "").trim();
  if (sha.length < 7) {
    throw new Error("GITHUB_SHA must be at least 7 hex chars to stamp staging version");
  }
  const devN = parseInt(sha.slice(0, 7), 16);
  if (!Number.isFinite(devN)) {
    throw new Error(`Could not parse staging stamp from SHA prefix: ${sha.slice(0, 7)}`);
  }
  const version = `${base}-dev.${devN}`;
  pkg.version = version;
  fs.writeFileSync(packageJsonPath, `${JSON.stringify(pkg, null, 2)}\n`, "utf8");
  return version;
}

module.exports = {
  PYPI_SIMPLE,
  TEST_PYPI_SIMPLE,
  resolvePythonPackage,
  resolveTestPyPIArtifactUrl,
  stampStagingVersion,
};
