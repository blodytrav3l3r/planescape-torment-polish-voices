(() => {
  const booleanKeys = [
    "namelessResponses",
    "examine",
    "cut",
    "quests",
    "journal",
    "bestiary",
    "items",
    "spells",
    "biography",
    "characterHelp",
    "narration",
    "narrationJournal",
    "narrationBestiary",
  ];
  const defaults = Object.freeze({
    namelessResponses: true,
    examine: true,
    cut: false,
    quests: true,
    journal: true,
    bestiary: true,
    items: true,
    spells: true,
    biography: true,
    characterHelp: true,
    narration: true,
    narrationJournal: true,
    narrationBestiary: true,
    narrationDelayMs: 3000,
  });

  function delayValue(value) {
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) return defaults.narrationDelayMs;
    return Math.max(0, Math.min(10000, Math.round(parsed / 250) * 250));
  }

  function read(root) {
    const settings = { ...defaults };
    for (const control of root.querySelectorAll("[data-voice-setting]")) {
      const key = control.dataset.voiceSetting;
      if (booleanKeys.includes(key)) settings[key] = Boolean(control.checked);
      if (key === "narrationDelayMs") settings.narrationDelayMs = delayValue(control.value);
    }
    return settings;
  }

  function render(root, settings, disabled) {
    const values = { ...defaults, ...settings };
    for (const control of root.querySelectorAll("[data-voice-setting]")) {
      const key = control.dataset.voiceSetting;
      const panelDependent = ["narrationJournal", "narrationBestiary", "narrationDelayMs"].includes(key);
      control.disabled = Boolean(disabled) || (panelDependent && !values.narration);
      if (booleanKeys.includes(key)) control.checked = Boolean(values[key]);
      if (key === "narrationDelayMs") control.value = String(delayValue(values[key]));
    }
  }

  async function installPreservingSettings(native, gameDir, sourceRoot, hasManagedRuntime) {
    const previous = hasManagedRuntime ? await native.readVoiceSettings() : null;
    await native.installNativeRuntime(gameDir, sourceRoot);
    if (previous) await native.writeVoiceSettings(previous);
  }

  window.SigilVoiceSettings = Object.freeze({ defaults, read, render, installPreservingSettings });
})();
