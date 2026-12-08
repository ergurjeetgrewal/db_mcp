"use strict";

/**
 * Map this npm package version to the uvx Python package spec + index URLs.
 *
 * Staging convention (matches publish-python.yml / publish-npm.yml):
 *   npm    0.1.0-dev.<N>  →  multi-dbs-mcp==0.1.0.dev<N> on TestPyPI
 * Production:
 *   npm    0.1.0          →  multi-dbs-mcp==0.1.0 on PyPI
 */

const TEST_PYPI_SIMPLE = "https://test.pypi.org/simple/";
const PYPI_SIMPLE = "https://pypi.org/simple/";

/**
 * @param {string} npmVersion
 * @returns {{
 *   spec: string,
 *   pythonVersion: string,
 *   staging: boolean,
 *   indexUrl: string|null,
 *   extraIndexUrl: string|null,
 *   uvxIndexArgs: string[],
 * }}
 */
function resolvePythonPackage(npmVersion) {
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

  const spec = override || `multi-dbs-mcp==${pythonVersion}`;

  if (!staging) {
    return {
      spec,
      pythonVersion,
      staging: false,
      indexUrl: null,
      extraIndexUrl: null,
      uvxIndexArgs: [],
    };
  }

  return {
    spec,
    pythonVersion,
    staging: true,
    indexUrl: TEST_PYPI_SIMPLE,
    extraIndexUrl: PYPI_SIMPLE,
    // uv: --extra-index-url outranks --index-url, and first-index stops at the
    // first index that has the package name. Prefer --index (TestPyPI) over
    // --default-index (PyPI), with unsafe-best-match so an exact .devN pin can
    // still resolve from TestPyPI while dependencies come from PyPI.
    uvxIndexArgs: [
      "--index-strategy",
      "unsafe-best-match",
      "--index",
      TEST_PYPI_SIMPLE,
      "--default-index",
      PYPI_SIMPLE,
    ],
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
  stampStagingVersion,
};
