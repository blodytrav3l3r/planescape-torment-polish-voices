const ui = {
  characters: [],
  summary: null,
  items: [],
  speakerId: "",
  groupId: "",
  search: "",
  characterSearch: "",
  page: 1,
  pages: 1,
  total: 0,
  selected: 0,
  jobId: "",
  jobTimer: 0,
  searchTimer: 0,
  sampleSpeakerId: "",
  packageJobId: "",
  packageTimer: 0,
  missingOnly: false,
  longResrefOnly: false,
  audioStatus: "",
};

const byId = (id) => document.getElementById(id);
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[character]));
const formatNumber = (value) => new Intl.NumberFormat("pl-PL").format(value || 0);

async function api(path, options) {
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : data.detail?.message || "Nie udało się połączyć z lokalnym serwerem.");
  return data;
}

function showToast(message, isError) {
  const toast = byId("toast");
  toast.textContent = message;
  toast.classList.toggle("error", Boolean(isError));
  toast.classList.add("visible");
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => toast.classList.remove("visible"), 3500);
}

function activeCharacter() {
  return ui.characters.find((character) => character.speaker_id === ui.speakerId) || null;
}

function groupLabel(groupId) {
  const labels = { companions: "TOWARZYSZE", key_npcs: "WAŻNI NPC", side_npcs: "NPC POBOCZNI", minor_npcs: "NPC POMNIEJSI" };
  return labels[groupId] || "WSZYSTKIE GRUPY";
}

async function refreshSummary() {
  ui.summary = await api("/api/summary");
  const data = ui.summary;
  const percent = data.total ? Math.round((data.completed / data.total) * 100) : 0;
  byId("progressFill").style.width = percent + "%";
  byId("progressText").textContent = formatNumber(data.completed) + " z " + formatNumber(data.total) + " nagrań";
  byId("progressPercent").textContent = percent + "%";
  byId("approvedCount").textContent = formatNumber(data.approved);
  byId("generatedCount").textContent = formatNumber(data.generated);
  byId("totalCount").textContent = formatNumber(data.total);
  byId("metricLines").textContent = formatNumber(data.total);
  byId("metricCharacters").textContent = formatNumber(data.characters);
  byId("metricGenerated").textContent = formatNumber(data.to_review);
  byId("metricApproved").textContent = formatNumber(data.approved);
  byId("allCount").textContent = formatNumber(data.total);
  updateMissingFilterButton();
  updateLongResrefFilterButton();
  updateAudioFilterCards();
  ui.selected = data.selected;
  renderSelectionCount();
}

function updateAudioFilterCards() {
  document.querySelectorAll("[data-audio-filter]").forEach((button) => {
    const active = button.dataset.audioFilter === ui.audioStatus;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
}

function updateMissingFilterButton() {
  const button = byId("missingFilterButton");
  button.textContent = "Brak polskiego tekstu (" + formatNumber(ui.summary?.missing_polish_text) + ")";
  button.classList.toggle("active", ui.missingOnly);
  button.setAttribute("aria-pressed", String(ui.missingOnly));
}

function updateLongResrefFilterButton() {
  const button = byId("longResrefFilterButton");
  button.textContent = "Długie ResRefy (" + formatNumber(ui.summary?.long_resref_count) + ")";
  button.classList.toggle("active", ui.longResrefOnly);
  button.setAttribute("aria-pressed", String(ui.longResrefOnly));
}

async function refreshPackageReadiness() {
  const data = await api("/api/package/readiness");
  const blockerText = data.blockers.map((blocker) => blocker.message + " (" + formatNumber(blocker.count) + ")").join(" · ");
  byId("packageReadiness").textContent = data.ready
    ? formatNumber(data.included) + " kwestii gotowych · cisza: " + formatNumber(data.silent) + " · wykluczone: " + formatNumber(data.excluded) + ". Można zbudować instalator."
    : "Do paczki: " + formatNumber(data.included) + " · cisza: " + formatNumber(data.silent) + " · brak tekstu: " + formatNumber(data.missing_text) + " · brak audio: " + formatNumber(data.missing_audio) + " · wykluczone: " + formatNumber(data.excluded) + ". " + blockerText;
  byId("buildPackageButton").disabled = !data.ready || Boolean(ui.packageJobId);
}

async function refreshCharacters() {
  ui.characters = await api("/api/characters");
  renderCharacters();
  renderVoiceProfile();
}

function renderCharacters() {
  const query = ui.characterSearch.trim().toLocaleLowerCase("pl-PL");
  const visible = ui.characters.filter((character) => {
    const matchesGroup = !ui.groupId || character.group_id === ui.groupId;
    const matchesQuery = !query || character.speaker_name.toLocaleLowerCase("pl-PL").includes(query) || character.speaker_id.includes(query);
    return matchesGroup && matchesQuery;
  });
  byId("rosterCount").textContent = formatNumber(visible.length);
  byId("characterList").innerHTML = visible.length ? visible.map((character) => {
    const active = character.speaker_id === ui.speakerId ? " active" : "";
    const ready = character.generated ? " · " + formatNumber(character.generated) + " audio" : "";
    return '<button class="character-row' + active + '" data-speaker="' + escapeHtml(character.speaker_id) + '"><span><span class="character-name">' + escapeHtml(character.speaker_name) + '</span><small class="character-sub">' + escapeHtml(character.group_name) + ready + '</small></span><span class="character-count">' + formatNumber(character.total) + '</span></button>';
  }).join("") : '<div class="loading-state">Nie znaleziono postaci.</div>';
  byId("characterList").querySelectorAll("[data-speaker]").forEach((button) => {
    button.addEventListener("click", () => {
      ui.speakerId = button.dataset.speaker;
      ui.page = 1;
      renderCharacters();
      renderVoiceProfile();
      refreshDialogues().catch((error) => showToast(error.message, true));
    });
  });
  byId("activeGroupLabel").textContent = ui.audioStatus === "review" ? "DO ODSŁUCHU" : ui.audioStatus === "approved" ? "ZATWIERDZONE" : groupLabel(ui.groupId);
  const character = activeCharacter();
  byId("activeTitle").textContent = character ? character.speaker_name : (ui.groupId ? ui.characters.find((item) => item.group_id === ui.groupId)?.group_name || "Kwestie" : "Wszystkie kwestie");
  renderCharacterSelectionButton();
}

function renderCharacterSelectionButton() {
  const button = byId("selectCharacterButton");
  const character = activeCharacter();
  button.hidden = !character;
  if (!character) return;
  const selectable = character.package_selectable || 0;
  const selected = character.package_selected || 0;
  const selectedAll = selectable > 0 && selected >= selectable;
  const deselectOnly = selectable === 0 && (character.character_selected || 0) > 0;
  button.dataset.selected = String(!selectedAll && !deselectOnly);
  button.textContent = selectedAll || deselectOnly
    ? "Odznacz postać (" + formatNumber(character.character_selected || selected) + ")"
    : "Zaznacz całą postać (" + formatNumber(selectable) + ")";
  button.disabled = Boolean(ui.jobId) || (selectable === 0 && !deselectOnly);
  button.title = "Zaznacza kwalifikujące się kwestie tej postaci do polskiej paczki, niezależnie od strony i filtrów.";
}

function renderVoiceProfile() {
  const character = activeCharacter();
  const panel = byId("voiceProfile");
  panel.hidden = !character;
  if (!character) return;
  byId("voiceAvatar").textContent = character.speaker_name.slice(0, 1).toLocaleUpperCase("pl-PL");
  byId("voiceName").textContent = character.speaker_name;
  const profile = character.voice_reference || {};
  byId("voiceSourceLabel").textContent = profile.kind === "upload" ? "Własna próbka referencyjna" : "Próbka z angielskiego moda";
  byId("voiceTranscript").value = profile.transcript || "";
  const controls = profile.controls || { mode: "controlled", accent: "polish", pitch: "natural", timbre: "", style: "" };
  byId("voiceMode").value = controls.mode || "controlled";
  byId("voiceAccent").value = controls.accent || "polish";
  byId("voicePitch").value = controls.pitch || "natural";
  byId("voiceTimbre").value = controls.timbre || "";
  byId("voiceStyle").value = controls.style || "";
  updateVoiceModeForm(controls.mode || "controlled");
  if (ui.sampleSpeakerId !== character.speaker_id) {
    ui.sampleSpeakerId = character.speaker_id;
    byId("voiceSampleText").value = character.suggested_sample_text || "";
  }
  const audio = byId("voiceAudio");
  audio.src = character.voice_reference_url || "";
  audio.hidden = !character.voice_reference_url;
  renderVoiceSamples(character.voice_samples || []);
}

function updateVoiceModeForm(mode) {
  const faithful = mode === "faithful";
  byId("voiceTranscript").disabled = !faithful;
  byId("voiceTranscript").placeholder = faithful ? "Wymagana dokładna transkrypcja próbki" : "Używana tylko w trybie wiernej referencji";
  ["voiceAccent", "voicePitch", "voiceTimbre", "voiceStyle"].forEach((id) => { byId(id).disabled = faithful; });
  byId("voiceModeHint").textContent = faithful
    ? "Tryb wierny używa audio i transkrypcji, aby odtworzyć wykonanie. Ustawienia wymowy, tonu, barwy i stylu są w nim pomijane."
    : "Tryb sterowany przekazuje samo audio referencyjne oraz instrukcję głosu; angielski tekst próbki nie kotwiczy wymowy polskiej. Akcent pozostaje zależny od wyniku modelu.";
}

function renderVoiceSamples(samples) {
  const panel = byId("voiceSamples");
  panel.hidden = !samples.length;
  panel.innerHTML = samples.map((sample) => '<article class="voice-sample-card"><div><span class="label">PRÓBKA KANDYDUJĄCA · ' + escapeHtml(sample.created_at || "") + '</span><p>' + escapeHtml(sample.text) + '</p>' + audioControl(sample.audio_url, "Polska próbka głosu") + '</div><div class="voice-sample-actions"><button class="button button-quiet" data-activate-sample="' + escapeHtml(sample.id) + '">Ustaw jako próbkę postaci</button><button class="button button-quiet button-danger" data-delete-sample="' + escapeHtml(sample.id) + '">Usuń próbkę</button></div></article>').join("");
  panel.querySelectorAll("[data-activate-sample]").forEach((button) => button.addEventListener("click", () => activateVoiceSample(button.dataset.activateSample)));
  panel.querySelectorAll("[data-delete-sample]").forEach((button) => button.addEventListener("click", () => deleteVoiceSample(button.dataset.deleteSample)));
}

function voiceControlsPayload() {
  return {
    mode: byId("voiceMode").value,
    accent: byId("voiceAccent").value,
    pitch: byId("voicePitch").value,
    timbre: byId("voiceTimbre").value.trim(),
    style: byId("voiceStyle").value.trim(),
  };
}

async function saveVoiceSettings() {
  const character = activeCharacter();
  if (!character) return;
  try {
    const result = await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/settings", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(voiceControlsPayload()) });
    ui.characters = ui.characters.map((item) => item.speaker_id === character.speaker_id ? { ...item, voice_reference: result.voice_reference } : item);
    showToast("Zapisano ustawienia wymowy i głosu.");
  } catch (error) { showToast(error.message, true); }
}

async function generateVoiceSample() {
  const character = activeCharacter();
  const text = byId("voiceSampleText").value.trim();
  if (!character || !text) { showToast("Wpisz polski tekst próbki.", true); return; }
  const button = byId("generateVoiceSample");
  button.disabled = true;
  button.textContent = "Generuję próbkę na GPU…";
  try {
    await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/samples", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, ...voiceControlsPayload() }) });
    await refreshCharacters();
    showToast("Próbka gotowa. Odsłuchaj ją i wybierz, jeśli chcesz podmienić referencję.");
  } catch (error) { showToast(error.message, true); }
  finally { button.disabled = false; button.textContent = "Wygeneruj próbkę głosu"; }
}

async function activateVoiceSample(sampleId) {
  const character = activeCharacter();
  if (!character) return;
  try {
    await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/samples/" + encodeURIComponent(sampleId) + "/activate", { method: "POST" });
    await refreshCharacters();
    showToast("Wybrana polska próbka jest teraz referencją tej postaci.");
  } catch (error) { showToast(error.message, true); }
}

async function deleteVoiceSample(sampleId) {
  const character = activeCharacter();
  if (!character || !window.confirm("Usunąć tę próbkę głosu i jej plik audio? Aktywna próbka postaci nie zostanie zmieniona.")) return;
  try {
    const result = await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/samples/" + encodeURIComponent(sampleId), { method: "DELETE" });
    await refreshCharacters();
    showToast(result.cleanup_warning ? "Próbka usunięta z listy, ale nie udało się skasować pliku audio." : "Usunięto próbkę głosu.", Boolean(result.cleanup_warning));
  } catch (error) { showToast(error.message, true); }
}

async function refreshDialogues() {
  const query = new URLSearchParams({ page: String(ui.page), page_size: "35" });
  if (ui.speakerId) query.set("speaker_id", ui.speakerId);
  if (ui.groupId) query.set("group_id", ui.groupId);
  if (ui.search.trim()) query.set("q", ui.search.trim());
  if (ui.missingOnly) query.set("missing_only", "true");
  if (ui.longResrefOnly) query.set("long_resref_only", "true");
  if (ui.audioStatus) query.set("audio_status", ui.audioStatus);
  const result = await api("/api/dialogues?" + query.toString());
  ui.items = result.items;
  ui.pages = result.pages;
  ui.total = result.total;
  renderDialogues();
}

function audioControl(url, label) {
  if (!url) return '<span class="audio-empty">brak nagrania</span>';
  return '<audio controls preload="none" src="' + escapeHtml(url) + '" aria-label="' + escapeHtml(label) + '"></audio>';
}

function renderDialogues() {
  byId("resultCount").textContent = formatNumber(ui.total) + " kwestii";
  byId("pageLabel").textContent = "Strona " + ui.page + " z " + ui.pages;
  byId("previousPage").disabled = ui.page <= 1;
  byId("nextPage").disabled = ui.page >= ui.pages;
  byId("selectPageButton").textContent = ui.items.length && ui.items.every((item) => item.selected) ? "Odznacz stronę" : "Zaznacz stronę";
  const list = byId("dialogueList");
  if (!ui.items.length) {
    list.innerHTML = '<div class="loading-card card-surface">Brak kwestii dla wybranych filtrów.</div>';
    return;
  }
  list.innerHTML = ui.items.map((line) => {
    const statusLabels = { waiting: "OCZEKUJE", queued: "W KOLEJCE", generating: "GENEROWANIE", generated: "GOTOWE", approved: "ZATWIERDZONE", error: "BŁĄD", silent: "CISZA" };
    const status = line.status || "waiting";
    const conflict = line.mapping_conflict ? '<span class="conflict-tag" title="Do paczki trafi ResRef ' + escapeHtml(line.canonical_resref || "brak") + ', ostatnio przypisany w TP2 moda EN.">STRREF WSPÓŁDZIELONY · ' + escapeHtml(line.canonical_speaker_id || "brak wyboru") + ' / ' + escapeHtml(line.canonical_resref || "brak") + '</span>' : "";
    const longResref = line.resref_exceeds_limit ? '<span class="long-resref-tag" title="Oryginalny ResRef moda EN: ' + escapeHtml(line.resref) + '. Do paczki zostanie użyty bezkolizyjny ResRef: ' + escapeHtml(line.package_resref) + '.">RESREF ŹRÓDŁOWY ' + escapeHtml(line.resref) + ' → PACZKA ' + escapeHtml(line.package_resref) + '</span>' : "";
    const translationStatus = line.excluded ? '<span class="conflict-tag">WYKLUCZONA Z PACZKI</span>' : line.silent_audio ? '<span class="group-tag">PUSTY WĘZEŁ · KROPKA · CISZA</span>' : line.polish_text_missing ? '<span class="conflict-tag">BRAK POLSKIEGO TEKSTU</span>' : line.translation_overridden ? '<span class="group-tag">TEKST POPRAWIONY</span>' : "";
    const selectedDisabled = line.polish_text_missing || line.excluded || line.silent_audio;
    const translationValue = line.polish_text_missing ? "" : line.polish_text || "";
    const translationPlaceholder = line.polish_text_missing ? ' placeholder="Wpisz brakujące polskie tłumaczenie…"' : "";
    const translationClass = line.polish_text_missing ? " missing-translation" : "";
    const translationControls = '<div class="translation-editor"><textarea class="translation-input' + translationClass + '" data-translation-text="' + escapeHtml(line.id) + '" rows="2" maxlength="4000" aria-label="Tekst polski dla StrRef ' + line.strref + '"' + translationPlaceholder + '>' + escapeHtml(translationValue) + '</textarea><div><button class="button button-quiet" data-save-translation="' + escapeHtml(line.id) + '">Zapisz polski tekst</button><button class="text-button" data-exclude="' + escapeHtml(line.id) + '" data-excluded="' + (line.excluded ? "true" : "false") + '">' + (line.excluded ? "Przywróć do paczki" : "Wyklucz z paczki") + '</button></div></div>';
    const group = '<span class="group-tag">' + escapeHtml(line.group_name) + '</span>';
    const useVoice = '<button class="voice-use" data-voice-line="' + escapeHtml(line.id) + '" title="Ustaw oryginalne nagranie jako próbkę tej postaci">Ustaw jako próbkę postaci</button>';
    const approve = line.reviewable_audio || status === "approved" ? '<button class="approve-button' + (status === "approved" ? " is-approved" : "") + '" data-review="' + escapeHtml(line.id) + '" data-approved="' + (status === "approved") + '">' + (status === "approved" ? "Cofnij zatwierdzenie" : "Zatwierdź próbkę") + '</button>' : "";
    const original = line.original_audio_url ? audioControl(line.original_audio_url, "Oryginalne audio: " + line.speaker_name) : '<span class="audio-empty">brak oryginalnego audio</span>';
    const generated = line.generated_audio_url ? audioControl(line.generated_audio_url, "Polskie audio: " + line.speaker_name) : line.silent_audio ? '<span class="audio-empty">cisza · plik powstanie w paczce</span>' : '<span class="audio-empty">nie wygenerowano</span>';
    return '<article class="dialogue-card card-surface" data-line="' + escapeHtml(line.id) + '">' +
      '<div class="dialogue-card-top"><input class="row-check" type="checkbox" aria-label="Zaznacz kwestię ' + line.strref + '" data-select="' + escapeHtml(line.id) + '" ' + (line.selected ? "checked" : "") + (selectedDisabled ? " disabled" : "") + '><span class="strref">STRREF ' + line.strref + '</span><span class="speaker-tag">' + escapeHtml(line.speaker_name) + '</span>' + group + conflict + longResref + translationStatus + '<span class="status-tag ' + status + '">' + (statusLabels[status] || status) + '</span>' + useVoice + '</div>' +
      '<div class="dialogue-columns"><section class="text-panel original"><div class="text-head"><span class="label">ORYGINALNY TEKST Z MODA · EN</span></div><div class="line-text">' + escapeHtml(line.english_text || "—") + '</div></section><section class="text-panel polish"><div class="text-head"><span class="label">TEKST ŹRÓDŁOWY · pl_PL/dialog.tlk</span></div><div class="line-text">' + escapeHtml(line.source_polish_text || "Brak tekstu dla tego StrRef.") + '</div></section></div>' + translationControls +
      '<div class="audio-row"><div class="audio-cell"><span class="label">ORYGINAŁ</span>' + original + '</div><div class="audio-cell"><span class="label">POLSKI PODGLĄD</span>' + generated + approve + '</div></div></article>';
  }).join("");
  list.querySelectorAll("[data-select]").forEach((checkbox) => checkbox.addEventListener("change", () => updateSelection([checkbox.dataset.select], checkbox.checked)));
  list.querySelectorAll("[data-voice-line]").forEach((button) => button.addEventListener("click", () => setVoiceFromLine(button.dataset.voiceLine)));
  list.querySelectorAll("[data-review]").forEach((button) => button.addEventListener("click", () => reviewLine(button.dataset.review, button.dataset.approved !== "true")));
  list.querySelectorAll("[data-save-translation]").forEach((button) => button.addEventListener("click", () => saveTranslation(button.dataset.saveTranslation)));
  list.querySelectorAll("[data-exclude]").forEach((button) => button.addEventListener("click", () => excludeTranslation(button.dataset.exclude, button.dataset.excluded !== "true")));
}

function renderSelectionCount() {
  byId("selectionCount").textContent = formatNumber(ui.selected);
  byId("selectedLabel").textContent = formatNumber(ui.selected);
  byId("generateButton").disabled = ui.selected === 0 || Boolean(ui.jobId);
  byId("clearAllSelectionButton").hidden = ui.selected === 0;
  byId("selectionBar").classList.toggle("visible", ui.selected > 0);
  renderCharacterSelectionButton();
}

async function updateSelection(ids, selected, speakerId) {
  const payload = speakerId ? { speaker_id: speakerId, selected } : { ids, selected };
  const result = await api("/api/selection", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
  ui.selected = result.selected;
  for (const [speakerId, counts] of Object.entries(result.character_selection || {})) {
    ui.characters = ui.characters.map((character) => character.speaker_id === speakerId ? { ...character, ...counts } : character);
  }
  renderSelectionCount();
  renderCharacterSelectionButton();
  refreshDialogues().catch((error) => showToast(error.message, true));
}

async function updateCharacterSelection(selected) {
  const character = activeCharacter();
  if (!character) return;
  await updateSelection([], selected, character.speaker_id);
  const latest = activeCharacter();
  showToast(selected
    ? "Zaznaczono " + formatNumber(latest?.package_selected || 0) + " kwestii postaci do paczki."
    : "Odznaczono kwestie postaci.");
}

async function clearAllSelection() {
  const result = await api("/api/selection", { method: "DELETE" });
  ui.selected = result.selected;
  renderSelectionCount();
  await Promise.all([refreshDialogues(), refreshCharacters()]);
}

async function saveTranslation(lineId) {
  const field = document.querySelector('[data-translation-text="' + CSS.escape(lineId) + '"]');
  try {
    await api("/api/dialogues/" + encodeURIComponent(lineId) + "/translation", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: field.value }) });
    await Promise.all([refreshDialogues(), refreshSummary(), refreshPackageReadiness(), refreshCharacters()]);
    showToast("Zapisano tekst dla tego StrRef; przypisanie obejmuje wszystkie jego wystąpienia.");
  } catch (error) { showToast(error.message, true); }
}

async function excludeTranslation(lineId, excluded) {
  try {
    await api("/api/dialogues/" + encodeURIComponent(lineId) + "/translation", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ excluded }) });
    await Promise.all([refreshDialogues(), refreshSummary(), refreshPackageReadiness(), refreshCharacters()]);
  } catch (error) { showToast(error.message, true); }
}

async function setVoiceFromLine(lineId) {
  if (!ui.speakerId) {
    const line = ui.items.find((item) => item.id === lineId);
    ui.speakerId = line ? line.speaker_id : "";
  }
  if (!ui.speakerId) return;
  try {
    await api("/api/voices/" + encodeURIComponent(ui.speakerId) + "/reference", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ line_id: lineId }) });
    await refreshCharacters();
    showToast("Zmieniono próbkę głosu postaci.");
  } catch (error) { showToast(error.message, true); }
}

async function saveVoiceTranscript() {
  const character = activeCharacter();
  if (!character || !character.voice_reference) return;
  const profile = character.voice_reference;
  const payload = profile.kind === "upload" ? { filename: profile.filename, transcript: byId("voiceTranscript").value } : { line_id: profile.line_id, transcript: byId("voiceTranscript").value };
  try {
    await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/reference", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    showToast("Zapisano tekst próbki referencyjnej.");
  } catch (error) { showToast(error.message, true); }
}

async function uploadVoice(file) {
  const character = activeCharacter();
  if (!character || !file) return;
  const body = new FormData();
  body.append("file", file);
  body.append("transcript", byId("voiceTranscript").value);
  Object.entries(voiceControlsPayload()).forEach(([key, value]) => body.append(key, value));
  try {
    await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/upload", { method: "POST", body });
    await refreshCharacters();
    showToast("Nowa próbka została przypisana do " + character.speaker_name + ".");
  } catch (error) { showToast(error.message, true); }
  byId("voiceUpload").value = "";
}

async function reviewLine(lineId, approved) {
  try {
    await api("/api/review/" + encodeURIComponent(lineId), { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approved }) });
    await Promise.all([refreshSummary(), refreshDialogues(), refreshCharacters()]);
  } catch (error) { showToast(error.message, true); }
}

async function startGeneration() {
  try {
    const result = await api("/api/generation", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}) });
    ui.jobId = result.job_id;
    byId("jobPanel").hidden = false;
    byId("jobPanel").classList.remove("done");
    byId("jobLabel").textContent = "Uruchamiam VoxCPM2 na lokalnym GPU…";
    byId("jobFoot").textContent = "W kolejce: " + formatNumber(result.total) + " kwestii";
    renderSelectionCount();
    pollJob();
  } catch (error) { showToast(error.message, true); }
}

async function pollJob() {
  if (!ui.jobId) return;
  try {
    const job = await api("/api/generation/" + encodeURIComponent(ui.jobId));
    const percent = job.total ? Math.round((job.completed / job.total) * 100) : 0;
    byId("jobFill").style.width = percent + "%";
    byId("jobPercent").textContent = percent + "%";
    byId("jobLabel").textContent = job.current ? "Generuję polski głos…" : (job.state === "queued" ? "Zadanie oczekuje w kolejce…" : "Przetwarzanie zakończone");
    byId("jobFoot").textContent = formatNumber(job.completed) + " / " + formatNumber(job.total) + " · błędy: " + formatNumber(job.failed) + (job.current ? " · aktualna kwestia „" + (ui.items.find((line) => line.id === job.current)?.speaker_name || "") + "”" : "");
    if (["completed", "completed_with_errors", "failed"].includes(job.state)) {
      window.clearTimeout(ui.jobTimer);
      ui.jobId = "";
      byId("jobPanel").classList.add("done");
      await Promise.all([refreshSummary(), refreshCharacters(), refreshDialogues(), refreshPackageReadiness()]);
      renderSelectionCount();
      showToast(job.state === "completed" ? "Generowanie zakończone." : "Zadanie zakończone z błędami.", job.failed > 0 || job.state === "failed");
      if (job.errors?.length) byId("jobFoot").textContent += " · " + job.errors.slice(0, 3).map((error) => error.message).join(" | ");
      return;
    }
    await refreshSummary();
    ui.jobTimer = window.setTimeout(pollJob, 1600);
  } catch (error) {
    ui.jobTimer = window.setTimeout(pollJob, 3000);
    showToast(error.message, true);
  }
}

async function buildPackage() {
  try {
    const result = await api("/api/package/build", { method: "POST" });
    ui.packageJobId = result.job_id;
    byId("packageProgress").hidden = false;
    byId("packageStatus").textContent = "Kompiluję instalator i archiwizuję pliki…";
    byId("packageDownload").hidden = true;
    await pollPackageBuild();
  } catch (error) { showToast(error.message, true); }
}

async function pollPackageBuild() {
  if (!ui.packageJobId) return;
  try {
    const job = await api("/api/package/build/" + encodeURIComponent(ui.packageJobId));
    const percent = job.total ? Math.round((job.completed / job.total) * 100) : (job.state === "completed" ? 100 : 0);
    byId("packageFill").style.width = percent + "%";
    if (job.state === "completed") {
      ui.packageJobId = "";
      byId("packageStatus").textContent = "Gotowe: " + job.archive;
      byId("packageDownload").href = job.download_url;
      byId("packageDownload").hidden = false;
      showToast("Zbudowano polską paczkę audio.");
      await refreshPackageReadiness();
      return;
    }
    if (job.state === "failed") {
      ui.packageJobId = "";
      byId("packageStatus").textContent = "Błąd kompilacji: " + job.error;
      await refreshPackageReadiness();
      return;
    }
    byId("packageStatus").textContent = job.state === "queued" ? "Oczekuję na kompilację…" : "Kompiluję pliki paczki…";
    ui.packageTimer = window.setTimeout(pollPackageBuild, 1200);
  } catch (error) {
    ui.packageTimer = window.setTimeout(pollPackageBuild, 2500);
    showToast(error.message, true);
  }
}

function setGroup(groupId) {
  ui.groupId = groupId;
  ui.speakerId = "";
  ui.page = 1;
  document.querySelectorAll(".group-chip").forEach((button) => {
    const selected = button.dataset.group === groupId;
    button.classList.toggle("active", selected);
    button.setAttribute("aria-pressed", String(selected));
  });
  renderCharacters();
  renderVoiceProfile();
  refreshDialogues().catch((error) => showToast(error.message, true));
}

byId("groupFilters").addEventListener("click", (event) => {
  const button = event.target.closest("[data-group]");
  if (button) setGroup(button.dataset.group);
});
byId("characterSearch").addEventListener("input", (event) => { ui.characterSearch = event.target.value; renderCharacters(); });
byId("dialogueSearch").addEventListener("input", (event) => {
  window.clearTimeout(ui.searchTimer);
  ui.searchTimer = window.setTimeout(() => { ui.search = event.target.value; ui.page = 1; refreshDialogues().catch((error) => showToast(error.message, true)); }, 250);
});
byId("missingFilterButton").addEventListener("click", () => {
  ui.missingOnly = !ui.missingOnly;
  ui.page = 1;
  updateMissingFilterButton();
  refreshDialogues().catch((error) => showToast(error.message, true));
});
byId("longResrefFilterButton").addEventListener("click", () => {
  ui.longResrefOnly = !ui.longResrefOnly;
  ui.page = 1;
  updateLongResrefFilterButton();
  refreshDialogues().catch((error) => showToast(error.message, true));
});
document.querySelectorAll("[data-audio-filter]").forEach((button) => {
  button.addEventListener("click", () => {
    ui.audioStatus = ui.audioStatus === button.dataset.audioFilter ? "" : button.dataset.audioFilter;
    ui.page = 1;
    updateAudioFilterCards();
    renderCharacters();
    refreshDialogues().catch((error) => showToast(error.message, true));
  });
});
byId("selectPageButton").addEventListener("click", () => {
  const selected = !(ui.items.length && ui.items.every((item) => item.selected));
  updateSelection(ui.items.map((item) => item.id), selected).catch((error) => showToast(error.message, true));
});
byId("selectCharacterButton").addEventListener("click", () => {
  updateCharacterSelection(byId("selectCharacterButton").dataset.selected === "true").catch((error) => showToast(error.message, true));
});
byId("clearAllSelectionButton").addEventListener("click", () => clearAllSelection().catch((error) => showToast(error.message, true)));
byId("clearSelectionButton").addEventListener("click", () => clearAllSelection().catch((error) => showToast(error.message, true)));
byId("generateButton").addEventListener("click", startGeneration);
byId("buildPackageButton").addEventListener("click", buildPackage);
byId("previousPage").addEventListener("click", () => { ui.page = Math.max(1, ui.page - 1); refreshDialogues().catch((error) => showToast(error.message, true)); });
byId("nextPage").addEventListener("click", () => { ui.page = Math.min(ui.pages, ui.page + 1); refreshDialogues().catch((error) => showToast(error.message, true)); });
byId("voiceUpload").addEventListener("change", (event) => uploadVoice(event.target.files[0]));
byId("voiceTranscript").addEventListener("change", saveVoiceTranscript);
byId("voiceMode").addEventListener("change", () => {
  updateVoiceModeForm(byId("voiceMode").value);
  saveVoiceSettings();
});
byId("voiceAccent").addEventListener("change", saveVoiceSettings);
byId("voicePitch").addEventListener("change", saveVoiceSettings);
byId("voiceTimbre").addEventListener("change", saveVoiceSettings);
byId("voiceStyle").addEventListener("change", saveVoiceSettings);
byId("generateVoiceSample").addEventListener("click", generateVoiceSample);

async function init() {
  try {
    await Promise.all([refreshSummary(), refreshCharacters(), refreshPackageReadiness()]);
    renderCharacters();
    await refreshDialogues();
  } catch (error) {
    byId("dialogueList").innerHTML = '<div class="loading-card card-surface">' + escapeHtml(error.message) + '</div>';
    showToast(error.message, true);
  }
}

init();
