const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { runInNewContext } = require("node:vm");
const { join } = require("node:path");
const test = require("node:test");

const source = readFileSync(join(__dirname, "..", "resources", "install-progress.js"), "utf8");
const context = {};
runInNewContext(source, context);

test("component percentage follows completed WeiDU components and reserves 100% for success", () => {
  assert.equal(context.PstInstallProgress.componentPercent(0, 4), 0);
  assert.equal(context.PstInstallProgress.componentPercent(1, 4), 25);
  assert.equal(context.PstInstallProgress.componentPercent(3, 4), 75);
  assert.equal(context.PstInstallProgress.componentPercent(4, 4), 99);
});

test("component percentage clamps invalid counts safely", () => {
  assert.equal(context.PstInstallProgress.componentPercent(-2, 4), 0);
  assert.equal(context.PstInstallProgress.componentPercent(8, 4), 99);
  assert.equal(context.PstInstallProgress.componentPercent(1, 0), 0);
  assert.equal(context.PstInstallProgress.componentPercent(Number.NaN, 4), 0);
});
