const test = require("node:test");
const assert = require("node:assert/strict");
const {referencePresets, referencePresetValues} = require("../web/drama-reference-presets.js");

test("presets cover all controls within server limits and return independent values", () => {
  const limits = {pitch: [-4, 4], warmth: [-6, 6], brightness: [-6, 6], presence: [-6, 6], volume: [-12, 6], denoise: [0, 100], formant: [-3, 3], sibilance: [0, 100], compression: [0, 100], reverb: [0, 30], gate: [0, 100]};
  assert.ok(referencePresets.length >= 5);
  for (const preset of referencePresets) {
    const values = referencePresetValues(preset.id);
    for (const [key, [min, max]] of Object.entries(limits)) {
      assert.ok(values[key] >= min && values[key] <= max);
    }
    values.pitch = 999;
    assert.notEqual(referencePresetValues(preset.id).pitch, 999);
  }
});
