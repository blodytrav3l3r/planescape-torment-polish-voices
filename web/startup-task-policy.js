const StartupTaskPolicy = (() => {
  const activeViewByTask = Object.freeze({ audioLibrary: "audio-tools", package: "mod-build" });
  const deferredTaskKeys = new Set(["characters", "summary"]);

  function forActiveView(tasks, activeView) {
    return tasks.filter(([key]) => !deferredTaskKeys.has(key) && (!activeViewByTask[key] || activeViewByTask[key] === activeView));
  }

  function deferredAfterInitialRender(tasks) {
    return tasks.filter(([key]) => deferredTaskKeys.has(key));
  }

  return Object.freeze({ forActiveView, deferredAfterInitialRender });
})();

if (typeof module !== "undefined" && module.exports) module.exports = StartupTaskPolicy;
