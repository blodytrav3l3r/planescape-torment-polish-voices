(function (root, factory) {
  const exports = factory();
  if (typeof module === "object" && module.exports) module.exports = exports;
  else root.DramaReferencePresets = exports;
})(globalThis, function () {
  const referencePresets = [
    {id: "natural", label: "Naturalny", values: {}},
    {id: "dark", label: "Mroczny", values: {pitch: -3, formant: -1.5, warmth: 4, brightness: -4, presence: 1}},
    {id: "comic", label: "Zabawny", values: {pitch: 2, formant: 1, warmth: -1, brightness: 3, presence: 2}},
    {id: "squeaky", label: "Piskliwy", values: {pitch: 4, formant: 2.5, warmth: -4, brightness: 4, presence: 1}},
    {id: "soft", label: "Ciepły i łagodny", values: {pitch: -1, formant: -0.5, warmth: 3, brightness: -2, presence: -1, compression: 15}},
    {id: "clear", label: "Wyraźny", values: {brightness: 2, presence: 4, denoise: 20, sibilance: 20}},
    {id: "deep", label: "Głęboki", values: {pitch: -4, formant: -2, warmth: 3, brightness: -2}},
  ];
  function referencePresetValues(id) {
    const preset = referencePresets.find(item => item.id === id);
    if (!preset) throw new Error("Nieznany preset barwy.");
    return {
      pitch: 0, warmth: 0, brightness: 0, presence: 0, volume: 0, denoise: 0,
      formant: 0, sibilance: 0, compression: 0, reverb: 0, gate: 0, ...preset.values,
    };
  }
  return {referencePresets, referencePresetValues};
});
