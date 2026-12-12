"use strict";

const gameVoices = (() => {
  const pageSize = 12;
  const search = document.getElementById("gameVoiceSearch");
  const cards = document.getElementById("gameVoiceCards");
  const status = document.getElementById("gameVoiceStatus");
  const previous = document.getElementById("gameVoicePrevious");
  const next = document.getElementById("gameVoiceNext");
  const pageInput = document.getElementById("gameVoicePageInput");
  const pageCountLabel = document.getElementById("gameVoicePageCount");
  const pageGo = document.getElementById("gameVoicePageGo");
  const panel = document.getElementById("gameVoiceLibrary");
  const scopes = panel.querySelectorAll("[data-game-scope]");
  const targetLabel = document.getElementById("gameVoiceTarget");
  const ownerFilter = document.getElementById("gameVoiceOwner");
  const evidenceFilter = document.getElementById("gameVoiceEvidence");
  const qualityFilter = document.getElementById("gameVoiceQuality");
  const filters = [ownerFilter, evidenceFilter, qualityFilter];

  function clearFilters() {
    search.value = "";
    filters.forEach((field) => { field.value = ""; });
  }

  function renderOwners(names) {
    const previousValue = ownerFilter.value;
    const existing = Array.from(ownerFilter.options).slice(2);
    if (existing.length === names.length && existing.every((option, i) => option.value === names[i])) return;
    existing.forEach((option) => option.remove());
    ownerFilter.append(...names.map((name) => new Option(name, name)));
    ownerFilter.value = names.includes(previousValue) || previousValue === "__unknown__" ? previousValue : "";
  }

  let speakerId = "";
  let scope = "confirmed";
  let offset = 0;
  let pageCount = 1;
  let request = 0;
  let timer;
  let saving = false;
  let loadedQuery = "";

  function updateTarget() {
    const target = activeVoiceProfile();
    if (!panel.hidden && speakerId !== (target?.speaker_id || "")) {
      load();
      return;
    }
    const reference = target?.voice_reference;
    cards.querySelectorAll("button").forEach((button) => {
      const active = reference?.kind === "game_pl" && reference.game_resref === button.dataset.gameVoice;
      button.disabled = saving || !target || active;
      button.textContent = target
        ? localizedText(active ? "Aktywny wzorzec" : "Ustaw jako wzorzec") + " · " + (target.speaker_name || "Narrator")
        : localizedText("Najpierw wybierz postać po lewej");
    });
  }

  function renderScopes(counts = {}) {
    scopes.forEach((button) => {
      const key = button.dataset.gameScope;
      button.disabled = (!speakerId || speakerId === "narrator") && key !== "all";
      button.classList.toggle("is-active", scope === key);
      button.setAttribute("aria-pressed", String(scope === key));
      const resetsFilters = key !== "all" && (ownerFilter.value || evidenceFilter.value);
      button.querySelector("b").textContent = !resetsFilters && Number.isFinite(counts[key]) ? "· " + formatNumber(counts[key]) : "";
    });
  }

  function card(item) {
    const id = escapeHtml(item.id);
    const url = "/api/game-voices/" + encodeURIComponent(item.id) + "/audio";
    const sources = { cre: "Plik postaci (CRE)", dlg: "Dialog (DLG)", prefix: "Kod nagrania" };
    const qualities = { good: "Kandydat na wzorzec", short: "Krótkie nagranie", reaction: "Możliwa reakcja" };
    const source = localizedText(sources[item.evidence] || "Brak przypisania");
    const quality = localizedText(qualities[item.quality] || "Do sprawdzenia");
    const duration = Number.isFinite(item.duration_seconds) && item.duration_seconds > 0
      ? item.duration_seconds.toLocaleString(currentLocale(), { maximumFractionDigits: 1 }) + " s"
      : "—";
    const owner = escapeHtml(item.speaker_name || localizedText("Nieustalona postać"));
    const label = localizedText(item.evidence === "prefix" ? "Prawdopodobna postać" : "Postać z nagrania");
    return '<article class="voice-pattern-card"><div class="voice-pattern-heading"><div><span>' + escapeHtml(label)
      + '</span><strong class="game-voice-owner">' + owner + '</strong><span>' + id + ' · ' + escapeHtml(source) + '</span></div>'
      + (item.recommended ? '<strong class="voice-pattern-source">' + escapeHtml(localizedText("Polecany wzorzec")) + '</strong>' : "")
      + '</div><div class="voice-pattern-meta"><span>' + duration + '</span><span>' + escapeHtml(quality) + '</span></div>'
      + '<p class="voice-pattern-transcript">' + escapeHtml(item.text || "—") + '</p>'
      + '<div class="voice-pattern-audio">' + audioControl(url, item.id) + '</div>'
      + '<div class="voice-pattern-actions"><button type="button" class="button button-primary" data-game-voice="' + id + '"></button></div></article>';
  }

  async function load(start = 0) {
    clearTimeout(timer);
    const target = activeVoiceProfile();
    const selected = target?.speaker_id || "";
    if (selected !== speakerId) {
      speakerId = selected;
      clearFilters();
      start = 0;
      scope = speakerId && speakerId !== "narrator" ? "confirmed" : "all";
    }
    if (!speakerId) scope = "all";
    targetLabel.textContent = target
      ? localizedText("Cel przypisania:") + " " + (target.speaker_name || "Narrator")
      : localizedText("Najpierw wybierz postać po lewej");
    renderScopes();
    const current = ++request;
    previous.disabled = next.disabled = pageInput.disabled = pageGo.disabled = true;
    cards.replaceChildren();
    status.textContent = localizedText("Wczytuję nagrania…");
    const params = new URLSearchParams({ query: search.value.trim(), speaker_id: speakerId, scope, owner: ownerFilter.value, evidence: evidenceFilter.value, quality: qualityFilter.value, offset: start, limit: pageSize });
    try {
      const { items, total, counts, owners } = await api("/api/game-voices?" + params);
      if (request !== current) return;
      if (!Array.isArray(owners)) throw new Error(localizedText("Uruchom ponownie Voice Studio, aby wczytać przypisania postaci."));
      renderOwners(owners);
      renderScopes(counts);
      loadedQuery = search.value.trim();
      pageCount = Math.max(1, Math.ceil(total / pageSize));
      if (total && start >= total) return load((pageCount - 1) * pageSize);
      offset = total ? start : 0;
      const currentPage = Math.floor(offset / pageSize) + 1;
      pageInput.value = String(currentPage);
      pageInput.max = String(pageCount);
      pageCountLabel.textContent = String(pageCount);
      pageInput.disabled = pageGo.disabled = pageCount === 1;
      cards.innerHTML = items.map(card).join("");
      updateTarget();
      status.textContent = total
        ? (start + 1) + "–" + (start + items.length) + " / " + formatNumber(total)
        : localizedText(scope === "all" || loadedQuery ? "Brak pasujących nagrań." : "Brak nagrań w tej grupie. Sprawdź pozostałe grupy.");
      previous.disabled = !offset;
      next.disabled = offset + items.length >= total;
    } catch (error) {
      if (request === current) status.textContent = error.message;
    }
  }

  async function activate(event) {
    const id = event.target.closest("[data-game-voice]")?.dataset.gameVoice;
    const target = activeVoiceProfile();
    if (!id || !target || saving || target.speaker_id !== speakerId) return;
    saving = true;
    updateTarget();
    try {
      await api("/api/voices/" + encodeURIComponent(target.speaker_id) + "/game-reference", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id }),
      });
      await refreshCharacters();
      showToast(localizedText("Aktywny wzorzec") + " · " + (target.speaker_name || "Narrator") + " · " + id);
    } catch (error) {
      showToast(error.message, true);
    } finally {
      saving = false;
      updateTarget();
    }
  }

  scopes.forEach((button) => button.addEventListener("click", () => {
    scope = button.dataset.gameScope;
    if (scope !== "all") {
      ownerFilter.value = "";
      evidenceFilter.value = "";
    }
    load();
  }));
  filters.forEach((field) => field.addEventListener("change", () => {
    if (field === ownerFilter || field === evidenceFilter) scope = "all";
    load();
  }));
  document.getElementById("gameVoiceClear").addEventListener("click", () => {
    clearFilters();
    scope = "all";
    load();
  });
  search.addEventListener("input", () => {
    ++request;
    clearTimeout(timer);
    timer = setTimeout(load, 250);
  });
  cards.addEventListener("click", activate);
  previous.addEventListener("click", () => load(Math.max(0, offset - pageSize)));
  next.addEventListener("click", () => load(offset + pageSize));
  const goToPage = () => {
    const page = Number(pageInput.value);
    const currentPage = Math.floor(offset / pageSize) + 1;
    if (!Number.isSafeInteger(page) || page < 1 || page > pageCount) {
      pageInput.value = String(currentPage);
      return;
    }
    clearTimeout(timer);
    if (page !== currentPage || search.value.trim() !== loadedQuery) load((page - 1) * pageSize);
  };
  pageGo.addEventListener("click", goToPage);
  pageInput.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    goToPage();
  });
  return { load, updateTarget };
})();
