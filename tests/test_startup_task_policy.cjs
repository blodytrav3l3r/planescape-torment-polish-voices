const test = require("node:test");
const assert = require("node:assert/strict");
const StartupTaskPolicy = require("../web/startup-task-policy.js");

const task = (key) => [key, key, () => key];

test("audio library is deferred when the dialogue view is active", () => {
  const tasks = [task("runtime"), task("dialogues"), task("audioLibrary"), task("summary")];

  const selected = StartupTaskPolicy.forActiveView(tasks, "dialogues");

  assert.deepEqual(selected.map(([key]) => key), ["runtime", "dialogues", "summary"]);
  assert.equal(tasks.length, 4);
});

test("audio library is loaded on startup when it is the active view", () => {
  const tasks = [task("runtime"), task("audioLibrary"), task("summary")];

  const selected = StartupTaskPolicy.forActiveView(tasks, "audio-tools");

  assert.deepEqual(selected.map(([key]) => key), ["runtime", "audioLibrary", "summary"]);
});

test("tasks without an active-view dependency remain part of startup", () => {
  const tasks = [task("runtime"), task("summary"), task("package")];

  const selected = StartupTaskPolicy.forActiveView(tasks, "dialogues");

  assert.deepEqual(selected.map(([key]) => key), ["runtime", "summary"]);
});

test("character roster is deferred from blocking startup", () => {
  const tasks = [task("runtime"), task("dialogues"), task("characters"), task("summary")];

  const selected = StartupTaskPolicy.forActiveView(tasks, "dialogues");

  assert.deepEqual(selected.map(([key]) => key), ["runtime", "dialogues", "summary"]);
});

test("deferred startup work includes the character roster", () => {
  const tasks = [task("runtime"), task("characters"), task("package")];

  const selected = StartupTaskPolicy.deferredAfterInitialRender(tasks);

  assert.deepEqual(selected.map(([key]) => key), ["characters"]);
});

test("package readiness is loaded when the package builder is active", () => {
  const tasks = [task("runtime"), task("summary"), task("package")];

  const selected = StartupTaskPolicy.forActiveView(tasks, "mod-build");

  assert.deepEqual(selected.map(([key]) => key), ["runtime", "summary", "package"]);
});
