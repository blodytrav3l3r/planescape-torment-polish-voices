const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { runInNewContext } = require("node:vm");
const { join } = require("node:path");
const test = require("node:test");

const source = readFileSync(join(__dirname, "..", "resources", "voice-settings.js"), "utf8");
const context = { window: {} };
runInNewContext(source, context);

function controlsFrom(settings) {
  return Object.entries(settings).map(([voiceSetting, value]) => ({
    dataset: { voiceSetting },
    type: typeof value === "boolean" ? "checkbox" : "range",
    checked: typeof value === "boolean" ? value : false,
    value: typeof value === "number" ? String(value) : "",
    disabled: false,
  }));
}

test("reads voice switches and clamps the read-aloud delay", () => {
  const controls = controlsFrom({ namelessResponses: false, cut: true, journal: true, quests: false, narrationDelayMs: 12500 });
  const settings = context.window.SigilVoiceSettings.read({ querySelectorAll: () => controls });

  assert.equal(settings.journal, true);
  assert.equal(settings.cut, true);
  assert.equal(settings.quests, false);
  assert.equal(settings.namelessResponses, false);
  assert.equal(settings.narrationDelayMs, 10000);
});

test("Nameless One reply playback is enabled by default", () => {
  assert.equal(context.window.SigilVoiceSettings.defaults.namelessResponses, true);
});

test("renders saved voice switches and disables every control when runtime is absent", () => {
  const controls = controlsFrom({ journal: false, narrationDelayMs: 3000 });
  context.window.SigilVoiceSettings.render(
    { querySelectorAll: () => controls },
    { journal: true, narrationDelayMs: 2250 },
    true,
  );

  assert.equal(controls[0].checked, true);
  assert.equal(controls[1].value, "2250");
  assert.equal(controls.every((control) => control.disabled), true);
});

test("reinstalling the runtime restores the launcher's saved voice settings", async () => {
  const calls = [];
  const saved = { ...context.window.SigilVoiceSettings.defaults, journal: false };
  const native = {
    readVoiceSettings: async () => { calls.push("read"); return saved; },
    installNativeRuntime: async () => { calls.push("install"); },
    writeVoiceSettings: async (settings) => { calls.push(["write", settings]); },
  };

  await context.window.SigilVoiceSettings.installPreservingSettings(native, "game", "runtime", true);

  assert.deepEqual(calls, ["read", "install", ["write", saved]]);
});

test("first runtime install does not read or write previous voice settings", async () => {
  const calls = [];
  const native = {
    readVoiceSettings: async () => { calls.push("read"); return context.window.SigilVoiceSettings.defaults; },
    installNativeRuntime: async () => { calls.push("install"); },
    writeVoiceSettings: async () => { calls.push("write"); },
  };

  await context.window.SigilVoiceSettings.installPreservingSettings(native, "game", "runtime", false);

  assert.deepEqual(calls, ["install"]);
});

test("the read-aloud panel sub-options follow the panel switch", () => {
  const controls = controlsFrom({ narration: true, narrationJournal: true, narrationDelayMs: 3000 });
  context.window.SigilVoiceSettings.render(
    { querySelectorAll: () => controls },
    { narration: false, narrationJournal: true, narrationDelayMs: 3000 },
    false,
  );

  assert.equal(controls[0].disabled, false);
  assert.equal(controls[1].disabled, true);
  assert.equal(controls[2].disabled, true);
});
