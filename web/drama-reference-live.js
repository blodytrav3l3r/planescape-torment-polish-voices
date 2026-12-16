(function (root, factory) {
  const exports = factory();
  if (typeof module === "object" && module.exports) module.exports = exports;
  else root.DramaReferenceLive = exports;
})(globalThis, function () {
  function createPreviewScheduler(run, delay = 400) {
    let timer;
    let controller;
    function cancel() {
      clearTimeout(timer);
      if (controller) controller.abort();
      controller = undefined;
    }
    function schedule(wait = delay) {
      cancel();
      timer = setTimeout(() => {
        controller = new AbortController();
        run(controller.signal);
      }, wait);
    }
    return {schedule, cancel};
  }

  function restorePlayback(audio, state) {
    if (Number.isFinite(audio.duration)) audio.currentTime = Math.min(state.time || 0, audio.duration);
    if (state.playing) {
      const playing = audio.play();
      if (playing && playing.catch) playing.catch(() => {});
    }
  }

  return {createPreviewScheduler, restorePlayback};
});
