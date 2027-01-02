const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { runInNewContext } = require("node:vm");
const { join } = require("node:path");
const test = require("node:test");

const source = readFileSync(join(__dirname, "..", "resources", "js", "tauri-bridge.js"), "utf8");

function createLauncherBridge() {
  const listeners = new Map();
  let dragCalls = 0;
  const resizeCalls = [];
  const region = {
    addEventListener: (name, handler) => listeners.set(name, handler),
  };
  const currentWindow = {
    minimize: async () => {},
    toggleMaximize: async () => {},
    startDragging: async () => { dragCalls += 1; },
    startResizeDragging: async (direction) => { resizeCalls.push(direction); },
  };
  const tauriWindow = { getCurrentWindow: () => currentWindow };
  const context = {
    document: { getElementById: (id) => id === "titlebar" ? region : null },
    window: {
      __TAURI__: {
        core: { invoke: async () => null },
        window: tauriWindow,
        event: { listen: async () => () => {} },
      },
    },
  };
  context.window.window = context.window;
  runInNewContext(source, context);
  return {
    launcher: context.window.LauncherNative,
    listeners,
    dragCalls: () => dragCalls,
    resizeCalls,
  };
}

test("the launcher titlebar starts a native drag", async () => {
  const { launcher, listeners, dragCalls } = createLauncherBridge();
  await launcher.window.setDraggableRegion("titlebar");
  await listeners.get("mousedown")({ button: 0, target: { closest: () => null } });
  assert.equal(dragCalls(), 1);
});

test("titlebar controls do not start a native drag", async () => {
  const { launcher, listeners, dragCalls } = createLauncherBridge();
  const excluded = { closest: () => null };
  await launcher.window.setDraggableRegion("titlebar", { exclude: [excluded] });
  await listeners.get("mousedown")({ button: 0, target: excluded });
  assert.equal(dragCalls(), 0);
});

test("the launcher exposes native resizing for custom window borders", async () => {
  const { launcher, resizeCalls } = createLauncherBridge();
  await launcher.window.startResizeDragging("SouthEast");
  assert.deepEqual(resizeCalls, ["SouthEast"]);
});

test("the custom window actions have Tauri permissions", () => {
  const capability = JSON.parse(readFileSync(join(__dirname, "..", "src-tauri", "capabilities", "default.json"), "utf8"));
  assert.ok(capability.permissions.includes("core:window:allow-minimize"));
  assert.ok(capability.permissions.includes("core:window:allow-toggle-maximize"));
  assert.ok(capability.permissions.includes("core:window:allow-start-dragging"));
  assert.ok(capability.permissions.includes("core:window:allow-start-resize-dragging"));
});
