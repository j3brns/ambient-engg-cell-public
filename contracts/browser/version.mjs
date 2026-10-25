import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const cwd = fileURLToPath(new URL("../../frontend", import.meta.url));
const version = JSON.parse(
  readFileSync(new URL("../../frontend/dist/version.json", import.meta.url)),
);
const gitCommit =
  process.env.GITHUB_SHA ||
  process.env.GIT_COMMIT ||
  execFileSync("git", ["rev-parse", "HEAD"], { cwd, encoding: "utf8" }).trim();
assert.equal(version.gitCommit, gitCommit);
assert.ok(Number.isFinite(Date.parse(version.buildTime)));
assert.equal(Number(version.hash), Date.parse(version.buildTime));
assert.equal(
  execFileSync(
    "git",
    ["status", "--porcelain", "--untracked-files=no", "--", "."],
    { cwd, encoding: "utf8" },
  ).trim(),
  "",
  "build must leave tracked frontend source clean",
);
console.log("Build metadata matches revision and leaves source clean");
