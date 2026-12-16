const test = require("node:test");
const assert = require("node:assert/strict");
const {createPreviewScheduler, restorePlayback} = require("../web/drama-reference-live.js");

test("rapid edits cancel stale requests and only run the last preview", async () => {
  const calls = [];
  const scheduler = createPreviewScheduler((signal) => calls.push(signal), 10);
  scheduler.schedule();
  scheduler.schedule();
  await new Promise(resolve => setTimeout(resolve, 35));
  assert.equal(calls.length, 1);
  scheduler.cancel();
  assert.equal(calls[0].aborted, true);
});

test("replacement resumes at the previous position only when playing", () => {
  const audio = {duration: 8, currentTime: 0, play: () => { audio.played = true; return Promise.resolve(); }};
  restorePlayback(audio, {time: 12, playing: true});
  assert.equal(audio.currentTime, 8);
  assert.equal(audio.played, true);
});
