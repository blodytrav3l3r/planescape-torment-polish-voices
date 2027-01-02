const CHARACTER_ROSTER_CHUNK_SIZE = 80;
const DIALOGUE_PAGE_SIZE = 35;
const DIALOGUE_BUFFER_PAGE_SIZE = 500;
let localizedCharacterNames = null;
let localizedCharacterNamesRequest = null;
let sigilCatalogRequestId = 0;
let sigilCatalogRequestController = null;

let ui = {
  characters: [],
  charactersLoading: false,
  characterLoadError: "",
  narratorProfile: null,
  narratorReview: null,
  voiceProfilesBySpeaker: {},
  voiceProfileRequestId: 0,
  voiceLibraryCharacters: null,
  voiceLibraryNarrator: null,
  voiceLibraryLoadPromise: null,
  voiceLibraryGeneration: 0,
  pronunciationRules: [],
  pronunciationRulesSpeakerId: "",
  pronunciationRulesRequestId: 0,
  activeTab: "dialogues",
  namelessReturnTab: "dialogues",
  dialogueSource: "dialogues",
  sigilCatalogPage: 0,
  sigilCatalogPages: 1,
  sigilCatalogTotal: 0,
  sigilCatalogItems: [],
  sigilCatalogCharacters: [],
  sigilGameNpcs: [],
  sigilGameNpcDialog: "",
  sigilCatalogSpeakerId: "",
  sigilCatalogSelectedRefs: [],
  sigilCatalogSelectedLineIds: [],
  sigilCatalogSelectedNamelessRefs: [],
  sigilCatalogLoaded: false,
  sigilCatalogSummary: {},
  sigilDubbingBulkBusy: false,
  sigilCatalogLanguage: "PL",
  sigilCatalogSearchTimer: 0,
  localModelId: "voxcpm2",
  localModels: [],
  localModelInstallJob: null,
  localModelInstallTimer: 0,
  localModelsRequestId: 0,
  hybridPage: 1,
  hybridPages: 1,
  hybridTotal: 0,
  hybridLines: [],
  hybridSelectedIds: new Set(),
  hybridStatusFilter: "all",
  hybridSpeakerFilter: "",
  hybridGroupFilter: "",
  hybridSearch: "",
  hybridDetailLineId: "",
  hybridRequestId: 0,
  hybridQueue: { active: null, jobs: [] },
  hybridPreflight: null,
  sigilHybridPreflight: null,
  hybridQueueTimer: 0,
  hybridModelTimer: 0,
  hybridLoaded: false,
  hybridSearchTimer: 0,
  revoicedCoverageLoaded: false,
  revoicedCoverageLoading: false,
  revoicedCoverageItems: [],
  revoicedCoverageSummary: {},
  revoicedCoveragePage: 1,
  revoicedCoveragePages: 1,
  revoicedCoverageTotal: 0,
  revoicedCoverageRequestId: 0,
  revoicedCoverageSearchTimer: 0,
  revoicedBatchSelection: new Map(),
  revoicedBatchRunning: false,
  revoicedBatchStopRequested: false,
  revoicedSelectedSpeakerId: "narrator",
  revoicedSelectedItem: null,
  profileSpeakerId: "narrator",
  summary: null,
  modelAudioCounts: null,
  packageModelVersionsRequestId: 0,
  items: [],
  speakerId: "",
  groupId: "",
  referenceReviewOnly: false,
  search: "",
  dialogueRequestController: null,
  dialoguePageNavigation: false,
  dialogueBuffer: null,
  characterSearch: "",
  characterListLimit: CHARACTER_ROSTER_CHUNK_SIZE,
  page: 1,
  pages: 1,
  total: 0,
  selected: 0,
  jobId: "",
  jobTimer: 0,
  jobPollToken: 0,
  notifiedGenerationJobIds: new Set(),
    generationRateRefreshInProgress: false,
  searchTimer: 0,
  projectMetricsRefreshTimer: 0,
  sampleSpeakerId: "",
  referenceOptionsSpeakerId: "",
  referenceAssignmentBusy: false,
  referenceCatalogItems: [],
  referenceCatalogOffset: 0,
  referenceCatalogTotal: 0,
  referenceCatalogRequestId: 0,
  referenceCatalogTimer: 0,
  trimSpeakerId: "",
  trimSourceLineId: "",
  trimSourceItems: [],
  trimTranscriptBySource: {},
  trimSourceOffset: 0,
  trimSourceTotal: 0,
  trimSourceTimer: 0,
  trimSourceRequestId: 0,
  trimStopHandler: null,
  trimPreviewRequestId: 0,
  packageJobId: "",
  packageTimer: 0,
  packageLogSequence: 0,
  packageReleases: [],
  packageHistoryRequestId: 0,
  packageBuildJobs: [],
  packageJobsRequestId: 0,
  packageJobsRefreshTimer: 0,
  packageReady: false,
  runtimeTimer: 0,
  runtimeRequestId: 0,
  serverLogTimer: 0,
  progressCount: 0,
  progressSequence: 0,
  progressOperations: [],
  listLoadingSequence: 0,
  listLoadingOperations: [],
  reviewBulkInProgress: false,
  dubbingBulkUpdateBusy: false,
  characterSelectionBusy: false,
  engineId: "voxcpm2",
  globalInferenceSteps: 30,
  voiceStepsChanged: false,
  modelStatus: "unloaded",
  supportsGenerationRecovery: false,
  engineChangeInProgress: false,
  missingOnly: false,
  hidePolishAudio: false,
  longResrefOnly: false,
  audioStatus: "",
  audioLibraryPage: 1,
  voicePatternPage: 1,
  voicePatternPages: 1,
  voiceLocalFiles: [],
  voiceLocalFilesLoaded: false,
  voiceLocalFilesLoading: false,
  voiceLocalFilesSelected: new Set(),
  voiceLocalFilesBusy: false,
  audioLibraryPages: 1,
  audioLibraryRequestId: 0,
  audioLibraryProgressTimer: 0,
  audioLibraryItems: [],
  audioLibraryTotal: 0,
  audioLibraryLoaded: false,
  audioLibraryStale: false,
  audioLibraryRevision: 0,
  audioLibraryInitialLoadPromise: null,
  audioLibraryLoadError: null,
  namelessAudioPage: 1,
  namelessAudioPages: 1,
  namelessAudioTotal: 0,
  namelessAudioItems: [],
  namelessAudioLoaded: false,
  namelessAudioStale: true,
  namelessAudioRequestId: 0,
  namelessAudioTimer: 0,
  namelessAudioSelection: new Map(),
  namelessAudioActiveEngine: "",
  audioLibrarySelected: new Set(),
  audioVersionSelected: new Map(),
  audioActiveSwitching: new Set(),
  audioVersionDeletionJobId: "",
  audioVersionDeletionInProgress: false,
  audioVersionDeletionTimer: 0,
  audioVersionDeletionClearSelection: false,
  audioVersionSelectionJobId: "",
  audioVersionSelectionInProgress: false,
  audioVersionSelectionTimer: 0,
  audioSelectionInProgress: false,
  audioConversionJobId: "",
  audioConversionTimer: 0,
  audioLibraryTimer: 0,
  audioSettingsLoaded: false,
  audioQualityBusy: new Set(),
  audioQualityReports: {},
};

const byId = (id) => document.getElementById(id);
const ACTIVE_GENERATION_STORAGE_KEY = "planescape-active-generation-id";
const RUNTIME_PANEL_COLLAPSED_STORAGE_KEY = "planescape-runtime-panel-collapsed";
const GENERATION_COMPLETION_SOUND_STORAGE_KEY = "planescape-generation-completion-sound";
const ORIGINAL_DUBBING_COLLAPSED_STORAGE_KEY = "planescape-original-dubbing-collapsed";
let validatedGameLocation = "";
let gameLocationTasksActive = false;
let validatedModelsLocation = "";
let modelsLocationTasksActive = false;
let generationCompletionAudioContext = null;
const localizedText = (value) => window.StudioI18n?.t(value) ?? value;
const audioVersionSelectionKey = (lineId, filename) => JSON.stringify([lineId, filename]);
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[character]));
const currentLocale = () => window.StudioI18n?.locale === "en" ? "en-US" : "pl-PL";
const formatNumber = (value) => new Intl.NumberFormat(currentLocale()).format(value || 0);
const formatDuration = (seconds) => {
  if (!Number.isFinite(seconds)) return window.StudioI18n?.locale === "en" ? "Calculating…" : "Obliczam…";
  const total = Math.max(0, Math.round(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const remainder = total % 60;
  if (window.StudioI18n?.locale === "en") return hours ? `${hours} hr ${minutes} min` : minutes ? `${minutes} min ${remainder} sec` : `${remainder} sec`;
  return hours ? `${hours} godz. ${minutes} min` : minutes ? `${minutes} min ${remainder} s` : `${remainder} s`;
};
const formatGigabytes = (bytes) => Number.isFinite(bytes) ? (bytes / (1024 ** 3)).toLocaleString(currentLocale(), { maximumFractionDigits: 1 }) + " GB" : "—";
const formatAudioSize = (bytes) => Number.isFinite(bytes) ? bytes >= 1024 ** 3 ? (bytes / (1024 ** 3)).toLocaleString(currentLocale(), { maximumFractionDigits: 2 }) + " GB" : (bytes / (1024 ** 2)).toLocaleString(currentLocale(), { maximumFractionDigits: 1 }) + " MB" : "—";

function requestedPage(input, pageCount, currentPage) {
  const page = Number(input.value);
  if (!Number.isSafeInteger(page) || page < 1 || page > pageCount) {
    input.value = String(currentPage);
    return null;
  }
  return page;
}

function bindPageJump(inputId, buttonId, getPageCount, getCurrentPage, navigate) {
  const input = byId(inputId);
  const goToPage = () => {
    const page = requestedPage(input, getPageCount(), getCurrentPage());
    if (page !== null) navigate(page);
  };
  byId(buttonId).addEventListener("click", goToPage);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      goToPage();
    }
  });
}

function createApiRequestTimeout(signal) {
  const controller = new AbortController();
  const relayAbort = () => controller.abort(signal.reason);
  if (signal?.aborted) relayAbort();
  else signal?.addEventListener("abort", relayAbort, { once: true });
  const timeoutId = window.setTimeout(() => controller.abort(new Error(localizedText("Brak odpowiedzi serwera po 120 s."))), 120_000);
  return {
    signal: controller.signal,
    dispose() {
      window.clearTimeout(timeoutId);
      signal?.removeEventListener("abort", relayAbort);
    },
  };
}

function createRequestDeadline(timeoutMs, message) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(new Error(localizedText(message))), timeoutMs);
  return {
    signal: controller.signal,
    dispose() { window.clearTimeout(timeoutId); },
  };
}

async function api(path, options, onProgress) {
  onProgress?.(0);
  const requestTimeout = createApiRequestTimeout(options?.signal);
  try {
    const requestOptions = requestTimeout ? { ...(options || {}), signal: requestTimeout.signal } : options;
    const response = await fetch(path, requestOptions);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(typeof data.detail === "string" ? data.detail : data.detail?.message || "Nie udało się połączyć z lokalnym serwerem.");
      error.status = response.status;
      throw error;
    }
    return data;
  } finally {
    requestTimeout?.dispose();
  }
}

async function apiWithProgressStream(path, onProgress, options = {}) {
  const requestTimeout = createApiRequestTimeout(options.signal);
  try {
    const response = await fetch(path, requestTimeout ? { signal: requestTimeout.signal } : undefined);
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === "string" ? data.detail : data.detail?.message || "Nie udało się połączyć z lokalnym serwerem.");
    }
    if (!response.body) throw new Error(localizedText("Serwer nie udostępnił strumienia postępu."));
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let result;
    let completed = false;
    const processEvent = (block) => {
      const data = block.split(/\r?\n/).filter((line) => line.startsWith("data:")).map((line) => line.slice(5).trimStart()).join("\n");
      if (!data) return;
      const event = JSON.parse(data);
      if (event.type === "progress") {
        const percent = event.total > 0 ? Math.min(99, Math.floor((event.completed / event.total) * 100)) : 0;
        onProgress?.(percent, event.detail || "");
      } else if (event.type === "complete") {
        result = event.result;
        completed = true;
      } else if (event.type === "error") {
        throw new Error(localizedText(event.message || "Nie udało się wczytać danych modułu."));
      }
    };
    while (true) {
      const chunk = await reader.read();
      buffer += decoder.decode(chunk.value || new Uint8Array(), { stream: !chunk.done });
      const blocks = buffer.split(/\r?\n\r?\n/);
      buffer = blocks.pop() || "";
      blocks.forEach(processEvent);
      if (chunk.done) break;
    }
    if (buffer.trim()) processEvent(buffer);
    if (!completed) throw new Error(localizedText("Serwer przerwał przesyłanie postępu przed końcem wczytywania."));
    return result;
  } finally {
    requestTimeout?.dispose();
  }
}

function audioOutputProfileFromForm() {
  return {
    format: byId("audioFormat").value,
    quality: byId("audioQuality").value,
    sample_rate: byId("audioSampleRate").value,
  };
}

function renderAudioLibraryRow(item) {
  const variants = Array.isArray(item.variants) ? item.variants : [];
  const activeSwitchDisabled = ui.audioActiveSwitching.has(item.id);
  const variantCards = variants.map((variant) => {
    const selected = ui.audioVersionSelected.has(audioVersionSelectionKey(item.id, variant.filename));
    const versionActionsDisabled = ui.audioVersionDeletionJobId || ui.audioVersionDeletionInProgress || ui.audioVersionSelectionJobId || ui.audioVersionSelectionInProgress || activeSwitchDisabled;
    const activeLabel = variant.active ? '<span class="audio-variant-protected">AKTYWNA · CHRONIONA</span>' : `<label class="audio-variant-select"><input type="checkbox" data-audio-version-select data-line-id="${escapeHtml(item.id)}" data-filename="${escapeHtml(variant.filename)}" aria-label="Zaznacz wersję ${escapeHtml(variant.format.toUpperCase())} dla STRREF ${escapeHtml(item.strref)}" ${selected ? "checked" : ""} ${versionActionsDisabled ? "disabled" : ""}><span>Zaznacz</span></label>`;
    const actions = variant.active
      ? '<span class="audio-variant-active-note">Aktywnego pliku nie można usunąć.</span>'
      : `<div class="audio-variant-card-actions"><button type="button" class="button button-quiet" data-audio-set-active="${escapeHtml(item.id)}" data-audio-filename="${escapeHtml(variant.filename)}" ${activeSwitchDisabled ? "disabled" : ""}>Ustaw aktywną</button><button type="button" class="button button-danger" data-audio-version-delete data-line-id="${escapeHtml(item.id)}" data-filename="${escapeHtml(variant.filename)}" ${versionActionsDisabled || activeSwitchDisabled ? "disabled" : ""}>Usuń wersję</button></div>`;
    return `<article class="audio-variant-card${variant.active ? " is-active" : ""}${selected ? " is-selected" : ""}"><div class="audio-variant-card-heading"><strong>${escapeHtml(variant.format.toUpperCase())}</strong>${activeLabel}</div><span class="audio-variant-card-size">${formatAudioSize(variant.size_bytes)}</span><small><span class="label">UTWORZONO</span> ${formatAudioCreatedAt(variant.created_at)}${variant.recovered ? " · odnaleziona na dysku" : ""}</small>${actions}</article>`;
  }).join("");
  const audio = `<audio controls preload="none" src="/api/media/generated/${encodeURIComponent(item.id)}?v=${encodeURIComponent(item.active_file || "")}"></audio>`;
  const tags = `<span class="audio-file-tag">STRREF ${escapeHtml(item.strref)}</span><span class="audio-file-tag">${escapeHtml(item.group_name)}</span><span class="audio-file-tag">${item.approved ? "ZATWIERDZONE" : "NIEZATWIERDZONE"}</span>`;
  return `<article class="audio-library-row" data-audio-library-row="${escapeHtml(item.id)}"><label class="audio-library-row-check"><input type="checkbox" data-audio-select="${escapeHtml(item.id)}" aria-label="Zaznacz STRREF ${escapeHtml(item.strref)}" ${ui.audioLibrarySelected.has(item.id) ? "checked" : ""}></label><div class="audio-library-row-main"><div class="audio-library-row-heading"><strong>${escapeHtml(item.speaker_name)}</strong>${tags}</div><small>STRREF ${escapeHtml(item.strref)} · ${escapeHtml(item.format.toUpperCase())} · ${formatAudioSize(item.size_bytes)} · ${variants.length} wersji</small>${audio}<div class="audio-variant-grid" aria-label="Warianty pliku audio">${variantCards}</div></div></article>`;
}

function renderAudioLibraryRows(items) {
  const list = byId("audioLibraryList");
  if (!items.length) {
    list.innerHTML = '<div class="audio-library-empty">Brak wygenerowanych plików w tym widoku.</div>';
    updateAudioVersionSelectionControls();
    return;
  }
  list.innerHTML = items.map(renderAudioLibraryRow).join("");
  updateAudioVersionSelectionControls();
}

function renderNamelessAudioRows(items) {
  const list = byId("namelessAudioList");
  if (!items.length) {
    list.innerHTML = `<div class="audio-library-empty">${localizedText("Brak odpowiedzi pasujących do filtrów.")}</div>`;
    updateNamelessAudioControls();
    return;
  }
  list.innerHTML = items.map((item) => {
    const versions = Array.isArray(item.versions) ? item.versions : [];
    const players = versions.length ? versions.map((version, index) => {
      const key = namelessAudioSelectionKey(item.strref, version.id);
      const selected = ui.namelessAudioSelection.has(key);
      const files = Array.isArray(version.files) ? version.files : [];
      const fileCards = files.length ? files.map((file) => {
        const format = file.format.toUpperCase();
        const freshness = file.format === "ogg" ? ` · ${localizedText(file.current === false ? "nieaktualne" : "aktualne")}` : "";
        return `<div class="audio-nameless-file"><div class="audio-nameless-file-heading"><strong>${escapeHtml(format)}</strong><small>${formatAudioSize(file.size_bytes)}${freshness}</small></div><audio controls preload="none" src="${escapeHtml(file.audio_url)}" aria-label="${localizedText("Odsłuch STRREF ")}${escapeHtml(item.strref)} · ${escapeHtml(format)}"></audio></div>`;
      }).join("") : `<small class="audio-nameless-no-audio">${localizedText("Brak wygenerowanego pliku audio.")}</small>`;
      const status = version.approved && version.current ? "ZATWIERDZONE" : version.current ? "DO ODSŁUCHU" : "NIEAKTUALNE";
      return `<article class="audio-nameless-version${selected ? " is-selected" : ""}"><header><label class="audio-variant-select"><input type="checkbox" data-nameless-audio-select data-strref="${escapeHtml(item.strref)}" data-version="${escapeHtml(version.id)}" data-engine="${escapeHtml(version.engine || "")}" data-current="${version.current ? "true" : "false"}" data-approved="${version.approved ? "true" : "false"}" ${selected ? "checked" : ""}><span>${localizedText("Zaznacz wersję")}</span></label><div class="audio-nameless-version-meta"><strong>${localizedText("Wersja")} ${index + 1} · ${escapeHtml(version.engine || localizedText("silnik nieznany"))}</strong><small>${localizedText(status)} · ${version.current ? localizedText("aktualna") : localizedText("nieaktualna")}</small></div><div class="audio-nameless-version-actions">${version.current && !version.approved ? `<button type="button" class="button button-quiet" data-nameless-audio-approve data-strref="${escapeHtml(item.strref)}" data-version="${escapeHtml(version.id)}">${localizedText("Zatwierdź")}</button>` : ""}<button type="button" class="button button-danger" data-nameless-audio-delete data-strref="${escapeHtml(item.strref)}" data-version="${escapeHtml(version.id)}">${localizedText("Usuń wersję")}</button></div></header><div class="audio-nameless-files">${fileCards}</div></article>`;
    }).join("") : `<small class="audio-nameless-no-audio">${localizedText("Brak wygenerowanego pliku audio.")}</small>`;
    const status = { approved: "ZATWIERDZONE", review: "DO ODSŁUCHU", outdated: "NIEAKTUALNE", other_engine: "INNY MODEL", missing: "BEZ AUDIO" }[item.status] || "AUDIO";
    const resref = item.resref || `PN${Number(item.strref).toString(16).toUpperCase().padStart(6, "0")}`;
    return `<article class="audio-library-row audio-nameless-row"><header class="audio-nameless-item-heading"><div class="audio-library-row-heading"><strong>${localizedText("Bezimienny")}</strong><span class="audio-file-tag">STRREF ${escapeHtml(item.strref)}</span><span class="audio-file-tag">${escapeHtml(resref)}</span><span class="audio-file-tag">${localizedText(status)}</span></div><span class="audio-nameless-version-count">${formatNumber(versions.length)} ${localizedText("wersji audio")}</span></header><p class="audio-nameless-text">${escapeHtml(item.polish || `(${localizedText("brak polskiego tekstu")})`)}</p><div class="audio-nameless-translation"><span class="label">TEKST ANGIELSKI</span><p>${escapeHtml(item.english || "—")}</p></div><div class="audio-nameless-version-list">${players}</div></article>`;
  }).join("");
  updateNamelessAudioControls();
}

const namelessAudioSelectionKey = (strref, version) => `${strref}:${version}`;

function updateNamelessAudioControls() {
  const selected = [...ui.namelessAudioSelection.values()];
  const currentEngine = selected.filter((item) => item.engine === ui.namelessAudioActiveEngine && item.current && !item.approved);
  byId("namelessAudioSelectionCount").textContent = `${formatNumber(selected.length)} ${localizedText("wersji zaznaczonych")}`;
  byId("namelessAudioConvertSelected").disabled = !selected.length || Boolean(ui.audioConversionJobId);
  byId("namelessAudioApproveSelected").disabled = !currentEngine.length || Boolean(ui.audioConversionJobId);
  byId("namelessAudioDeleteSelected").disabled = !selected.length || selected.length > 250 || Boolean(ui.audioConversionJobId);
  byId("namelessAudioDeleteSelected").title = selected.length > 250 ? localizedText("Usuwaj maksymalnie 250 wersji naraz.") : "";
  byId("namelessAudioClearSelection").disabled = !selected.length;
  byId("namelessAudioSelectPage").disabled = !ui.namelessAudioItems.length || Boolean(ui.audioConversionJobId);
  byId("namelessAudioSelectFiltered").disabled = Boolean(ui.audioConversionJobId);
  byId("namelessAudioSelectMissingOgg").disabled = Boolean(ui.audioConversionJobId);
  byId("namelessAudioSelectWithOgg").disabled = Boolean(ui.audioConversionJobId);
}

function selectNamelessAudioVersions(items) {
  const next = new Map(ui.namelessAudioSelection);
  items.forEach((item) => next.set(namelessAudioSelectionKey(item.strref, item.version), item));
  ui.namelessAudioSelection = next;
  renderNamelessAudioRows(ui.namelessAudioItems);
}

async function selectFilteredNamelessAudioVersions(format = "all") {
  const params = new URLSearchParams({
    query: byId("namelessAudioSearch").value,
    status: byId("namelessAudioStatus").value,
    format,
  });
  byId("namelessAudioProgress").hidden = false;
  byId("namelessAudioProgress").textContent = localizedText("Pobieram listę wersji audio Bezimiennego…");
  try {
    const result = await api(`/api/nameless/audio-files?${params}`);
    selectNamelessAudioVersions(result.items || []);
    showToast(`${localizedText("Zaznaczono wersje audio:")} ${formatNumber(result.total || 0)}.`);
  } catch (error) {
    showToast(error.message, true);
  } finally {
    byId("namelessAudioProgress").hidden = true;
  }
}

async function deleteSelectedNamelessAudioVersions(items) {
  if (!items.length || items.length > 250 || ui.audioConversionJobId) return;
  if (!window.confirm(`${localizedText("Usunąć zaznaczone wersje Bezimiennego wraz z powiązanymi plikami WAV i OGG?")}\n${formatNumber(items.length)} ${localizedText("wersji audio")}`)) return;
  byId("namelessAudioProgress").hidden = false;
  byId("namelessAudioProgress").textContent = localizedText("Usuwam zaznaczone wersje audio Bezimiennego…");
  try {
    const result = await api("/api/nameless/audio", { method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ items: items.map(({ strref, version }) => ({ strref, version })) }) });
    ui.namelessAudioSelection = new Map();
    showToast(result.cleanup_warning || `${localizedText("Usunięto wersje audio:")} ${formatNumber(result.deleted)}.`, Boolean(result.cleanup_warning));
    await loadNamelessAudioLibrary();
  } catch (error) {
    showToast(error.message, true);
  } finally {
    byId("namelessAudioProgress").hidden = true;
  }
}

async function convertSelectedNamelessAudioToOgg() {
  const items = [...ui.namelessAudioSelection.values()];
  if (!items.length || ui.audioConversionJobId) return;
  if (!window.confirm(`${localizedText("Utworzyć brakujące OGG dla zaznaczonych wersji Bezimiennego?")}\n${formatNumber(items.length)} ${localizedText("wersji audio")}`)) return;
  try {
    const result = await api("/api/audio/conversions", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ scope: "nameless_selected", nameless_items: items.map(({ strref, version }) => ({ strref, version })), profile: { ...audioOutputProfileFromForm(), format: "ogg" }, mode: "variant" }) });
    ui.audioConversionJobId = result.job_id;
    updateAudioSelectionCount();
    await pollAudioConversion(result.job_id);
    await loadNamelessAudioLibrary();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function approveSelectedNamelessAudioVersions() {
  const items = [...ui.namelessAudioSelection.values()]
    .filter((item) => item.engine === ui.namelessAudioActiveEngine && item.current && !item.approved)
    .map(({ strref, version }) => ({ strref, version }));
  if (!items.length || ui.audioConversionJobId) return;
  try {
    const result = await api("/api/nameless/review", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ items, approved: true }) });
    showToast(`${localizedText("Zatwierdzono aktualne wersje:")} ${formatNumber(result.updated)} · ${localizedText("pominięto:")} ${formatNumber(result.skipped)}.`);
    await loadNamelessAudioLibrary();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function loadNamelessAudioLibrary() {
  const requestId = ++ui.namelessAudioRequestId;
  const params = new URLSearchParams({
    query: byId("namelessAudioSearch").value,
    status: byId("namelessAudioStatus").value,
    offset: String((ui.namelessAudioPage - 1) * 50),
    limit: "50",
  });
  const list = byId("namelessAudioList");
  list.setAttribute("aria-busy", "true");
  try {
    const result = await api(`/api/nameless/responses?${params}`);
    if (requestId !== ui.namelessAudioRequestId) return;
    ui.namelessAudioActiveEngine = result.active_engine || ui.namelessAudioActiveEngine;
    ui.namelessAudioItems = Array.isArray(result.items) ? result.items : [];
    ui.namelessAudioTotal = result.total || 0;
    ui.namelessAudioPages = Math.max(1, Math.ceil(ui.namelessAudioTotal / 50));
    ui.namelessAudioPage = Math.min(ui.namelessAudioPage, ui.namelessAudioPages);
    ui.namelessAudioLoaded = true;
    ui.namelessAudioStale = false;
    byId("namelessAudioCount").textContent = `${formatNumber(ui.namelessAudioTotal)} kwestii`;
    byId("namelessAudioPage").textContent = `Strona ${formatNumber(ui.namelessAudioPage)} z ${formatNumber(ui.namelessAudioPages)}`;
    byId("namelessAudioPageInput").value = String(ui.namelessAudioPage);
    byId("namelessAudioPageInput").max = String(ui.namelessAudioPages);
    byId("namelessAudioPrevious").disabled = ui.namelessAudioPage <= 1;
    byId("namelessAudioNext").disabled = ui.namelessAudioPage >= ui.namelessAudioPages;
    renderNamelessAudioRows(ui.namelessAudioItems);
  } catch (error) {
    if (requestId === ui.namelessAudioRequestId) {
      byId("namelessAudioCount").textContent = localizedText("Błąd wczytywania");
      list.innerHTML = `<div class="audio-library-empty">${escapeHtml(error.message)}<br><button type="button" class="button button-quiet" id="retryNamelessAudioLibrary">${localizedText("Spróbuj ponownie")}</button></div>`;
    }
  } finally {
    if (requestId === ui.namelessAudioRequestId) list.removeAttribute("aria-busy");
  }
}

function updateActiveAudioVariant(lineId, filename, result) {
  const updatedItems = ui.audioLibraryItems.map((item) => {
    if (item.id !== lineId) return item;
    const variants = (item.variants || []).map((variant) => ({ ...variant, active: variant.filename === filename }));
    const activeVariant = variants.find((variant) => variant.active);
    return activeVariant
      ? { ...item, active_file: result.active_file, format: result.format, size_bytes: activeVariant.size_bytes, variants }
      : item;
  });
  ui.audioLibraryItems = updatedItems;
  pruneAudioVersionSelection(updatedItems);
  const updatedItem = updatedItems.find((item) => item.id === lineId);
  const currentRow = [...byId("audioLibraryList").querySelectorAll("[data-audio-library-row]")].find((row) => row.dataset.audioLibraryRow === lineId);
  if (updatedItem && currentRow) currentRow.outerHTML = renderAudioLibraryRow(updatedItem);
  updateAudioVersionSelectionControls();
}

function renderAudioLibraryRowInPlace(lineId) {
  const item = ui.audioLibraryItems.find((entry) => entry.id === lineId);
  const row = [...byId("audioLibraryList").querySelectorAll("[data-audio-library-row]")].find((entry) => entry.dataset.audioLibraryRow === lineId);
  if (item && row) row.outerHTML = renderAudioLibraryRow(item);
}

function formatAudioCreatedAt(value) {
  const timestamp = typeof value === "number" ? value * 1000 : Date.parse(value || "");
  if (!Number.isFinite(timestamp)) return "Data nieznana";
  const locale = window.StudioI18n?.locale === "en" ? "en-GB" : "pl-PL";
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" }).format(new Date(timestamp));
}

function pruneAudioVersionSelection(items) {
  const visible = new Map(items.map((item) => [item.id, new Map((item.variants || []).map((variant) => [variant.filename, variant]))]));
  const nextSelection = new Map([...ui.audioVersionSelected].filter(([key, selected]) => {
    const variants = visible.get(selected.line_id);
    if (!variants) return true;
    const variant = variants.get(selected.filename);
    return Boolean(variant && !variant.active);
  }));
  ui.audioVersionSelected = nextSelection;
}

async function loadAudioLibrary(options = {}) {
  return withListLoading(localizedText("Wczytuję bibliotekę audio…"), () => loadAudioLibraryData(options), { silent: options.silent });
}

async function loadAudioLibraryData(options = {}) {
  const requestId = ++ui.audioLibraryRequestId;
  const libraryRevision = ui.audioLibraryRevision;
  const scanId = crypto.randomUUID().replaceAll("-", "");
  const params = new URLSearchParams({ page: String(ui.audioLibraryPage), page_size: "50", q: byId("audioLibrarySearch").value });
  params.set("scan_id", scanId);
  if (options.refreshAudioStatus) params.set("refresh_audio_status", "true");
  if (byId("audioLibraryFormat").value) params.set("format", byId("audioLibraryFormat").value);
  if (byId("audioLibrarySort").value) params.set("sort", byId("audioLibrarySort").value);
  if (byId("audioLibrarySpeaker").value) params.set("speaker_id", byId("audioLibrarySpeaker").value);
  if (byId("audioLibraryGroup").value) params.set("group_id", byId("audioLibraryGroup").value);
  const loading = byId("audioLibraryLoading");
  const list = byId("audioLibraryList");
  const progressLabel = byId("audioLibraryLoadingLabel");
  options.onProgress?.(0);
  loading.hidden = false;
  progressLabel.textContent = localizedText("Wczytuję listę nagrań…");
  list.setAttribute("aria-busy", "true");
  byId("audioLibraryLoadingTrack").dataset.mode = "indeterminate";
  byId("audioLibraryLoadingFill").style.width = "";
  window.clearInterval(ui.audioLibraryProgressTimer);
  let progressRequestActive = false;
  const updateLoadingProgress = async () => {
    if (progressRequestActive || requestId !== ui.audioLibraryRequestId) return;
    progressRequestActive = true;
    try {
      const progress = await api(`/api/audio/library/progress/${scanId}`);
      if (requestId !== ui.audioLibraryRequestId) return;
      const scanned = Math.min(progress.scanned || 0, progress.total || 0);
      const total = progress.total || 0;
      const fill = byId("audioLibraryLoadingFill");
      const track = byId("audioLibraryLoadingTrack");
      progressLabel.textContent = `${localizedText("Wczytuję listę nagrań…")} ${formatNumber(scanned)} / ${formatNumber(total)} ${localizedText("kwestii przeskanowanych")}`;
      options.onProgress?.(total ? Math.round((scanned / total) * 100) : 0);
      fill.style.width = `${total ? (scanned / total) * 100 : 0}%`;
      track.dataset.mode = "determinate";
      track.setAttribute("aria-valuemin", "0");
      track.setAttribute("aria-valuemax", String(total));
      track.setAttribute("aria-valuenow", String(scanned));
    } catch (error) {
      if (error.status !== 404) progressLabel.textContent = localizedText("Wczytuję listę nagrań…");
    } finally {
      progressRequestActive = false;
    }
  };
  void updateLoadingProgress();
  ui.audioLibraryProgressTimer = window.setInterval(updateLoadingProgress, 250);
  try {
    const result = await api(`/api/audio/library?${params}`);
    if (requestId !== ui.audioLibraryRequestId) return;
    if (ui.audioLibraryPage > result.pages) {
      ui.audioLibraryPages = result.pages;
      ui.audioLibraryPage = result.pages;
      return await loadAudioLibrary();
    }
    ui.audioLibraryItems = result.items;
    ui.audioLibraryPages = result.pages;
    ui.audioLibraryTotal = result.total;
    ui.audioLibraryLoaded = true;
    ui.audioLibraryStale = libraryRevision !== ui.audioLibraryRevision;
    ui.audioLibraryLoadError = null;
    pruneAudioVersionSelection(result.items);
    byId("audioLibraryCount").textContent = `${formatNumber(result.total)} plików`;
    byId("audioLibraryPage").textContent = `Strona ${formatNumber(result.page)} z ${formatNumber(result.pages)}`;
    byId("audioLibraryPageInput").value = String(result.page);
    byId("audioLibraryPageInput").max = String(result.pages);
    byId("audioLibraryPrevious").disabled = result.page <= 1;
    byId("audioLibraryNext").disabled = result.page >= result.pages;
    renderAudioLibraryRows(result.items);
    updateAudioSelectionCount();
  } catch (error) {
    if (requestId === ui.audioLibraryRequestId) {
      ui.audioLibraryStale = true;
      ui.audioLibraryLoadError = error;
      list.innerHTML = `<div class="audio-library-empty">${escapeHtml(error.message)}</div>`;
    }
  } finally {
    if (requestId === ui.audioLibraryRequestId) {
      window.clearInterval(ui.audioLibraryProgressTimer);
      loading.hidden = true;
      list.removeAttribute("aria-busy");
    }
  }
}

function audioLibraryFilterParams(includeFormat = true) {
  const params = new URLSearchParams({ q: byId("audioLibrarySearch").value });
  if (byId("audioLibrarySpeaker").value) params.set("speaker_id", byId("audioLibrarySpeaker").value);
  if (byId("audioLibraryGroup").value) params.set("group_id", byId("audioLibraryGroup").value);
  if (includeFormat && byId("audioLibraryFormat").value) params.set("format", byId("audioLibraryFormat").value);
  return params;
}

async function fetchAudioLibraryIds(filters, button) {
  return withListLoading(localizedText("Wczytuję pliki do zaznaczenia…"), () => fetchAudioLibraryIdsData(filters, button));
}

async function fetchAudioLibraryIdsData(filters, button) {
  button.textContent = localizedText("Pobieram listę plików…");
  try {
    const result = await api(`/api/audio/library/selection?${filters}`);
    if (!Array.isArray(result.ids)) throw new Error("Serwer zwrócił nieprawidłową listę plików.");
    return result.ids;
  } catch (error) {
    if (error.status === 404) {
      throw new Error(localizedText("Serwer aplikacji jest nieaktualny i nie obsługuje szybkiego zaznaczania. Zamknij i uruchom ponownie Voice Studio."));
    }
    throw error;
  }
}

function renderAudioSelectionProgress(message, state) {
  const progress = byId("audioSelectionProgress");
  progress.hidden = false;
  progress.dataset.state = state;
  byId("audioSelectionProgressStatus").textContent = localizedText(message);
}

async function selectAllAudioFiles(excludeFormat = "") {
  if (ui.audioSelectionInProgress || ui.audioConversionJobId || ui.audioVersionDeletionInProgress || ui.audioVersionDeletionJobId) return;
  ui.audioSelectionInProgress = true;
  const button = byId("audioSelectAll");
  button.textContent = localizedText("Wybieram pliki…");
  renderAudioSelectionProgress("Pobieram listę plików…", "loading");
  updateAudioSelectionCount();
  try {
    const filters = audioLibraryFilterParams(!excludeFormat);
    if (excludeFormat) filters.set("exclude_format", excludeFormat);
    const ids = await fetchAudioLibraryIds(filters, button);
    const previousCount = ui.audioLibrarySelected.size;
    ids.forEach((id) => ui.audioLibrarySelected.add(id));
    const addedCount = ui.audioLibrarySelected.size - previousCount;
    renderAudioSelectionProgress("Zaznaczanie plików zakończone.", "complete");
    renderAudioLibraryRows(ui.audioLibraryItems);
    updateAudioSelectionCount();
    const selectionScope = excludeFormat ? ` (bez ${excludeFormat.toUpperCase()})` : "";
    showToast(`Dodano ${formatNumber(addedCount)} nowych plików do zaznaczenia${selectionScope}.`);
  } catch (error) {
    renderAudioSelectionProgress(error.message, "error");
    showToast(error.message, true);
  } finally {
    ui.audioSelectionInProgress = false;
    button.textContent = localizedText("Zaznacz wszystkie pliki");
    updateAudioSelectionCount();
  }
}

function updateAudioSelectionCount() {
  byId("audioSelectionCount").textContent = `${formatNumber(ui.audioLibrarySelected.size)} zaznaczonych`;
  const projectBusy = ui.audioVersionDeletionInProgress || Boolean(ui.audioVersionDeletionJobId) || ui.audioVersionSelectionInProgress || Boolean(ui.audioVersionSelectionJobId);
  document.querySelectorAll('[data-audio-convert-scope="selected"]').forEach((button) => { button.disabled = !ui.audioLibrarySelected.size || Boolean(ui.audioConversionJobId) || projectBusy; });
  byId("audioSelectAll").disabled = ui.audioSelectionInProgress || Boolean(ui.audioConversionJobId) || projectBusy;
  byId("audioSelectExceptFormat").disabled = ui.audioSelectionInProgress || Boolean(ui.audioConversionJobId) || projectBusy;
  byId("audioSelectionExcludeFormat").disabled = ui.audioSelectionInProgress || Boolean(ui.audioConversionJobId) || projectBusy;
  document.querySelectorAll('[data-audio-convert-scope]:not([data-audio-convert-scope="selected"])').forEach((button) => { button.disabled = Boolean(ui.audioConversionJobId) || projectBusy; });
  updateAudioVersionSelectionControls();
}

function updateAudioVersionSelectionControls() {
  const deletionActive = ui.audioVersionDeletionInProgress || Boolean(ui.audioVersionDeletionJobId);
  const selectionActive = ui.audioVersionSelectionInProgress || Boolean(ui.audioVersionSelectionJobId);
  const projectOperationActive = Boolean(ui.jobId || ui.packageJobId || ui.audioConversionJobId);
  const versionsBusy = deletionActive || selectionActive || projectOperationActive;
  byId("audioVersionSelectionCount").textContent = `${localizedText("Zaznaczone wersje:")} ${formatNumber(ui.audioVersionSelected.size)}`;
  byId("audioVersionDeleteSelected").disabled = !ui.audioVersionSelected.size || versionsBusy;
  byId("audioVersionClearSelection").disabled = !ui.audioVersionSelected.size || deletionActive || selectionActive;
  byId("audioVersionSelectInactive").disabled = deletionActive || selectionActive || !ui.audioLibraryItems.some((item) => (item.variants || []).some((variant) => !variant.active));
  byId("audioVersionSelectProjectInactive").disabled = versionsBusy;
}

function selectInactiveAudioVersionsOnPage() {
  if (ui.audioVersionDeletionInProgress || ui.audioVersionDeletionJobId || ui.audioVersionSelectionInProgress || ui.audioVersionSelectionJobId) return;
  const selected = new Map(ui.audioVersionSelected);
  ui.audioLibraryItems.forEach((item) => (item.variants || []).filter((variant) => !variant.active).forEach((variant) => {
    selected.set(audioVersionSelectionKey(item.id, variant.filename), { line_id: item.id, filename: variant.filename, size_bytes: variant.size_bytes });
  }));
  ui.audioVersionSelected = selected;
  renderAudioLibraryRows(ui.audioLibraryItems);
}

function clearAudioVersionSelection() {
  if (ui.audioVersionDeletionInProgress || ui.audioVersionDeletionJobId || ui.audioVersionSelectionInProgress || ui.audioVersionSelectionJobId) return;
  ui.audioVersionSelected = new Map();
  renderAudioLibraryRows(ui.audioLibraryItems);
}

function renderAudioVersionDeletionProgress(job) {
  const progress = byId("audioVersionProgress");
  const percent = job.total ? Math.floor((job.completed / job.total) * 100) : 0;
  const active = ["queued", "running"].includes(job.state);
  progress.hidden = false;
  progress.dataset.state = job.state;
  byId("audioVersionProgressBar").parentElement.setAttribute("aria-label", localizedText("Postęp usuwania wersji"));
  byId("audioVersionProgressStatus").textContent = active
    ? job.state === "queued" ? "Oczekuję na bezpieczne usunięcie…" : `Usuwam wersje audio · ${formatNumber(job.completed)} / ${formatNumber(job.total)}`
    : job.state === "completed" ? "Usuwanie zakończone." : job.state === "completed_with_errors" ? "Usuwanie zakończone z błędami." : `Błąd usuwania: ${job.error || "sprawdź log serwera"}`;
  byId("audioVersionProgressPercent").textContent = `${percent}%`;
  const progressBar = byId("audioVersionProgressBar");
  progressBar.style.width = `${percent}%`;
  progressBar.parentElement.setAttribute("aria-valuenow", String(percent));
  progressBar.parentElement.setAttribute("aria-valuetext", `${percent}%`);
  const recentErrors = (job.errors || []).slice(-3).map((error) => `${error.filename}: ${error.message}`).join(" · ");
  byId("audioVersionProgressSummary").textContent = `${formatNumber(job.deleted || 0)} usuniętych · ${formatAudioSize(job.bytes_removed || 0)} odzyskano · ${formatNumber(job.failed || 0)} błędów${recentErrors ? ` · ${recentErrors}` : ""}`;
}

function renderAudioVersionSelectionProgress(job) {
  const progress = byId("audioVersionProgress");
  const percent = job.total ? Math.floor((job.completed / job.total) * 100) : 0;
  const active = ["queued", "running"].includes(job.state);
  progress.hidden = false;
  progress.dataset.state = active ? "selecting" : job.state;
  byId("audioVersionProgressBar").parentElement.setAttribute("aria-label", localizedText("Postęp skanowania wersji"));
  byId("audioVersionProgressStatus").textContent = active
    ? job.state === "queued" ? "Przygotowuję skan całego projektu…" : `Skanuję nieaktywne wersje · ${formatNumber(job.completed)} / ${formatNumber(job.total)} kwestii`
    : job.state === "completed" ? "Zaznaczanie nieaktywnych wersji zakończone." : `Błąd skanowania: ${job.error || "sprawdź log serwera"}`;
  byId("audioVersionProgressPercent").textContent = `${percent}%`;
  const progressBar = byId("audioVersionProgressBar");
  progressBar.style.width = `${percent}%`;
  progressBar.parentElement.setAttribute("aria-valuenow", String(percent));
  progressBar.parentElement.setAttribute("aria-valuetext", `${percent}%`);
  byId("audioVersionProgressSummary").textContent = `${formatNumber(job.selected || 0)} nieaktywnych wersji · ${formatAudioSize(job.bytes_selected || 0)}`;
}

async function pollAudioVersionSelection(jobId) {
  window.clearTimeout(ui.audioVersionSelectionTimer);
  try {
    const job = await api(`/api/audio/versions/selections/${encodeURIComponent(jobId)}`);
    renderAudioVersionSelectionProgress(job);
    if (["queued", "running"].includes(job.state)) {
      ui.audioVersionSelectionTimer = window.setTimeout(() => pollAudioVersionSelection(jobId), 500);
      return;
    }
    ui.audioVersionSelectionJobId = "";
    ui.audioVersionSelectionInProgress = false;
    if (job.state === "completed") {
      const nextSelection = new Map(ui.audioVersionSelected);
      (job.items || []).forEach((item) => nextSelection.set(audioVersionSelectionKey(item.line_id, item.filename), item));
      ui.audioVersionSelected = nextSelection;
      showToast(`${formatNumber(job.selected || 0)} nieaktywnych wersji zaznaczono w projekcie.`);
    } else {
      showToast(job.error || "Nie udało się przeskanować wersji audio.", true);
    }
    updateAudioSelectionCount();
    renderAudioLibraryRows(ui.audioLibraryItems);
  } catch (error) {
    if (error.status !== 404) {
      byId("audioVersionProgressStatus").textContent = localizedText("Połączenie przerwane — ponawiam odczyt postępu…");
      ui.audioVersionSelectionTimer = window.setTimeout(() => pollAudioVersionSelection(jobId), 1500);
      return;
    }
    ui.audioVersionSelectionJobId = "";
    ui.audioVersionSelectionInProgress = false;
    renderAudioVersionSelectionProgress({ state: "failed", error: error.message, total: 0, completed: 0, selected: 0 });
    updateAudioSelectionCount();
    showToast(error.message, true);
  }
}

async function restoreActiveAudioVersionSelection() {
  try {
    const job = await api("/api/audio/versions/selections/active");
    if (!job || !["queued", "running"].includes(job.state)) return false;
    document.querySelector('[data-studio-tab="audio-tools"]')?.click();
    ui.audioVersionSelectionJobId = job.id;
    ui.audioVersionSelectionInProgress = false;
    renderAudioVersionSelectionProgress(job);
    updateAudioSelectionCount();
    ui.audioVersionSelectionTimer = window.setTimeout(() => pollAudioVersionSelection(job.id), 350);
    return true;
  } catch (error) {
    if (error.status !== 404) showToast(error.message, true);
    return false;
  }
}

async function selectInactiveAudioVersionsInProject() {
  if (ui.audioVersionDeletionInProgress || ui.audioVersionDeletionJobId || ui.audioVersionSelectionInProgress || ui.audioVersionSelectionJobId || ui.jobId || ui.packageJobId || ui.audioConversionJobId) return;
  ui.audioVersionSelectionInProgress = true;
  renderAudioVersionSelectionProgress({ state: "queued", total: 1, completed: 0, selected: 0, bytes_selected: 0 });
  updateAudioSelectionCount();
  renderAudioLibraryRows(ui.audioLibraryItems);
  try {
    const result = await api("/api/audio/versions/selections", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    ui.audioVersionSelectionJobId = result.job_id;
    ui.audioVersionSelectionInProgress = false;
    updateAudioSelectionCount();
    await pollAudioVersionSelection(result.job_id);
  } catch (error) {
    ui.audioVersionSelectionInProgress = false;
    if (await restoreActiveAudioVersionSelection()) return;
    renderAudioVersionSelectionProgress({ state: "failed", error: error.message, total: 1, completed: 0, selected: 0 });
    updateAudioSelectionCount();
    renderAudioLibraryRows(ui.audioLibraryItems);
    showToast(error.message, true);
  }
}

function updateAudioLibraryAfterVersionDeletion(items) {
  ui.audioLibraryRequestId += 1;
  window.clearInterval(ui.audioLibraryProgressTimer);
  ui.audioLibraryProgressTimer = 0;
  byId("audioLibraryLoading").hidden = true;
  byId("audioLibraryList").removeAttribute("aria-busy");
  const deletedByLine = new Map();
  items.forEach(({ line_id, filename }) => {
    const filenames = deletedByLine.get(line_id) || new Set();
    filenames.add(filename);
    deletedByLine.set(line_id, filenames);
  });
  ui.audioLibraryItems = ui.audioLibraryItems.map((item) => {
    const deletedFilenames = deletedByLine.get(item.id);
    return deletedFilenames
      ? { ...item, variants: (item.variants || []).filter((variant) => !deletedFilenames.has(variant.filename)) }
      : item;
  });
  const deletedKeys = new Set(items.map(({ line_id, filename }) => audioVersionSelectionKey(line_id, filename)));
  ui.audioVersionSelected = new Map([...ui.audioVersionSelected].filter(([key]) => !deletedKeys.has(key)));
  renderAudioLibraryRows(ui.audioLibraryItems);
  updateAudioSelectionCount();
}

async function pollAudioVersionDeletion(jobId, requestedItems = null) {
  window.clearTimeout(ui.audioVersionDeletionTimer);
  try {
    const job = await api(`/api/audio/versions/deletions/${encodeURIComponent(jobId)}`);
    renderAudioVersionDeletionProgress(job);
    if (["queued", "running"].includes(job.state)) {
      ui.audioVersionDeletionTimer = window.setTimeout(() => pollAudioVersionDeletion(jobId, requestedItems), 500);
      return;
    }
    ui.audioVersionDeletionJobId = "";
    if (ui.audioVersionDeletionClearSelection) {
      if (!job.failed) ui.audioVersionSelected = new Map();
      else if (job.failed === (job.errors || []).length) {
        ui.audioVersionSelected = new Map(job.errors.map((error) => {
          const key = audioVersionSelectionKey(error.line_id, error.filename);
          return [key, { line_id: error.line_id, filename: error.filename, size_bytes: ui.audioVersionSelected.get(key)?.size_bytes ?? 0 }];
        }));
      } else ui.audioVersionSelected = new Map();
    }
    ui.audioVersionDeletionClearSelection = false;
    if (requestedItems && !job.failed && job.deleted === requestedItems.length) {
      updateAudioLibraryAfterVersionDeletion(requestedItems);
    } else {
      await loadAudioLibrary();
    }
    updateAudioSelectionCount();
    showToast(`${formatNumber(job.deleted || 0)} wersji usunięto · odzyskano ${formatAudioSize(job.bytes_removed || 0)}${job.failed ? ` · ${formatNumber(job.failed)} błędów` : ""}`, Boolean(job.failed));
  } catch (error) {
    if (error.status !== 404) {
      byId("audioVersionProgressStatus").textContent = localizedText("Połączenie przerwane — ponawiam odczyt postępu…");
      ui.audioVersionDeletionTimer = window.setTimeout(() => pollAudioVersionDeletion(jobId, requestedItems), 1500);
      return;
    }
    ui.audioVersionDeletionJobId = "";
    renderAudioVersionDeletionProgress({ state: "failed", error: error.message, total: 0, completed: 0, failed: 1 });
    updateAudioSelectionCount();
    showToast(error.message, true);
  }
}

async function restoreActiveAudioVersionDeletion() {
  try {
    const job = await api("/api/audio/versions/deletions/active");
    if (!job || !["queued", "running"].includes(job.state)) return false;
    document.querySelector('[data-studio-tab="audio-tools"]')?.click();
    ui.audioVersionDeletionJobId = job.id;
    ui.audioVersionDeletionInProgress = false;
    renderAudioVersionDeletionProgress(job);
    updateAudioSelectionCount();
    ui.audioVersionDeletionTimer = window.setTimeout(() => pollAudioVersionDeletion(job.id), 350);
    return true;
  } catch (error) {
    if (error.status !== 404) showToast(error.message, true);
    return false;
  }
}

async function startAudioVersionDeletion(items, clearSelection) {
  if (!items.length || ui.audioVersionDeletionInProgress || ui.audioVersionDeletionJobId || ui.audioVersionSelectionInProgress || ui.audioVersionSelectionJobId || ui.jobId || ui.packageJobId || ui.audioConversionJobId) return;
  const uniqueItems = [...new Map(items.map((item) => [audioVersionSelectionKey(item.line_id, item.filename), item])).values()];
  const bytes = uniqueItems.reduce((sum, item) => sum + (Number.isFinite(item.size_bytes) ? item.size_bytes : 0), 0);
  const confirmation = `${localizedText("Liczba wersji do usunięcia:")} ${formatNumber(uniqueItems.length)} · ${localizedText("rozmiar:")} ${formatAudioSize(bytes)}. ${localizedText("Aktywne wersje pozostaną bez zmian.")}\n\n${localizedText("Kontynuować?")}`;
  if (!window.confirm(confirmation)) return;
  ui.audioVersionDeletionInProgress = true;
  ui.audioVersionDeletionClearSelection = clearSelection;
  renderAudioVersionDeletionProgress({ state: "queued", total: uniqueItems.length, completed: 0, deleted: 0, failed: 0, bytes_removed: 0 });
  updateAudioSelectionCount();
  renderAudioLibraryRows(ui.audioLibraryItems);
  try {
    const result = await api("/api/audio/versions/deletions", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ items: uniqueItems.map(({ line_id, filename }) => ({ line_id, filename })) }) });
    ui.audioVersionDeletionJobId = result.job_id;
    ui.audioVersionDeletionInProgress = false;
    updateAudioSelectionCount();
    await pollAudioVersionDeletion(result.job_id, uniqueItems);
  } catch (error) {
    ui.audioVersionDeletionInProgress = false;
    if (error.status === 409) ui.audioVersionDeletionClearSelection = false;
    if (await restoreActiveAudioVersionDeletion()) return;
    ui.audioVersionDeletionClearSelection = false;
    renderAudioVersionDeletionProgress({ state: "failed", error: error.message, total: uniqueItems.length, completed: 0, failed: 1 });
    updateAudioSelectionCount();
    renderAudioLibraryRows(ui.audioLibraryItems);
    showToast(error.message, true);
  }
}

async function loadAudioOutputSettings() {
  try {
    const settings = await api("/api/audio/settings");
    byId("audioFormat").value = settings.format;
    byId("audioQuality").value = settings.quality;
    byId("audioSampleRate").value = settings.sample_rate;
    ui.audioSettingsLoaded = true;
  } catch (error) {
    showToast(error.message, true);
  }
}

async function initializeAudioTools(onProgress) {
  ui.namelessAudioStale = true;
  void loadNamelessAudioLibrary();
  if (!ui.audioSettingsLoaded) await loadAudioOutputSettings();
  const speaker = byId("audioLibrarySpeaker");
  if (speaker.options.length <= 1 && Array.isArray(ui.characters)) {
    const options = ui.characters.map((character) => `<option value="${escapeHtml(character.speaker_id)}">${escapeHtml(character.speaker_name)}</option>`).join("");
    speaker.insertAdjacentHTML("beforeend", options);
  }
  if (ui.audioLibraryLoaded && !ui.audioLibraryStale) return;
  if (ui.audioLibraryInitialLoadPromise) return ui.audioLibraryInitialLoadPromise;
  const initialLoad = loadAudioLibrary({ onProgress, silent: !byId("interfaceLoading").hidden });
  ui.audioLibraryInitialLoadPromise = initialLoad;
  try {
    await initialLoad;
    if (ui.audioLibraryLoadError) throw ui.audioLibraryLoadError;
  } finally {
    if (ui.audioLibraryInitialLoadPromise === initialLoad) ui.audioLibraryInitialLoadPromise = null;
  }
}

function markAudioLibraryStale() {
  ui.audioLibraryRevision += 1;
  ui.audioLibraryStale = true;
  if (ui.activeTab === "audio-tools") {
    loadAudioLibrary().catch((error) => showToast(error.message, true));
  }
}

function renderAudioConversionProgress(job) {
  const progress = byId("audioConversionProgress");
  const active = ["queued", "running", "cancelling"].includes(job.state);
  const percent = job.total ? Math.round((job.completed / job.total) * 100) : 0;
  const currentFile = job.current_line_id?.startsWith("nameless:")
    ? ` · STRREF ${job.current_line_id.slice("nameless:".length)}`
    : job.current_line_id ? ` · ${job.current_line_id}` : "";
  progress.hidden = false;
  byId("audioConversionStatus").textContent = active ? `${job.state === "queued" ? "Oczekuje na konwersję" : job.state === "cancelling" ? "Kończę bieżący plik" : job.stage === "scanning" ? "Sprawdzam dostępne nagrania" : "Konwertuję pliki audio"} · ${formatNumber(job.completed)} / ${formatNumber(job.total)}${currentFile}` : `Konwersja ${job.state === "completed" ? "zakończona" : job.state === "cancelled" ? "przerwana" : "zakończona z błędami"}`;
  byId("audioConversionPercent").textContent = `${percent}%`;
  byId("audioConversionBar").style.width = `${percent}%`;
  const errorSummary = (job.errors || []).slice(0, 3).map((error) => `${error.line_id || "Audio"}: ${error.message}`).join(" · ");
  byId("audioConversionSummary").textContent = `Pominięte: ${formatNumber(job.skipped)} · błędy: ${formatNumber(job.failed)} · ${formatAudioSize(job.bytes_before)} → ${formatAudioSize(job.bytes_after)}${errorSummary ? ` · ${errorSummary}` : ""}`;
  byId("cancelAudioConversion").hidden = !active;
  document.querySelectorAll("[data-audio-convert-scope]").forEach((button) => { button.disabled = active; });
  if (!active) {
    ui.audioConversionJobId = "";
    updateAudioSelectionCount();
    if (job.completed) loadAudioLibrary();
  }
}

async function pollAudioConversion(jobId) {
  window.clearTimeout(ui.audioConversionTimer);
  try {
    const job = await api(`/api/audio/conversions/${encodeURIComponent(jobId)}`);
    renderAudioConversionProgress(job);
    if (["queued", "running", "cancelling"].includes(job.state)) {
      ui.audioConversionTimer = window.setTimeout(() => pollAudioConversion(jobId), 700);
      return;
    }
    if (job.errors?.length) showToast(`${formatNumber(job.failed)} plików nie udało się przekonwertować.`, true);
  } catch (error) {
    showToast(error.message, true);
  }
}

async function startAudioConversion(scope) {
  if (ui.audioConversionJobId || ui.audioVersionDeletionInProgress || ui.audioVersionDeletionJobId) return;
  const missingOgg = scope === "missing_ogg";
  const profile = audioOutputProfileFromForm();
  const payload = {
    scope,
    profile: missingOgg ? { ...profile, format: "ogg" } : profile,
    mode: missingOgg ? "variant" : byId("audioConversionMode").value,
    ...(scope === "selected" ? { ids: [...ui.audioLibrarySelected] } : {}),
    ...(scope === "speaker" ? { speaker_id: byId("audioLibrarySpeaker").value } : {}),
    ...(scope === "group" ? { group_id: byId("audioLibraryGroup").value } : {}),
  };
  if ((scope === "speaker" && !payload.speaker_id) || (scope === "group" && !payload.group_id)) {
    showToast(scope === "speaker" ? "Wybierz postać na liście." : "Wybierz grupę na liście.", true);
    return;
  }
  if (missingOgg) {
    if (!window.confirm("Znalezione pliki bez OGG zostaną przekonwertowane do OGG. Oryginały pozostaną dostępne jako warianty. Kontynuować?")) return;
  }
  if (payload.mode === "replace" && !window.confirm("Aktywny plik zostanie podmieniony. Poprzednie nagranie pozostanie dostępne jako wariant do przywrócenia. Kontynuować?")) return;
  if (scope === "project" && !window.confirm("Konwertować wszystkie dostępne wygenerowane pliki audio w całym projekcie?")) return;
  try {
    const result = await api("/api/audio/conversions", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    ui.audioConversionJobId = result.job_id;
    updateAudioSelectionCount();
    await pollAudioConversion(result.job_id);
  } catch (error) {
    showToast(error.message, true);
  }
}

async function saveAudioOutputSettings() {
  try {
    await api("/api/audio/settings", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(audioOutputProfileFromForm()) });
    showToast("Ustawienia jakości zapisane.", false);
  } catch (error) {
    showToast(error.message, true);
  }
}

function applySourceAudioProfile() {
  byId("audioFormat").value = "ogg";
  byId("audioQuality").value = "compact";
  byId("audioSampleRate").value = "22050";
  showToast("Profil ustawiono. Zapisz ustawienia, aby używać go w przyszłych nagraniach.");
}

function saveActiveGenerationId(jobId) {
  try {
    if (jobId) sessionStorage.setItem(ACTIVE_GENERATION_STORAGE_KEY, jobId);
    else sessionStorage.removeItem(ACTIVE_GENERATION_STORAGE_KEY);
  } catch (error) {
    // Progress recovery remains available through the server endpoint when browser storage is unavailable.
  }
}

function readActiveGenerationId() {
  try {
    return sessionStorage.getItem(ACTIVE_GENERATION_STORAGE_KEY) || "";
  } catch (error) {
    return "";
  }
}

function showToast(message, isError) {
  const toast = byId("toast");
  toast.textContent = message;
  toast.classList.toggle("error", Boolean(isError));
  toast.classList.add("visible");
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => toast.classList.remove("visible"), 3500);
}

function setGameLocationStatus(message, state = "") {
  const status = byId("gameLocationStatus");
  status.textContent = message;
  status.classList.remove("is-success", "is-error", "is-pending");
  if (state) status.classList.add("is-" + state);
}

async function showGameLocationControlIfSupported() {
  try {
    await api("/api/config/game");
    byId("openGameLocation").hidden = false;
  } catch (error) {
    byId("openGameLocation").hidden = error.status === 404;
  }
}

async function openGameLocationDialog() {
  const dialog = byId("gameLocationDialog");
  const input = byId("gameLocationPath");
  validatedGameLocation = "";
  byId("saveGameLocation").disabled = true;
  setGameLocationStatus("Wczytuję lokalną konfigurację…");
  dialog.showModal();
  try {
    const config = await api("/api/config/game");
    gameLocationTasksActive = config.tasks_active;
    input.value = config.game_root;
    byId("gameLocationExpected").textContent = "Wymagany plik: lang/" + config.language + "/dialog.tlk oraz chitin.key.";
    if (config.tasks_active) {
      setGameLocationStatus("Trwa generowanie lub kompilacja paczki. Możesz sprawdzić ścieżkę, ale zapis będzie dostępny po zakończeniu zadania.", "pending");
    } else if (config.restart_required) {
      setGameLocationStatus("W lokalnej konfiguracji oczekuje inna ścieżka. Zmiana wymaga ponownego uruchomienia pracowni.", "pending");
    } else {
      setGameLocationStatus("Obecna ścieżka jest przechowywana wyłącznie w lokalnej konfiguracji.");
    }
    input.focus();
    input.select();
  } catch (error) {
    setGameLocationStatus(error.message || "Nie można sprawdzić folderu gry.", "error");
  }
}

async function validateGameLocation() {
  const input = byId("gameLocationPath");
  const requestedPath = input.value.trim();
  validatedGameLocation = "";
  byId("saveGameLocation").disabled = true;
  if (!requestedPath) {
    setGameLocationStatus("Podaj pełną ścieżkę do katalogu gry.", "error");
    input.focus();
    return;
  }
  const button = byId("validateGameLocation");
  button.disabled = true;
  input.disabled = true;
  setGameLocationStatus("Sprawdzam katalog…", "pending");
  try {
    const result = await api("/api/config/game/validate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ game_root: requestedPath }),
    });
    gameLocationTasksActive = result.tasks_active;
    input.value = result.game_root;
    validatedGameLocation = result.game_root;
    byId("saveGameLocation").disabled = gameLocationTasksActive;
    if (gameLocationTasksActive) {
      setGameLocationStatus(result.message + " Zapis będzie dostępny po zakończeniu generowania lub kompilacji.", "pending");
    } else {
      setGameLocationStatus(result.message + " Wybierz „Zapisz ścieżkę”, aby zachować zmianę.", "success");
    }
  } catch (error) {
    setGameLocationStatus(error.message || "Nie można sprawdzić folderu gry.", "error");
  } finally {
    button.disabled = false;
    input.disabled = false;
  }
}

async function saveGameLocation() {
  if (!validatedGameLocation || byId("gameLocationPath").value.trim() !== validatedGameLocation) {
    setGameLocationStatus("Najpierw sprawdź poprawność katalogu gry.", "error");
    byId("saveGameLocation").disabled = true;
    return;
  }
  const button = byId("saveGameLocation");
  const input = byId("gameLocationPath");
  button.disabled = true;
  byId("validateGameLocation").disabled = true;
  input.disabled = true;
  setGameLocationStatus("Zapisuję lokalną konfigurację…", "pending");
  try {
    const result = await api("/api/config/game", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ game_root: validatedGameLocation }),
    });
    input.value = result.game_root;
    validatedGameLocation = "";
    setGameLocationStatus(result.restart_required
      ? "Ścieżka zapisana. Uruchom ponownie pracownię po zakończeniu bieżących zadań, aby przebudować manifest."
      : "Ta ścieżka jest już aktywna. Nie trzeba restartować pracowni.", "success");
  } catch (error) {
    setGameLocationStatus(error.message || "Nie można zapisać lokalizacji gry.", "error");
    button.disabled = false;
  } finally {
    byId("validateGameLocation").disabled = false;
    input.disabled = false;
  }
}

async function openModelsLocationDialog() {
  const dialog = byId("modelsLocationDialog");
  const input = byId("modelsLocationPath");
  validatedModelsLocation = "";
  byId("saveModelsLocation").disabled = true;
  setModelsLocationStatus("Wczytuję lokalną konfigurację…");
  dialog.showModal();
  try {
    const config = await api("/api/config/models");
    modelsLocationTasksActive = config.tasks_active;
    input.value = config.models_root;
    setModelsLocationStatus(config.tasks_active
      ? "Trwa zadanie. Możesz sprawdzić folder, ale zapis będzie dostępny po zakończeniu."
      : config.restart_required
        ? "W konfiguracji jest już zapisana zmiana. Uruchom pracownię ponownie, aby ją zastosować."
        : "Folder modeli można zmienić bez przenoszenia aplikacji.");
    input.focus();
    input.select();
  } catch (error) {
    setModelsLocationStatus(error.message || "Nie można odczytać lokalizacji modeli.", "error");
  }
}

function setModelsLocationStatus(message, state = "") {
  const status = byId("modelsLocationStatus");
  status.textContent = localizedText(message);
  status.classList.remove("is-success", "is-error", "is-pending");
  if (state) status.classList.add("is-" + state);
}

async function validateModelsLocation() {
  const input = byId("modelsLocationPath");
  const requestedPath = input.value.trim();
  validatedModelsLocation = "";
  byId("saveModelsLocation").disabled = true;
  if (!requestedPath) {
    setModelsLocationStatus("Podaj pełną ścieżkę do istniejącego folderu.", "error");
    input.focus();
    return;
  }
  const button = byId("validateModelsLocation");
  button.disabled = true;
  input.disabled = true;
  setModelsLocationStatus("Sprawdzam folder i uprawnienia zapisu…", "pending");
  try {
    const result = await api("/api/config/models/validate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ models_root: requestedPath }),
    });
    validatedModelsLocation = result.models_root;
    input.value = result.models_root;
    byId("saveModelsLocation").disabled = modelsLocationTasksActive;
    setModelsLocationStatus(modelsLocationTasksActive
      ? "Folder jest dostępny. Zapis będzie możliwy po zakończeniu bieżącego zadania."
      : "Folder istnieje i jest zapisywalny. Możesz zapisać lokalizację.", "success");
  } catch (error) {
    setModelsLocationStatus(error.message || "Nie można użyć tego folderu.", "error");
  } finally {
    button.disabled = false;
    input.disabled = false;
  }
}

async function saveModelsLocation() {
  const input = byId("modelsLocationPath");
  if (!validatedModelsLocation || input.value.trim() !== validatedModelsLocation) {
    setModelsLocationStatus("Najpierw sprawdź folder przed zapisaniem.", "error");
    byId("saveModelsLocation").disabled = true;
    return;
  }
  const saveButton = byId("saveModelsLocation");
  saveButton.disabled = true;
  byId("validateModelsLocation").disabled = true;
  input.disabled = true;
  setModelsLocationStatus("Zapisuję lokalną konfigurację…", "pending");
  try {
    const result = await api("/api/config/models", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ models_root: validatedModelsLocation }),
    });
    input.value = result.models_root;
    validatedModelsLocation = "";
    byId("localModelRootPending").hidden = !result.restart_required;
    byId("localModelRootPending").textContent = result.restart_required
      ? `${localizedText("Nowa lokalizacja po restarcie:")} ${result.models_root}`
      : "";
    setModelsLocationStatus(result.restart_required
      ? "Lokalizacja zapisana. Zakończ pracownię i uruchom ją ponownie launcherem."
      : "Ta lokalizacja jest już aktywna.", "success");
  } catch (error) {
    setModelsLocationStatus(error.message || "Nie można zapisać lokalizacji modeli.", "error");
    saveButton.disabled = false;
  } finally {
    byId("validateModelsLocation").disabled = false;
    input.disabled = false;
  }
}

async function runWithProgress(message, operation) {
  const operationId = ++ui.progressSequence;
  const startedAt = Date.now();
  ui.progressOperations = [...ui.progressOperations, { id: operationId, message, detail: "", progress: null, startedAt, lastProgressAt: startedAt, elapsedSeconds: 0, staleSeconds: 0 }];
  ui.progressCount = ui.progressOperations.length;
  renderOperationProgress();
  const timer = window.setInterval(() => {
    ui.progressOperations = ui.progressOperations.map((item) => item.id === operationId
      ? { ...item, elapsedSeconds: Math.floor((Date.now() - item.startedAt) / 1000), staleSeconds: Math.floor((Date.now() - item.lastProgressAt) / 1000) }
      : item);
    renderOperationProgress();
  }, 1000);
  try {
    return await operation((detail, progress = null) => updateOperationProgress(operationId, detail, progress));
  } finally {
    window.clearInterval(timer);
    ui.progressOperations = ui.progressOperations.filter((item) => item.id !== operationId);
    ui.progressCount = ui.progressOperations.length;
    renderOperationProgress();
  }
}

function updateOperationProgress(operationId, detail, progress = null) {
  ui.progressOperations = ui.progressOperations.map((item) => item.id === operationId
    ? { ...item, detail: String(detail || ""), progress: Number.isFinite(progress) ? Math.min(100, Math.max(0, progress)) : null, lastProgressAt: Date.now() }
    : item);
  renderOperationProgress();
}

function renderOperationProgress() {
  const current = ui.progressOperations.at(-1);
  const panel = byId("operationProgress");
  panel.hidden = !current;
  if (!current) return;
  byId("operationProgressLabel").textContent = current.message;
  const activity = current.detail || "Operacja może chwilę potrwać.";
  const elapsed = current.elapsedSeconds ? " · czas: " + current.elapsedSeconds + " s" : "";
  const stale = current.staleSeconds >= 3 ? " · bez aktualizacji: " + current.staleSeconds + " s" : "";
  byId("operationProgressDetail").textContent = activity + elapsed + stale;
  const track = panel.querySelector(".progress-track");
  const fill = track.querySelector("span");
  track.classList.toggle("is-determinate", current.progress !== null);
  fill.style.width = current.progress === null ? "" : current.progress + "%";
}

function renderListLoadingPopup() {
  const popup = byId("listLoadingPopup");
  const visibleOperations = ui.listLoadingOperations.filter((operation) => operation.visible);
  if (!visibleOperations.length || !byId("interfaceLoading").hidden) {
    popup.hidden = true;
    popup.setAttribute("aria-busy", "false");
    return;
  }
  const current = visibleOperations.at(-1);
  byId("listLoadingTitle").textContent = current.title;
  const progressCopy = current.detail || localizedText("Trwa pobieranie danych. Widok odświeży się po zakończeniu.");
  byId("listLoadingStatus").textContent = progressCopy;
  const countDetails = Number.isFinite(current.progress)
    ? `${Math.round(current.progress)}% · ${localizedText("Aktywne listy:")} ${formatNumber(ui.listLoadingOperations.length)}`
    : localizedText("Aktywne listy:") + " " + formatNumber(ui.listLoadingOperations.length);
  byId("listLoadingDetails").textContent = countDetails + (current.elapsedSeconds ? ` · ${formatNumber(current.elapsedSeconds)} s` : "");
  const track = popup.querySelector(".list-loading-track");
  track.classList.toggle("is-determinate", Number.isFinite(current.progress));
  if (Number.isFinite(current.progress)) {
    track.style.setProperty("--loading-progress", `${Math.max(0, Math.min(100, current.progress))}%`);
    track.setAttribute("aria-valuenow", String(Math.round(current.progress)));
    track.setAttribute("aria-valuetext", `${Math.round(current.progress)}%`);
  } else {
    track.style.removeProperty("--loading-progress");
    track.removeAttribute("aria-valuenow");
    track.setAttribute("aria-valuetext", localizedText("Wczytywanie trwa"));
  }
  popup.hidden = false;
  popup.setAttribute("aria-busy", "true");
}

async function withListLoading(title, operation, { silent = false } = {}) {
  if (silent || !byId("interfaceLoading").hidden) return operation();
  const id = ++ui.listLoadingSequence;
  const startedAt = Date.now();
  const loadingOperation = { id, title, visible: false, timer: 0, elapsedTimer: 0, elapsedSeconds: 0, progress: null, detail: "" };
  ui.listLoadingOperations = [...ui.listLoadingOperations, loadingOperation];
  loadingOperation.timer = window.setTimeout(() => {
    ui.listLoadingOperations = ui.listLoadingOperations.map((item) => item.id === id ? { ...item, visible: true } : item);
    renderListLoadingPopup();
  }, 180);
  loadingOperation.elapsedTimer = window.setInterval(() => {
    const elapsedSeconds = Math.floor((Date.now() - startedAt) / 1000);
    ui.listLoadingOperations = ui.listLoadingOperations.map((item) => item.id === id ? { ...item, elapsedSeconds } : item);
    renderListLoadingPopup();
  }, 1000);
  try {
    const reportProgress = (progress, detail = "") => {
      ui.listLoadingOperations = ui.listLoadingOperations.map((item) => item.id === id
        ? { ...item, progress: Number.isFinite(progress) ? progress : null, detail: String(detail || "") }
        : item);
      renderListLoadingPopup();
    };
    return await operation(reportProgress);
  } finally {
    window.clearTimeout(loadingOperation.timer);
    window.clearInterval(loadingOperation.elapsedTimer);
    ui.listLoadingOperations = ui.listLoadingOperations.filter((item) => item.id !== id);
    renderListLoadingPopup();
  }
}

function activeCharacter() {
  return ui.characters.find((character) => character.speaker_id === ui.speakerId) || null;
}

function activeVoiceProfile() {
  if (ui.profileSpeakerId === "narrator") return ui.voiceProfilesBySpeaker.narrator || ui.narratorProfile;
  const rosterCharacter = ui.characters.find((item) => item.speaker_id === ui.profileSpeakerId);
  const profile = ui.voiceProfilesBySpeaker[ui.profileSpeakerId];
  if (!profile && !rosterCharacter?.voice_reference) return rosterCharacter || null;
  return {
    ...profile,
    ...rosterCharacter,
    voice_reference: rosterCharacter?.voice_reference ?? profile?.voice_reference,
    reference_audit: rosterCharacter?.voice_reference_audit ?? profile?.reference_audit,
    audio_url: rosterCharacter?.voice_reference_url ?? profile?.audio_url,
    voice_samples: profile?.voice_samples ?? rosterCharacter?.voice_samples,
  };
}

async function ensureVoiceProfile(speakerId, { force = false, signal } = {}) {
  if (!speakerId) return null;
  if (!force && ui.voiceProfilesBySpeaker[speakerId]) return ui.voiceProfilesBySpeaker[speakerId];
  const requestId = ++ui.voiceProfileRequestId;
  const profile = await api("/api/voices/" + encodeURIComponent(speakerId), { signal });
  if (requestId !== ui.voiceProfileRequestId) return profile;
  ui.voiceProfilesBySpeaker = { ...ui.voiceProfilesBySpeaker, [speakerId]: profile };
  if (speakerId === "narrator") ui.narratorProfile = profile;
  if (requestId === ui.voiceProfileRequestId && ui.profileSpeakerId === speakerId) {
    renderCharacters();
    renderVoiceProfile();
    if (ui.activeTab === "voice-library") renderVoiceLibrary();
  }
  return profile;
}

async function ensureVoiceLibraryData({ force = false, signal } = {}) {
  if (!force && ui.voiceLibraryCharacters) return;
  if (!force && ui.voiceLibraryLoadPromise) return ui.voiceLibraryLoadPromise;
  if (force) ui.voiceLibraryGeneration += 1;
  const generation = ui.voiceLibraryGeneration;
  const loadPromise = Promise.all([api("/api/characters", { signal }), api("/api/voices/narrator", { signal })]).then(([characters, narrator]) => {
    if (generation !== ui.voiceLibraryGeneration) return;
    ui.voiceLibraryCharacters = characters;
    ui.voiceLibraryNarrator = narrator;
    ui.voiceProfilesBySpeaker = { ...ui.voiceProfilesBySpeaker, narrator };
    ui.narratorProfile = narrator;
    renderVoiceLibrary();
  }).finally(() => {
    if (ui.voiceLibraryLoadPromise === loadPromise) ui.voiceLibraryLoadPromise = null;
  });
  ui.voiceLibraryLoadPromise = loadPromise;
  return loadPromise;
}

function voiceLibraryCharacters() {
  return ui.voiceLibraryCharacters || ui.characters;
}

const NAMELESS_PAGE_SIZE = 50;
let namelessOffset = 0;
let namelessPageCount = 1;
const namelessSelection = new Set();
const namelessFileSelection = new Set();
let namelessLoading = false;
let namelessRefreshToken = 0;
let namelessPageItems = [];
let namelessPageFiles = [];
let namelessDeletePending = false;
function updateNamelessSelection() {
  byId("namelessGenerateSelected").disabled = !namelessSelection.size || Boolean(ui.jobId);
  byId("namelessGenerateSelected").textContent = "Generuj zaznaczone (" + namelessSelection.size + ")";
  byId("namelessApproveSelected").disabled = !namelessSelection.size || Boolean(ui.jobId);
  byId("namelessApproveSelected").textContent = "Zatwierdź zaznaczone audio (" + namelessSelection.size + ")";
  byId("namelessIncludeSelected").disabled = !namelessSelection.size || Boolean(ui.jobId) || namelessLoading;
  byId("namelessIncludeSelected").textContent = "Uwzględnij zaznaczone jako Bezimiennego (" + namelessSelection.size + ")";
  byId("namelessSelectPage").disabled = Boolean(ui.jobId) || namelessLoading;
  byId("namelessSelectAll").disabled = Boolean(ui.jobId) || namelessLoading;
  byId("namelessSelectReviewable").disabled = Boolean(ui.jobId) || namelessLoading;
  byId("namelessSelectMissing").disabled = Boolean(ui.jobId) || namelessLoading;
  byId("namelessSelectHasAudio").disabled = Boolean(ui.jobId) || namelessLoading;
  byId("namelessSelectUnassigned").disabled = Boolean(ui.jobId) || namelessLoading;
  byId("namelessClearSelection").disabled = !namelessSelection.size;
  byId("namelessList").querySelectorAll("[data-nameless-check]").forEach((input) => {
    input.checked = namelessSelection.has(Number(input.dataset.namelessCheck));
    input.disabled = Boolean(ui.jobId) || input.dataset.namelessBlocked === "true";
  });
  byId("namelessList").querySelectorAll("[data-nameless-generate]").forEach((button) => {
    button.disabled = Boolean(ui.jobId) || button.dataset.namelessBlocked === "true";
  });
}
function updateNamelessFileSelection() {
  const count = namelessFileSelection.size;
  const selectionLabel = window.StudioI18n?.locale === "en"
    ? (count === 1 ? "audio file selected" : "audio files selected")
    : count === 1 ? "zaznaczony plik audio"
      : count % 10 >= 2 && count % 10 <= 4 && (count % 100 < 12 || count % 100 > 14)
        ? "zaznaczone pliki audio" : "zaznaczonych plików audio";
  byId("namelessFileSelectionCount").textContent = count + " " + selectionLabel;
  byId("namelessDeleteSelected").disabled = !namelessFileSelection.size || Boolean(ui.jobId) || namelessDeletePending;
  byId("namelessSelectFilesAll").disabled = Boolean(ui.jobId) || namelessDeletePending;
  const status = byId("namelessFileManagementStatus");
  const statusText = namelessDeletePending
    ? (window.StudioI18n?.locale === "en" ? "Deleting selected recordings…" : "Usuwam zaznaczone nagrania…")
    : ui.jobId
      ? (window.StudioI18n?.locale === "en" ? "Deleting recordings is unavailable during generation. The buttons will be enabled when the job finishes." : "Usuwanie nagrań jest zablokowane podczas generowania. Przyciski odblokują się po zakończeniu zadania.")
      : count === 0
        ? (window.StudioI18n?.locale === "en" ? "Select the checkbox next to an audio version. The checkbox next to a STRREF selects a dialogue for generation." : "Zaznacz checkbox obok konkretnej wersji audio. Checkbox przy STRREF wybiera kwestię do generowania.")
        : "";
  status.textContent = statusText;
  status.hidden = !statusText;
  byId("namelessList").querySelectorAll("[data-nameless-file-check]").forEach((input) => {
    input.checked = namelessFileSelection.has(input.dataset.namelessFileCheck);
    input.disabled = Boolean(ui.jobId);
  });
  byId("namelessList").querySelectorAll("[data-nameless-delete]").forEach((button) => { button.disabled = Boolean(ui.jobId) || namelessDeletePending; });
}
function namelessFileKey(strref, version) { return strref + ":" + version; }
async function deleteNamelessFiles(keys) {
  if (!keys.length || ui.jobId || namelessDeletePending) return;
  const confirmation = window.StudioI18n?.locale === "en"
    ? `Delete ${keys.length} generated Nameless One audio files? Approval of the deleted versions will be removed.`
    : `Usunąć ${keys.length} wygenerowanych plików audio Bezimiennego? Zatwierdzenie usuwanych wersji zostanie cofnięte.`;
  if (!window.confirm(confirmation)) return;
  const items = keys.map((key) => {
    const [strref, version] = key.split(":");
    return { strref: Number(strref), version };
  });
  namelessDeletePending = true;
  updateNamelessFileSelection();
  try {
    let deleted = 0;
    for (let offset = 0; offset < items.length; offset += 250) {
      const batch = items.slice(offset, offset + 250);
      const result = await api("/api/nameless/audio", { method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ items: batch }) });
      deleted += result.deleted;
      batch.forEach((item) => namelessFileSelection.delete(namelessFileKey(item.strref, item.version)));
      updateNamelessFileSelection();
      const status = byId("namelessFileManagementStatus");
      status.textContent = "Usunięto " + formatNumber(deleted) + " z " + formatNumber(keys.length) + " plików audio.";
      status.hidden = false;
    }
    await refreshNameless();
    showToast(window.StudioI18n?.locale === "en" ? `Deleted ${deleted} audio files.` : `Usunięto ${deleted} plików audio.`);
  } finally {
    namelessDeletePending = false;
    updateNamelessFileSelection();
  }
}
async function startNamelessGeneration(refs) {
  if (ui.jobId || !refs.length) return;
  if (refs.length > 250 && !window.confirm(window.StudioI18n?.locale === "en"
    ? `Generate ${formatNumber(refs.length)} Nameless One responses? This may take a long time. You can cancel the job while it runs.`
    : `Wygenerować ${formatNumber(refs.length)} odpowiedzi Bezimiennego? To może potrwać bardzo długo. Zadanie można przerwać w trakcie.`)) return;
  const result = await api("/api/nameless/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ strrefs: refs }) });
  restoreGenerationId(result.job_id);
  updateNamelessSelection();
  updateNamelessFileSelection();
  pollJob();
}
function namelessRowHtml(r, { embedded = false } = {}) {
  const selectable = typeof r.nameless_selectable === "boolean"
    ? r.nameless_selectable
    : !r.has_tokens && (!(r.shared_with_npc || r.uncertain_context) || r.nameless_included);
  const blocked = !selectable;
  const versions = r.versions.map((v, index) => {
    const checkboxLabel = window.StudioI18n?.locale === "en"
      ? `Select audio for STRREF ${r.strref}, version ${index + 1}`
      : `Zaznacz audio STRREF ${r.strref}, wersja ${index + 1}`;
    return '<div class="nameless-version"><label class="nameless-file-check"><input type="checkbox" data-nameless-file-check="' + namelessFileKey(r.strref, v.id) + '" aria-label="' + checkboxLabel + '"></label><span>Wersja ' + (index + 1) + ' · ' + escapeHtml(v.engine) + (v.approved ? ' · zatwierdzona' : ' · do odsłuchu') + (!v.current ? ' · nieaktualny głos lub podział' : '') + '</span><audio controls preload="none" src="' + escapeHtml(v.audio_url) + '" aria-label="Odtwarzacz wersji ' + (index + 1) + '"></audio><button class="button button-quiet" data-nameless-review="' + r.strref + ':' + v.id + '" data-approved="' + !v.approved + '" ' + (!v.current && !v.approved ? 'disabled' : '') + '>' + (v.approved ? 'Cofnij zatwierdzenie' : 'Zatwierdź wersję') + '</button><button class="button button-danger" data-nameless-delete="' + r.strref + ':' + v.id + '">Usuń plik</button></div>';
  }).join("");
  const statuses = { missing: localizedText("Bez audio"), outdated: localizedText("Nieaktualne"), review: localizedText("Do odsłuchu"), approved: localizedText("Zatwierdzone") };
  const contexts = r.contexts.map((c) => '<li>' + escapeHtml((c.speakers.join(", ") || "Nieustalony rozmówca") + " · " + c.dialogue + (c.mapped_speakers?.length ? " · powiązany kontekst: " + c.mapped_speakers.join(", ") : "") + " · stan " + c.state + " · przejście " + c.transition) + (c.condition ? '<pre>' + escapeHtml(c.condition) + '</pre>' : '') + '</li>').join("");
  const direction = r.direction || {};
  const options = (values, selected) => Object.entries(values).map(([value, label]) => '<option value="' + value + '" ' + (value === (selected || "neutral") ? "selected" : "") + '>' + label + '</option>').join("");
  const automaticLabel = r.text_structure === "mixed" ? "Automatycznie · narrator + Bezimienny" : r.text_structure === "quoted" ? "Automatycznie · Bezimienny" : "Automatycznie · Narrator";
  const voiceOptionIds = new Set((r.voice_options || []).map((option) => option.id));
  const assignmentInContext = r.voice_assignment === "auto" || voiceOptionIds.has(r.voice_assignment);
  const voiceOptions = '<option value="auto" ' + (assignmentInContext && r.voice_assignment === "auto" ? "selected" : "") + '>' + automaticLabel + '</option>' + (r.voice_options || []).map((option) => '<option value="' + escapeHtml(option.id) + '" ' + (option.id === r.voice_assignment ? "selected" : "") + '>' + escapeHtml(option.label) + '</option>').join("");
  const selectedCharacter = !assignmentInContext ? ui.characters.find((character) => character.speaker_id === r.voice_assignment) : null;
  const voiceControlsDisabled = ui.jobId ? "disabled" : "";
  const fallbackText = String(r.polish || "").trim().toLocaleLowerCase();
  const textReady = typeof r.text_ready === "boolean" ? r.text_ready
    : !["[no text]", "<no text>", "no text"].includes(fallbackText) && /[\p{L}\p{N}]/u.test(fallbackText);
  const generationBlocked = blocked || !textReady;
  const generationTitle = !textReady ? localizedText("Uzupełnij polski tekst przed generowaniem audio.")
    : blocked ? localizedText("Ta odpowiedź wymaga sprawdzenia kontekstu lub zmiennych.") : "";
  const rowIdentity = embedded
    ? '<span class="strref">STRREF ' + r.strref + '</span><span class="strref">ResRef ' + escapeHtml(r.resref || ('PN' + Number(r.strref).toString(16).toUpperCase().padStart(6, '0'))) + '</span>'
    : '<label><input type="checkbox" class="row-check" data-nameless-check="' + r.strref + '" data-nameless-blocked="' + blocked + '" ' + (blocked ? 'disabled' : '') + '> <span class="strref">STRREF ' + r.strref + '</span><span class="strref">ResRef ' + escapeHtml(r.resref || ('PN' + Number(r.strref).toString(16).toUpperCase().padStart(6, '0'))) + '</span></label>';
  const voiceRoute = r.text_structure === "narration"
    ? '<div class="nameless-voice-route nameless-narrator-route"><strong>Głos narratora</strong><small>Tekst bez cudzysłowu zawsze czyta Narrator.</small></div>'
    : '<div class="nameless-voice-route"><label>Głos wypowiedzi w cudzysłowie<select data-nameless-voice="' + r.strref + '" ' + voiceControlsDisabled + '>' + voiceOptions + '</select></label><label>Inna postać z obsady<input type="search" list="namelessCharacterOptions" data-nameless-character-voice="' + r.strref + '" value="' + escapeHtml(selectedCharacter?.speaker_name || "") + '" placeholder="Wpisz nazwę postaci" ' + voiceControlsDisabled + '></label><small>' + (r.text_structure === "mixed" ? "Tekst bez cudzysłowu czyta Narrator. Część w cudzysłowie domyślnie czyta Bezimienny albo wybrana postać." : "Wypowiedź w cudzysłowie domyślnie czyta Bezimienny albo wybrana postać.") + '</small></div>';
  const acting = '<details><summary>Kierunek wykonania</summary><form class="nameless-direction" data-nameless-direction="' + r.strref + '"><label>Emocja<select name="intent">' + options({neutral:"Neutralna",happy:"Radość",sad:"Smutek",angry:"Gniew",afraid:"Strach",ironic:"Ironia",tender:"Czułość",curious:"Ciekawość",reluctant:"Niechęć",disgusted:"Wstręt",determined:"Determinacja"}, direction.intent) + '</select></label><label>Sposób mówienia<select name="delivery">' + options({neutral:"Naturalnie",whisper:"Szept",hiss:"Syk",raised:"Podniesiony głos",calm:"Spokojnie",firm:"Stanowczo",trembling:"Drżąco",breathy:"Oddechowo",crying:"Płacz",laughing:"Śmiech",slow:"Powoli",quick:"Szybko"}, direction.delivery) + '</select></label><label>Własna instrukcja<input name="custom_instruction" maxlength="300" value="' + escapeHtml(direction.custom_instruction || "") + '"></label><button class="button button-quiet" type="submit">Zapisz kierunek</button></form></details>';
  return '<article class="nameless-row dialogue-card card-surface">' +
    '<div class="nameless-row-head">' + rowIdentity +
    '<span class="speaker-tag">Bezimienny</span><span class="status-tag">' + escapeHtml(statuses[r.status] || r.status) + '</span>' +
    '<button class="button button-quiet nameless-generate" data-nameless-generate="' + r.strref + '" data-nameless-blocked="' + generationBlocked + '" ' + (generationBlocked || ui.jobId ? 'disabled title="' + generationTitle + '"' : '') + '>Generuj</button></div>' +
    '<label class="nameless-line-edit"><span class="label">POLSKI TEKST · KOREKTA PROJEKTU</span><textarea rows="3" data-nameless-translation="' + r.strref + '">' + escapeHtml(r.polish || "") + '</textarea><button type="button" class="button button-quiet" data-nameless-save-text="' + r.strref + '">Zapisz tekst</button></label>' +
    voiceRoute +
    (!textReady ? '<small class="nameless-text-blocked">' + localizedText("Generowanie zablokowane: tekst nie zawiera słów ani cyfr. Popraw tekst i zapisz, aby włączyć syntezę.") + '</small>' : '') +
    (r.has_tokens ? '<small>Generowanie zablokowane: tekst zawiera zmienne gry.</small>' : r.shared_with_npc ? '<small>' + (r.nameless_included ? 'Ręcznie dopuszczono osobne nagranie mimo tekstu współdzielonego z NPC.' : 'Tekst jest współdzielony z NPC. Po sprawdzeniu możesz ręcznie dopuścić osobne nagranie Bezimiennego.') + '</small>' : '') +
    ((r.uncertain_context || r.shared_with_npc) && !r.has_tokens ? '<div class="nameless-attribution"><label><input type="checkbox" data-nameless-attribution="' + r.strref + '" ' + (r.nameless_included ? 'checked ' : '') + voiceControlsDisabled + '> Po sprawdzeniu uwzględnij jako kwestię Bezimiennego</label><small>' + (r.shared_with_npc ? 'Tekst jest współdzielony z kwestią NPC. Zaznaczenie utworzy osobne nagranie przypisane odpowiedzi Bezimiennego.' : r.dialogue_context_speakers?.length ? 'Powiązany rozmówca: ' + escapeHtml(r.dialogue_context_speakers.join(", ")) + '. To wskazuje kontekst dialogu, nie potwierdza automatycznie autora kwestii.' : 'Nie ustalono rozmówcy DLG. Po ręcznym sprawdzeniu możesz mimo to przypisać tę odpowiedź Bezimiennemu.') + '</small></div>' : '') +
    (versions ? '<div class="nameless-versions">' + versions + '</div>' : '') +
    '<div class="nameless-row-details"><details><summary>Kontekst i EN</summary><p>' + escapeHtml(r.english) + '</p><ul>' + contexts + '</ul></details>' + acting + '</div></article>';
}

async function loadSigilNamelessResponse(details, { force = false } = {}) {
  if (!details?.open || (!force && details.dataset.sigilLoaded === "true")) return;
  const strref = Number(details.dataset.sigilNamelessStrref);
  const content = details.querySelector("[data-sigil-nameless-content]");
  if (!Number.isInteger(strref) || !content) return;
  content.setAttribute("aria-busy", "true");
  content.innerHTML = '<div class="loading-card">Wczytuję odpowiedź Bezimiennego…</div>';
  try {
    const row = await api(`/api/nameless/responses/${encodeURIComponent(strref)}`);
    if (Number(row.strref) !== strref) throw new Error("Nie znaleziono odpowiedzi Bezimiennego powiązanej z tym STRREF-em.");
    content.innerHTML = namelessRowHtml(row, { embedded: true });
    details.dataset.sigilLoaded = "true";
  } catch (error) {
    details.dataset.sigilLoaded = "false";
    content.innerHTML = `<p class="loading-card" role="alert">${escapeHtml(error.message)} <button type="button" class="button button-quiet" data-sigil-nameless-retry>Spróbuj ponownie</button></p>`;
  } finally {
    content.removeAttribute("aria-busy");
  }
}

async function refreshNamelessSurface(target) {
  const details = target?.closest?.("details[data-sigil-nameless-strref]");
  if (details) {
    const catalogList = details.closest("#sigilCatalogList");
    const strref = details.dataset.sigilNamelessStrref;
    const wasOpen = details.open;
    await loadSigilNamelessResponse(details, { force: true });
    if (catalogList) {
      await loadSigilCatalog();
      const refreshedDetails = catalogList.querySelector(`details[data-sigil-nameless-strref="${CSS.escape(strref)}"]`);
      if (wasOpen && refreshedDetails) {
        refreshedDetails.open = true;
        await loadSigilNamelessResponse(refreshedDetails, { force: true });
      }
    }
    return;
  }
  await refreshNameless();
}

async function refreshNameless() {
  const refreshToken = ++namelessRefreshToken;
  namelessLoading = true;
  byId("namelessCount").textContent = localizedText("Filtrowanie odpowiedzi…");
  byId("namelessList").setAttribute("aria-busy", "true");
  updateNamelessSelection();
  try {
    await refreshNamelessData(refreshToken);
  } finally {
    if (refreshToken === namelessRefreshToken) {
      namelessLoading = false;
      byId("namelessList").removeAttribute("aria-busy");
      updateNamelessSelection();
    }
  }
}
async function refreshNamelessData(refreshToken) {
  const params = new URLSearchParams({ query: byId("namelessSearch").value, speaker: byId("namelessSpeaker").value, dialogue: byId("namelessDialogue").value, status: byId("namelessStatus").value, structure: byId("namelessStructure").value, assignment: byId("namelessAssignment").value, offset: String(namelessOffset), limit: String(NAMELESS_PAGE_SIZE) });
  const [data, samples, summary, voice] = await Promise.all([
    api("/api/nameless/responses?" + params), api("/api/nameless/samples"),
    api("/api/nameless/summary"), api("/api/voices/nameless"),
  ]);
  if (refreshToken !== namelessRefreshToken) return;
  const counts = summary.models[summary.active_engine];
  const missingAudio = Number.isFinite(counts.missing_audio) ? counts.missing_audio : Math.max(0, summary.total - counts.generated);
  const blockedText = Number.isFinite(counts.missing_audio_text_blocked) ? counts.missing_audio_text_blocked : 0;
  byId("namelessSummary").textContent = selectedEngineName(summary.active_engine) + " · wygenerowane " + formatNumber(counts.generated) + " · zatwierdzone " + formatNumber(counts.approved) + " · " + localizedText("Brak audio:") + " " + formatNumber(missingAudio) + " · " + localizedText("Bez tekstu do TTS:") + " " + formatNumber(blockedText);
  byId("namelessMetricTotal").textContent = formatNumber(summary.total);
  byId("namelessMetricGenerated").textContent = formatNumber(counts.generated);
  byId("namelessMetricReview").textContent = formatNumber(Math.max(0, counts.generated - counts.approved));
  byId("namelessMetricApproved").textContent = formatNumber(counts.approved);
  byId("namelessExportEngine").value = summary.active_engine;
  byId("namelessExport").href = "/api/nameless/export?audio_source=" + encodeURIComponent(summary.active_engine);
  byId("namelessCount").textContent = formatNumber(data.total) + " odpowiedzi";
  byId("namelessStatus").value = byId("namelessStatus").value || "all";
  document.querySelectorAll("[data-nameless-status]").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.namelessStatus === byId("namelessStatus").value));
  });
  namelessPageCount = Math.max(1, Math.ceil(data.total / NAMELESS_PAGE_SIZE));
  const namelessCurrentPage = Math.floor(namelessOffset / NAMELESS_PAGE_SIZE) + 1;
  byId("namelessPage").textContent = window.StudioI18n?.locale === "en"
    ? `Page ${namelessCurrentPage} of ${namelessPageCount}`
    : `Strona ${namelessCurrentPage} z ${namelessPageCount}`;
  byId("namelessPageInput").max = String(namelessPageCount);
  byId("namelessPageInput").value = String(namelessCurrentPage);
  byId("namelessPrev").disabled = namelessOffset === 0;
  byId("namelessNext").disabled = namelessCurrentPage >= namelessPageCount;
  byId("namelessSamples").innerHTML = samples.items.map((s) => '<div class="nameless-sample"><strong>' + escapeHtml(s.id) + ' · slot ' + s.slot + '</strong><small>' + escapeHtml(s.label || "Reakcja głosowa") + '</small><audio controls preload="none" src="' + escapeHtml(s.audio_url) + '"></audio><button class="button button-quiet" data-nameless-sample="' + escapeHtml(s.id) + '">Ustaw głos</button></div>').join("");
  byId("namelessCharacterOptions").innerHTML = ui.characters.flatMap((character) => [...new Set([character.speaker_name, character.polish_name].filter(Boolean))]
    .map((name) => '<option value="' + escapeHtml(name) + '"></option>')).join("");
  byId("namelessVoiceStatus").textContent = voice.voice_reference?.game_resref ? "Aktywna próbka: " + voice.voice_reference.game_resref : voice.voice_reference ? "Aktywna próbka własna" : "Wybierz próbkę głosu przed generowaniem.";
  const player = byId("namelessVoiceAudio");
  player.hidden = !voice.audio_url;
  const voiceUrl = voice.audio_url ? voice.audio_url + "?v=" + encodeURIComponent(voice.voice_reference?.game_resref || voice.voice_reference?.filename || "") : "";
  if (voiceUrl && player.getAttribute("src") !== voiceUrl) player.src = voiceUrl;
  if (byId("namelessTranscript").value === byId("namelessTranscript").defaultValue) {
    byId("namelessTranscript").value = voice.transcript || "";
    byId("namelessTranscript").defaultValue = voice.transcript || "";
  }
  namelessPageItems = data.items.filter((r) => typeof r.nameless_selectable === "boolean"
    ? r.nameless_selectable
    : !r.has_tokens && (!(r.shared_with_npc || r.uncertain_context) || r.nameless_included)).map((r) => r.strref);
  namelessPageFiles = data.items.flatMap((r) => r.versions.map((v) => namelessFileKey(r.strref, v.id)));
  byId("namelessList").innerHTML = data.items.map((row) => namelessRowHtml(row)).join("");
  updateNamelessSelection();
  updateNamelessFileSelection();
}
function namelessResponseFilters() {
  return new URLSearchParams({
    query: byId("namelessSearch").value,
    speaker: byId("namelessSpeaker").value,
    dialogue: byId("namelessDialogue").value,
    status: byId("namelessStatus").value,
    structure: byId("namelessStructure").value,
    assignment: byId("namelessAssignment").value,
  });
}
async function selectAllNamelessResults() {
  if (ui.jobId) return;
  const result = await api("/api/nameless/selectable-refs?" + namelessResponseFilters());
  namelessSelection.clear();
  result.refs.forEach((ref) => namelessSelection.add(ref));
  updateNamelessSelection();
  const skipped = result.total - result.selectable_total;
  showToast(window.StudioI18n?.locale === "en"
    ? `Selected ${formatNumber(result.selectable_total)} responses. Skipped ${formatNumber(skipped)} requiring review.`
    : "Zaznaczono " + formatNumber(result.selectable_total) + " odpowiedzi. Pominięto " + formatNumber(skipped) + " wymagających kontroli.");
}
async function selectNamelessByAudioStatus(status) {
  if (ui.jobId) return;
  const filters = namelessResponseFilters();
  filters.set("status", status);
  const result = await api("/api/nameless/selectable-refs?" + filters);
  namelessSelection.clear();
  result.refs.forEach((ref) => namelessSelection.add(ref));
  updateNamelessSelection();
  showToast("Zaznaczono " + formatNumber(result.selectable_total) + " odpowiedzi. Pominięto " + formatNumber(result.total - result.selectable_total) + " wymagających kontroli.");
}
async function selectUnassignedNamelessResults() {
  if (ui.jobId) return;
  const filters = namelessResponseFilters();
  filters.set("assignment", "unassigned");
  const result = await api("/api/nameless/selectable-refs?" + filters);
  namelessSelection.clear();
  result.refs.forEach((ref) => namelessSelection.add(ref));
  updateNamelessSelection();
  const skipped = formatNumber(result.total - result.selectable_total);
  showToast(window.StudioI18n?.locale === "en"
    ? `Selected ${formatNumber(result.selectable_total)} responses without a manual voice assignment. Skipped ${skipped} requiring review.`
    : "Zaznaczono " + formatNumber(result.selectable_total) + " odpowiedzi bez ręcznego przypisania głosu. Pominięto " + skipped + " wymagających kontroli.");
}
async function selectReviewableNamelessResults() {
  if (ui.jobId) return;
  const result = await api("/api/nameless/reviewable-refs?" + namelessResponseFilters());
  namelessSelection.clear();
  result.refs.forEach((ref) => namelessSelection.add(ref));
  updateNamelessSelection();
  showToast("Zaznaczono " + formatNumber(result.total) + " kwestii wymagających ręcznej decyzji.");
}
async function includeSelectedNamelessResponses() {
  if (ui.jobId || !namelessSelection.size) return;
  const refs = [...namelessSelection];
  if (!window.confirm("Uwzględnić " + formatNumber(refs.length) + " zaznaczonych kwestii jako odpowiedzi Bezimiennego? Po tej decyzji będzie można je generować i zatwierdzać.")) return;
  const result = await api("/api/nameless/attribution", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ strrefs: refs, include: true }),
  });
  await refreshNameless();
  showToast("Uwzględniono " + formatNumber(result.updated) + " kwestii. Pominięto " + formatNumber(result.skipped) + " niedopuszczalnych do przypisania.");
}
async function selectAllFilteredNamelessAudioFiles() {
  if (ui.jobId || namelessDeletePending) return;
  const button = byId("namelessSelectFilesAll");
  button.disabled = true;
  try {
    const result = await api("/api/nameless/audio-files?" + namelessResponseFilters());
    namelessFileSelection.clear();
    result.items.forEach((item) => namelessFileSelection.add(namelessFileKey(item.strref, item.version)));
    updateNamelessFileSelection();
    showToast("Zaznaczono " + formatNumber(result.total) + " plików audio z wyników filtra.");
  } finally {
    button.disabled = Boolean(ui.jobId) || namelessDeletePending;
  }
}
async function approveSelectedNamelessResponses() {
  if (ui.jobId || !namelessSelection.size) return;
  const result = await api("/api/nameless/review", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ strrefs: [...namelessSelection], approved: true }),
  });
  namelessSelection.clear();
  await refreshNameless();
  showToast("Zatwierdzono " + formatNumber(result.updated) + " nagrań. Pominięto " + formatNumber(result.skipped) + " bez aktualnego audio aktywnego modelu.");
}
function handleNamelessChange(event) {
  const voiceRef = event.target.dataset.namelessVoice;
  if (voiceRef) {
    const speakerId = event.target.value;
    event.target.disabled = true;
    api("/api/nameless/voice/" + voiceRef, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ speaker_id: speakerId }),
    }).then(() => refreshNamelessSurface(event.target)).catch((error) => {
      showToast(error.message, true);
      refreshNamelessSurface(event.target).catch(() => {});
    });
    return;
  }
  const characterVoiceRef = event.target.dataset.namelessCharacterVoice;
  if (characterVoiceRef) {
    const enteredName = event.target.value.trim();
    const character = enteredName ? ui.characters.find((item) => item.speaker_name.toLocaleLowerCase() === enteredName.toLocaleLowerCase()
      || item.polish_name?.toLocaleLowerCase() === enteredName.toLocaleLowerCase()
      || item.speaker_id.toLocaleLowerCase() === enteredName.toLocaleLowerCase()) : null;
    if (enteredName && !character) {
      showToast("Wybierz postać z podpowiedzi listy obsady.", true);
      refreshNamelessSurface(event.target).catch(() => {});
      return;
    }
    event.target.disabled = true;
    api("/api/nameless/voice/" + characterVoiceRef, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ speaker_id: character?.speaker_id || "auto" }),
    }).then(() => refreshNamelessSurface(event.target)).catch((error) => {
      showToast(error.message, true);
      refreshNamelessSurface(event.target).catch(() => {});
    });
    return;
  }
  const attributionRef = event.target.dataset.namelessAttribution;
  if (attributionRef) {
    const include = event.target.checked;
    event.target.disabled = true;
    api("/api/nameless/attribution/" + attributionRef, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ include }),
    }).then(() => refreshNamelessSurface(event.target)).catch((error) => {
      event.target.checked = !include;
      event.target.disabled = false;
      showToast(error.message, true);
    });
    return;
  }
  const fileKey = event.target.dataset.namelessFileCheck;
  if (fileKey) {
    event.target.checked ? namelessFileSelection.add(fileKey) : namelessFileSelection.delete(fileKey);
    updateNamelessFileSelection();
    return;
  }
  const ref = event.target.dataset.namelessCheck;
  if (!ref) return;
  event.target.checked ? namelessSelection.add(Number(ref)) : namelessSelection.delete(Number(ref));
  updateNamelessSelection();
}
byId("namelessList").addEventListener("change", handleNamelessChange);
byId("sigilCatalogList").addEventListener("change", handleNamelessChange);
byId("namelessSelectPage").addEventListener("click", () => { namelessPageItems.forEach((ref) => namelessSelection.add(ref)); updateNamelessSelection(); });
byId("namelessSelectAll").addEventListener("click", () => selectAllNamelessResults().catch((error) => showToast(error.message, true)));
byId("namelessSelectReviewable").addEventListener("click", () => selectReviewableNamelessResults().catch((error) => showToast(error.message, true)));
byId("namelessSelectMissing").addEventListener("click", () => selectNamelessByAudioStatus("missing").catch((error) => showToast(error.message, true)));
byId("namelessSelectHasAudio").addEventListener("click", () => selectNamelessByAudioStatus("has_audio").catch((error) => showToast(error.message, true)));
byId("namelessSelectUnassigned").addEventListener("click", () => selectUnassignedNamelessResults().catch((error) => showToast(error.message, true)));
byId("namelessClearSelection").addEventListener("click", () => { namelessSelection.clear(); updateNamelessSelection(); });
byId("namelessApproveSelected").addEventListener("click", () => approveSelectedNamelessResponses().catch((error) => showToast(error.message, true)));
byId("namelessIncludeSelected").addEventListener("click", () => includeSelectedNamelessResponses().catch((error) => showToast(error.message, true)));
byId("namelessSelectFilesPage").addEventListener("click", () => { namelessPageFiles.forEach((key) => namelessFileSelection.add(key)); updateNamelessFileSelection(); });
byId("namelessSelectFilesAll").addEventListener("click", () => selectAllFilteredNamelessAudioFiles().catch((error) => showToast(error.message, true)));
byId("namelessClearFiles").addEventListener("click", () => { namelessFileSelection.clear(); updateNamelessFileSelection(); });
byId("namelessDeleteSelected").addEventListener("click", () => deleteNamelessFiles([...namelessFileSelection]).catch((error) => showToast(error.message, true)));
window.addEventListener("localechange", updateNamelessFileSelection);
byId("openNamelessSection").addEventListener("click", () => activateStudioView("nameless"));
byId("namelessBackToDialogues").addEventListener("click", () => {
  const returnTab = ui.namelessReturnTab;
  ui.namelessReturnTab = "dialogues";
  activateStudioView(returnTab);
});
byId("namelessGenerateSelected").addEventListener("click", () => startNamelessGeneration([...namelessSelection]).catch((error) => showToast(error.message, true)));
byId("namelessSaveTranscript").addEventListener("click", async () => {
  try {
    const voice = await api("/api/voices/nameless");
    const id = voice.voice_reference?.game_resref;
    const transcript = byId("namelessTranscript").value;
    if (!voice.voice_reference) throw new Error("Najpierw wybierz próbkę głosu.");
    if (id) {
      await api("/api/voices/nameless/game-reference", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id, transcript }) });
    } else {
      await api("/api/voices/nameless/reference", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ filename: voice.voice_reference.filename, reference_language: voice.reference_language, transcript }) });
    }
    showToast("Zapisano transkrypcję.");
    byId("namelessTranscript").defaultValue = transcript;
  } catch (error) { showToast(error.message, true); }
});
byId("namelessSuggestTranscript").addEventListener("click", async () => {
  try {
    const result = await api("/api/voices/nameless/transcript/suggest", { method: "POST" });
    byId("namelessTranscript").value = result.text;
    showToast("Sprawdź propozycję i zapisz transkrypcję.");
  } catch (error) { showToast(error.message, true); }
});
byId("namelessUpload").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  const form = new FormData();
  form.append("file", file);
  form.append("reference_language", "pl");
  try {
    await api("/api/voices/nameless/upload", { method: "POST", body: form });
    await refreshNameless();
    showToast("Zapisano własną próbkę Bezimiennego.");
  } catch (error) { showToast(error.message, true); }
  finally { event.target.value = ""; }
});
async function handleNamelessSubmit(event) {
  const form = event.target.closest("[data-nameless-direction]");
  if (!form) return;
  event.preventDefault();
  try {
    const payload = Object.fromEntries(new FormData(form));
    await api("/api/nameless/direction/" + form.dataset.namelessDirection, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    await refreshNamelessSurface(form);
    showToast("Zapisano kierunek wykonania.");
  } catch (error) { showToast(error.message, true); }
}
byId("namelessList").addEventListener("submit", handleNamelessSubmit);
byId("sigilCatalogList").addEventListener("submit", handleNamelessSubmit);

["namelessSearch", "namelessSpeaker", "namelessDialogue", "namelessStructure", "namelessAssignment"].forEach((id) => {
  byId(id).addEventListener("change", () => { namelessOffset = 0; refreshNameless().catch((error) => showToast(error.message, true)); });
});
document.querySelectorAll("[data-nameless-status]").forEach((button) => button.addEventListener("click", () => {
  byId("namelessStatus").value = button.dataset.namelessStatus;
  namelessOffset = 0;
  refreshNameless().catch((error) => showToast(error.message, true));
}));
byId("namelessReset").addEventListener("click", () => {
  byId("namelessSearch").value = ""; byId("namelessSpeaker").value = ""; byId("namelessStatus").value = "all"; byId("namelessStructure").value = "all"; byId("namelessAssignment").value = "all";
  byId("namelessDialogue").value = "";
  namelessOffset = 0; refreshNameless().catch((error) => showToast(error.message, true));
});
byId("namelessPrev").addEventListener("click", () => { namelessOffset = Math.max(0, namelessOffset - NAMELESS_PAGE_SIZE); refreshNameless().catch((error) => showToast(error.message, true)); });
byId("namelessNext").addEventListener("click", () => { namelessOffset = Math.min((namelessPageCount - 1) * NAMELESS_PAGE_SIZE, namelessOffset + NAMELESS_PAGE_SIZE); refreshNameless().catch((error) => showToast(error.message, true)); });
bindPageJump("namelessPageInput", "namelessPageGo", () => namelessPageCount, () => Math.floor(namelessOffset / NAMELESS_PAGE_SIZE) + 1, (page) => {
  const nextOffset = (page - 1) * NAMELESS_PAGE_SIZE;
  if (nextOffset === namelessOffset) return;
  namelessOffset = nextOffset;
  refreshNameless().catch((error) => showToast(error.message, true));
});
byId("namelessExportEngine").addEventListener("change", () => { byId("namelessExport").href = "/api/nameless/export?audio_source=" + encodeURIComponent(byId("namelessExportEngine").value); });
byId("namelessList").addEventListener("play", (event) => {
  if (!(event.target instanceof HTMLAudioElement)) return;
  document.querySelectorAll("audio").forEach((audio) => { if (audio !== event.target) audio.pause(); });
}, true);

document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-nameless-save-text],[data-nameless-sample],[data-nameless-generate],[data-nameless-review],[data-nameless-delete]");
  if (!button) return;
  try {
    button.disabled = true;
    if (button.dataset.namelessSaveText) {
      const text = button.closest(".nameless-row")?.querySelector(`[data-nameless-translation="${CSS.escape(button.dataset.namelessSaveText)}"]`)?.value || "";
      await api(`/api/nameless/text/${encodeURIComponent(button.dataset.namelessSaveText)}`, {
        method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }),
      });
      await refreshNamelessSurface(button);
      showToast("Zapisano korektę. Wcześniejsze nagrania pozostają w historii i będą oznaczone jako nieaktualne.");
    } else if (button.dataset.namelessSample) {
      const id = button.dataset.namelessSample;
      await api("/api/voices/nameless/game-reference", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id, transcript: "" }) });
      byId("namelessTranscript").value = "";
      byId("namelessTranscript").defaultValue = "";
      showToast("Ustawiono głos Bezimiennego. Transkrypcja powstanie przed generowaniem.");
      await refreshNameless();
    } else if (button.dataset.namelessGenerate) {
      await startNamelessGeneration([Number(button.dataset.namelessGenerate)]);
      await refreshNamelessSurface(button);
    } else if (button.dataset.namelessReview) {
      const [ref, version] = button.dataset.namelessReview.split(":");
      await api(`/api/nameless/review/${ref}/${version}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approved: button.dataset.approved === "true" }) });
      await refreshNamelessSurface(button);
    } else if (button.dataset.namelessDelete) {
      await deleteNamelessFiles([button.dataset.namelessDelete]);
      await refreshNamelessSurface(button);
    }
  } catch (error) { showToast(error.message, true); }
  finally { button.disabled = false; }
});

function groupLabel(groupId) {
  const labels = { companions: "TOWARZYSZE", key_npcs: "WAŻNI NPC", side_npcs: "NPC POBOCZNI", minor_npcs: "NPC POMNIEJSI" };
  if (groupId === "silent") return "CISZA";
  return labels[groupId] || "WSZYSTKIE GRUPY";
}

async function refreshSummary(onProgress, { includeModelCounts = false } = {}) {
  const query = includeModelCounts ? "" : "?include_model_counts=false";
  const summary = onProgress
    ? await apiWithProgressStream("/api/summary/progress" + query, (percent, detail) => onProgress(Math.round(percent * 0.9), detail))
    : await api("/api/summary" + query);
  const requiredCounts = ["total", "completed", "generated", "approved", "characters", "to_review", "selected"];
  if (!summary || typeof summary !== "object" || Array.isArray(summary) ||
      requiredCounts.some((field) => !Number.isSafeInteger(summary[field]) || summary[field] < 0)) {
    throw new Error("Serwer nie zwrócił prawidłowego podsumowania projektu.");
  }
  ui.summary = summary;
  onProgress?.(90);
  renderSummaryData(ui.summary);
  onProgress?.(100);
}

function renderSummaryData(data) {
  if (data.model_audio_counts) {
    ui.modelAudioCounts = data.model_audio_counts;
    renderPackageModelVersions(ui.modelAudioCounts);
  }
  const percent = data.total ? Math.round((data.completed / data.total) * 100) : 0;
  byId("progressFill").style.width = percent + "%";
  byId("progressText").textContent = formatNumber(data.completed) + " z " + formatNumber(data.total) + " kwestii";
  byId("progressPercent").textContent = percent + "%";
  byId("approvedCount").textContent = formatNumber(data.approved);
  byId("generatedCount").textContent = formatNumber(data.generated);
  byId("savedAudioCount").textContent = formatNumber(data.saved_polish_audio || 0);
  byId("silentCount").textContent = formatNumber(data.silent || 0);
  byId("totalCount").textContent = formatNumber(data.total);
  byId("metricLines").textContent = formatNumber(data.total);
  byId("metricCharacters").textContent = formatNumber(data.characters);
  byId("metricGenerated").textContent = formatNumber(data.to_review);
  byId("metricApproved").textContent = formatNumber(data.approved);
  byId("allCount").textContent = formatNumber(data.total);
  updateMissingFilterButton();
  updatePolishAudioFilterButton();
  updateLongResrefFilterButton();
  updateAudioFilterCards();
  ui.selected = data.selected;
  renderSelectionCount();
  renderBulkReviewControls();
}

function renderPackageModelVersions(models) {
  if (!models) return;
  const select = byId("packageAudioSource");
  const previous = select.value;
  const options = ['<option value="active">Aktywne nagrania</option>'];
  for (const [engine, model] of Object.entries(models)) {
    options.push('<option value="' + escapeHtml(engine) + '">' + escapeHtml(model.label) + ' · ostatnia wersja</option>');
    for (const version of model.versions) {
      const date = version.created_at ? new Date(version.created_at * 1000).toLocaleString(currentLocale()) : version.id.slice(0, 8);
      options.push('<option value="' + escapeHtml(engine + ":" + version.id) + '">' + escapeHtml(model.label + " · " + date + " · " + version.id.slice(0, 8)) + '</option>');
    }
  }
  select.innerHTML = options.join("");
  select.value = [...select.options].some((option) => option.value === previous) ? previous : "active";
  byId("packageModelCounts").innerHTML = Object.values(models).map((model) =>
    '<div class="mod-model-count"><strong>' + escapeHtml(model.label) + '</strong><span>Wygenerowane: ' +
    formatNumber(model.saved) + ' · zatwierdzone: ' + formatNumber(model.approved) + '</span>' +
    (model.nameless_generated === undefined ? "" : '<span>' + localizedText("Odpowiedzi Bezimiennego") + ': ' +
      localizedText("wygenerowane") + ' ' + formatNumber(model.nameless_generated) + ' · ' +
      localizedText("zatwierdzone") + ' ' + formatNumber(model.nameless_approved || 0) + '</span>') + '</div>'
  ).join("");
}

async function refreshPackageModelVersions() {
  const requestId = ui.packageModelVersionsRequestId + 1;
  ui.packageModelVersionsRequestId = requestId;
  const data = await api("/api/audio/model-versions");
  if (requestId !== ui.packageModelVersionsRequestId) return ui.modelAudioCounts || {};
  ui.modelAudioCounts = data.models || {};
  renderPackageModelVersions(ui.modelAudioCounts);
  return ui.modelAudioCounts;
}

function renderRuntimeLoadHealth(model, health = byId("runtimeLoadHealth")) {
  const age = Math.max(0, Number(model.load_progress_age_seconds) || 0);
  const elapsed = Math.max(0, Number(model.load_elapsed_seconds) || 0);
  health.hidden = false;
  const apiWaitTooLong = model.load_waiting_api_too_long === true;
  health.dataset.state = model.load_stalled ? "stalled" : apiWaitTooLong ? "waiting" : "active";
  if (model.load_stalled) {
    health.textContent = `${localizedText("Brak sygnału postępu od")} ${age} s · ${localizedText("możliwe zawieszenie")}. ${localizedText("Ostatni etap")}: ${model.load_stage || localizedText("nieznany")}.`;
    return;
  }
  if (apiWaitTooLong) {
    const stateAge = Math.max(0, Number(model.load_process_state_age_seconds) || 0);
    health.textContent = `${localizedText("ComfyUI nadal działa, API nie odpowiada od")} ${stateAge} s · ${localizedText("pierwsze uruchomienie może trwać dłużej")}. ${localizedText("Ostatni etap")}: ${model.load_stage || localizedText("nieznany")}.`;
    return;
  }
  const waitingForApi = model.load_process_state === "waiting_api";
  const stateText = waitingForApi
    ? localizedText("Proces ComfyUI działa, oczekuje na API")
    : localizedText("Proces działa");
  health.textContent = `${stateText} · ${localizedText("sygnał")} ${age} s temu · ${localizedText("ładowanie trwa")} ${elapsed} s.`;
}

function renderModelLoadingDialog(model) {
  const dialog = byId("modelLoadDialog");
  if (!dialog) return;
  if (model.status !== "loading") {
    dialog.dataset.dismissed = "false";
    if (dialog.open) dialog.close();
    return;
  }
  const percent = Math.max(0, Math.min(99, Number(model.load_progress) || 0));
  const engineName = selectedEngineName(model.engine_id || ui.engineId || "voxcpm2");
  byId("modelLoadDialogTitle").textContent = localizedText("Wczytuję model") + " · " + engineName;
  byId("modelLoadDialogStage").textContent = model.load_stage || localizedText("Przygotowanie modelu");
  byId("modelLoadDialogPercent").textContent = percent + "%";
  byId("modelLoadDialogBar").value = percent;
  byId("modelLoadDialogDescription").textContent = localizedText("Ładowanie trwa") + " " + formatDuration(model.load_elapsed_seconds || 0) + ". " + localizedText("Etapy i sygnał procesu są aktualizowane na żywo.");
  const health = byId("modelLoadDialogHealth");
  renderRuntimeLoadHealth({ ...model, load_stage: model.load_stage || localizedText("Przygotowanie modelu") }, health);
  if (dialog.dataset.dismissed !== "true" && !dialog.open) dialog.showModal();
}

function renderRuntime(data) {
  ui.supportsGenerationRecovery = data.capabilities?.generation_recovery === true;
  const model = data.model || {};
  const gpu = data.gpu || {};
  const stats = data.engine_synthesis || data.synthesis || {};
  const sessionStats = data.engine_session_synthesis || data.session_synthesis || {};
  const engineId = data.selected_engine || model.engine_id || "voxcpm2";
  const engineName = selectedEngineName(engineId);
  ui.engineId = engineId;
  renderSigilDirectionEngineNotes(engineId);
  const statusLabels = { loaded: engineName + " załadowany", loading: "Ładowanie " + engineName + "…", unloading: "Zwalnianie pamięci GPU…", error: "Błąd modelu " + engineName, unloaded: engineName + " niezaładowany" };
  const status = statusLabels[model.status] ? model.status : "unloaded";
  renderModelLoadingDialog(model);
  const loadProgress = byId("runtimeLoadProgress");
  loadProgress.hidden = status !== "loading";
  if (status === "loading") {
    const percent = Math.max(0, Math.min(99, Number(model.load_progress) || 0));
    byId("runtimeLoadStage").textContent = model.load_stage || "Przygotowanie modelu";
    byId("runtimeLoadPercent").textContent = percent + "%";
    byId("runtimeLoadBar").value = percent;
    renderRuntimeLoadHealth(model);
  } else {
    byId("runtimeLoadHealth").hidden = true;
  }
  ui.modelStatus = status;
  const pill = byId("modelStatePill");
  pill.dataset.status = status;
  byId("modelStateText").textContent = statusLabels[status];
  byId("modelStateDetail").textContent = status === "loaded"
    ? "Model gotowy do generowania na " + (model.device || "GPU") + "."
    : status === "loading" ? "Model ładuje się w tle. Pierwsze użycie może potrwać dłużej."
      : status === "unloading" ? "Zwalniam model i pamięć GPU."
        : status === "error" ? "Nie udało się załadować modelu: " + (model.last_error || "sprawdź log serwera.")
          : "Model jest wyłączony; generowanie załaduje go automatycznie.";
  byId("runtimeVersion").textContent = "v" + (data.version || "?");
  byId("runtimeEngineLabel").textContent = "SILNIK AUDIO · " + engineName.toLocaleUpperCase("pl-PL") + (engineId === "reverb" ? " · FP16" : "");
  byId("voiceSettingsEngineLabel").textContent = "PROFILE GŁOSOWE · " + engineName.toLocaleUpperCase("pl-PL");
  byId("voiceDesignEngineLabel").textContent = localizedText(engineId === "omnivoice" ? "OmniVoice · BEZ REFERENCJI WAV" : "VOXCPM2 · BEZ REFERENCJI WAV");
  byId("voiceDesignEngineNote").textContent = localizedText(engineId === "omnivoice"
    ? "Opis głosu wpisz po angielsku. Voice design dla polskiego jest eksperymentalne; sprawdź odsłuch przed zapisaniem próbki."
    : "Opis prowadzi do stworzenia kandydackiej próbki WAV. Dialogi nadal będą generowane z aktywnego pliku audio.");
  byId("designVoiceSample").closest(".voice-design-maker").hidden = engineId.startsWith("drama3-") || engineId === "reverb";
  byId("voiceDesignQualityNote").textContent = localizedText("Użyje jakości z ustawień wybranej postaci. Nie zmieni jej profilu ani silnika dialogów.");
  byId("engineSelector").value = engineId;
  byId("engineSelector").disabled = ui.engineChangeInProgress || status === "loading" || status === "unloading";
  byId("engineSelectorHint").textContent = ui.engineChangeInProgress
    ? "Zwalniam bieżący model i przełączam silnik…"
    : status === "loaded"
      ? "Wybór innego silnika najpierw zwolni ten model z GPU."
      : engineId === "reverb"
        ? "Wagi FP16 pobiorą się z Hugging Face przy pierwszym załadowaniu."
        : engineId.startsWith("drama3-")
          ? "Drama 3 utrzymuje model w pamięci między kwestiami; możesz generować zaznaczone kwestie."
        : engineId === "omnivoice"
          ? "OmniVoice działa w osobnym środowisku lokalnym. Szczegóły są w zakładce Modele lokalne."
        : "Model VoxCPM2 działa z lokalnego cache i wymaga CUDA.";
  byId("omnivoiceManager").hidden = ui.activeTab !== "local-models" || ui.localModelId !== "omnivoice";
  if (engineId === "omnivoice") refreshOmniVoiceModel().catch(() => {});
  byId("projectQualityControl").hidden = engineId !== "voxcpm2";
  document.querySelectorAll(".engine-specific-control[data-engine]").forEach((control) => {
    control.hidden = control.dataset.engine !== engineId;
  });
  byId("loadModelButton").hidden = status === "loaded";
  byId("loadModelButton").disabled = status === "loading" || status === "unloading";
  byId("loadModelButton").textContent = status === "loading" ? "Ładowanie…" : "Włącz model";
  byId("unloadModelButton").hidden = status !== "loaded";
  byId("unloadModelButton").disabled = status !== "loaded";

  byId("runtimeGpu").textContent = status !== "loaded" ? "Model wyłączony" : (model.device || (gpu.available ? gpu.name || "CUDA" : "Niedostępne"));
  byId("runtimeGpu").title = status !== "loaded" ? "Informacje o CUDA pojawią się po załadowaniu silnika TTS." : (gpu.error || "Urządzenie CUDA widoczne dla aplikacji.");
  const used = Number.isFinite(gpu.allocated_bytes) ? gpu.allocated_bytes : 0;
  byId("runtimeVram").textContent = gpu.available
    ? formatGigabytes(used) + " / " + formatGigabytes(gpu.total_bytes)
    : (status !== "loaded" ? "—" : "Niedostępne");
  byId("runtimeVram").title = gpu.available ? "Wolne: " + formatGigabytes(gpu.free_bytes) + " · zarezerwowane przez proces: " + formatGigabytes(gpu.reserved_bytes) : (gpu.error || "Brak odczytu pamięci GPU.");
  if (gpu.scope === "cała karta GPU") {
    byId("runtimeVram").title = "Pamięć całej karty GPU, łącznie z innymi procesami.";
  }
  byId("runtimeSession").textContent = formatDuration(data.server_uptime_seconds);
  byId("runtimeModelUptime").textContent = status === "loaded" ? formatDuration(model.uptime_seconds) : "—";
  byId("runtimeInferenceTotal").textContent = formatDuration(stats.inference_seconds || 0);
  byId("runtimeTaskTotal").textContent = formatDuration(stats.task_seconds || 0);
  byId("runtimeSessionInference").textContent = formatDuration(sessionStats.inference_seconds || 0);
  byId("runtimeSessionTasks").textContent = formatDuration(sessionStats.task_seconds || 0);
  byId("runtimeFiles").textContent = formatNumber(stats.dialogue_files || 0) + " / " + formatNumber(stats.sample_files || 0);
  byId("runtimeFiles").title = "W tej sesji: " + formatNumber(sessionStats.dialogue_files || 0) + " dialogów i " + formatNumber(sessionStats.sample_files || 0) + " próbek.";
  byId("runtimeRtf").textContent = Number.isFinite(stats.real_time_factor) ? stats.real_time_factor.toLocaleString(currentLocale(), { maximumFractionDigits: 2 }) + "×" : "—";
  byId("runtimeRtf").title = "Niższy RTF oznacza szybsze obliczenia względem długości wygenerowanego audio.";
  byId("runtimeFailures").textContent = formatNumber(stats.failures || 0);
  if (stats.measured === false) {
    ["runtimeInferenceTotal", "runtimeTaskTotal", "runtimeFiles", "runtimeRtf", "runtimeFailures", "runtimeSummaryFiles", "runtimeSummaryCompute", "runtimeSummaryRtf", "runtimeSummaryFailures"]
      .forEach((id) => { byId(id).textContent = "—"; });
  }
  byId("runtimeSummaryVram").textContent = gpu.available
    ? formatGigabytes(used) + " / " + formatGigabytes(gpu.total_bytes)
    : (status !== "loaded" ? "—" : "Niedostępne");
  byId("runtimeSummaryVram").title = gpu.available
    ? "Użycie GPU: " + formatGigabytes(used) + " z " + formatGigabytes(gpu.total_bytes) + "; wolne: " + formatGigabytes(gpu.free_bytes)
    : (gpu.error || "Brak odczytu pamięci GPU.");
  byId("runtimeSummaryFiles").textContent = formatNumber(stats.dialogue_files || 0) + " / " + formatNumber(stats.sample_files || 0);
  byId("runtimeSummaryFiles").title = "Dialogi / próbki od " + (stats.scope || "uruchomienia statystyk") + ".";
  byId("runtimeSummaryCompute").textContent = formatDuration(stats.inference_seconds || 0);
  byId("runtimeSummaryCompute").title = "Czas obliczeń modelu; pełny czas zadań: " + formatDuration(stats.task_seconds || 0) + ".";
  byId("runtimeSummaryRtf").textContent = Number.isFinite(stats.real_time_factor) ? stats.real_time_factor.toLocaleString(currentLocale(), { maximumFractionDigits: 2 }) + "×" : "—";
  byId("runtimeSummaryRtf").title = "Średni czas obliczeń w relacji do długości audio od " + (stats.scope || "uruchomienia statystyk") + ".";
  byId("runtimeSummaryFailures").textContent = formatNumber(stats.failures || 0);
  byId("runtimeNote").textContent = "Statystyki · " + engineName + ". Suma obejmuje pomiary przypisane do tego silnika; starsze pomiary bez oznaczenia silnika pozostają w statystykach projektu." + (engineId === "reverb" ? " Wagi Reverb FP16 są objęte licencją CC BY-NC 4.0." : "") + " Sesja od uruchomienia serwera.";
  document.querySelector(".runtime-panel").dataset.status = status;
}

function renderSigilDirectionEngineNotes(engineId = ui.engineId) {
  const supportsDirection = engineId === "omnivoice" || engineId === "voxcpm2";
  const noteText = supportsDirection
    ? "OmniVoice przyjmuje instrukcję; VoxCPM2 stosuje ją w trybie kontrolowanym."
    : "Wybrany silnik nie obsługuje tych instrukcji; zapiszą się, ale synteza ich nie zastosuje.";
  document.querySelectorAll("[data-sigil-direction-engine-note]").forEach((note) => { note.textContent = noteText; });
}

let omniVoiceRefreshPromise = null;
let omniVoicePollTimer = 0;

async function refreshOmniVoiceModel() {
  if (omniVoiceRefreshPromise) return omniVoiceRefreshPromise;
  omniVoiceRefreshPromise = api("/api/omnivoice/model").then((model) => {
    const installationState = model.installation?.status;
    const activeInstallation = ["preparing", "installing_runtime", "downloading", "cancelling"].includes(installationState);
    const state = activeInstallation || ["error", "cancelled"].includes(installationState) ? installationState : model.state;
    const stateElement = byId("omnivoiceModelState");
    stateElement.dataset.state = state;
    const labels = { missing: "Brak wag", incomplete: "Niekompletne pliki", unsafe: "Niebezpieczna ścieżka", ready: model.loaded ? "Wczytany do pamięci" : "Gotowy do wczytania", preparing: "Przygotowuję…", installing_runtime: "Instaluję środowisko…", downloading: "Pobieram model…", cancelling: "Anuluję instalację…", cancelled: "Instalacja przerwana", complete: "Instalacja gotowa", error: "Błąd instalacji" };
    stateElement.textContent = labels[state] || "Sprawdzam…";
    byId("omnivoiceModelSize").textContent = Number(model.size_bytes || 0) ? (model.size_bytes / 1_073_741_824).toLocaleString(currentLocale(), { maximumFractionDigits: 2 }) + " GB" : "—";
    byId("omnivoiceModelDisk").textContent = Number.isFinite(model.free_bytes) ? (model.free_bytes / 1_073_741_824).toLocaleString(currentLocale(), { maximumFractionDigits: 1 }) + " GB" : "—";
    byId("omnivoiceModelRevision").textContent = model.revision ? model.revision.slice(0, 12) : "—";
    byId("omnivoiceModelRevision").title = model.revision || "";
    byId("omnivoiceRuntimeState").textContent = model.runtime_ready ? "Zainstalowane lokalnie" : "Do zainstalowania";
    byId("omnivoiceRuntimePath").textContent = model.runtime_path || "—";
    byId("omnivoiceModelPath").textContent = model.path || "—";
    byId("omnivoiceModelMessage").textContent = model.installation?.message || (model.state === "ready" ? "Pliki modelu są kompletne. Po wczytaniu działa lokalnie." : "Dodaj model z oficjalnego źródła lub umieść pliki ręcznie w podanym katalogu.");
    const issue = byId("omnivoiceModelProblem");
    const problems = [...(model.missing || []), ...(model.error ? [model.error] : []), ...(model.installation?.error ? [model.installation.error] : [])];
    issue.hidden = !problems.length;
    issue.textContent = problems.length ? "Wymaga uwagi: " + problems.join(" · ") : "";
    const busy = ["preparing", "installing_runtime", "downloading", "cancelling"].includes(state);
    byId("omnivoiceInstall").disabled = busy || model.loaded;
    byId("omnivoiceInstall").textContent = busy ? "Instalacja w toku…" : model.state === "ready" && !model.runtime_ready ? "Zainstaluj środowisko OmniVoice" : "Zainstaluj model i środowisko";
    byId("omnivoiceCancel").hidden = !["preparing", "installing_runtime", "downloading", "cancelling"].includes(state);
    byId("omnivoiceCancel").disabled = state === "cancelling";
    byId("omnivoiceCancel").textContent = state === "cancelling" ? "Anulowanie…" : "Anuluj instalację";
    byId("omnivoiceValidate").disabled = busy || model.loaded;
    byId("omnivoiceDelete").hidden = !["ready", "incomplete", "error"].includes(model.state);
    byId("omnivoiceDelete").disabled = busy || model.loaded;
    if (ui.engineId === "omnivoice") byId("loadModelButton").disabled = ui.modelStatus === "loading" || ui.modelStatus === "unloading" || model.state !== "ready" || !model.runtime_ready;
    const progress = byId("omnivoiceModelProgress");
    progress.hidden = !busy;
    if (busy) byId("omnivoiceModelProgressBar").style.width = Math.max(12, Math.min(100, Number(model.installation?.progress || 0))) + "%";
    window.clearTimeout(omniVoicePollTimer);
    if (busy) omniVoicePollTimer = window.setTimeout(() => refreshOmniVoiceModel().catch(() => {}), 1600);
  }).finally(() => { omniVoiceRefreshPromise = null; });
  return omniVoiceRefreshPromise;
}

async function refreshOmniVoiceAdapters() {
  const data = await api("/api/omnivoice/adapters");
  const list = byId("omnivoiceAdapterList");
  const loaded = ui.engineId === "omnivoice" && ["loaded", "loading", "unloading"].includes(ui.modelStatus);
  byId("omnivoiceActiveAdapter").textContent = data.active_id || "Model bazowy";
  list.replaceChildren();
  if (!data.adapters.length) {
    const empty = document.createElement("p");
    empty.className = "omnivoice-adapter-empty";
    empty.textContent = "Nie dodano adapterów. OmniVoice użyje modelu bazowego.";
    list.append(empty);
    return;
  }
  data.adapters.forEach((adapter) => {
    const row = document.createElement("article");
    row.className = "omnivoice-adapter-row";
    row.dataset.active = String(adapter.active);
    const copy = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = adapter.id + (adapter.active ? " · aktywny" : "");
    const meta = document.createElement("small");
    meta.textContent = adapter.state === "ready"
      ? `${formatAudioSize(adapter.size_bytes)} · ${adapter.compatibility === "unverified" ? "model bazowy niepodany; sprawdzenie przy wczytaniu" : "zgodność modelu potwierdzona"} · ${adapter.path}`
      : `${adapter.state} · ${adapter.error || "sprawdź pliki adaptera"}`;
    copy.append(title, meta);
    const actions = document.createElement("div");
    actions.className = "omnivoice-adapter-row-actions";
    const activate = document.createElement("button");
    activate.type = "button";
    activate.className = "button button-quiet";
    activate.textContent = adapter.active ? "Aktywny" : "Ustaw jako aktywny";
    activate.disabled = loaded || adapter.state !== "ready" || adapter.active;
    activate.addEventListener("click", () => setOmniVoiceAdapter(adapter.id));
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "button button-danger";
    remove.textContent = "Usuń";
    remove.disabled = loaded;
    remove.addEventListener("click", () => deleteOmniVoiceAdapter(adapter.id));
    actions.append(activate, remove);
    row.append(copy, actions);
    list.append(row);
  });
}

async function setOmniVoiceAdapter(adapterId) {
  try {
    await api("/api/omnivoice/adapters/active", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ adapter_id: adapterId }) });
    await refreshOmniVoiceAdapters();
    showToast("Adapter będzie użyty po ponownym wczytaniu OmniVoice.");
  } catch (error) {
    showToast(error.message, true);
  }
}

async function deleteOmniVoiceAdapter(adapterId) {
  if (!window.confirm(`Usunąć adapter „${adapterId}” z lokalnego katalogu? Tej operacji nie można cofnąć.`)) return;
  try {
    await api(`/api/omnivoice/adapters/${encodeURIComponent(adapterId)}`, { method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ confirm_id: adapterId }) });
    await refreshOmniVoiceAdapters();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function importOmniVoiceAdapter(event) {
  event.preventDefault();
  const file = byId("omnivoiceAdapterFile").files?.[0];
  if (!file) return;
  const form = new FormData();
  form.set("name", byId("omnivoiceAdapterName").value.trim());
  form.set("file", file);
  byId("omnivoiceAdapterImport").disabled = true;
  try {
    await api("/api/omnivoice/adapters/import", { method: "POST", body: form });
    byId("omnivoiceAdapterImportForm").reset();
    await refreshOmniVoiceAdapters();
    showToast("Adapter został sprawdzony i dodany.");
  } catch (error) {
    showToast(error.message, true);
  } finally {
    byId("omnivoiceAdapterImport").disabled = false;
  }
}

async function refreshVoxCPM2Adapters() {
  const data = await api("/api/voxcpm2/adapters");
  const list = byId("voxcpm2AdapterList");
  const loaded = ui.localModels.find((model) => model.id === "voxcpm2")?.loaded;
  byId("voxcpm2ActiveAdapter").textContent = data.active_id || "Model bazowy";
  byId("voxcpm2UseBase").disabled = loaded || !data.active_id;
  list.replaceChildren();
  if (!data.adapters.length) {
    const empty = document.createElement("p");
    empty.className = "omnivoice-adapter-empty";
    empty.textContent = "Nie dodano adapterów. VoxCPM2 użyje modelu bazowego.";
    list.append(empty);
    return;
  }
  data.adapters.forEach((adapter) => {
    const row = document.createElement("article");
    row.className = "omnivoice-adapter-row";
    row.dataset.active = String(adapter.active);
    const copy = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = adapter.id + (adapter.active ? " · aktywny" : "");
    const meta = document.createElement("small");
    meta.textContent = adapter.state === "ready"
      ? `${formatAudioSize(adapter.size_bytes)} · ${adapter.compatibility === "unverified" ? "model bazowy niezweryfikowany; zgodność sprawdzi się przy wczytaniu" : "VoxCPM2 · zgodność potwierdzona"} · ${adapter.path}`
      : `${adapter.state} · ${adapter.error || "sprawdź pliki adaptera"}`;
    copy.append(title, meta);
    const actions = document.createElement("div");
    actions.className = "omnivoice-adapter-row-actions";
    const activate = document.createElement("button");
    activate.type = "button";
    activate.className = "button button-quiet";
    activate.textContent = adapter.active ? "Aktywny" : "Ustaw jako aktywny";
    activate.disabled = loaded || adapter.state !== "ready" || adapter.active;
    activate.addEventListener("click", () => setVoxCPM2Adapter(adapter.id));
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "button button-danger";
    remove.textContent = "Usuń";
    remove.disabled = loaded;
    remove.addEventListener("click", () => deleteVoxCPM2Adapter(adapter.id));
    actions.append(activate, remove);
    row.append(copy, actions);
    list.append(row);
  });
}

async function setVoxCPM2Adapter(adapterId) {
  try {
    await api("/api/voxcpm2/adapters/active", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ adapter_id: adapterId }) });
    await refreshVoxCPM2Adapters();
    showToast("Adapter VoxCPM2 będzie użyty po ponownym wczytaniu modelu.");
  } catch (error) {
    showToast(error.message, true);
  }
}

async function useVoxCPM2BaseModel() {
  try {
    await api("/api/voxcpm2/adapters/active", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ adapter_id: null }) });
    await refreshVoxCPM2Adapters();
    showToast("Model bazowy VoxCPM2 będzie użyty po ponownym wczytaniu.");
  } catch (error) {
    showToast(error.message, true);
  }
}

async function deleteVoxCPM2Adapter(adapterId) {
  if (!window.confirm(`Usunąć adapter VoxCPM2 „${adapterId}” z lokalnego katalogu? Tej operacji nie można cofnąć.`)) return;
  try {
    await api(`/api/voxcpm2/adapters/${encodeURIComponent(adapterId)}`, { method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ confirm_id: adapterId }) });
    await refreshVoxCPM2Adapters();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function importVoxCPM2Adapter(event) {
  event.preventDefault();
  const file = byId("voxcpm2AdapterFile").files?.[0];
  if (!file) return;
  const form = new FormData();
  form.set("name", byId("voxcpm2AdapterName").value.trim());
  form.set("file", file);
  byId("voxcpm2AdapterImport").disabled = true;
  try {
    await api("/api/voxcpm2/adapters/import", { method: "POST", body: form });
    byId("voxcpm2AdapterImportForm").reset();
    await refreshVoxCPM2Adapters();
    showToast("Adapter VoxCPM2 został sprawdzony i dodany.");
  } catch (error) {
    showToast(error.message, true);
  } finally {
    byId("voxcpm2AdapterImport").disabled = false;
  }
}

async function installOmniVoiceModel() {
  byId("omnivoiceInstall").disabled = true;
  try {
    await api("/api/omnivoice/model/install", { method: "POST" });
    await refreshOmniVoiceModel();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function validateOmniVoiceModel() {
  try {
    await api("/api/omnivoice/model/validate", { method: "POST" });
    await refreshOmniVoiceModel();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function cancelOmniVoiceInstallation() {
  try {
    await api("/api/omnivoice/model/cancel", { method: "POST" });
    await refreshOmniVoiceModel();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function deleteOmniVoiceModel() {
  try {
    const model = await api("/api/omnivoice/model");
    if (!window.confirm("Usunąć wagi OmniVoice oraz jego adaptery LoRA?\n\nWagi: " + model.path + "\nAdaptery: models/tts/omnivoice-adapters\n\nOsobne środowisko Pythona, próbki głosu i wygenerowane audio pozostaną.")) return;
    await api("/api/omnivoice/model", { method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ confirm_path: model.path }) });
    await refreshOmniVoiceModel();
  } catch (error) {
    showToast(error.message, true);
  }
}

function setRuntimePanelCollapsed(collapsed, persist = false) {
  const button = byId("runtimeCollapseButton");
  button.setAttribute("aria-expanded", String(!collapsed));
  button.setAttribute("aria-label", localizedText(collapsed ? "Rozwiń statystyki" : "Zwiń statystyki"));
  button.title = localizedText(collapsed ? "Rozwiń statystyki i ustawienia silnika" : "Zwiń statystyki do paska");
  byId("runtimeDetails").hidden = collapsed;
  byId("runtimeControls").hidden = collapsed;
  byId("runtimeSummary").hidden = !collapsed;
  document.querySelector(".runtime-panel").classList.toggle("is-collapsed", collapsed);
  if (!persist) return;
  try {
    localStorage.setItem(RUNTIME_PANEL_COLLAPSED_STORAGE_KEY, String(collapsed));
  } catch (error) {
    // Keep the panel usable when browser storage is unavailable.
  }
}

function restoreRuntimePanelState() {
  try {
    const savedState = localStorage.getItem(RUNTIME_PANEL_COLLAPSED_STORAGE_KEY);
    if (savedState === "true" || savedState === "false") setRuntimePanelCollapsed(savedState === "true");
  } catch (error) {
    // The default expanded state remains available when browser storage is unavailable.
  }
}

async function refreshRuntime(onProgress) {
  const requestId = ++ui.runtimeRequestId;
  try {
    const data = await api("/api/runtime", undefined, onProgress);
    if (requestId === ui.runtimeRequestId) {
      renderRuntime(data);
      onProgress?.(100);
    }
  } catch (error) {
    if (requestId === ui.runtimeRequestId) {
      byId("modelStatePill").dataset.status = "error";
      byId("modelStateText").textContent = "Brak statusu modelu";
      byId("modelStateDetail").textContent = error.message;
    }
    if (onProgress) throw error;
  } finally {
    if (requestId === ui.runtimeRequestId) {
      window.clearTimeout(ui.runtimeTimer);
      ui.runtimeTimer = window.setTimeout(refreshRuntime, ui.modelStatus === "loading" ? 1000 : 4000);
    }
  }
}

const LOCAL_MODEL_STATE_LABELS = Object.freeze({
  missing: "Brak wag",
  incomplete: "Niekompletne pliki",
  unsafe: "Niebezpieczna ścieżka",
  ready: "Gotowy do wczytania",
  downloaded: "Gotowy do wczytania",
  loaded: "Wczytany do pamięci",
  downloading: "Pobieranie",
  loading: "Wczytywanie",
  unloading: "Zwalnianie pamięci",
  error: "Błąd",
});

const LOCAL_MODEL_INSTALL_ACTIVE_STATES = Object.freeze(["preparing", "installing_runtime", "metadata", "downloading", "verifying", "cancelling"]);
const LOCAL_MODEL_INSTALL_STATE_LABELS = Object.freeze({ preparing: "Przygotowywanie", installing_runtime: "Instalowanie środowiska", metadata: "Pobieranie informacji o plikach", downloading: "Pobieranie z sieci", verifying: "Sprawdzanie plików", cancelling: "Anulowanie", cancelled: "Anulowano", complete: "Gotowe", error: "Błąd instalacji" });

function selectedEngineName(engineId) {
  const selector = byId("engineSelector");
  return selector.querySelector(`option[value="${engineId}"]`)?.textContent || engineId;
}

const LOCAL_MODEL_PURPOSES = Object.freeze({
  "drama3-w4a8": "Pełny silnik Drama 3 w izolowanym ComfyUI/PyTorch. Wiele kwestii korzysta ze wspólnego modelu i kodeka w jednym workflow.",
  "drama3-q3": "Eksperymentalna synteza i klonowanie głosu przez lokalny audio.cpp. Q3 zużywa mniej miejsca.",
  "drama3-q4": "Eksperymentalna synteza i klonowanie głosu przez lokalny audio.cpp. Q4 wymaga więcej pamięci.",
  voxcpm2: "Generuje polskie kwestie i próbki głosu; obsługuje projektowanie głosu oraz sterowanie wykonaniem.",
  reverb: "Tworzy mowę na podstawie próbki referencyjnej i jej dokładnej transkrypcji, zachowując barwę głosu.",
  omnivoice: "Alternatywny lokalny silnik do generowania, klonowania i projektowania głosów; działa w osobnym środowisku.",
  whisper: "Lokalnie rozpoznaje i transkrybuje mowę z nagrań. Nie generuje audio.",
});

const LOCAL_MODEL_GUIDANCE = Object.freeze({
  "drama3-w4a8": {
    summary: "W4A8 używa osobnego środowiska ComfyUI/PyTorch, współdzielonego modelu i kodeka. Wagi zajmują około 24,6 GB; eksperci modelu są ładowani raz dla zbiorczego workflow.",
    steps: ["Wymagany katalog runtime: .tools/drama3-pytorch-bench/ComfyUI z przypiętym ComfyUI i węzłem Drama3.", "Wymagane pliki: models/diffusion_models/drama3_w4a8experts_bf16.safetensors oraz models/vae/drama3_codec.safetensors.", "Wybierz próbki z dokładną transkrypcją. Zaznaczone kwestie trafiają razem do jednego workflow; zapis audio jest przypisany do Drama 3 W4A8."],
    links: [["Wagi Drama 3", "https://huggingface.co/fishaudio/drama-3"], ["Runtime ComfyUI-Drama3", "https://github.com/PedroMarinhoDev/ComfyUI-Drama3"]],
  },
  "drama3-q3": {
    summary: "Pobierz wagi Q3 i przygotuj natywny runtime audio.cpp. Polska wymowa wymaga odsłuchu.",
    steps: ["Zbuduj audiocpp_server zgodnie z docs/plan-drama3-gguf.md.", "Pobierz wagi przyciskiem instalacji lub umieść plik w podanej ścieżce i sprawdź SHA-256.", "Wybierz potwierdzoną próbkę głosu i jej transkrypcję. Serwer ładuje model raz i obsługuje kolejne kwestie."],
    links: [["Oficjalne pliki GGUF", "https://huggingface.co/Jmica/Drama-3-GGUF"], ["Instrukcja audio.cpp", "https://github.com/0xShug0/audio.cpp/blob/main/docs/models/fish_drama3.md"]],
  },
  "drama3-q4": {
    summary: "Pobierz wagi Q4 i przygotuj natywny runtime audio.cpp. Wariant wymaga dodatkowego miejsca i pamięci.",
    steps: ["Zbuduj audiocpp_server zgodnie z docs/plan-drama3-gguf.md.", "Pobierz wagi przyciskiem instalacji lub umieść plik w podanej ścieżce i sprawdź SHA-256.", "Wybierz potwierdzoną próbkę głosu i transkrypcję. Serwer ładuje model raz i obsługuje kolejne kwestie."],
    links: [["Oficjalne pliki GGUF", "https://huggingface.co/Jmica/Drama-3-GGUF"], ["Instrukcja audio.cpp", "https://github.com/0xShug0/audio.cpp/blob/main/docs/models/fish_drama3.md"]],
  },
  voxcpm2: {
    summary: "Użyj przycisku „Pobierz i zainstaluj model”. Aplikacja pobiera przypiętą rewizję do wspólnego cache Hugging Face, pokazuje postęp i sprawdza kompletność przed wczytaniem.",
    steps: ["Źródło: oficjalne repozytorium openbmb/VoxCPM2 na Hugging Face.", "Pliki trafiają do wspólnego katalogu cache modeli aplikacji.", "Przerwane pobieranie można wznowić; inne modele w cache pozostają nietknięte."],
  },
  reverb: {
    summary: "Użyj tego samego przycisku pobierania i walidacji. Aplikacja zapisuje Reverb-TTS we wspólnym cache Hugging Face i zachowuje wznowienie niepełnego pobierania.",
    steps: ["Źródło: oficjalne repozytorium software-mansion/Reverb-TTS na Hugging Face.", "Pliki trafiają do wspólnego katalogu cache modeli aplikacji.", "Licencja wag Reverb-TTS pozostaje CC BY-NC 4.0."],
  },
  omnivoice: {
    summary: "Wspólny instalator pobiera przypięte wagi OmniVoice i przygotowuje izolowane środowisko Pythona. Obie części mają status i postęp w jednym panelu.",
    steps: ["Źródło wag: oficjalna karta k2-fsa/OmniVoice na Hugging Face.", "Wagi trafiają do models/tts/omnivoice, a środowisko pozostaje w .tools/venvs/omnivoice.", "Adaptery LoRA: models/tts/omnivoice-adapters/<nazwa>/; importuj je jako ZIP w sekcji Adaptery OmniVoice."],
    links: [
      ["Oficjalne pliki modelu", "https://huggingface.co/k2-fsa/OmniVoice/tree/main"],
      ["Instrukcja i kod OmniVoice", "https://github.com/k2-fsa/OmniVoice"],
    ],
  },
  whisper: {
    summary: "Whisper jest instalowany tym samym panelem. Aplikacja pobiera przypięte pliki do lokalnego katalogu ASR, pokazuje rzeczywiste pobrane bajty i sprawdza kompletność.",
    steps: ["Źródło: oficjalne repozytorium openai/whisper-large-v3-turbo na Hugging Face.", "Katalog aplikacji: models/asr/whisper-large-v3-turbo.", "Po zakończeniu rozpoznawanie działa lokalnie."],
  },
});

const LOCAL_MODEL_SOURCE_LINKS = Object.freeze({
  voxcpm2: [["Oficjalne pliki modelu", "https://huggingface.co/openbmb/VoxCPM2/tree/main"]],
  reverb: [["Oficjalne pliki modelu", "https://huggingface.co/software-mansion/Reverb-TTS/tree/main"]],
  whisper: [["Oficjalne pliki modelu", "https://huggingface.co/openai/whisper-large-v3-turbo/tree/main"]],
});

function moveLocalModelPanels() {
  byId("omnivoiceManagerMount").append(byId("omnivoiceManager"));
  byId("whisperModelMount").append(byId("hybridModelSection"));
}

async function refreshLocalModels() {
  const requestId = ++ui.localModelsRequestId;
  const [response, modelLocation] = await Promise.all([api("/api/local-models"), api("/api/config/models")]);
  if (requestId !== ui.localModelsRequestId) return;
  ui.localModels = response.models || [];
  ui.localModelInstallJob = response.installation || null;
  byId("localModelRootPath").textContent = response.models_root || localizedText("Nie ustalono ścieżki");
  byId("localModelRootPending").hidden = !modelLocation.restart_required;
  byId("localModelRootPending").textContent = modelLocation.restart_required
    ? `${localizedText("Nowa lokalizacja po restarcie:")} ${modelLocation.models_root}`
    : "";
  renderLocalModelCards();
  renderLocalModelDetail();
  scheduleLocalModelInstallRefresh();
}

function renderLocalModelCards() {
  const container = byId("localModelCards");
  container.replaceChildren();
  ui.localModels.forEach((model) => {
    const card = document.createElement("article");
    card.className = "local-model-card card-surface";
    card.dataset.modelId = model.id;
    card.dataset.selected = String(model.id === ui.localModelId);
    const select = document.createElement("button");
    select.type = "button";
    select.className = "local-model-card-select";
    select.setAttribute("aria-pressed", String(model.id === ui.localModelId));
    const kind = document.createElement("span");
    kind.className = "label";
    kind.textContent = model.kind === "ASR" ? "ASR" : "TTS";
    const name = document.createElement("strong");
    name.textContent = model.name;
    const purpose = document.createElement("span");
    purpose.className = "local-model-card-purpose";
    purpose.textContent = localizedText(LOCAL_MODEL_PURPOSES[model.id]);
    const state = document.createElement("span");
    state.className = "local-model-card-state";
    const installState = model.installation?.status;
    state.textContent = localizedText(LOCAL_MODEL_INSTALL_ACTIVE_STATES.includes(installState) ? LOCAL_MODEL_INSTALL_STATE_LABELS[installState] : model.loaded ? "Wczytany do pamięci" : LOCAL_MODEL_STATE_LABELS[model.state] || "Sprawdzam…");
    const size = document.createElement("small");
    size.textContent = Number(model.size_bytes) > 0 ? formatGigabytes(model.size_bytes) : localizedText("Brak lokalnych wag");
    const path = document.createElement("small");
    path.className = "local-model-card-path";
    const pathLabel = document.createElement("span");
    pathLabel.textContent = localizedText("Lokalizacja plików");
    path.append(pathLabel, document.createTextNode(model.path || localizedText("Nie ustalono ścieżki")));
    select.append(kind, name, purpose, state, size, path);
    select.addEventListener("click", () => {
      ui.localModelId = model.id;
      renderLocalModelCards();
      renderLocalModelDetail();
    });
    card.append(select);
    if (model.loaded) {
      const unload = document.createElement("button");
      unload.type = "button";
      unload.className = "button button-quiet local-model-unload";
      unload.textContent = localizedText("Wyłącz i zwolnij pamięć");
      unload.setAttribute("aria-label", `${localizedText("Wyłącz i zwolnij pamięć")}: ${model.name}`);
      const installationBusy = LOCAL_MODEL_INSTALL_ACTIVE_STATES.includes(installState);
      const transitionBusy = ["loading", "unloading"].includes(model.state);
      unload.disabled = installationBusy || transitionBusy;
      if (transitionBusy) unload.textContent = localizedText(LOCAL_MODEL_STATE_LABELS[model.state]);
      unload.addEventListener("click", () => runLocalModelAction(model, unload));
      card.append(unload);
    }
    container.append(card);
  });
}

function renderLocalModelDetail() {
  const model = ui.localModels.find((item) => item.id === ui.localModelId);
  if (!model) return;
  byId("drama3SettingsPanel").hidden = !["drama3-q3", "drama3-q4"].includes(model.id);
  if (["drama3-q3", "drama3-q4"].includes(model.id)) refreshDrama3Settings().catch((error) => showToast(error.message, true));
  byId("w4a8ResourcePanel").hidden = model.id !== "drama3-w4a8";
  if (model.id === "drama3-w4a8") refreshW4a8ResourceSettings().catch((error) => showToast(error.message, true));
  byId("localModelDetailKind").textContent = model.kind === "ASR" ? "MODEL ASR · ROZPOZNAWANIE" : "MODEL TTS · SYNTEZA";
  byId("localModelDetailHeading").textContent = model.name;
  byId("localModelDetailSummary").textContent = `${model.repository} · ${localizedText(model.loaded ? "Wczytany do pamięci" : LOCAL_MODEL_STATE_LABELS[model.state] || "Sprawdzam…")}`;
  if (model.error) byId("localModelDetailSummary").textContent += ` · ${model.error}`;
  if (model.id.startsWith("drama3-") && !model.runtime_ready) {
    byId("localModelDetailSummary").textContent += " · Brak runtime audio.cpp";
  }
  if (model.id === "drama3-w4a8" && !model.runtime_ready) {
    byId("localModelDetailSummary").textContent = `${model.repository} · Brak przypiętego runtime ComfyUI/Drama3`;
  }
  byId("localModelDetailPurpose").textContent = localizedText(LOCAL_MODEL_PURPOSES[model.id]);
  byId("localModelDetailState").textContent = localizedText(model.loaded ? "Wczytany do pamięci" : LOCAL_MODEL_STATE_LABELS[model.state] || "Sprawdzam…");
  byId("localModelDetailState").dataset.state = model.state;
  byId("localModelDetailPath").textContent = model.path || localizedText("Nie ustalono ścieżki");
  renderLocalModelDownloadInfo(model);
  const stats = byId("localModelDetailStats");
  stats.replaceChildren();
  [
    ["TYP", model.kind],
    ["WAGI · ZAJĘTE", Number(model.size_bytes) > 0 ? formatGigabytes(model.size_bytes) : "—"],
    ["REWIZJA", Array.isArray(model.revision) ? model.revision.join(", ") || "—" : model.revision || "—"],
    ["UŻYCIE", localizedText(model.selected ? "Wybrany silnik" : "Model lokalny")],
  ].forEach(([label, value]) => {
    const item = document.createElement("article");
    item.className = "local-model-stat";
    const caption = document.createElement("span");
    caption.textContent = label;
    const content = document.createElement("strong");
    content.textContent = value;
    item.append(caption, content);
    stats.append(item);
  });
  const actions = byId("localModelDetailActions");
  actions.replaceChildren();
  addLocalModelCopyPathAction(actions, model);
  if (model.id === "drama3-w4a8" && model.files_ready) addW4a8MoveAction(actions, model);
  byId("hybridModelSection").hidden = true;
  byId("omnivoiceManager").hidden = model.id !== "omnivoice";
  byId("voxcpm2Adapters").hidden = model.id !== "voxcpm2";
  if (model.id === "omnivoice") {
    refreshOmniVoiceModel().catch(() => {});
    refreshOmniVoiceAdapters().catch((error) => showToast(error.message, true));
  }
  if (model.id === "voxcpm2") refreshVoxCPM2Adapters().catch((error) => showToast(error.message, true));
  if (model.id === "whisper") refreshAsrModel().catch(() => {});
  renderLocalModelInstallPanel(model);
  const activeInstallation = LOCAL_MODEL_INSTALL_ACTIVE_STATES.includes(ui.localModelInstallJob?.status) ? ui.localModelInstallJob : null;
  const installation = activeInstallation || model.installation;
  const installing = LOCAL_MODEL_INSTALL_ACTIVE_STATES.includes(installation?.status);
    const needsInstall = model.id !== "drama3-w4a8" && (["missing", "incomplete", "error", "cancelled"].includes(model.state) || (model.id === "omnivoice" && !model.runtime_ready));
  if (needsInstall && !installing && model.state !== "unsafe") {
    const install = document.createElement("button");
    install.type = "button";
    install.className = "button button-primary";
    install.textContent = localizedText(installation?.status === "error" || installation?.status === "cancelled" ? "Ponów instalację" : "Pobierz i zainstaluj model");
    install.addEventListener("click", () => startLocalModelInstallation(model));
    actions.append(install);
  }
  const validate = document.createElement("button");
  validate.type = "button";
  validate.className = "button button-quiet";
  validate.textContent = localizedText("Sprawdź pliki modelu");
  validate.disabled = installing || model.loaded;
  validate.addEventListener("click", () => validateLocalModel(model));
  actions.append(validate);
  if (model.state === "ready" || model.state === "loaded") {
    const action = document.createElement("button");
    action.type = "button";
    action.className = "button button-quiet";
    action.textContent = localizedText(model.loaded ? "Zwolnij model" : model.selected ? "Wczytaj model" : "Ustaw jako silnik i wczytaj");
    action.disabled = installing;
    action.addEventListener("click", () => runLocalModelAction(model));
    actions.append(action);
  }
  addLocalModelDeleteAction(actions, model);
}

const DRAMA3_PRESETS = {
  preview: { context_length: 2048, max_tokens: 512, temperature: 0.9, top_p: 0.9, text_chunk_size: 96 },
  standard: { context_length: 2048, max_tokens: 1024, temperature: 0.9, top_p: 0.9, text_chunk_size: 128 },
  quality: { context_length: 2048, max_tokens: 1024, temperature: 1.0, top_p: 0.9, text_chunk_size: 128 },
};
document.querySelectorAll("[data-drama3-preset]").forEach((button) => {
  button.addEventListener("click", () => {
    const form = byId("drama3SettingsForm");
    Object.entries(DRAMA3_PRESETS[button.dataset.drama3Preset]).forEach(([key, value]) => {
      form.elements.namedItem(key).value = String(value);
    });
    showToast("Uzupełniono profil. Sprawdź wartości i zapisz ustawienia.");
  });
});

async function refreshDrama3Settings() {
  const form = byId("drama3SettingsForm");
  const settings = await api("/api/drama3/settings");
  if (form.contains(document.activeElement)) return;
  Object.entries(settings).forEach(([key, value]) => {
    const field = form.elements.namedItem(key);
    if (!field) return;
    if (field.type === "checkbox") field.checked = value === true;
    else field.value = String(value);
  });
}

byId("drama3SettingsForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const values = Object.fromEntries([...event.currentTarget.elements]
    .filter((field) => field.name)
    .map((field) => [field.name, field.type === "checkbox" ? field.checked : Number(field.value)]));
  try {
    await api("/api/drama3/settings", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(values) });
    showToast("Zapisano ustawienia Drama 3.");
  } catch (error) { showToast(error.message, true); }
});

async function refreshW4a8ResourceSettings() {
  const form = byId("w4a8ResourceForm");
  const settings = await api("/api/drama3/w4a8/resources");
  if (form.contains(document.activeElement)) return;
  form.elements.namedItem("vram_cache_gb").value = String(settings.vram_cache_gb);
  form.elements.namedItem("ram_budget_gb").value = String(settings.ram_budget_gb);
  form.elements.namedItem("storage_mode").value = settings.storage_mode || "pinned_ram";
  form.elements.namedItem("disk_cache_gb").value = String(settings.disk_cache_gb ?? 16);
  form.elements.namedItem("parallel_lines").value = String(settings.parallel_lines ?? 8);
  byId("w4a8DiskCacheField").hidden = settings.storage_mode !== "disk_cache";
  syncW4a8ParallelLines();
}

byId("w4a8StorageMode").addEventListener("change", (event) => {
  byId("w4a8DiskCacheField").hidden = event.currentTarget.value !== "disk_cache";
  syncW4a8ParallelLines();
});

function syncW4a8ParallelLines() {
  const field = byId("w4a8ParallelLines");
  if (byId("w4a8StorageMode").value !== "pinned_ram") field.value = "1";
  field.disabled = byId("w4a8StorageMode").value !== "pinned_ram";
}

byId("w4a8ResourceForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button[type='submit']");
  const settings = Object.fromEntries([...form.elements]
    .filter((field) => field.name)
    .map((field) => [field.name, field.type === "number" || field.name === "parallel_lines"
      ? Number(field.value) : field.value]));
  button.disabled = true;
  try {
    const saved = await api("/api/drama3/w4a8/resources", {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(settings),
    });
    if (saved.storage_mode === "disk_cache") showToast("Włączono odczyt ekspertów z dysku z limitem cache’u RAM " + saved.disk_cache_gb + " GB. Zmiana działa po ponownym wczytaniu W4A8.");
    else if (saved.parallel_lines > 1) showToast("Zapisano dekodowanie " + saved.parallel_lines + " kwestii równolegle. Zmiana działa po ponownym wczytaniu W4A8.");
    else if (!saved.ram_budget_enforced) showToast("Zapisano tryb ekspertów i budżet. Limit RAM pozostaje celem, nie twardym ograniczeniem.");
    else showToast("Zapisano budżet zasobów W4A8.");
  } catch (error) { showToast(error.message, true); }
  finally { button.disabled = false; }
});

function renderLocalModelInstallPanel(model) {
  const panel = byId("localModelInstallPanel");
  const activeJob = LOCAL_MODEL_INSTALL_ACTIVE_STATES.includes(ui.localModelInstallJob?.status) ? ui.localModelInstallJob : null;
  const installation = activeJob || (model.installation?.model_id === model.id ? model.installation : null);
  if (!installation || installation.status === "idle") {
    panel.hidden = true;
    return;
  }
  panel.hidden = false;
  const targetModel = ui.localModels.find((item) => item.id === installation.model_id);
  byId("localModelInstallTitle").textContent = `${localizedText("Instalacja modelu")}${targetModel ? ` · ${targetModel.name}` : ""}`;
  const state = installation.status || "preparing";
  const stage = installation.stage || state;
  byId("localModelInstallState").textContent = localizedText(LOCAL_MODEL_INSTALL_STATE_LABELS[state] || LOCAL_MODEL_INSTALL_STATE_LABELS[stage] || "Przygotowywanie");
  byId("localModelInstallMessage").textContent = installation.error || installation.message || "";
  byId("localModelInstallFile").textContent = installation.current_file || "";
  const downloaded = Number(installation.downloaded_bytes);
  const total = Number(installation.total_bytes);
  byId("localModelInstallBytes").textContent = Number.isFinite(total) && total > 0
    ? `${formatInstallBytes(downloaded)} / ${formatInstallBytes(total)}`
    : downloaded > 0 ? `${formatInstallBytes(downloaded)} ${localizedText("pobrano")}` : "";
  const progress = byId("localModelInstallProgress");
  const progressValue = Number(installation.progress);
  const determinate = Number.isFinite(progressValue) && LOCAL_MODEL_INSTALL_ACTIVE_STATES.includes(state);
  progress.dataset.indeterminate = String(!determinate && LOCAL_MODEL_INSTALL_ACTIVE_STATES.includes(state));
  progress.setAttribute("aria-valuetext", determinate ? `${Math.round(progressValue)}%` : byId("localModelInstallState").textContent);
  if (determinate) {
    progress.setAttribute("aria-valuenow", String(Math.round(progressValue)));
    byId("localModelInstallProgressBar").style.width = `${Math.max(0, Math.min(100, progressValue))}%`;
  } else if (state === "complete") {
    progress.setAttribute("aria-valuenow", "100");
    byId("localModelInstallProgressBar").style.width = "100%";
  } else {
    progress.removeAttribute("aria-valuenow");
    byId("localModelInstallProgressBar").style.width = "0%";
  }
  const cancel = byId("localModelInstallCancel");
  cancel.hidden = !LOCAL_MODEL_INSTALL_ACTIVE_STATES.includes(state);
  cancel.disabled = state === "cancelling";
  cancel.textContent = localizedText(state === "cancelling" ? "Anulowanie…" : "Anuluj instalację");
  cancel.onclick = () => cancelLocalModelInstallation(targetModel || model);
}

function formatInstallBytes(value) {
  const bytes = Math.max(0, Number(value) || 0);
  if (bytes >= 1_073_741_824) return `${(bytes / 1_073_741_824).toLocaleString(currentLocale(), { maximumFractionDigits: 2 })} GB`;
  if (bytes >= 1_048_576) return `${(bytes / 1_048_576).toLocaleString(currentLocale(), { maximumFractionDigits: 1 })} MB`;
  return `${Math.round(bytes / 1024).toLocaleString(currentLocale())} kB`;
}

async function startLocalModelInstallation(model) {
  try {
    const result = await api(`/api/local-models/${encodeURIComponent(model.id)}/install`, { method: "POST" });
    ui.localModelInstallJob = result.job;
    ui.localModels = ui.localModels.map((item) => item.id === model.id ? { ...item, installation: result.job } : item);
    renderLocalModelCards();
    renderLocalModelDetail();
    scheduleLocalModelInstallRefresh();
  } catch (error) {
    showToast(error.message, true);
  }
}

async function cancelLocalModelInstallation(model) {
  try {
    const result = await api(`/api/local-models/${encodeURIComponent(model.id)}/install/cancel`, { method: "POST" });
    ui.localModelInstallJob = result.job;
    ui.localModels = ui.localModels.map((item) => item.id === model.id ? { ...item, installation: result.job } : item);
    renderLocalModelCards();
    renderLocalModelDetail();
    scheduleLocalModelInstallRefresh();
  } catch (error) {
    showToast(error.message, true);
  }
}

function scheduleLocalModelInstallRefresh() {
  window.clearTimeout(ui.localModelInstallTimer);
  if (!LOCAL_MODEL_INSTALL_ACTIVE_STATES.includes(ui.localModelInstallJob?.status)) return;
  ui.localModelInstallTimer = window.setTimeout(async () => {
    try {
      const job = await api("/api/local-models/install");
      ui.localModelInstallJob = job;
      ui.localModels = ui.localModels.map((item) => item.id === job.model_id ? { ...item, installation: job } : item);
      renderLocalModelCards();
      if (ui.activeTab === "local-models") renderLocalModelDetail();
      if (LOCAL_MODEL_INSTALL_ACTIVE_STATES.includes(job.status)) scheduleLocalModelInstallRefresh();
      else if (ui.activeTab === "local-models") await refreshLocalModels();
    } catch (error) {
      showToast(error.message, true);
    }
  }, 900);
}

async function validateLocalModel(model) {
  try {
    if (model.id.startsWith("drama3-")) await api(`/api/local-models/${model.id}/validate`, { method: "POST" });
    if (model.id === "omnivoice") await api("/api/omnivoice/model/validate", { method: "POST" });
    if (model.id === "whisper") await refreshAsrModel();
    await refreshLocalModels();
    showToast(localizedText("Sprawdzenie plików modelu zakończone."));
  } catch (error) {
    showToast(error.message, true);
  }
}

function renderLocalModelDownloadInfo(model) {
  const guidance = LOCAL_MODEL_GUIDANCE[model.id];
  byId("localModelDownloadSummary").textContent = localizedText(guidance.summary);
  const steps = byId("localModelDownloadSteps");
  steps.replaceChildren();
  guidance.steps.forEach((step) => {
    const item = document.createElement("li");
    item.textContent = localizedText(step);
    steps.append(item);
  });
  const commandPanel = byId("localModelDownloadCommand");
  const commandText = byId("localModelDownloadCommandText");
  commandText.textContent = "";
  commandPanel.hidden = true;
  const links = byId("localModelSourceLinks");
  links.replaceChildren();
  const sourceLinks = [...(LOCAL_MODEL_SOURCE_LINKS[model.id] || []), ...(guidance.links || [])];
  sourceLinks.forEach(([label, url]) => {
    const link = document.createElement("a");
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = localizedText(label);
    links.append(link);
  });
}

byId("localModelDownloadCommandCopy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(byId("localModelDownloadCommandText").textContent);
    showToast(localizedText("Skopiowano polecenie pobierania."));
  } catch (error) {
    showToast(localizedText("Nie udało się skopiować polecenia."), true);
  }
});

function addLocalModelCopyPathAction(actions, model) {
  if (!model.path) return;
  const copy = document.createElement("button");
  copy.type = "button";
  copy.className = "button button-quiet";
  copy.textContent = localizedText("Kopiuj ścieżkę");
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(model.path);
      showToast(localizedText("Skopiowano ścieżkę lokalnych plików."));
    } catch (error) {
      showToast(localizedText("Nie udało się skopiować ścieżki."), true);
    }
  });
  actions.append(copy);
}

function addW4a8MoveAction(actions, model) {
  const move = document.createElement("button");
  move.type = "button";
  move.className = "button button-quiet";
  move.textContent = localizedText("Przenieś model na inny dysk");
  move.disabled = model.loaded || ["loading", "unloading"].includes(model.state);
  move.addEventListener("click", () => {
    byId("w4a8MovePath").value = "";
    byId("w4a8MoveStatus").textContent = localizedText("Runtime PyTorch zostanie na dysku aplikacji; przeniesione będą tylko wagi i kodek.");
    byId("w4a8MoveProgress").hidden = true;
    byId("w4a8MoveProgress").dataset.state = "queued";
    byId("w4a8MoveProgressBar").value = 0;
    byId("w4a8MovePercent").textContent = "0%";
    byId("w4a8MoveFile").textContent = "";
    byId("w4a8MoveBytes").textContent = "";
    byId("w4a8MoveDialog").showModal();
    byId("w4a8MovePath").focus();
  });
  actions.append(move);
}

async function moveW4a8Model() {
  const input = byId("w4a8MovePath");
  const destination = input.value.trim();
  if (!destination) {
    byId("w4a8MoveStatus").textContent = localizedText("Wpisz ścieżkę istniejącego folderu docelowego.");
    input.focus();
    return;
  }
  const model = ui.localModels.find((item) => item.id === "drama3-w4a8");
  const confirmed = window.confirm(
    `${localizedText("Przenieść model i kodek Drama 3 W4A8?")}\n\n${localizedText("Obecna ścieżka:")} ${model?.path || "—"}\n${localizedText("Folder docelowy:")} ${destination}\n\n${localizedText("Wymagane 26,2 GB wolnego miejsca. Źródło zostanie usunięte dopiero po weryfikacji kopii.")}`,
  );
  if (!confirmed) return;
  const button = byId("confirmW4a8Move");
  button.disabled = true;
  byId("w4a8MovePath").disabled = true;
  byId("cancelW4a8Move").disabled = true;
  byId("closeW4a8Move").disabled = true;
  byId("w4a8MoveProgress").hidden = false;
  byId("w4a8MoveProgress").dataset.state = "queued";
  byId("w4a8MoveStage").textContent = localizedText("Rozpoczynam przenoszenie…");
  byId("w4a8MoveStatus").textContent = localizedText("Pasek pokaże weryfikację, kopiowanie i zapis nowej lokalizacji.");
  ui.w4a8MoveJobId = "pending";
  try {
    const response = await api("/api/local-models/drama3-w4a8/move", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ destination_root: destination }),
    });
    ui.w4a8MoveJobId = response.job.id;
    await pollW4a8MoveJob(response.job.id);
  } catch (error) {
    ui.w4a8MoveJobId = null;
    byId("w4a8MoveProgress").hidden = true;
    byId("w4a8MoveStatus").textContent = error.message;
    resetW4a8MoveControls();
  }
}

function renderW4a8MoveProgress(job) {
  const stageLabels = {
    queued: "Oczekuję na rozpoczęcie przenoszenia…",
    verifying: "Weryfikuję pliki źródłowe",
    copying: "Kopiuję i sprawdzam wagi oraz kodek",
    configuring: "Zapisuję nową lokalizację i porządkuję pliki źródłowe",
    completed: "Przenoszenie zakończone",
    failed: "Przenoszenie nie powiodło się",
  };
  const progress = Math.max(0, Math.min(100, Number(job.progress) || 0));
  const total = Number(job.total_bytes) || 0;
  const processed = Number(job.processed_bytes) || 0;
  byId("w4a8MoveProgress").hidden = false;
  byId("w4a8MoveProgress").dataset.state = job.state;
  byId("w4a8MoveStage").textContent = localizedText(stageLabels[job.stage] || job.message || "Przenoszę model i kodek.");
  byId("w4a8MoveProgressBar").value = progress;
  byId("w4a8MovePercent").textContent = `${progress}%`;
  byId("w4a8MoveFile").textContent = job.current_file || "";
  byId("w4a8MoveBytes").textContent = total > 0
    ? `${formatInstallBytes(processed)} / ${formatInstallBytes(total)}`
    : "";
  if (job.state === "failed") byId("w4a8MoveStatus").textContent = job.error || job.message;
}

async function pollW4a8MoveJob(jobId) {
  try {
    const job = await api(`/api/local-models/drama3-w4a8/move/${encodeURIComponent(jobId)}`);
    renderW4a8MoveProgress(job);
    if (job.state === "completed") {
      ui.w4a8MoveJobId = null;
      byId("w4a8MoveStatus").textContent = localizedText(job.message);
      byId("w4a8MoveDialog").close();
      resetW4a8MoveControls();
      await refreshLocalModels();
      const result = job.result || {};
      const cleanupNote = result.source_cleanup_errors?.length
        ? ` ${localizedText("Kopia jest aktywna, ale nie udało się usunąć wszystkich plików źródłowych.")}`
        : "";
      showToast(`${localizedText("Model i kodek przeniesiono. Nowa ścieżka:")} ${result.path}.${cleanupNote}`);
      return;
    }
    if (job.state === "failed") {
      ui.w4a8MoveJobId = null;
      resetW4a8MoveControls();
      return;
    }
    ui.w4a8MovePollTimer = window.setTimeout(() => pollW4a8MoveJob(jobId), 500);
  } catch (error) {
    byId("w4a8MoveStatus").textContent = error.message;
    ui.w4a8MovePollTimer = window.setTimeout(() => pollW4a8MoveJob(jobId), 1500);
  }
}

function resetW4a8MoveControls() {
  byId("confirmW4a8Move").disabled = false;
  byId("w4a8MovePath").disabled = false;
  byId("cancelW4a8Move").disabled = false;
  byId("closeW4a8Move").disabled = false;
}

function addLocalModelDeleteAction(actions, model) {
  if (!model.path || model.state === "missing" || model.state === "unsafe") return;
  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "button button-danger";
  remove.textContent = model.id === "voxcpm2" ? "Usuń model i adaptery" : "Usuń wagi modelu";
  remove.disabled = model.loaded || LOCAL_MODEL_INSTALL_ACTIVE_STATES.includes(ui.localModelInstallJob?.status) || LOCAL_MODEL_INSTALL_ACTIVE_STATES.includes(model.installation?.status) || ["loading", "downloading", "transcribing", "unloading"].includes(model.state);
  remove.addEventListener("click", () => deleteLocalModel(model));
  actions.append(remove);
}

async function deleteLocalModel(model) {
  const retained = model.id === "whisper"
    ? "Inne modele i środowisko Pythona pozostaną."
    : model.id === "voxcpm2"
      ? "Zostaną usunięte także adaptery LoRA VoxCPM2. Inne modele i pozostałe pliki cache pozostaną."
      : "Pozostałe modele oraz współdzielone pliki cache zostaną zachowane.";
  if (!window.confirm(`Usunąć ${model.id === "voxcpm2" ? "wagi i adaptery" : "wagi"} ${model.name}?\n\nRepozytorium: ${model.repository}\nŚcieżka: ${model.path}\n\n${retained}`)) return;
  try {
    const result = await api(`/api/local-models/${encodeURIComponent(model.id)}`, {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm_path: model.path, confirm_repository: model.repository }),
    });
    await Promise.all([refreshLocalModels(), model.id === "whisper" ? refreshAsrModel() : refreshRuntime()]);
    const adapterNote = Number(result.removed_adapter_bytes) > 0 ? ` oraz adaptery (${formatAudioSize(result.removed_adapter_bytes)})` : "";
    showToast(`${model.name}: wagi${adapterNote} usunięto.`);
  } catch (error) {
    showToast(error.message, true);
  }
}

async function runLocalModelAction(model, trigger = null) {
  if (trigger) {
    trigger.disabled = true;
    trigger.textContent = localizedText("Zwalniam pamięć…");
  }
  try {
    if (model.kind === "ASR") {
      await changeAsrModel(model.loaded ? "unload" : "load");
      await Promise.all([refreshAsrModel(), refreshLocalModels()]);
      return;
    }
    if (model.loaded) {
      await api("/api/model", { method: "DELETE" });
    } else {
      if (!model.selected) await api("/api/model/engine", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ engine_id: model.id }) });
      await api("/api/model/load", { method: "POST" });
    }
    await Promise.all([refreshRuntime(), refreshLocalModels()]);
  } catch (error) {
    showToast(error.message, true);
  } finally {
    if (trigger?.isConnected) {
      trigger.disabled = false;
      trigger.textContent = localizedText("Wyłącz i zwolnij pamięć");
    }
  }
}

async function refreshProjectVoiceQuality(onProgress) {
  const data = await api("/api/voice-settings/quality", undefined, onProgress);
  ui.globalInferenceSteps = data.inference_steps;
  byId("projectVoiceSteps").value = String(data.inference_steps);
  byId("projectVoiceStepsValue").textContent = String(data.inference_steps);
  onProgress?.(100);
}

async function applyProjectVoiceQuality() {
  const button = byId("applyProjectVoiceSteps");
  const inferenceSteps = Number.parseInt(byId("projectVoiceSteps").value, 10);
  button.disabled = true;
  try {
    await runWithProgress("Stosuję jakość głosu dla całego projektu…", async () => {
      const result = await api("/api/voice-settings/quality", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ inference_steps: inferenceSteps }),
      });
      ui.globalInferenceSteps = result.inference_steps;
      await refreshCharacters();
      showToast("Ustawiono " + result.inference_steps + " kroków jakości dla całego projektu.");
    });
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

async function applyProjectPolishArticulation() {
  const button = byId("applyProjectPolishArticulation");
  button.disabled = true;
  try {
    const result = await api("/api/voice-settings/polish-articulation", { method: "PUT" });
    await refreshCharacters();
    showToast("Ustawiono polską artykulację w profilach: " + result.updated_profiles + ".");
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

async function changeModelState(enabled) {
  const button = byId(enabled ? "loadModelButton" : "unloadModelButton");
  button.disabled = true;
  try {
    await runWithProgress(enabled ? "Ładuję model audio…" : "Zwalniam model i pamięć GPU…", async () => {
      await api(enabled ? "/api/model/load" : "/api/model", { method: enabled ? "POST" : "DELETE" });
      await refreshRuntime();
      if (enabled) {
        while (ui.modelStatus === "loading" || ui.modelStatus === "unloading") {
          await new Promise((resolve) => window.setTimeout(resolve, 900));
          const runtime = await api("/api/runtime");
          renderRuntime(runtime);
        }
      }
      const engineName = selectedEngineName(ui.engineId);
      showToast(enabled
        ? ui.modelStatus === "loaded" ? engineName + " jest gotowy do pracy." : "Ładowanie modelu zakończone ze statusem: " + ui.modelStatus + "."
        : engineName + " wyłączony, pamięć GPU zwolniona.");
    });
  } catch (error) {
    showToast(error.message, true);
    await refreshRuntime();
  }
}

async function changeSelectedEngine(engineId) {
  if (engineId === ui.engineId || ui.engineChangeInProgress) return;
  ui.engineChangeInProgress = true;
  byId("engineSelector").disabled = true;
  byId("engineSelectorHint").textContent = "Zwalniam bieżący model i przełączam silnik…";
  let switched = false;
  try {
    await runWithProgress("Przełączam silnik audio…", async () => {
      await api("/api/model/engine", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ engine_id: engineId }) });
      switched = true;
    });
  } catch (error) {
    showToast(error.message, true);
  } finally {
    ui.engineChangeInProgress = false;
    await refreshRuntime();
  }
  if (switched) {
    renderVoiceProfile();
    await Promise.all([refreshSummary(), refreshCharacters(), refreshDialogues(), refreshPackageReadiness()]);
    showToast("Wybrano silnik " + selectedEngineName(engineId) + ".");
  }
}

function updateAudioFilterCards() {
  document.querySelectorAll("[data-audio-filter]").forEach((button) => {
    const active = button.dataset.audioFilter === ui.audioStatus;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  byId("unapprovedAudioFilterButton").textContent = localizedText("Niezatwierdzone audio") + " (" + formatNumber(ui.summary?.to_review) + ")";
  const selectWithoutAudio = byId("selectWithoutAudioButton");
  const selectMixedWithoutAudio = byId("selectMixedWithoutAudioButton");
  selectWithoutAudio.disabled = Boolean(ui.audioStatus);
  selectMixedWithoutAudio.disabled = Boolean(ui.audioStatus);
  selectWithoutAudio.title = ui.audioStatus
    ? localizedText("Wyłącz filtr nagrań do odsłuchu lub zatwierdzonych, aby zaznaczyć kwestie bez audio.")
    : localizedText("Zastąp zaznaczenie w bieżącym zakresie kwestiami gotowymi do paczki, które nie mają zapisanego polskiego audio");
  selectMixedWithoutAudio.title = ui.audioStatus
    ? localizedText("Wyłącz filtr nagrań do odsłuchu lub zatwierdzonych, aby zaznaczyć kwestie bez audio.")
    : localizedText("AI wygeneruje oba segmenty osobnymi głosami. Chroniony dubbing zostanie pominięty.");
}

function updateMissingFilterButton() {
  const button = byId("missingFilterButton");
  button.textContent = "Brak polskiego tekstu (" + formatNumber(ui.summary?.missing_polish_text) + ")";
  button.classList.toggle("active", ui.missingOnly);
  button.setAttribute("aria-pressed", String(ui.missingOnly));
}

function updatePolishAudioFilterButton() {
  const button = byId("polishAudioFilterButton");
  button.textContent = "Ukryj z polskim audio (" + formatNumber(ui.summary?.saved_polish_audio) + ")";
  button.classList.toggle("active", ui.hidePolishAudio);
  button.setAttribute("aria-pressed", String(ui.hidePolishAudio));
}

function updateLongResrefFilterButton() {
  const button = byId("longResrefFilterButton");
  button.textContent = "Długie ResRefy (" + formatNumber(ui.summary?.long_resref_count) + ")";
  button.classList.toggle("active", ui.longResrefOnly);
  button.setAttribute("aria-pressed", String(ui.longResrefOnly));
}

function updateClearFiltersButton() {
  const active = Boolean(
    ui.speakerId || ui.groupId || ui.search.trim() || ui.characterSearch.trim() ||
    byId("dialogueSearch").value.trim() || byId("characterSearch").value.trim() ||
    ui.missingOnly || ui.hidePolishAudio || ui.longResrefOnly || ui.audioStatus || byId("dubbingFilter").value || byId("voiceStructureFilter").value || ui.referenceReviewOnly
  );
  byId("clearFiltersButton").hidden = !active;
}

function updateFilterResetButtons() {
  const activeFilters = {
    hybridClearFilters: Boolean(byId("hybridSearch").value.trim() || byId("hybridStatusFilter").value !== "all" || byId("hybridSpeakerFilter").value || byId("hybridGroupFilter").value || byId("hybridSortFilter").value !== "status"),
    voicePatternClearFilters: Boolean(byId("voicePatternSearch").value.trim() || byId("voicePatternCharacterSearch").value || byId("voicePatternGroup").value || byId("voicePatternSource").value),
    voiceLibraryClearFilters: Boolean(byId("voiceLibrarySearch").value.trim()),
    voiceLocalFilesClearFilters: Boolean(byId("voiceLocalFilesSearch").value.trim() || byId("voiceLocalFilesOwner").value),
    voiceTrimClearFilters: Boolean(byId("voiceTrimSearch").value.trim()),
    audioLibraryClearFilters: Boolean(byId("audioLibrarySearch").value.trim() || byId("audioLibrarySpeaker").value || byId("audioLibraryGroup").value || byId("audioLibraryFormat").value || byId("audioLibrarySort").value !== "default"),
    packageHistoryClearFilter: byId("packageHistoryFilter").value !== "all",
  };
  Object.entries(activeFilters).forEach(([id, active]) => { byId(id).disabled = !active; });
}

async function loadModelAudio(details) {
  const list = details.querySelector("[data-model-audio-list]");
  list.textContent = localizedText("Wczytuję nagrania…");
  try {
    const data = await api("/api/dialogues/" + encodeURIComponent(details.dataset.modelAudio) + "/model-audio");
    if (!data.recordings.length) {
      list.textContent = localizedText("Brak nagrań przypisanych do modelu. Starsze nagrania mogą być dostępne jako aktywny podgląd.");
      return;
    }
    list.innerHTML = data.recordings.flatMap((item) => (item.versions?.length ? item.versions : [item]).map((version) =>
      '<div class="audio-candidate-card"><strong>' + escapeHtml(item.label) + '</strong><small>' +
      escapeHtml(version.version?.slice(0, 8) || "Wersja lokalna") + (version.approved ? " · Zatwierdzone" : " · Do odsłuchu") +
      '</small><audio controls preload="none" src="' + escapeHtml(version.audio_url) + '"></audio>' +
      (version.version ? '<button type="button" class="button button-quiet" data-model-review="' + escapeHtml(item.engine) +
        '" data-version="' + escapeHtml(version.version) + '" data-approved="' + String(Boolean(version.approved)) + '">' +
        (version.approved ? 'Cofnij zatwierdzenie' : 'Zatwierdź wersję') + '</button>' : '') +
      (version.version && !version.approved ? '<button type="button" class="button button-danger" data-model-delete="' + escapeHtml(item.engine) + '" data-version="' + escapeHtml(version.version) + '">Usuń nagranie</button>' : '') + '</div>'
    )).join("");
    list.querySelectorAll("[data-model-delete]").forEach((button) => button.addEventListener("click", async () => {
      if (!window.confirm(localizedText("Usunąć tę wersję nagrania z dysku? Tej operacji nie można cofnąć."))) return;
      button.disabled = true;
      try {
        const result = await api("/api/dialogues/" + encodeURIComponent(details.dataset.modelAudio) + "/model-audio/" + encodeURIComponent(button.dataset.modelDelete) + "/versions/" + encodeURIComponent(button.dataset.version), { method: "DELETE" });
        await Promise.all([loadModelAudio(details), refreshSummary(), refreshCharacters(), refreshPackageReadiness()]);
        if (details.closest("#sigilCatalogList")) await loadSigilCatalog();
        showToast(result.cleanup_warning || localizedText("Usunięto wersję nagrania."), Boolean(result.cleanup_warning));
      } catch (error) {
        showToast(error.message, true);
        button.disabled = false;
      }
    }));
    list.querySelectorAll("[data-model-review]").forEach((button) => button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await api("/api/dialogues/" + encodeURIComponent(details.dataset.modelAudio) + "/model-audio/" + button.dataset.modelReview + "/review", {
          method: "PUT", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ version: button.dataset.version, approved: button.dataset.approved !== "true" }),
        });
        await Promise.all([loadModelAudio(details), refreshSummary(), refreshCharacters(), refreshPackageReadiness()]);
        if (details.closest("#sigilCatalogList")) await loadSigilCatalog();
      } catch (error) {
        showToast(error.message, true);
        button.disabled = false;
      }
    }));
  } catch (error) {
    list.textContent = error.message;
  }
}

function selectedPackageSections() {
  return Array.from(byId("packageSections").querySelectorAll("[data-package-section]:checked"), (input) => input.dataset.packageSection);
}

function setPackageSectionsForScope(packageScope) {
  const presets = {
    full: ["characters", "nameless", "sigil", "en2"],
    characters: ["characters"],
    nameless: ["nameless"],
    sigil: ["sigil"],
  };
  if (!presets[packageScope]) return;
  const selected = new Set(presets[packageScope]);
  byId("packageSections").querySelectorAll("[data-package-section]").forEach((input) => {
    input.checked = selected.has(input.dataset.packageSection);
  });
}

function packageScopeForSections(sections) {
  const selected = new Set(sections);
  const presets = [
    ["full", ["characters", "nameless", "sigil", "en2"]],
    ["characters", ["characters"]],
    ["nameless", ["nameless"]],
    ["sigil", ["sigil"]],
  ];
  return presets.find(([, preset]) => preset.length === selected.size && preset.every((section) => selected.has(section)))?.[0] || "custom";
}

async function refreshPackageReadiness(onProgress) {
  const source = byId("packageAudioSource").value;
  const includeWeiduExe = byId("packageIncludeWeiduExe").checked;
  const packageScope = byId("packageScope").value;
  const packageSections = selectedPackageSections();
  const sectionsQuery = packageScope === "custom" ? "&package_sections=" + encodeURIComponent(packageSections.join(",")) : "";
  const query = "?audio_source=" + encodeURIComponent(source) + "&include_weidu_exe=" + includeWeiduExe + "&package_scope=" + encodeURIComponent(packageScope) + sectionsQuery;
  const data = onProgress
    ? await apiWithProgressStream("/api/package/readiness/progress" + query, onProgress)
    : await api("/api/package/readiness" + query);
  if (source !== byId("packageAudioSource").value || includeWeiduExe !== byId("packageIncludeWeiduExe").checked || packageScope !== byId("packageScope").value || packageSections.join(",") !== selectedPackageSections().join(",")) return;
  ui.packageReady = Boolean(data.ready);
  byId("protectedOriginals").textContent = formatNumber(data.protected_originals);
  const blockerText = data.blockers.map((blocker) => blocker.message + " (" + formatNumber(blocker.count) + ")").join(" · ");
  const warningText = (data.warnings || []).map((warning) => {
    return ` · ${warning.message} (${formatNumber(warning.count)})`;
  }).join("");
  const warningPanel = byId("packageReadinessWarnings");
  const warnings = data.warnings || [];
  warningPanel.hidden = warnings.length === 0;
  warningPanel.innerHTML = warnings.map((warning) => {
    const refs = Array.isArray(warning.strrefs) ? warning.strrefs : [];
    const refTotal = Number(warning.strref_total) || refs.length;
    const referenceList = refs.length
      ? `<details><summary>${refTotal > refs.length ? "Pokaż pierwsze" : "Pokaż"} STRREF-y (${formatNumber(refs.length)}${refTotal > refs.length ? ` z ${formatNumber(refTotal)}` : ""})</summary><p>${refs.map(escapeHtml).join(", ")}</p></details>` : "";
    return `<section class="package-readiness-warning"><strong>${escapeHtml(warning.message)} (${formatNumber(warning.count)})</strong>${referenceList}</section>`;
  }).join("");
  const readAloudTotal = (data.revoiced_read_aloud || 0) + (data.sigil_catalog_read_aloud || 0);
  const readAloudCategories = data.read_aloud_categories || [];
  const categoryCandidates = readAloudCategories.reduce(
    (total, category) => total + Math.max(0, Number(category.candidates) || 0), 0,
  );
  const readAloudCandidates = readAloudCategories.length
    ? categoryCandidates : Number(data.sigil_catalog_read_aloud_candidates || 0);
  const readAloudProgress = readAloudCandidates > 0
    ? Math.min(100, Number(((readAloudTotal / readAloudCandidates) * 100).toFixed(1))) : 0;
  const progressBar = byId("packageRuntimeProgress");
  const progressValue = Math.min(readAloudTotal, readAloudCandidates);
  if (readAloudCandidates > 0) {
    progressBar.setAttribute("role", "progressbar");
    progressBar.removeAttribute("aria-hidden");
    progressBar.setAttribute("aria-valuemin", "0");
    progressBar.setAttribute("aria-valuemax", String(readAloudCandidates));
    progressBar.setAttribute("aria-valuenow", String(progressValue));
    progressBar.setAttribute("aria-valuetext", `${formatNumber(readAloudTotal)} z ${formatNumber(readAloudCandidates)} gotowych · ${readAloudProgress}%`);
  } else {
    progressBar.removeAttribute("role");
    progressBar.setAttribute("aria-hidden", "true");
    progressBar.removeAttribute("aria-valuemin");
    progressBar.removeAttribute("aria-valuemax");
    progressBar.removeAttribute("aria-valuenow");
    progressBar.removeAttribute("aria-valuetext");
  }
  progressBar.querySelector("span").style.width = `${readAloudProgress}%`;
  byId("packageRuntimeProgressText").textContent = `${formatNumber(readAloudTotal)} / ${formatNumber(readAloudCandidates)} · ${readAloudProgress}%`;
  const readAloudCategoryLabels = {
    journal: "Dziennik", quest: "Zadania", examine: "Oględziny", biography: "Biografie",
    bestiary: "Bestiariusz", character_help: "Umiejętności i cechy", item: "Opisy przedmiotów", spell: "Zaklęcia",
    other: "Pozostałe teksty",
  };
  const categoryData = new Map(readAloudCategories.map((category) => [category.category, category]));
  byId("packageRuntimeCategories").innerHTML = Object.entries(readAloudCategoryLabels).map(([key, rawLabel]) => {
    const category = categoryData.get(key) || { ready: 0, candidates: 0 };
    const ready = Number(category.ready || 0);
    const candidates = Number(category.candidates || 0);
    const state = candidates === 0 ? "empty" : ready === candidates ? "ready" : ready > 0 ? "partial" : "missing";
    const label = localizedText(rawLabel);
    const percent = candidates > 0 ? Math.min(100, Number(((ready / candidates) * 100).toFixed(1))) : 0;
    const progressSemantics = candidates > 0
      ? `role="progressbar" aria-label="${escapeHtml(label)}" aria-valuemin="0" aria-valuemax="${candidates}" aria-valuenow="${Math.min(ready, candidates)}" aria-valuetext="${formatNumber(ready)} z ${formatNumber(candidates)} gotowych · ${percent}%"`
      : 'aria-hidden="true"';
    return `<div class="package-runtime-category" data-state="${state}"><span>${escapeHtml(label)}</span><strong>${formatNumber(ready)} / ${formatNumber(candidates)}</strong><small>gotowe / kandydaci · ${percent}%</small><div class="package-runtime-category-progress" ${progressSemantics}><span style="width:${percent}%"></span></div></div>`;
  }).join("");
  const runtimeStatus = byId("packageRuntimeStatus");
  const runtimeInstallHint = byId("packageRuntimeInstallHint");
  const includesSigil = packageScope === "full" || packageScope === "sigil" || (packageScope === "custom" && selectedPackageSections().includes("sigil"));
  if (!includesSigil) {
    runtimeStatus.dataset.state = "omitted";
    runtimeStatus.textContent = "Poza zakresem";
    runtimeInstallHint.textContent = "Wydanie dla wybranego zakresu nie zawiera komponentu dziennika, zadań ani opisów.";
  } else if (readAloudTotal > 0 && !data.native_runtime_ready) {
    runtimeStatus.dataset.state = "blocked";
    runtimeStatus.textContent = "Brak runtime’u";
    runtimeInstallHint.textContent = "Przygotuj runtime PST Forever przed budowaniem: scripts/build_pst_forever_runtime.ps1.";
  } else if (readAloudTotal > 0) {
    runtimeStatus.dataset.state = "included";
    runtimeStatus.textContent = "Gotowy do dołączenia · " + formatNumber(readAloudTotal) + " nagrań";
    runtimeInstallHint.textContent = byId("packageIncludeWeiduExe").checked
      ? "Launcher zainstaluje runtime razem z modem i pozwoli zarządzać jego ustawieniami audio."
      : "Runtime znajdzie się w ZIP-ie; instrukcja README opisze ręczną instalację.";
  } else {
    runtimeStatus.dataset.state = "omitted";
    runtimeStatus.textContent = "Brak nagrań odczytu";
    runtimeInstallHint.textContent = "Runtime i menu audio w grze zostaną dołączone automatycznie po zatwierdzeniu nagrań z tych kategorii.";
  }
  const sigilCatalogPackageCopy = " · próbki katalogu Sigil: " + formatNumber(data.sigil_catalog_included || 0)
    + " (zaakceptowany odczyt: " + formatNumber(data.sigil_catalog_read_aloud || 0) + "/"
    + formatNumber(data.sigil_catalog_read_aloud_candidates || 0) + "; bez akceptacji: "
    + formatNumber(data.sigil_catalog_read_aloud_missing || 0) + ")"
    + " · kandydaci do odczytu Sigil: " + formatNumber(data.sigil_catalog_read_aloud_candidates || 0)
    + " · zatwierdzone nagrania odczytu EN2 + Sigil: " + formatNumber(readAloudTotal);
  const readAloudGapCopy = (data.sigil_catalog_read_aloud_missing || 0) > 0
    ? " W katalogu Sigil nie ma zaakceptowanego odczytu dla " + formatNumber(data.sigil_catalog_read_aloud_missing) + " wpisów."
    : "";
  const fullPackageCoverageCopy = packageScope === "full"
    ? "Dialogi: " + formatNumber(data.dialogue_unique_strrefs ?? data.included) + " unikalnych STRREF-ów / "
      + formatNumber(data.dialogue_project_lines ?? data.included) + " kwestii projektu · Bezimienny: "
      + formatNumber(data.nameless_included || 0) + "/" + formatNumber(data.nameless_total || 0) + " odpowiedzi"
    : "";
  const scopeCoverageCopy = packageScope === "sigil"
    ? formatNumber(data.sigil_catalog_read_aloud || 0) + " nagrań Sigil V2 gotowych · kandydaci: " + formatNumber(data.sigil_catalog_read_aloud_candidates || 0)
    : packageScope === "full" ? fullPackageCoverageCopy
    : packageScope === "custom" ? "Wybrane sekcje: " + selectedPackageSections().map((section) => ({ characters: "dialogi postaci", nameless: "odpowiedzi Bezimiennego", sigil: "odczyt Sigil V2", en2: "dubbing EN2" })[section]).join(", ") + " · " + formatNumber(data.included) + " gotowych wpisów"
    : formatNumber(data.included) + (packageScope === "nameless" ? " zatwierdzonych odpowiedzi Bezimiennego gotowych" : " kwestii gotowych · cisza: " + formatNumber(data.silent) + " · wykluczone: " + formatNumber(data.excluded));
  renderPackageReadinessTiles(data, packageScope);
  byId("packageReadiness").textContent = data.ready
    ? (packageScope === "full" ? scopeCoverageCopy + " · cisza: " + formatNumber(data.silent) + " · wykluczone: " + formatNumber(data.excluded) : scopeCoverageCopy)
      + (["full", "sigil", "custom"].includes(packageScope) ? " · teksty EN2: " + formatNumber(data.revoiced_included || 0) + (packageScope === "full" ? " (dialogi: " + formatNumber((data.revoiced_included || 0) - (data.revoiced_read_aloud || 0)) + "; odczyt EN2: " + formatNumber(data.revoiced_read_aloud || 0) + ")" : "") + (packageScope === "custom" && !includesSigil ? "" : sigilCatalogPackageCopy) : "")
      + ". " + (includeWeiduExe ? "Można technicznie zbudować paczkę z graficznym instalatorem." : "Można technicznie zbudować paczkę bez EXE; README zawiera kroki instalacji.") + readAloudGapCopy + warningText
    : (packageScope === "full" ? fullPackageCoverageCopy : packageScope === "sigil" ? scopeCoverageCopy : (packageScope === "nameless" ? "Odpowiedzi Bezimiennego gotowe: " : "Do paczki: ") + formatNumber(data.included))
      + (["full", "sigil"].includes(packageScope) || (packageScope === "custom" && includesSigil) ? sigilCatalogPackageCopy : "")
      + " · brak audio: " + formatNumber(data.missing_audio ?? data.sigil_catalog_read_aloud_missing ?? 0) + (packageScope === "full" ? " dialogów + " + formatNumber(data.nameless_missing_audio || 0) + " Bezimiennego" : "") + ". " + blockerText + readAloudGapCopy + warningText;
  if (source !== "active" && data.missing_audio_strrefs?.length) {
    byId("packageReadiness").textContent += " STRREF: " + data.missing_audio_strrefs.join(", ") + (data.missing_audio > 50 ? "…" : "");
  }
  updatePackageReleaseControls(data.ready);
  onProgress?.(100);
}

function renderPackageReadinessTiles(data, packageScope) {
  if (packageScope === "custom") {
    const selected = new Set(selectedPackageSections());
    const tiles = [
      ["Dialogi postaci", selected.has("characters") ? data.dialogue_unique_strrefs || data.included || 0 : "—", "sekcja " + (selected.has("characters") ? "w paczce" : "pominięta")],
      ["Odpowiedzi Bezimiennego", selected.has("nameless") ? (data.nameless_included || 0) + " / " + (data.nameless_total || 0) : "—", selected.has("nameless") ? "zatwierdzone odpowiedzi" : "sekcja pominięta"],
      ["Odczyt Sigil V2", selected.has("sigil") ? data.sigil_catalog_read_aloud || 0 : "—", selected.has("sigil") ? "zaakceptowanych nagrań" : "sekcja pominięta"],
      ["Dubbing EN2", selected.has("en2") ? data.revoiced_included || 0 : "—", selected.has("en2") ? "zatwierdzonych nagrań" : "sekcja pominięta"],
    ];
    byId("packageReadinessTiles").innerHTML = tiles.map(([label, value, detail]) =>
      `<article class="package-readiness-tile"><span class="label">${escapeHtml(String(label))}</span><strong>${escapeHtml(typeof value === "number" ? formatNumber(value) : String(value))}</strong><small>${escapeHtml(String(detail))}</small></article>`
    ).join("");
    return;
  }
  const tiles = packageScope === "sigil"
    ? [
        ["Zatwierdzony odczyt", data.sigil_catalog_read_aloud || 0, "nagrań Sigil V2"],
        ["Wpisy z tekstem", data.sigil_catalog_read_aloud_candidates || 0, "kandydatów w kategoriach"],
        ["EN2 w projekcie", data.revoiced_included || 0, "tekstów do odczytu"],
        ["Bez akceptacji", data.sigil_catalog_read_aloud_missing || 0, "wpisów bez gotowego audio"],
      ]
    : packageScope === "nameless"
      ? [["Gotowe odpowiedzi", data.nameless_included || 0, "z " + formatNumber(data.nameless_total || 0)], ["Brak audio", data.nameless_missing_audio || 0, "odpowiedzi"], ["Chronione audio", data.protected_originals || 0, "oryginalnych kwestii"], ["Zakres", "Bezimienny", "odpowiedzi gracza"]]
      : packageScope === "characters"
        ? [["Gotowe kwestie", data.included || 0, "dialogów postaci"], ["Unikalne STRREF-y", data.dialogue_unique_strrefs || 0, "w projekcie"], ["Brak audio", data.missing_audio || 0, "kwestii dialogowych"], ["Chronione audio", data.protected_originals || 0, "oryginalnych kwestii"]]
        : [["Dialogi postaci", data.dialogue_unique_strrefs ?? data.included ?? 0, "unikalne STRREF-y"], ["Odpowiedzi Bezimiennego", (data.nameless_included || 0) + " / " + (data.nameless_total || 0), "zatwierdzone odpowiedzi"], ["Odczyt Sigil V2", data.sigil_catalog_read_aloud || 0, "zaakceptowanych nagrań"], ["Teksty EN2", data.revoiced_included || 0, "dialogi i odczyt"]];
  byId("packageReadinessTiles").innerHTML = tiles.map(([label, value, detail]) =>
    `<article class="package-readiness-tile"><span class="label">${escapeHtml(String(label))}</span><strong>${escapeHtml(typeof value === "number" ? formatNumber(value) : String(value))}</strong><small>${escapeHtml(String(detail))}</small></article>`
  ).join("");
}

function syncPackageScopeTiles() {
  const scope = byId("packageScope").value;
  byId("packageScopeTiles").querySelectorAll("[data-package-scope]").forEach((tile) => {
    tile.setAttribute("aria-pressed", String(tile.dataset.packageScope === scope));
  });
}

function updatePackageReleaseControls(ready = ui.packageReady) {
  const releaseType = byId("packageReleaseType").value;
  const packageScope = byId("packageScope").value;
  const packageSections = selectedPackageSections();
  const selected = new Set(packageSections);
  const version = byId("packageVersion").value.trim();
  const baseReleaseId = byId("packageBaseRelease").value;
  const needsBaseRelease = releaseType === "update";
  const launcherRequired = packageScope === "characters";
  const sigilScope = packageScope === "sigil";
  syncPackageScopeTiles();
  if (launcherRequired) byId("packageIncludeWeiduExe").checked = true;
  byId("packageIncludeWeiduExe").disabled = launcherRequired;
  byId("packageAudioSource").disabled = sigilScope;
  byId("packageAudioSourceLabel").textContent = sigilScope ? "ŹRÓDŁO · AKTYWNE SIGIL V2" : "ŹRÓDŁO NAGRAŃ";
  byId("packageAudioSourceHint").textContent = sigilScope
    ? "Osobny mod Sigil V2 dołącza aktywne, zatwierdzone nagrania z katalogu. Wybór silnika poniżej nie zmienia tych próbek."
    : "Budowa używa aktywnego OGG, jeśli istnieje; w przeciwnym razie konwertuje wybrane źródło. Zatwierdzone nagrania EN2 oraz audio odczytu są dołączane jako osobne komponenty WeiDU.";
  const includeWeiduExe = byId("packageIncludeWeiduExe").checked;
  const includesNameless = packageScope === "full" || packageScope === "nameless" || selected.has("nameless");
  byId("packageNamelessPreview").disabled = !includesNameless;
  if (!includesNameless) byId("packageNamelessPreview").checked = false;
  byId("packageGameStrrefToggle").disabled = !includesNameless;
  if (!includesNameless) byId("packageGameStrrefToggle").checked = false;
  byId("packageReleaseType").disabled = false;
  byId("packageBaseReleaseField").hidden = !needsBaseRelease;
  const scopeHint = packageScope === "custom"
    ? "Paczka zawiera wybrane sekcje: " + packageSections.map((section) => ({ characters: "dialogi postaci", nameless: "odpowiedzi Bezimiennego", sigil: "odczyt Sigil V2", en2: "dubbing EN2" })[section]).join(", ") + ". " + (includesNameless ? "Odpowiedzi Bezimiennego zostaną dołączone." : "Odpowiedzi Bezimiennego są pominięte.")
    : packageScope === "sigil"
    ? (needsBaseRelease ? "Aktualizacja zawiera samodzielny komponent odczytu Sigil V2 z kategorii widocznych w katalogu." : "Osobny mod zawiera zatwierdzone aktywne nagrania odczytu Sigil V2: oględziny, dziennik, zadania, bestiariusz, biografie, opisy, zaklęcia i pomoc postaci.") + " Nie zawiera dialogów postaci ani odpowiedzi Bezimiennego."
    : packageScope === "nameless"
    ? (needsBaseRelease ? "Aktualizacja Bezimiennego to pełny, samodzielny instalator oparty na innym wydaniu Bezimiennego." : "Osobny mod zawiera tylko aktualne, zatwierdzone odpowiedzi Bezimiennego.") + " Może dodać opcjonalny przycisk odsłuchu w menu wyboru (wymaga zgodnego UI.MENU); nie zawiera komponentów NPC."
    : packageScope === "characters"
      ? "Osobny mod zawiera tylko kwestie postaci i zawsze dołącza launcher Rust z WeiDU. Odpowiedzi Bezimiennego nie zostaną dołączone."
    : needsBaseRelease
    ? "Aktualizacja jest pełną, samodzielną paczką. Możesz przejść bezpośrednio z wybranej wersji; wszystkie cztery komponenty i ich identyfikatory pozostają stałe."
    : "Pełne wydanie zawiera wszystkie gotowe kwestie oraz zatwierdzone, zgodne dialogi EN2. Kolejne wydania zachowują nazwę TP2 i kolejność czterech głównych komponentów; dodatkowe komponenty są dopisywane na końcu.";
  byId("packageReleaseTypeHint").textContent = scopeHint + (includeWeiduExe
    ? " Do ZIP-a zostanie dołączony graficzny instalator (launcher) z silnikiem WeiDU."
    : " ZIP nie zawiera EXE; README opisze pobranie WeiDU i instalację.");
  byId("buildPackageButton").textContent = packageScope === "custom"
    ? (needsBaseRelease ? "Buduj aktualizację wybranych sekcji" : "Buduj wybrane sekcje")
    : packageScope === "sigil"
    ? (needsBaseRelease ? "Buduj aktualizację Sigil V2" : "Buduj mod Sigil V2")
    : packageScope === "nameless"
    ? (needsBaseRelease ? (includeWeiduExe ? "Buduj aktualizację Bezimiennego" : "Buduj aktualizację Bezimiennego bez EXE") : (includeWeiduExe ? "Buduj mod Bezimiennego" : "Buduj mod Bezimiennego bez EXE"))
    : packageScope === "characters"
      ? (includeWeiduExe ? "Buduj mod postaci" : "Buduj mod postaci bez EXE")
    : !includeWeiduExe
      ? (needsBaseRelease ? "Buduj aktualizację bez EXE" : "Buduj paczkę bez EXE")
      : (needsBaseRelease ? "Buduj pełną aktualizację" : "Buduj pełny instalator");
  byId("buildPackageButton").disabled = !ready || Boolean(ui.packageJobId) || !/^\d+\.\d+\.\d+$/.test(version) || (needsBaseRelease && !baseReleaseId);
}

function nextPackageVersion(releases) {
  if (!releases.length) return "0.1.0";
  const latest = releases.reduce((current, release) => {
    const version = String(release.version || "0.0.0").split(".").map(Number);
    return version[0] > current[0] || (version[0] === current[0] && (version[1] > current[1] || (version[1] === current[1] && version[2] > current[2]))) ? version : current;
  }, [0, 0, 0]);
  const maxPart = 999999999;
  if (latest[2] < maxPart) latest[2] += 1;
  else if (latest[1] < maxPart) { latest[1] += 1; latest[2] = 0; }
  else if (latest[0] < maxPart) { latest[0] += 1; latest[1] = 0; latest[2] = 0; }
  return latest.join(".");
}

function renderPackageReleaseHistory() {
  const filter = byId("packageHistoryFilter").value;
  const releases = ui.packageReleases.filter((release) => filter === "all" || release.release_type === filter);
  byId("packageReleaseCount").textContent = formatNumber(ui.packageReleases.length) + " wydań";
  const baseSelect = byId("packageBaseRelease");
  const currentBase = baseSelect.value;
  const selectedSections = selectedPackageSections();
  const scopedReleases = ui.packageReleases.filter((release) => (release.package_scope || "full") === byId("packageScope").value
    && (byId("packageScope").value !== "custom" || JSON.stringify(release.package_sections || []) === JSON.stringify(selectedSections)));
  baseSelect.innerHTML = '<option value="">Wybierz zapisane wydanie</option>' + scopedReleases.map((release) => '<option value="' + escapeHtml(release.id) + '">' + escapeHtml(release.version) + ' · ' + (release.release_type === "update" ? "aktualizacja" : "pełne") + '</option>').join("");
  if (scopedReleases.some((release) => release.id === currentBase)) baseSelect.value = currentBase;
  if (!byId("packageVersion").dataset.touched) byId("packageVersion").value = nextPackageVersion(ui.packageReleases.filter((release) => (release.package_scope || "full") === byId("packageScope").value));
  if (!releases.length) {
    byId("packageReleaseHistory").innerHTML = '<div class="audio-library-empty">Brak zapisanych wydań w tym widoku.</div>';
    updatePackageReleaseControls();
    return;
  }
  byId("packageReleaseHistory").innerHTML = releases.map((release) => {
    const typeLabel = release.package_scope === "sigil" ? "SIGIL V2 · ODCZYT TEKSTÓW" : release.package_scope === "nameless" ? "SAM BEZIMIENNY" : release.package_scope === "characters" ? "SAME POSTACIE" : (release.release_type === "update" ? "AKTUALIZACJA · PEŁNY MOD" : "PEŁNY MOD · POSTACIE + BEZIMIENNY + SIGIL V2");
    const date = release.created_at ? new Date(release.created_at).toLocaleString(currentLocale()) : "Data nieznana";
    const downloadUrl = "/api/package/download/" + encodeURIComponent(release.archive || "");
    const archiveCheck = release.archive_check || { status: "invalid", message: "Nie sprawdzono ZIP-a." };
    const archiveIsReady = archiveCheck.status === "ok";
    const archiveStatusLabel = archiveCheck.status === "ok" ? localizedText("Pliki z manifestu obecne") : archiveCheck.message || localizedText("Nie można potwierdzić plików ZIP.");
    const downloadButton = archiveIsReady
      ? '<a class="button button-quiet" href="' + downloadUrl + '">Pobierz ZIP</a>'
      : '<button type="button" class="button button-quiet" disabled title="' + escapeHtml(archiveStatusLabel) + '">Pobierz ZIP</button>';
    const updateButton = '<button type="button" class="button button-quiet" data-package-update-from="' + escapeHtml(release.id) + '">Utwórz aktualizację</button>';
    const openFolderButton = '<button type="button" class="button button-quiet" data-package-open-folder>' + escapeHtml(localizedText("Otwórz folder moda")) + '</button>';
    const installerLabel = release.include_weidu_exe === false ? "Paczka bez EXE" : "Z graficznym instalatorem";
    const deleteButton = '<button type="button" class="button button-danger" data-package-delete-release="' + escapeHtml(release.id) + '">' + escapeHtml(localizedText("Usuń wydanie")) + '</button>';
    return '<article class="mod-release-card"><div class="mod-release-card-heading"><div><span class="label">' + typeLabel + ' · ' + installerLabel + '</span><h4>v' + escapeHtml(release.version) + '</h4></div><span class="mod-release-size">' + formatAudioSize(release.bytes || 0) + '</span></div><div class="mod-release-metadata"><span>' + escapeHtml(date) + '</span><span>' + formatNumber(release.line_count || 0) + ' kwestii</span>' + (release.base_version ? '<span>Baza: v' + escapeHtml(release.base_version) + '</span>' : '') + '</div>' + (release.notes ? '<p>' + escapeHtml(release.notes) + '</p>' : '') + '<div class="mod-release-checksum">SHA-256 · ' + escapeHtml(String(release.sha256 || "").slice(0, 16)) + '…</div><p class="mod-release-integrity" data-status="' + escapeHtml(archiveCheck.status) + '" role="status">' + escapeHtml(archiveStatusLabel) + '</p><div class="mod-release-actions">' + downloadButton + updateButton + openFolderButton + deleteButton + '</div></article>';
  }).join("");
  byId("packageReleaseHistory").querySelectorAll("[data-package-open-folder]").forEach((button) => button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const result = await api("/api/package/open-folder", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      showToast(localizedText("Otworzono folder moda:") + " " + result.path);
    } catch (error) { showToast(error.message, true); }
    finally { button.disabled = false; }
  }));
  byId("packageReleaseHistory").querySelectorAll("[data-package-delete-release]").forEach((button) => button.addEventListener("click", async () => {
    const releaseId = button.dataset.packageDeleteRelease;
    const release = ui.packageReleases.find((item) => item.id === releaseId);
    if (!release || !window.confirm(localizedText("Usunąć wydanie v") + release.version + localizedText(" wraz z archiwum ZIP?"))) return;
    button.disabled = true;
    try {
      await api("/api/package/releases/" + encodeURIComponent(releaseId), { method: "DELETE" });
      ui.packageReleases = ui.packageReleases.filter((item) => item.id !== releaseId);
      renderPackageReleaseHistory();
      showToast(localizedText("Usunięto wydanie v") + release.version + ".");
    } catch (error) {
      button.disabled = false;
      showToast(error.message, true);
    }
  }));
  byId("packageReleaseHistory").querySelectorAll("[data-package-update-from]").forEach((button) => button.addEventListener("click", () => {
    const releaseId = button.dataset.packageUpdateFrom;
    const release = ui.packageReleases.find((item) => item.id === releaseId);
    if (!release) return;
    byId("packageScope").value = release.package_scope || "full";
    setPackageSectionsForScope(byId("packageScope").value);
    if (release.package_sections?.length) {
      const restored = new Set(release.package_sections);
      byId("packageSections").querySelectorAll("[data-package-section]").forEach((input) => { input.checked = restored.has(input.dataset.packageSection); });
    }
    byId("packageReleaseType").value = "update";
    byId("packageBaseRelease").value = releaseId;
    byId("packageIncludeWeiduExe").checked = release.include_weidu_exe !== false;
    byId("packageGameStrrefToggle").checked = release.game_strref_toggle !== false;
    byId("packageVersion").value = nextPackageVersion(ui.packageReleases.filter((item) => (item.package_scope || "full") === byId("packageScope").value));
    byId("packageVersion").dataset.touched = "";
    updatePackageReleaseControls();
    void refreshPackageReadiness().catch((error) => showToast(error.message, true));
    byId("packageVersion").focus();
  }));
  updatePackageReleaseControls();
}

async function refreshPackageReleases() {
  return withListLoading(localizedText("Wczytuję historię wydań…"), () => refreshPackageReleasesData());
}

async function refreshPackageReleasesData() {
  const requestId = ++ui.packageHistoryRequestId;
  byId("packageReleaseHistory").innerHTML = '<div class="audio-library-empty">Wczytuję historię wydań…</div>';
  try {
    const data = await api("/api/package/releases");
    if (requestId !== ui.packageHistoryRequestId) return;
    ui.packageReleases = data.releases || [];
    if (!byId("packageVersion").dataset.touched) byId("packageVersion").value = nextPackageVersion(ui.packageReleases);
    renderPackageReleaseHistory();
  } catch (error) {
    if (requestId !== ui.packageHistoryRequestId) return;
    byId("packageReleaseHistory").innerHTML = '<div class="audio-library-empty">Nie udało się wczytać historii: ' + escapeHtml(error.message) + '</div>';
  }
}

function renderPackageBuildJobs() {
  const jobs = ui.packageBuildJobs;
  const openLogJobs = new Set(Array.from(byId("packageBuildJobs").querySelectorAll("details[data-package-task-log][open]"), (details) => details.dataset.packageTaskLog));
  byId("packageBuildJobCount").textContent = formatNumber(jobs.length) + " " + localizedText("nieukończonych zadań");
  if (!jobs.length) {
    byId("packageBuildJobs").innerHTML = '<div class="audio-library-empty">' + escapeHtml(localizedText("Brak aktywnych lub przerwanych kompilacji.")) + "</div>";
    return;
  }
  const stateLabels = { queued: "Oczekuje", running: "W toku", cancelling: "Anulowanie…", cancelled: "Anulowana", failed: "Nieudana" };
  const stageLabels = { queued: "Oczekuje na uruchomienie", starting: "Uruchamianie workera i wczytywanie danych", preparing: "Sprawdzanie gotowości", building: "Przygotowywanie plików", manifest: "Weryfikacja manifestu", archiving: "Archiwizowanie", verifying: "Weryfikacja paczki", publishing: "Publikowanie wydania", cancelled: "Anulowano", failed: "Błąd kompilacji" };
  byId("packageBuildJobs").innerHTML = jobs.map((job) => {
    const active = ["queued", "running", "cancelling"].includes(job.state);
    const mainProgress = Math.min(90, Math.max(0, Math.round((Number(job.completed || 0) / Math.max(1, Number(job.total || 0))) * 90)));
    const namelessProgress = Number(job.nameless_total || 0) > 0
      ? 90 + Math.round((Number(job.nameless_completed || 0) / Number(job.nameless_total)) * 2)
      : 90;
    const progress = job.state === "completed" ? 100 : job.stage === "nameless" ? Math.min(92, namelessProgress) : mainProgress;
    const date = job.queued_at ? new Date(Number(job.queued_at) * 1000).toLocaleString(currentLocale()) : localizedText("Data nieznana");
    const stage = job.state === "cancelling" ? "Anulowanie…" : job.stage === "nameless" ? "Dodaję audio Bezimiennego…" : stageLabels[job.stage] || stageLabels[job.state] || job.stage || "—";
    const namelessCount = Number(job.nameless_total || 0) > 0
      ? ` · ${escapeHtml(localizedText("Odpowiedzi Bezimiennego audio"))} ${formatNumber(job.nameless_completed || 0)} / ${formatNumber(job.nameless_total)}`
      : "";
    const detail = job.error
      ? `<p class="package-task-error">${escapeHtml(job.error)}</p>`
      : job.current?.strref
        ? `<p>${escapeHtml(localizedText("Aktualnie:"))} ${escapeHtml(job.current.group || "")} · STRREF ${escapeHtml(job.current.strref)} · ${escapeHtml(job.current.speaker || "")}</p>`
        : "";
    const events = Array.isArray(job.events) ? job.events.slice(-12) : [];
    const log = events.length
      ? `<details class="package-task-log" data-package-task-log="${escapeHtml(job.id)}" ${openLogJobs.has(job.id) ? "open" : ""}><summary>${escapeHtml(localizedText("Logi kompilacji"))} · ${formatNumber(job.event_count || events.length)}</summary><ol>${events.map((event) => `<li class="${event.level === "error" ? "is-error" : ""}"><time>${escapeHtml(event.time || "")}</time><span>${escapeHtml(localizedText(String(event.message || "")))}</span></li>`).join("")}</ol></details>`
      : "";
    const cancelButton = active
      ? `<button type="button" class="button button-quiet" data-package-cancel="${escapeHtml(job.id)}" ${job.state === "cancelling" || job.stage === "publishing" ? "disabled" : ""}>${escapeHtml(localizedText(job.stage === "publishing" ? "Publikowanie · nie można anulować" : "Anuluj kompilację"))}</button>`
      : `<button type="button" class="button button-danger" data-package-delete="${escapeHtml(job.id)}">${escapeHtml(localizedText("Usuń zadanie i pliki robocze"))}</button>`;
    const installerLabel = job.include_weidu_exe === false ? "Paczka bez EXE" : "Z graficznym instalatorem";
    return `<article class="package-task-card" data-state="${escapeHtml(job.state)}"><div class="package-task-heading"><div><strong>v${escapeHtml(job.version || "—")}</strong><span>${escapeHtml(job.release_type === "update" ? localizedText("Aktualizacja") : localizedText("Pełne wydanie"))} · ${escapeHtml(localizedText(installerLabel))}</span></div><span class="package-task-state">${escapeHtml(localizedText(stateLabels[job.state] || job.state))}</span></div><div class="package-task-meta"><span>${escapeHtml(date)}</span><span>${escapeHtml(localizedText(stage))}</span><span>${formatNumber(job.completed || 0)} / ${formatNumber(job.total || 0)} ${escapeHtml(localizedText("kwestii"))}${namelessCount}</span></div><div class="package-task-progress"><span style="width:${progress}%"></span></div>${detail}${log}<div class="package-task-actions">${cancelButton}</div></article>`;
  }).join("");
  byId("packageBuildJobs").querySelectorAll("[data-package-cancel]").forEach((button) => button.addEventListener("click", () => cancelPackageBuild(button.dataset.packageCancel)));
  byId("packageBuildJobs").querySelectorAll("[data-package-delete]").forEach((button) => button.addEventListener("click", () => deletePackageBuild(button.dataset.packageDelete)));
}

async function refreshPackageBuildJobs({ silent = false } = {}) {
  return withListLoading(localizedText("Wczytuję zadania kompilacji…"), () => refreshPackageBuildJobsData(), { silent });
}

async function refreshPackageBuildJobsData() {
  const requestId = ++ui.packageJobsRequestId;
  window.clearTimeout(ui.packageJobsRefreshTimer);
  let data;
  try {
    data = await api("/api/package/jobs");
  } catch (error) {
    if (requestId === ui.packageJobsRequestId) {
      byId("packageBuildJobCount").textContent = "—";
      byId("packageBuildJobs").innerHTML = '<div class="audio-library-empty">' + escapeHtml(localizedText("Nie udało się wczytać zadań kompilacji: ")) + escapeHtml(error.message) + "</div>";
    }
    return;
  }
  if (requestId !== ui.packageJobsRequestId) return;
  ui.packageBuildJobs = Array.isArray(data.jobs) ? data.jobs : [];
  renderPackageBuildJobs();
  if (ui.packageBuildJobs.some((job) => ["queued", "running", "cancelling"].includes(job.state))) {
    ui.packageJobsRefreshTimer = window.setTimeout(() => refreshPackageBuildJobs({ silent: true }).catch((error) => showToast(error.message, true)), 2000);
  }
}

async function cancelPackageBuild(jobId) {
  try {
    await api("/api/package/build/" + encodeURIComponent(jobId) + "/cancel", { method: "POST" });
    showToast("Przyjęto żądanie anulowania kompilacji.");
    await refreshPackageBuildJobs();
  } catch (error) { showToast(error.message, true); }
}

async function deletePackageBuild(jobId) {
  if (!window.confirm(localizedText("Usunąć zapis zadania i nieukończone pliki robocze?"))) return;
  try {
    await api("/api/package/build/" + encodeURIComponent(jobId), { method: "DELETE" });
    showToast("Usunięto zapis nieudanej kompilacji.");
    await refreshPackageBuildJobs();
  } catch (error) { showToast(error.message, true); }
}

async function initializePackageStudio() {
  await Promise.all([refreshPackageReadiness(), refreshPackageReleases(), refreshPackageBuildJobs(), refreshPackageModelVersions()]);
}

async function refreshCharacters(onProgress, { silent = false } = {}) {
  const deadline = createRequestDeadline(60_000, "Wczytywanie obsady i biblioteki głosów przekroczyło limit 60 s. Spróbuj ponownie.");
  return withListLoading(localizedText("Wczytuję obsadę postaci…"), (reportProgress) =>
    refreshCharactersData(onProgress || reportProgress, deadline.signal), { silent }).finally(() => deadline.dispose());
}

async function refreshCharactersData(onProgress, signal) {
  const roster = onProgress
    ? await apiWithProgressStream("/api/characters/roster/progress", (percent, detail) => onProgress(Math.round(percent * 0.95), detail), { signal })
    : await api("/api/characters/roster", { signal });
  ui.characters = roster.characters;
  ui.narratorReview = roster.narrator_review;
  ui.charactersLoading = false;
  ui.characterLoadError = "";
  ui.voiceProfileRequestId += 1;
  ui.voiceProfilesBySpeaker = {};
  ui.narratorProfile = null;
  ui.voiceLibraryGeneration += 1;
  ui.voiceLibraryCharacters = null;
  ui.voiceLibraryNarrator = null;
  ui.voiceLibraryLoadPromise = null;
  renderCharacters();
  loadLocalizedCharacterNames().catch((error) => showToast(error.message, true));
  const workspace = byId("sigilVoiceWorkspaceDialog");
  const profileWorkspaceVisible = Boolean(workspace?.open && !byId("voiceSettingsView").hidden);
  const libraryWorkspaceVisible = Boolean(workspace?.open && !byId("voiceLibraryView").hidden);
  if (ui.activeTab === "voices" || profileWorkspaceVisible) {
    await ensureVoiceProfile(ui.profileSpeakerId, { force: true, signal });
  }
  if (ui.activeTab === "voice-library" || libraryWorkspaceVisible) {
    const profileRefresh = ui.profileSpeakerId === "narrator"
      ? Promise.resolve()
      : ensureVoiceProfile(ui.profileSpeakerId, { force: true, signal });
    await Promise.all([
      profileRefresh,
      ensureVoiceLibraryData({ force: true, signal }),
    ]);
    if (libraryWorkspaceVisible) renderVoiceLibrary();
  }
  onProgress?.(100);
}

function loadLocalizedCharacterNames() {
  if (localizedCharacterNames !== null) {
    applyLocalizedCharacterNames();
    return Promise.resolve();
  }
  if (localizedCharacterNamesRequest) return localizedCharacterNamesRequest;
  const request = api("/api/characters/localized-names")
    .then((response) => {
      localizedCharacterNames = response.names && typeof response.names === "object" ? response.names : {};
      applyLocalizedCharacterNames();
    })
    .finally(() => {
      if (localizedCharacterNamesRequest === request) localizedCharacterNamesRequest = null;
    });
  localizedCharacterNamesRequest = request;
  return request;
}

function applyLocalizedCharacterNames() {
  if (!localizedCharacterNames || !ui.characters.length) return;
  ui.characters = ui.characters.map((character) => {
    const polishName = localizedCharacterNames[character.speaker_id];
    return polishName ? { ...character, polish_name: polishName } : character;
  });
  renderCharacters();
  if (byId("sigilVoiceOptions")) renderSigilVoiceSearchOptions();
}

function renderCharacterAudioSummary(character) {
  const saved = character.saved_audio ?? ((character.to_review || 0) + (character.approved || 0));
  const current = character.current_generated ?? character.generated ?? 0;
  const generated = character.saved_audio ?? character.generated ?? 0;
  const target = character.generation_target ?? character.total ?? 0;
  const stale = character.stale_audio ?? Math.max(0, saved - current);
  const approved = character.approved || 0;
  const approvedStale = character.approved_stale || 0;
  const staleReview = character.stale_to_review || 0;
  const allGenerated = target > 0 && generated >= target;
  const allApproved = allGenerated && approved >= target;
  const hasOnlyStale = current === 0 && saved > 0;
  const stateClass = allApproved ? " all-audio-approved" : allGenerated ? " all-audio-generated" : hasOnlyStale ? " has-stale-audio" : generated > 0 ? " has-generated-audio" : "";
  const stateTitle = allApproved || allGenerated
    ? (allApproved ? "Wszystkie kwalifikujące się kwestie (" : "Zapisano audio dla wszystkich ") + formatNumber(target) + (allApproved ? ") mają zapisane audio i są zaakceptowane." : " kwalifikujących się kwestii.") + " Zgodne z bieżącym podpisem generowania: " + formatNumber(current) + "."
    : generated > 0 ? "Zapisano audio dla " + formatNumber(generated) + " spośród " + formatNumber(target) + " kwalifikujących się kwestii. Zgodne z bieżącym podpisem generowania: " + formatNumber(current) + "."
      : hasOnlyStale ? "Zapisane audio nie odpowiada bieżącemu podpisowi generowania." : "";
  const olderApprovalNote = approvedStale > 0 ? " Zatwierdzone starsze nagrania traktujemy jako poprawne i gotowe do paczki." : "";
  const freshness = (stale > 0 ? '<span class="character-audio-freshness">Zgodne z podpisem <b>' + formatNumber(current) + '</b></span>' : "")
    + (approvedStale > 0 ? '<span class="character-audio-approved-legacy">Starsze, zatwierdzone <b>' + formatNumber(approvedStale) + '</b></span>' : "")
    + (staleReview > 0 ? '<span class="character-audio-stale-review">Starsze do odsłuchu <b>' + formatNumber(staleReview) + '</b></span>' : "");
  const counts = '<small class="character-audio-counts" aria-label="Zapisane audio: ' + formatNumber(generated) + ' spośród ' + formatNumber(target) + '. Zgodne z podpisem: ' + formatNumber(current) + '. Zaakceptowane kwestie: ' + formatNumber(approved) + '"><span>Wygenerowane <b>' + formatNumber(generated) + ' / ' + formatNumber(target) + '</b></span>' + freshness + '<span>Zaakceptowane <b>' + formatNumber(approved) + '</b></span></small>';
  return { stateClass, stateTitle: stateTitle + olderApprovalNote, counts };
}

function renderCharacterSelectionControl(character) {
  const selectable = character.package_selectable || 0;
  const selected = character.package_selected || 0;
  const selectedAll = selectable > 0 && selected >= selectable;
  const deselectOnly = selectable === 0 && (character.character_selected || 0) > 0;
  const partial = !selectedAll && !deselectOnly && selected > 0;
  const label = selectedAll || deselectOnly
    ? "Odznacz całą postać (" + formatNumber(character.character_selected || selected) + ")"
    : "Zaznacz całą postać (" + formatNumber(selectable) + ")";
  const icon = selectedAll ? "✓" : partial ? "−" : "";
  const disabled = ui.characterSelectionBusy || (selectable === 0 && !deselectOnly);
  return '<button class="character-select-toggle' + (selectedAll || deselectOnly ? " selected" : "") + '" data-select-speaker="' + escapeHtml(character.speaker_id) + '" aria-label="' + escapeHtml(label) + '" title="' + escapeHtml(label) + '" aria-pressed="' + String(selectedAll || deselectOnly) + '"' + (disabled ? " disabled" : "") + '>' + icon + '</button>';
}

function renderCharacterCard(character, profileViewActive) {
  const audio = renderCharacterAudioSummary(character);
  const audit = character.reference_review || character.voice_reference_audit || {};
  const clean = audit.status === "clean_dialogue";
  const confirmed = audit.status === "user_confirmed";
  const trimmed = audit.status === "trimmed_accepted";
  const missing = audit.status === "missing";
  const indicatorClass = missing ? "missing" : trimmed || confirmed ? "accepted" : clean ? "" : "needs-review";
  const indicatorText = clean ? "czysty dialog" : confirmed ? "potwierdzona próbka" : trimmed ? "zaakceptowany wycinek głosu" : missing ? "brak audio" : "sprawdź próbkę";
  const indicator = '<small class="reference-indicator ' + indicatorClass + '" title="' + escapeHtml(audit.message || "Brak oceny referencji") + '">' + indicatorText + '</small>';
  const active = character.speaker_id === (profileViewActive ? ui.profileSpeakerId : ui.speakerId) ? " active" : "";
  const hasPolishName = Boolean(character.polish_name && character.polish_name.toLocaleLowerCase("pl-PL") !== character.speaker_name.toLocaleLowerCase("pl-PL"));
  const polishLocale = window.StudioI18n?.locale !== "en";
  const displayName = hasPolishName && polishLocale ? character.polish_name : character.speaker_name;
  const alternateName = hasPolishName
    ? '<small class="character-localized-name">' + escapeHtml(localizedText(polishLocale ? "Nazwa z moda:" : "Polska nazwa:")) + ' ' + escapeHtml(polishLocale ? character.speaker_name : character.polish_name) + '</small>'
    : "";
  return '<div class="character-row' + active + audio.stateClass + '"><button class="character-row-main" data-speaker="' + escapeHtml(character.speaker_id) + '"' + (audio.stateTitle ? ' title="' + escapeHtml(audio.stateTitle) + '"' : "") + '><span><span class="character-name">' + escapeHtml(displayName) + '</span>' + alternateName + '<small class="character-sub">' + escapeHtml(character.group_name) + '</small>' + audio.counts + indicator + '</span><span class="character-count">' + formatNumber(character.total) + '</span></button>' + renderCharacterSelectionControl(character) + '</div>';
}

function bindCharacterMainButtons(root) {
  root.querySelectorAll("[data-speaker]").forEach((button) => button.addEventListener("click", () => {
    if (ui.activeTab === "voices" || ui.activeTab === "voice-library") {
      if (ui.profileSpeakerId !== button.dataset.speaker) resetVoiceSampleImport();
      ui.profileSpeakerId = button.dataset.speaker;
    } else { ui.speakerId = button.dataset.speaker; ui.page = 1; }
    if (ui.activeTab === "nameless") document.querySelector('[data-studio-tab="dialogues"]').click();
    renderCharacters(); renderVoiceProfile();
    if (ui.activeTab === "voices" || ui.activeTab === "voice-library") ensureVoiceProfile(ui.profileSpeakerId).catch((error) => showToast(error.message, true));
    if (ui.activeTab === "voice-library") ensureVoiceLibraryData().catch((error) => showToast(error.message, true));
    if (ui.activeTab === "dialogues") refreshDialogues().catch((error) => showToast(error.message, true));
  }));
  root.querySelectorAll("[data-narrator-profile]").forEach((button) => button.addEventListener("click", () => {
    if (ui.profileSpeakerId !== "narrator") resetVoiceSampleImport();
    ui.profileSpeakerId = "narrator";
    if (ui.activeTab !== "voices" && ui.activeTab !== "voice-library") { document.querySelector('[data-studio-tab="voices"]').click(); return; }
    renderCharacters(); renderVoiceProfile(); renderVoiceLibrary();
    ensureVoiceProfile("narrator").catch((error) => showToast(error.message, true));
  }));
  root.querySelectorAll("[data-open-nameless]").forEach((button) => button.addEventListener("click", () => {
    ui.namelessReturnTab = ui.activeTab === "nameless" ? ui.namelessReturnTab : ui.activeTab;
    activateStudioView("nameless");
  }));
}

function bindCharacterSelectionButtons(root) {
  root.querySelectorAll("[data-select-speaker]").forEach((button) => button.addEventListener("click", () => {
    if (ui.characterSelectionBusy) return;
    const character = ui.characters.find((item) => item.speaker_id === button.dataset.selectSpeaker);
    if (!character) return;
    const selectable = character.package_selectable || 0;
    const selectedAll = selectable > 0 && (character.package_selected || 0) >= selectable;
    const deselectOnly = selectable === 0 && (character.character_selected || 0) > 0;
    ui.characterSelectionBusy = true;
    byId("characterList").setAttribute("aria-busy", "true");
    renderCharacters();
    const message = (selectedAll || deselectOnly ? "Odznaczam kwestie postaci: " : "Zaznaczam kwestie postaci: ") + character.speaker_name + "…";
    updateSelection([], !(selectedAll || deselectOnly), character.speaker_id, message)
      .then(() => showToast(selectedAll || deselectOnly ? "Odznaczono kwestie postaci." : "Zaznaczono całą postać do paczki."))
      .catch((error) => showToast(error.message, true))
      .finally(() => { ui.characterSelectionBusy = false; byId("characterList").removeAttribute("aria-busy"); renderCharacters(); });
  }));
}

function appendCharacterChunk(visible, currentCount, profileViewActive) {
  const end = Math.min(currentCount + CHARACTER_ROSTER_CHUNK_SIZE, visible.length);
  const list = byId("characterList");
  const button = byId("showMoreCharacters");
  if (!button || end <= currentCount) return;
  const staging = document.createElement("div");
  staging.innerHTML = visible.slice(currentCount, end).map((character) => renderCharacterCard(character, profileViewActive)).join("");
  const lastAddedSpeaker = [...staging.querySelectorAll("[data-speaker]")].at(-1);
  bindCharacterMainButtons(staging);
  bindCharacterSelectionButtons(staging);
  const fragment = document.createDocumentFragment();
  while (staging.firstElementChild) fragment.append(staging.firstElementChild);
  button.before(fragment);
  ui.characterListLimit = end;
  if (end < visible.length) {
    button.textContent = "Pokaż kolejne " + formatNumber(Math.min(CHARACTER_ROSTER_CHUNK_SIZE, visible.length - end)) + " z " + formatNumber(visible.length);
    button.focus();
    return;
  }
  button.remove();
  lastAddedSpeaker?.focus();
}

function renderCharacters() {
  const query = ui.characterSearch.trim().toLocaleLowerCase("pl-PL");
  updateReferenceReviewFilter();
  const visible = ui.characters.filter((character) => {
    const matchesGroup = ui.groupId === "silent"
      ? character.silent_total > 0
      : !ui.groupId || character.group_id === ui.groupId;
    const matchesQuery = !query || character.speaker_name.toLocaleLowerCase("pl-PL").includes(query) || character.polish_name?.toLocaleLowerCase("pl-PL").includes(query) || character.speaker_id.includes(query);
    const matchesReferenceReview = !ui.referenceReviewOnly || requiresVoiceReferenceReview(character.reference_review);
    return matchesGroup && matchesQuery && matchesReferenceReview;
  });
  byId("rosterCount").textContent = ui.charactersLoading && !ui.characters.length ? "…" : formatNumber(visible.length);
  const narratorMatchesSearch = !query || "narrator".includes(query);
  const profileViewActive = ui.activeTab === "voices" || ui.activeTab === "voice-library";
  const narratorActive = profileViewActive && ui.profileSpeakerId === "narrator";
  const narratorNeedsReview = !ui.narratorReview || requiresVoiceReferenceReview(ui.narratorReview);
  const narratorEntry = ui.groupId !== "silent" && narratorMatchesSearch && (!ui.referenceReviewOnly || narratorNeedsReview)
    ? '<div class="roster-special-category"><span class="label">GŁOS SPECJALNY</span><button type="button" class="character-row-main roster-narrator-entry' + (narratorActive ? " active" : "") + '" data-narrator-profile aria-label="Otwórz ustawienia głosu Narratora"><span><span class="character-name">Narrator</span><small class="character-sub">Głos narracji</small></span><span class="character-count">N</span></button></div>'
    : "";
  const characterListLimit = Math.max(CHARACTER_ROSTER_CHUNK_SIZE, ui.characterListLimit || CHARACTER_ROSTER_CHUNK_SIZE);
  const renderedCharacters = visible.slice(0, characterListLimit);
  const characterEntries = visible.length
    ? renderedCharacters.map((character) => renderCharacterCard(character, profileViewActive)).join("")
    : ui.charactersLoading
      ? '<div class="loading-state">Wczytuję obsadę…</div>'
      : ui.characterLoadError
        ? '<div class="loading-state">' + escapeHtml(ui.characterLoadError) + '</div><button type="button" class="button button-quiet" id="retryCharacterRoster">Spróbuj ponownie</button>'
        : '<div class="loading-state">Nie znaleziono postaci.</div>';
  const showMoreCharacters = visible.length > renderedCharacters.length
    ? '<button type="button" class="button button-quiet roster-show-more" id="showMoreCharacters">Pokaż kolejne ' + formatNumber(Math.min(CHARACTER_ROSTER_CHUNK_SIZE, visible.length - renderedCharacters.length)) + ' z ' + formatNumber(visible.length) + '</button>'
    : "";
  const list = byId("characterList");
  list.innerHTML = narratorEntry + characterEntries + showMoreCharacters;
  byId("sigilRosterScope").textContent = ui.speakerId
    ? `Postać: ${ui.characters.find((character) => character.speaker_id === ui.speakerId)?.speaker_name || ui.speakerId}`
    : "Wszystkie postacie NPC";
  byId("showMoreCharacters")?.addEventListener("click", () => {
    appendCharacterChunk(visible, Math.max(CHARACTER_ROSTER_CHUNK_SIZE, ui.characterListLimit || CHARACTER_ROSTER_CHUNK_SIZE), profileViewActive);
  });
  byId("retryCharacterRoster")?.addEventListener("click", loadCharacterRosterInBackground);
  if ((!ui.groupId || ui.groupId === "companions") && !ui.referenceReviewOnly && (!query || "bezimienny".includes(query))) {
    byId("characterList").insertAdjacentHTML("afterbegin", '<div class="roster-special-category"><span class="label">POSTAĆ GRACZA</span><button type="button" class="character-row-main roster-narrator-entry" data-open-nameless><span class="character-name">Bezimienny</span><small class="character-sub">Odpowiedzi dialogowe</small></button></div>');
  }
  bindCharacterMainButtons(list);
  bindCharacterSelectionButtons(list);
  updateClearFiltersButton();
  byId("activeGroupLabel").textContent = ui.audioStatus === "review" ? "DO ODSŁUCHU" : ui.audioStatus === "approved" ? "ZATWIERDZONE" : groupLabel(ui.groupId);
  const character = activeCharacter();
  byId("activeTitle").textContent = character
    ? character.speaker_name
    : ui.groupId === "silent"
      ? "Kwestie oznaczone jako cisza"
      : ui.groupId
        ? ui.characters.find((item) => item.group_id === ui.groupId)?.group_name || "Kwestie"
        : "Wszystkie kwestie";
  renderCharacterSelectionButton();
  renderBulkReviewControls();
  updateFilterResetButtons();
}

function requiresVoiceReferenceReview(audit) {
  return !["clean_dialogue", "trimmed_accepted", "user_confirmed"].includes(audit?.status);
}

function updateReferenceReviewFilter() {
  const button = byId("referenceReviewFilterButton");
  const narratorNeedsReview = !ui.narratorReview || requiresVoiceReferenceReview(ui.narratorReview);
  const reviewCount = ui.characters.filter((character) => requiresVoiceReferenceReview(character.reference_review || character.voice_reference_audit)).length + Number(narratorNeedsReview);
  button.classList.toggle("active", ui.referenceReviewOnly);
  button.setAttribute("aria-pressed", String(ui.referenceReviewOnly));
  byId("referenceReviewCount").textContent = formatNumber(reviewCount);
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

const dramaReferenceFields = [
  ["pitch", "Wysokość głosu", -4, 4, 0.1, "st"],
  ["warmth", "Ciepło", -6, 6, 0.5, "dB"],
  ["brightness", "Jasność", -6, 6, 0.5, "dB"],
  ["presence", "Obecność głosu", -6, 6, 0.5, "dB"],
  ["volume", "Głośność", -12, 6, 0.5, "dB"],
  ["denoise", "Redukcja szumu", 0, 100, 1, "%"],
  ["formant", "Formanty", -3, 3, 0.1, "st"],
  ["sibilance", "Redukcja sybilantów", 0, 100, 1, "%"],
  ["compression", "Kompresja", 0, 100, 1, "%"],
  ["reverb", "Pogłos", 0, 30, 1, "%"],
  ["gate", "Bramka szumów", 0, 100, 1, "%"],
];
let dramaReferenceSpeaker = "";
let dramaReferenceUrl = "";
let dramaReferenceRequest = 0;
const dramaReferenceScheduler = DramaReferenceLive.createPreviewScheduler((signal) => {
  previewDramaReference(false, signal, true);
});
const dramaPresetSelect = byId("dramaReferencePreset");
for (const preset of DramaReferencePresets.referencePresets) {
  dramaPresetSelect.add(new Option(preset.label, preset.id));
}

function syncDramaReferencePreset() {
  const values = dramaReferenceValues();
  const match = DramaReferencePresets.referencePresets.find(preset => {
    const expected = DramaReferencePresets.referencePresetValues(preset.id);
    return Object.keys(expected).every(key => expected[key] === values[key]);
  });
  dramaPresetSelect.value = match?.id || "";
}

dramaPresetSelect.addEventListener("change", () => {
  if (!dramaPresetSelect.value) return;
  const values = DramaReferencePresets.referencePresetValues(dramaPresetSelect.value);
  for (const [key, value] of Object.entries(values)) {
    const input = byId("dramaRef-" + key);
    input.value = value;
    input.dispatchEvent(new Event("input"));
  }
});

function cancelDramaReferencePreview() {
  dramaReferenceScheduler.cancel();
  dramaReferenceRequest++;
}

function scheduleDramaReferencePreview() {
  cancelDramaReferencePreview();
  if (!byId("dramaReferenceLive").checked) return;
  byId("dramaReferenceStatus").textContent = "Aktualizuję odsłuch po zmianie ustawień…";
  dramaReferenceScheduler.schedule();
}

function dramaReferenceValues() {
  return Object.fromEntries(dramaReferenceFields.map(([key]) => [key, Number(byId("dramaRef-" + key).value)]));
}

function dramaReferenceGender() {
  return {
    source: byId("dramaReferenceSourceGender").value,
    target: byId("dramaReferenceTargetGender").value,
  };
}

function renderDramaReferenceTuning(character) {
  const panel = byId("dramaReferencePanel");
  panel.hidden = !["drama3-q3", "drama3-q4", "drama3-w4a8"].includes(ui.engineId);
  if (dramaReferenceSpeaker === character.speaker_id) return;
  dramaReferenceSpeaker = character.speaker_id;
  cancelDramaReferencePreview();
  clearDramaReferenceAudio();
  byId("dramaReferenceStatus").textContent = "";
  const settings = character.drama3_reference_tuning || {};
  const gender = character.drama3_reference_gender || {};
  byId("dramaReferenceSourceGender").value = gender.source || "unknown";
  byId("dramaReferenceTargetGender").value = gender.target || "preserve";
  byId("dramaReferenceSliders").replaceChildren(...dramaReferenceFields.map(([key, title, min, max, step, unit]) => {
    const label = document.createElement("label");
    const heading = document.createElement("span");
    const output = document.createElement("output");
    const input = document.createElement("input");
    input.type = "range";
    input.id = "dramaRef-" + key;
    Object.assign(input, {min, max, step, value: settings[key] || 0});
    heading.textContent = title;
    const update = () => { output.textContent = input.value + " " + unit; };
    input.addEventListener("input", update);
    input.addEventListener("input", syncDramaReferencePreset);
    input.addEventListener("input", scheduleDramaReferencePreview);
    update();
    heading.append(output);
    label.append(heading, input);
    return label;
  }));
  syncDramaReferencePreset();
}

function clearDramaReferenceAudio() {
  const audio = byId("dramaReferenceAudio");
  audio.onloadedmetadata = null;
  audio.pause();
  audio.removeAttribute("src");
  audio.hidden = true;
  if (dramaReferenceUrl) URL.revokeObjectURL(dramaReferenceUrl);
  dramaReferenceUrl = "";
}

async function previewDramaReference(original, signal, live = false) {
  if (!live) cancelDramaReferencePreview();
  const speaker = dramaReferenceSpeaker;
  const request = ++dramaReferenceRequest;
  const values = original
    ? {tuning: {}, gender: {source: "unknown", target: "preserve"}}
    : {tuning: dramaReferenceValues(), gender: dramaReferenceGender()};
  const status = byId("dramaReferenceStatus");
  status.textContent = "Przygotowuję odsłuch…";
  try {
    const response = await fetch("/api/voices/" + encodeURIComponent(speaker) + "/drama3-reference-tuning/preview", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(values), signal,
    });
    if (!response.ok) {
      const error = new Error((await response.json()).detail || "Nie udało się przygotować próbki.");
      error.status = response.status;
      throw error;
    }
    const blob = await response.blob();
    if (request !== dramaReferenceRequest) return;
    const previous = byId("dramaReferenceAudio");
    const playback = {time: previous.currentTime || 0, playing: previous.hidden || !previous.paused};
    clearDramaReferenceAudio();
    dramaReferenceUrl = URL.createObjectURL(blob);
    const audio = byId("dramaReferenceAudio");
    audio.src = dramaReferenceUrl;
    audio.hidden = false;
    if (live) {
      audio.onloadedmetadata = () => {
        audio.onloadedmetadata = null;
        DramaReferenceLive.restorePlayback(audio, playback);
      };
    }
    status.textContent = original ? "Oryginał" : "Próbka po zmianach";
  } catch (error) {
    if (error.status === 409 && live && byId("dramaReferenceLive").checked) {
      status.textContent = "Poprzedni odsłuch jest jeszcze przetwarzany; ponawiam najnowszy podgląd…";
      dramaReferenceScheduler.schedule(600);
      return;
    }
    if (error.name !== "AbortError" && request === dramaReferenceRequest) status.textContent = error.message;
  }
}

byId("dramaReferenceOriginal").addEventListener("click", () => previewDramaReference(true));
byId("dramaReferencePreview").addEventListener("click", () => previewDramaReference(false));
byId("dramaReferenceSourceGender").addEventListener("change", scheduleDramaReferencePreview);
byId("dramaReferenceTargetGender").addEventListener("change", scheduleDramaReferencePreview);
byId("dramaReferenceLive").addEventListener("change", () => {
  if (byId("dramaReferenceLive").checked) scheduleDramaReferencePreview();
  else {
    cancelDramaReferencePreview();
    byId("dramaReferenceStatus").textContent = "Automatyczny odsłuch wyłączony.";
  }
});
byId("dramaReferenceReset").addEventListener("click", () => {
  dramaReferenceFields.forEach(([key]) => {
    const input = byId("dramaRef-" + key);
    if (input) { input.value = 0; input.dispatchEvent(new Event("input")); }
  });
  byId("dramaReferenceStatus").textContent = "Przywrócono wartości. Zapisz, aby je zastosować.";
});
byId("dramaReferenceSave").addEventListener("click", async () => {
  const speaker = dramaReferenceSpeaker;
  try {
    const response = await fetch("/api/voices/" + encodeURIComponent(speaker) + "/drama3-reference-tuning", {
      method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(dramaReferenceValues()),
    });
    const settings = await response.json();
    if (!response.ok) throw new Error(settings.detail || "Nie udało się zapisać ustawień.");
    const character = activeVoiceProfile();
    if (character?.speaker_id === speaker) {
      character.drama3_reference_tuning = settings;
    }
    const genderResponse = await fetch("/api/voices/" + encodeURIComponent(speaker) + "/drama3-reference-gender", {
      method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(dramaReferenceGender()),
    });
    const gender = await genderResponse.json();
    if (!genderResponse.ok) throw new Error(gender.detail || "Nie udało się zapisać ustawień płci próbki.");
    if (character?.speaker_id === speaker) character.drama3_reference_gender = gender;
    byId("dramaReferenceStatus").textContent = "Zapisano ustawienia barwy postaci.";
  } catch (error) { byId("dramaReferenceStatus").textContent = error.message; }
});

function renderVoiceProfile() {
  const character = activeVoiceProfile();
  const panel = byId("voiceProfile");
  const hasProfileDetails = Boolean(character && ("reference_audit" in character || "voice_reference" in character));
  byId("voiceProfileEmpty").hidden = hasProfileDetails;
  panel.hidden = !hasProfileDetails;
  if (!hasProfileDetails) return;
  const isNarrator = character.speaker_id === "narrator";
  const profile = character.voice_reference || {};
  renderDramaReferenceTuning(character);
  const rawAudit = character.reference_audit || character.voice_reference_audit || { status: "missing", message: "Brak oceny próbki." };
  const audit = { ...rawAudit, confirmed_by_user: Boolean(profile.reference_confirmed_by_user || rawAudit.confirmed_by_user || rawAudit.status === "user_confirmed") };
  byId("voiceAvatar").textContent = isNarrator ? "N" : character.speaker_name.slice(0, 1).toLocaleUpperCase("pl-PL");
  byId("voiceName").textContent = isNarrator ? "Narrator" : character.speaker_name;
  const fromGame = profile.kind === "game_pl";
  byId("voiceSourceLabel").textContent = fromGame ? localizedText("Polski dubbing z gry") + " · " + profile.game_resref : profile.kind === "upload" ? "Własna próbka referencyjna" : profile.kind === "missing" ? "Brak próbki referencyjnej" : "Próbka z angielskiego moda";
  renderVoiceReferenceAudit(audit, isNarrator, Boolean(profile.kind && profile.kind !== "missing"));
  const optionsPanel = byId("voiceReferenceOptions");
  if (ui.referenceOptionsSpeakerId !== character.speaker_id) {
    optionsPanel.hidden = true;
    optionsPanel.replaceChildren();
  }
  byId("voiceTranscript").value = profile.transcript || "";
  renderHifiPromptSelection(character);
  byId("voicePronunciationEnabled").checked = character.pronunciation_enabled !== false;
  if (ui.pronunciationRulesSpeakerId !== character.speaker_id) refreshPronunciationRules(character.speaker_id).catch((error) => showToast(error.message, true));
  byId("referenceLanguage").value = profile.reference_language || "en";
  byId("referenceLanguage").disabled = fromGame || profile.kind === "mod";
  byId("referenceLanguage").title = fromGame ? localizedText("Polski dubbing z gry") : profile.kind === "mod" ? "Nagrania z angielskiej wersji moda mają język referencji en." : "Wybierz język, w którym nagrano próbkę referencyjną.";
  const controls = profile.controls || { mode: "controlled", accent: "polish", pitch: "natural", timbre: "", style: "", inference_steps: ui.globalInferenceSteps, cfg_value: 2, normalize: false, retry_badcase: true, retry_badcase_max_times: 3, retry_badcase_ratio_threshold: 6 };
  byId("voiceMode").value = isNarrator ? "controlled" : (controls.mode || "controlled");
  byId("voiceMode").disabled = isNarrator;
  byId("voiceAccent").value = isNarrator ? "polish" : (controls.accent || "polish");
  byId("voicePitch").value = controls.pitch || "natural";
  byId("voiceTimbre").value = controls.timbre || "";
  byId("voiceStyle").value = controls.style || "";
  byId("voiceSteps").value = controls.inference_steps ?? ui.globalInferenceSteps;
  byId("voiceCfg").value = controls.cfg_value ?? 2;
  byId("voiceNormalize").checked = controls.normalize ?? false;
  byId("voiceRetry").checked = controls.retry_badcase ?? true;
  byId("voiceRetryCount").value = controls.retry_badcase_max_times ?? 3;
  byId("voiceRetryRatio").value = controls.retry_badcase_ratio_threshold ?? 6;
  byId("reverbSteps").value = controls.reverb_steps ?? 8;
  byId("reverbSpeed").value = controls.reverb_speed ?? 1;
  byId("reverbRemasking").checked = controls.reverb_remasking ?? true;
  document.querySelectorAll(".engine-specific-control[data-engine]").forEach((control) => {
    control.hidden = control.dataset.engine !== ui.engineId;
  });
  byId("voiceMode").querySelector('[value="faithful"]').disabled = !isNarrator && !character.audio_url;
  byId("previewVoiceSample").disabled = !character.audio_url;
  byId("generateVoiceSample").disabled = !character.audio_url;
  byId("designVoiceSample").disabled = false;
  const previewSteps = Math.min(4, Number(byId("reverbSteps").value));
  byId("previewVoiceSample").textContent = ui.engineId === "reverb" ? "Szybki podgląd · " + previewSteps + (previewSteps === 1 ? " krok" : " kroki") : "Szybki podgląd · 10 kroków";
  byId("voiceReferenceHint").textContent = ui.engineId === "reverb"
    ? "Reverb wymaga dokładnej transkrypcji i języka oryginalnego nagrania. Dla najlepszych wyników użyj czystej próbki 3–10 sekund."
    : isNarrator
    ? (character.audio_url ? "Głos narratora klonuje barwę wybranego nagrania z moda. Możesz wybrać inne źródło lub wgrać własne." : "Wybierz nagranie z moda jako barwę narratora albo wgraj własny klip, najlepiej 5–30 sekund.")
      : (character.audio_url ? "Odsłuchaj referencję. Wgranie nowego pliku zastąpi źródło głosu tej postaci." : "Wybierz lub wgraj czysty klip jednej osoby jako głos referencyjny.");
  updateVoiceRangeLabels();
  updateVoiceModeForm(controls.mode || "controlled");
  if (ui.sampleSpeakerId !== character.speaker_id) {
    ui.sampleSpeakerId = character.speaker_id;
    byId("voiceSampleText").value = character.suggested_sample_text || (isNarrator ? "Witaj, wędrowcze. Sigil skrywa więcej tajemnic, niż zdołasz odkryć." : "");
    byId("voiceDesignDescription").value = "";
    byId("voiceDesignText").value = character.suggested_sample_text || (isNarrator ? "Witaj, wędrowcze. Sigil skrywa więcej tajemnic, niż zdołasz odkryć." : "");
  }
  const audio = byId("voiceAudio");
  stopVoiceTrimPreview();
  audio.preload = character.audio_url ? "metadata" : "none";
  audio.src = character.audio_url || "";
  audio.hidden = !character.audio_url;
  if (character.audio_url) audio.load();
  byId("voiceTrimPanel").hidden = fromGame || (!character.audio_url && !isNarrator);
  if (fromGame) return;
  if (ui.trimSpeakerId !== character.speaker_id) {
    ui.trimSpeakerId = character.speaker_id;
    ui.trimSourceLineId = "";
    byId("voiceTrimStart").value = "0";
    byId("voiceTrimEnd").value = "";
    byId("voiceTrimTranscript").value = ui.trimTranscriptBySource[trimTranscriptKey("")] || "";
    resizeVoiceTrimTranscript();
  byId("voiceTrimStatus").textContent = ui.engineId === "reverb" ? "Reverb najlepiej działa z czystym wycinkiem 3–10 sekund i dokładną transkrypcją." : "Zalecane dla VoxCPM2: 5–30 sekund pojedynczego głosu.";
    byId("voiceTrimSearch").value = "";
    byId("voiceTrimSource").value = "";
    loadVoiceTrimSources(character.speaker_id, false);
  }
  const trimAudio = byId("voiceTrimAudio");
  if (!ui.trimSourceLineId && character.audio_url && trimAudio.dataset.sourceUrl !== character.audio_url) {
    trimAudio.dataset.sourceUrl = character.audio_url;
    trimAudio.src = character.audio_url;
    trimAudio.load();
  }
  updateVoiceTrimDuration(audit.duration_seconds);
}

function renderHifiPromptSelection(character) {
  const select = byId("hifiPromptSample");
  const currentId = character.hifi_prompt_sample_id || "";
  const samples = (character.voice_samples || []).filter((sample) => sample.language === "pl" && sample.transcript_verified === true && (sample.transcript || sample.text));
  select.innerHTML = '<option value="">Użyj aktywnej próbki jak dotychczas</option>' + samples.map((sample) => '<option value="' + escapeHtml(sample.id) + '">' + escapeHtml(sample.name || sample.filename || "Próbka polska") + '</option>').join("");
  select.value = samples.some((sample) => sample.id === currentId) ? currentId : "";
  const selected = samples.find((sample) => sample.id === select.value);
  const audio = byId("hifiPromptAudio");
  byId("applyPolishHifiPreset").disabled = !select.value;
  audio.hidden = !selected;
  if (selected) audio.src = selected.audio_url;
}

async function applyPolishHifiPreset() {
  const character = activeVoiceProfile();
  const sampleId = byId("hifiPromptSample").value;
  if (!character || !sampleId) return;
  try {
    const result = await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        hifi_prompt_sample_id: sampleId, mode: "controlled", accent: "polish", pitch: "natural",
        timbre: "", style: "", inference_steps: 30, inference_steps_changed: true,
        cfg_value: 2, normalize: false, retry_badcase: true, retry_badcase_max_times: 3,
        retry_badcase_ratio_threshold: 6, pronunciation_enabled: byId("voicePronunciationEnabled").checked
      })
    });
    if (character.speaker_id === "narrator") ui.narratorProfile = result;
    else ui.characters = ui.characters.map((item) => item.speaker_id === character.speaker_id
      ? { ...item, voice_reference: result.voice_reference, voice_reference_audit: result.reference_audit,
          hifi_prompt_sample_id: result.hifi_prompt_sample_id, pronunciation_enabled: result.pronunciation_enabled,
          voice_samples: result.voice_samples } : item);
    if (activeVoiceProfile()?.speaker_id === character.speaker_id) renderVoiceProfile();
    showToast("Zapisano polskie Hi‑Fi dla tej postaci.");
  } catch (error) { showToast(error.message, true); }
}

async function refreshPronunciationRules(speakerId) {
  const requestId = ++ui.pronunciationRulesRequestId;
  const result = await api("/api/pronunciation-rules?speaker_id=" + encodeURIComponent(speakerId));
  if (requestId !== ui.pronunciationRulesRequestId) return;
  ui.pronunciationRulesSpeakerId = speakerId;
  ui.pronunciationRules = result.rules || [];
  const scope = byId("pronunciationScope");
  const prior = scope.value;
  scope.innerHTML = '<option value="">Cały projekt</option>' + ui.characters.map((character) => '<option value="' + escapeHtml(character.speaker_id) + '">' + escapeHtml(character.speaker_name) + '</option>').join("");
  if (ui.characters.some((character) => character.speaker_id === prior)) scope.value = prior;
  byId("pronunciationRuleList").innerHTML = ui.pronunciationRules.length
    ? ui.pronunciationRules.map((rule) => '<li><span><strong>' + escapeHtml(rule.term) + '</strong><span aria-hidden="true"> → </span>' + escapeHtml(rule.spoken_as) + '<small>' + (rule.speaker_id ? escapeHtml(ui.characters.find((character) => character.speaker_id === rule.speaker_id)?.speaker_name || "Postać") : "Cały projekt") + '</small></span><button type="button" class="button button-quiet" data-delete-pronunciation-rule="' + escapeHtml(rule.id) + '">Usuń</button></li>').join("")
    : '<li class="pronunciation-empty">Brak reguł. Dodaj zapis, który poprawi wymowę w syntezie.</li>';
  byId("pronunciationRuleList").querySelectorAll("[data-delete-pronunciation-rule]").forEach((button) => button.addEventListener("click", async () => {
    try { await api("/api/pronunciation-rules/" + encodeURIComponent(button.dataset.deletePronunciationRule), { method: "DELETE" }); await refreshPronunciationRules(speakerId); showToast("Usunięto regułę wymowy."); }
    catch (error) { showToast(error.message, true); }
  }));
}

async function addPronunciationRule() {
  const term = byId("pronunciationTerm").value.trim();
  const spokenAs = byId("pronunciationSpokenAs").value.trim();
  if (!term || !spokenAs) { showToast("Wpisz zapis źródłowy i jego wymowę.", true); return; }
  const speakerId = byId("pronunciationScope").value;
  try {
    await api("/api/pronunciation-rules", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ term, spoken_as: spokenAs, speaker_id: speakerId || null }) });
    byId("pronunciationTerm").value = ""; byId("pronunciationSpokenAs").value = "";
    await refreshPronunciationRules(activeVoiceProfile()?.speaker_id || "narrator");
    showToast("Dodano regułę. Dotyczy kolejnych syntez.");
  } catch (error) { showToast(error.message, true); }
}

async function lookupPolishLexicon() {
  const term = byId("pronunciationTerm").value.trim();
  const output = byId("polishLexiconResult");
  if (!term) { output.textContent = "Wpisz słowo w polu Zapis w tekście."; return; }
  try {
    const result = await api("/api/polish-lexicon?term=" + encodeURIComponent(term));
    output.textContent = result.pronunciations.length ? "/" + result.pronunciations.join("/ · /") + "/" : "Brak hasła w słowniku.";
  } catch (error) { output.textContent = error.message; }
}

async function previewPronunciationText() {
  const text = byId("pronunciationPreviewInput").value;
  const speakerId = activeVoiceProfile()?.speaker_id || "narrator";
  try {
    const result = await api("/api/pronunciation-preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, speaker_id: speakerId }) });
    byId("pronunciationPreviewOutput").textContent = result.speech_text || "Brak tekstu do syntezy.";
  } catch (error) { showToast(error.message, true); }
}

function renderVoiceLibrary() {
  gameVoices.updateTarget();
  const character = activeVoiceProfile();
  const libraryCharacters = voiceLibraryCharacters();
  const libraryNarrator = ui.voiceLibraryNarrator || ui.narratorProfile;
  const samples = character?.voice_samples || [];
  const globalSamples = [
    ...(libraryNarrator?.voice_samples || []).map((sample) => ({ ...sample, owner_speaker_id: "narrator", owner_speaker_name: "Narrator" })),
    ...libraryCharacters.flatMap((owner) => (owner.voice_samples || []).map((sample) => ({ ...sample, owner_speaker_id: owner.speaker_id, owner_speaker_name: owner.speaker_name }))),
  ].sort((left, right) => String(right.created_at || "").localeCompare(String(left.created_at || "")));
  const activePanel = byId("voiceLibraryActive");
  byId("voiceLibraryCount").textContent = formatNumber(samples.length) + " " + voiceSampleCountLabel(samples.length);
  byId("voiceSampleLibraryTitle").textContent = character
    ? localizedText("Próbki dla") + " " + (character.speaker_name || "Narrator")
    : localizedText("Próbki wybranej postaci");
  const referenceKind = character?.voice_reference?.kind;
  const sharedOwnerId = character?.voice_reference?.source_sample_speaker_id;
  const sharedOwnerName = sharedOwnerId === "narrator" ? "Narrator" : libraryCharacters.find((item) => item.speaker_id === sharedOwnerId)?.speaker_name;
  const referenceLabel = referenceKind === "game_pl"
    ? localizedText("Polski dubbing z gry") + " · " + character.voice_reference.game_resref
    : sharedOwnerName
    ? "Próbka z biblioteki · " + sharedOwnerName
    : character?.voice_reference?.filename
    || (character?.voice_reference?.trim_accepted_by_user ? "Zaakceptowany wycinek" : referenceKind === "upload" ? "Własny plik audio" : referenceKind === "mod" ? "Nagranie z moda" : "Brak przypisanej próbki");
  const hasSavedActiveSample = samples.some((sample) => sample.is_active);
  const activeAudio = character?.audio_url
    ? audioControl(character.audio_url, "Odsłuch aktywnej próbki używanej przez generator")
      + (!hasSavedActiveSample && referenceKind !== "game_pl" ? '<button class="button button-quiet" data-save-active-sample="' + escapeHtml(character.speaker_id) + '">' + escapeHtml(localizedText("Zapisz aktywny głos jako próbkę")) + '</button>' : "")
    : '<span class="voice-library-no-audio">Brak aktywnego nagrania referencyjnego</span>';
  activePanel.innerHTML = character
    ? '<div class="voice-library-active-copy"><span class="label">' + escapeHtml(localizedText("GŁOS UŻYWANY PRZY GENEROWANIU")) + '</span><strong>' + escapeHtml(character.speaker_name || "Narrator") + '</strong><small>' + escapeHtml(referenceLabel) + '</small></div><div class="voice-library-active-controls">' + activeAudio + '</div>'
    : '<div class="voice-profile-empty">Wybierz postać z listy albo Narratora, aby zobaczyć przypisane próbki głosu.</div>';
  byId("voiceLibraryCount").hidden = !character;
  byId("voiceSamples").hidden = !samples.length;
  byId("voiceLibraryEmpty").hidden = !character || Boolean(samples.length);
  renderVoiceSamples(samples, character?.speaker_id || "");
  const globalQuery = byId("voiceLibrarySearch").value.trim().toLocaleLowerCase(currentLocale());
  const visibleGlobalSamples = globalSamples.filter((sample) => !globalQuery
    || sample.owner_speaker_name.toLocaleLowerCase(currentLocale()).includes(globalQuery)
    || String(sample.filename || "").toLocaleLowerCase(currentLocale()).includes(globalQuery)
    || String(sample.description || "").toLocaleLowerCase(currentLocale()).includes(globalQuery)
    || String(sample.text || "").toLocaleLowerCase(currentLocale()).includes(globalQuery));
  byId("voiceSampleGlobalCount").textContent = formatNumber(visibleGlobalSamples.length) + " " + voiceSampleCountLabel(visibleGlobalSamples.length);
  byId("voiceSampleTarget").textContent = localizedText("Cel przypisania:") + " " + (character?.speaker_name || localizedText("Najpierw wybierz postać po lewej"));
  byId("voiceSamplesGlobal").hidden = !visibleGlobalSamples.length;
  byId("voiceLibraryGlobalEmpty").hidden = Boolean(visibleGlobalSamples.length);
  byId("voiceLibraryGlobalEmpty").textContent = globalQuery
    ? "Nie znaleziono próbek pasujących do wyszukiwania."
    : "Brak próbek w bibliotece projektu. Dodaj plik lub wygeneruj próbkę dla wybranej postaci.";
  renderVoiceSamples(visibleGlobalSamples, character?.speaker_id || "", { global: true, activeReference: character?.voice_reference });
  activePanel.querySelector("[data-save-active-sample]")?.addEventListener("click", (event) => saveActiveVoiceToLibrary(event.currentTarget.dataset.saveActiveSample, event.currentTarget));
  renderVoiceReferencePatterns();
  renderLocalVoiceFiles();
}

function setVoiceLibraryPanel(panelId) {
  const panels = new Set(["gameVoiceLibrary", "voicePatternLibrary", "voiceSamplesGlobalLibrary", "voiceSampleLibrary", "voiceLocalFilesLibrary"]);
  if (!panels.has(panelId)) return;
  if (panelId === "gameVoiceLibrary") gameVoices.load();
  document.querySelectorAll("[data-voice-library-panel]").forEach((button) => {
    const active = button.dataset.voiceLibraryPanel === panelId;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  panels.forEach((id) => { byId(id).hidden = id !== panelId; });
  if (panelId === "voiceLocalFilesLibrary") loadLocalVoiceFiles().catch((error) => {
    byId("voiceLocalFilesStatus").textContent = localizedText("Nie udało się wczytać plików: ") + error.message;
    showToast(error.message, true);
  });
}

function activeLocalVoiceOwners() {
  const owners = [ui.voiceLibraryNarrator || ui.narratorProfile, ...voiceLibraryCharacters()].filter(Boolean);
  const activeByFilename = new Map();
  const addActiveOwner = (filename, name) => {
    if (!filename) return;
    const key = filename.split(/[\\/]/).pop().toLocaleLowerCase("en-US");
    const next = new Set(activeByFilename.get(key) || []);
    next.add(name);
    activeByFilename.set(key, [...next]);
  };
  owners.forEach((owner) => {
    const profile = owner.voice_reference || {};
    if (profile.kind !== "upload") return;
    if (profile.source_sample_id) {
      const sourceId = profile.source_sample_speaker_id || owner.speaker_id;
      const source = sourceId === "narrator" ? (ui.voiceLibraryNarrator || ui.narratorProfile) : voiceLibraryCharacters().find((character) => character.speaker_id === sourceId);
      const sample = source?.voice_samples?.find((item) => item.id === profile.source_sample_id);
      if (sample?.source_kind === "models/voices") addActiveOwner(sample.source_filename, owner.speaker_name);
      return;
    }
    addActiveOwner(profile.filename, owner.speaker_name);
  });
  return activeByFilename;
}

function renderLocalVoiceFiles() {
  const list = byId("voiceLocalFilesList");
  if (!list) return;
  const activeFiles = activeLocalVoiceOwners();
  const hasCharacterSnapshot = Boolean(ui.voiceLibraryCharacters || ui.voiceLibraryNarrator);
  if (hasCharacterSnapshot) {
    ui.voiceLocalFiles = ui.voiceLocalFiles.map((file) => ({
      ...file,
      active_for: activeFiles.get(file.filename.toLocaleLowerCase("en-US")) || [],
    }));
  }
  const query = byId("voiceLocalFilesSearch").value.trim().toLocaleLowerCase(currentLocale());
  const owners = [...new Map(ui.voiceLocalFiles.filter((file) => file.speaker_id).map((file) => [file.speaker_id, file.speaker_name])).entries()]
    .sort((left, right) => String(left[1]).localeCompare(String(right[1]), currentLocale()));
  const ownerSelect = byId("voiceLocalFilesOwner");
  const previousOwner = ownerSelect.value;
  ownerSelect.replaceChildren(new Option(localizedText("Wszystkie postacie"), ""));
  owners.forEach(([id, name]) => ownerSelect.add(new Option(name || id, id)));
  ownerSelect.value = owners.some(([id]) => id === previousOwner) ? previousOwner : "";
  const visible = ui.voiceLocalFiles.filter((file) => (!ownerSelect.value || file.speaker_id === ownerSelect.value)
    && (!query || `${file.filename} ${file.speaker_name || ""}`.toLocaleLowerCase(currentLocale()).includes(query)));
  const knownVisible = visible.filter((file) => file.speaker_id && !file.imported);
  const selectedVisible = knownVisible.filter((file) => ui.voiceLocalFilesSelected.has(file.filename));
  byId("voiceLocalFilesCount").textContent = `${formatNumber(visible.length)} / ${formatNumber(ui.voiceLocalFiles.length)} ${localizedText("plików")}`;
  byId("voiceLocalFilesSelectionCount").textContent = `${formatNumber(ui.voiceLocalFilesSelected.size)} ${localizedText("zaznaczonych")}`;
  byId("voiceLocalFilesSelectVisible").checked = knownVisible.length > 0 && selectedVisible.length === knownVisible.length;
  byId("voiceLocalFilesSelectVisible").indeterminate = selectedVisible.length > 0 && selectedVisible.length < knownVisible.length;
  byId("voiceLocalFilesSelectVisible").disabled = ui.voiceLocalFilesBusy || knownVisible.length === 0;
  byId("voiceLocalFilesClearSelection").disabled = ui.voiceLocalFilesBusy || ui.voiceLocalFilesSelected.size === 0;
  byId("voiceLocalFilesImportSelected").disabled = ui.voiceLocalFilesBusy || ui.voiceLocalFilesSelected.size === 0;
  byId("voiceLocalFilesImportSelected").textContent = ui.voiceLocalFilesBusy
    ? localizedText("Dodawanie…")
    : `${localizedText("Dodaj zaznaczone")} (${formatNumber(ui.voiceLocalFilesSelected.size)})`;
  byId("voiceLocalFilesEmpty").hidden = visible.length > 0 || !ui.voiceLocalFilesLoaded;
  list.innerHTML = visible.map((file) => {
    const owner = file.speaker_name || localizedText("Nieustalona postać");
    const imported = file.imported;
    const selected = ui.voiceLocalFilesSelected.has(file.filename);
    const activeFor = Array.isArray(file.active_for) ? file.active_for : [];
    const displayName = file.display_name || owner;
    const status = imported
      ? `<span class="voice-local-file-status is-imported">${escapeHtml(localizedText("W bibliotece"))}</span>`
      : file.speaker_id
        ? `<span class="voice-local-file-status">${escapeHtml(localizedText("Gotowy do dodania"))}</span>`
        : `<span class="voice-local-file-status is-unassigned">${escapeHtml(localizedText("Nieznana postać · import niedostępny"))}</span>`;
    const activeBadge = activeFor.length
      ? `<span class="voice-local-file-status is-active">${escapeHtml(localizedText("Wybrany do użycia"))} · ${escapeHtml(activeFor.join(", "))}</span>`
      : "";
    const checkbox = file.speaker_id && !imported
      ? `<label class="voice-local-file-select"><input type="checkbox" data-local-voice-select="${escapeHtml(file.filename)}" ${selected ? "checked" : ""} ${ui.voiceLocalFilesBusy ? "disabled" : ""}><span>${escapeHtml(localizedText("Zaznacz"))}</span></label>`
      : "";
    const action = imported
      ? `<button type="button" class="button button-quiet" disabled>${escapeHtml(localizedText("Dodano do biblioteki"))}</button>`
      : `<button type="button" class="button button-quiet" data-local-voice-import="${escapeHtml(file.filename)}" ${!file.speaker_id || ui.voiceLocalFilesBusy ? "disabled" : ""}>${escapeHtml(localizedText("Dodaj do biblioteki"))}</button>`;
    const deleteTitle = activeFor.length ? `${localizedText("Najpierw zmień aktywny głos:")} ${activeFor.join(", ")}` : localizedText("Usuń oryginalny plik z models/voices");
    const deleteButton = `<button type="button" class="button button-quiet button-danger" data-local-voice-delete="${escapeHtml(file.filename)}" title="${escapeHtml(deleteTitle)}" ${activeFor.length || ui.voiceLocalFilesBusy ? "disabled" : ""}>${escapeHtml(localizedText("Usuń plik"))}</button>`;
    const renameButton = `<button type="button" class="button button-quiet" data-local-voice-rename="${escapeHtml(file.filename)}" ${ui.voiceLocalFilesBusy ? "disabled" : ""}>${escapeHtml(localizedText("Zmień nazwę"))}</button>`;
    return `<article class="voice-local-file-card"><div class="voice-local-file-heading"><div><strong>${escapeHtml(displayName)}</strong><small>${escapeHtml(file.filename)}</small>${displayName !== owner ? `<small>${escapeHtml(localizedText("Postać źródłowa"))}: ${escapeHtml(owner)}</small>` : ""}</div><div class="voice-local-file-meta">${activeBadge}${status}<small>${formatAudioSize(file.size_bytes)}${Number.isFinite(file.duration_seconds) ? ` · ${formatDuration(file.duration_seconds)}` : ""}</small></div></div>${audioControl(file.audio_url, `${localizedText("Odsłuch pliku głosu")} · ${displayName} · ${file.filename}`)}<div class="voice-local-file-actions">${checkbox}<div class="voice-local-file-management">${renameButton}${deleteButton}</div>${action}</div></article>`;
  }).join("");
}

async function loadLocalVoiceFiles(force = false) {
  if (ui.voiceLocalFilesLoading || (ui.voiceLocalFilesLoaded && !force)) return;
  ui.voiceLocalFilesLoading = true;
  byId("voiceLocalFilesStatus").textContent = localizedText("Wczytuję pliki WAV z models/voices…");
  try {
    const response = await api("/api/voice-library/local-files");
    ui.voiceLocalFiles = Array.isArray(response.files) ? response.files : [];
    ui.voiceLocalFilesLoaded = true;
    ui.voiceLocalFilesSelected = new Set([...ui.voiceLocalFilesSelected].filter((filename) => ui.voiceLocalFiles.some((file) => file.filename === filename && !file.imported && file.speaker_id)));
    byId("voiceLocalFilesStatus").textContent = `${localizedText("W katalogu znaleziono")} ${formatNumber(response.total || 0)} ${localizedText("plików WAV. Dodanie tworzy kopię w bibliotece próbek.")}`;
    renderLocalVoiceFiles();
  } finally {
    ui.voiceLocalFilesLoading = false;
  }
}

async function importLocalVoiceFiles(filenames) {
  const uniqueFilenames = [...new Set(filenames)].filter((filename) => ui.voiceLocalFiles.some((file) => file.filename === filename && file.speaker_id && !file.imported));
  if (!uniqueFilenames.length || ui.voiceLocalFilesBusy) return;
  ui.voiceLocalFilesBusy = true;
  renderLocalVoiceFiles();
  try {
    const response = await api("/api/voice-library/local-files/import", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ filenames: uniqueFilenames }) });
    const sampleByFilename = new Map((response.items || []).filter((item) => item.sample).map((item) => [item.filename, item]));
    const completedFilenames = new Set((response.items || []).filter((item) => item.sample || item.already_imported).map((item) => item.filename));
    ui.voiceLocalFiles = ui.voiceLocalFiles.map((file) => completedFilenames.has(file.filename) ? { ...file, imported: true } : file);
    for (const item of sampleByFilename.values()) {
      const owner = item.speaker_id === "narrator" ? ui.narratorProfile : ui.characters.find((character) => character.speaker_id === item.speaker_id);
      if (!owner) continue;
      const nextSamples = [...(owner.voice_samples || []), item.sample];
      if (item.speaker_id === "narrator") ui.narratorProfile = { ...ui.narratorProfile, voice_samples: nextSamples };
      else ui.characters = ui.characters.map((character) => character.speaker_id === item.speaker_id ? { ...character, voice_samples: nextSamples } : character);
    }
    ui.voiceLocalFilesSelected = new Set([...ui.voiceLocalFilesSelected].filter((filename) => !uniqueFilenames.includes(filename)));
    renderVoiceLibrary();
    const failed = Number(response.failed || 0);
    showToast(`${formatNumber(response.added || 0)} ${localizedText("próbek dodano do biblioteki")}${response.already_imported ? ` · ${formatNumber(response.already_imported)} ${localizedText("już dodanych")}` : ""}${failed ? ` · ${formatNumber(failed)} ${localizedText("błędów")}` : ""}`, Boolean(failed));
    if (failed) byId("voiceLocalFilesStatus").textContent = (response.items || []).filter((item) => item.error).map((item) => `${item.filename}: ${item.error}`).join(" · ");
  } catch (error) {
    showToast(error.message, true);
  } finally {
    ui.voiceLocalFilesBusy = false;
    renderLocalVoiceFiles();
  }
}

function openLocalVoiceRename(filename) {
  const file = ui.voiceLocalFiles.find((item) => item.filename === filename);
  if (!file || ui.voiceLocalFilesBusy) return;
  const dialog = byId("voiceLocalFileRenameDialog");
  dialog.dataset.filename = filename;
  byId("voiceLocalFileRenameName").value = file.display_name || file.filename.replace(/\.wav$/i, "");
  byId("voiceLocalFileRenameStatus").textContent = "Nazwa zmieni się tylko w bibliotece. Plik na dysku pozostanie bez zmian.";
  dialog.showModal();
  byId("voiceLocalFileRenameName").focus();
  byId("voiceLocalFileRenameName").select();
}

async function saveLocalVoiceRename(event) {
  event.preventDefault();
  const dialog = byId("voiceLocalFileRenameDialog");
  const filename = dialog.dataset.filename;
  const name = byId("voiceLocalFileRenameName").value.trim();
  if (!filename || !name || ui.voiceLocalFilesBusy) return;
  ui.voiceLocalFilesBusy = true;
  renderLocalVoiceFiles();
  try {
    const result = await api(`/api/voice-library/local-files/${encodeURIComponent(filename)}/name`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    });
    ui.voiceLocalFiles = ui.voiceLocalFiles.map((file) => file.filename === filename ? { ...file, display_name: result.display_name } : file);
    const updateSampleNames = (samples) => (samples || []).map((sample) => sample.source_kind === "models/voices" && sample.source_filename === filename ? { ...sample, name: result.display_name } : sample);
    ui.narratorProfile = ui.narratorProfile ? { ...ui.narratorProfile, voice_samples: updateSampleNames(ui.narratorProfile.voice_samples) } : ui.narratorProfile;
    ui.characters = ui.characters.map((character) => ({ ...character, voice_samples: updateSampleNames(character.voice_samples) }));
    dialog.close();
    renderVoiceLibrary();
    showToast("Zmieniono nazwę wyświetlaną głosu.");
  } catch (error) {
    byId("voiceLocalFileRenameStatus").textContent = error.message;
    showToast(error.message, true);
  } finally {
    ui.voiceLocalFilesBusy = false;
    renderLocalVoiceFiles();
  }
}

async function deleteLocalVoiceFile(filename) {
  const file = ui.voiceLocalFiles.find((item) => item.filename === filename);
  if (!file || ui.voiceLocalFilesBusy) return;
  const activeFor = Array.isArray(file.active_for) ? file.active_for : [];
  if (activeFor.length) {
    showToast(`${localizedText("Najpierw zmień aktywny głos:")} ${activeFor.join(", ")}`, true);
    return;
  }
  const confirmation = file.imported
    ? `${localizedText("Usunąć oryginalny plik z models/voices?")} ${localizedText("Kopia w bibliotece próbek pozostanie dostępna.")}`
    : `${localizedText("Usunąć plik głosu?")} ${file.filename}`;
  if (!window.confirm(confirmation)) return;
  ui.voiceLocalFilesBusy = true;
  renderLocalVoiceFiles();
  try {
    const result = await api(`/api/voice-library/local-files/${encodeURIComponent(filename)}`, { method: "DELETE" });
    ui.voiceLocalFiles = ui.voiceLocalFiles.filter((item) => item.filename !== filename);
    ui.voiceLocalFilesSelected = new Set([...ui.voiceLocalFilesSelected].filter((item) => item !== filename));
    const detachDeletedSource = (samples) => (samples || []).map((sample) => sample.source_kind === "models/voices" && sample.source_filename === filename ? { ...sample, source_filename: "" } : sample);
    ui.narratorProfile = ui.narratorProfile ? { ...ui.narratorProfile, voice_samples: detachDeletedSource(ui.narratorProfile.voice_samples) } : ui.narratorProfile;
    ui.characters = ui.characters.map((character) => ({ ...character, voice_samples: detachDeletedSource(character.voice_samples) }));
    byId("voiceLocalFilesStatus").textContent = `${localizedText("W katalogu znaleziono")} ${formatNumber(ui.voiceLocalFiles.length)} ${localizedText("plików WAV. Dodanie tworzy kopię w bibliotece próbek.")}`;
    renderVoiceLibrary();
    showToast(result.imported_copy_preserved ? "Usunięto plik źródłowy. Kopia biblioteczna pozostała dostępna." : "Usunięto plik głosu.");
  } catch (error) {
    showToast(error.message, true);
  } finally {
    ui.voiceLocalFilesBusy = false;
    renderLocalVoiceFiles();
  }
}

function renderVoiceReferencePatterns() {
  const search = byId("voicePatternSearch").value.trim().toLocaleLowerCase(currentLocale());
  const groupId = byId("voicePatternGroup").value;
  const sourceFilter = byId("voicePatternSource").value;
  const characterSelect = byId("voicePatternCharacterSearch");
  const selectedCharacter = characterSelect.value;
  const libraryCharacters = voiceLibraryCharacters();
  const libraryNarrator = ui.voiceLibraryNarrator || ui.narratorProfile;
  const characterOptions = [new Option(localizedText("Wszystkie postacie"), ""), new Option(localizedText("Narrator"), "narrator"), ...libraryCharacters
    .map((character) => new Option(character.speaker_name || character.speaker_id, character.speaker_id))];
  characterSelect.replaceChildren(...characterOptions);
  characterSelect.value = characterOptions.some((option) => option.value === selectedCharacter) ? selectedCharacter : "";
  const characterId = characterSelect.value;
  const patterns = [
    ...(libraryNarrator ? [{ ...libraryNarrator, speaker_id: "narrator", speaker_name: "Narrator", group_id: "", group_name: "Głos narracji", voice_reference_url: libraryNarrator.audio_url }] : []),
    ...libraryCharacters,
  ].filter((pattern) => {
    const profile = pattern.voice_reference || {};
    const audioUrl = pattern.voice_reference_url || pattern.audio_url;
    const missing = !profile.kind || profile.kind === "missing" || !audioUrl;
    const isCustom = pattern.profile_is_custom === true;
    if (groupId && pattern.group_id !== groupId) return false;
    if (characterId && pattern.speaker_id !== characterId) return false;
    if (sourceFilter === "default" && (missing || isCustom || profile.kind !== "mod")) return false;
    if (sourceFilter === "custom" && (missing || !isCustom)) return false;
    if (sourceFilter === "missing" && !missing) return false;
    if (!search) return true;
    const audit = pattern.voice_reference_audit || pattern.reference_audit || {};
    return [pattern.speaker_name, pattern.speaker_id, pattern.group_name, profile.filename, profile.transcript, audit.strref, audit.resref]
      .some((value) => String(value || "").toLocaleLowerCase(currentLocale()).includes(search));
  }).sort((left, right) => String(left.speaker_name || "").localeCompare(String(right.speaker_name || ""), currentLocale()));
  const pageSize = 24;
  const pageCount = Math.max(1, Math.ceil(patterns.length / pageSize));
  ui.voicePatternPages = pageCount;
  ui.voicePatternPage = Math.min(Math.max(1, ui.voicePatternPage), pageCount);
  const pagePatterns = patterns.slice((ui.voicePatternPage - 1) * pageSize, ui.voicePatternPage * pageSize);
  const list = byId("voiceReferencePatterns");
  byId("voicePatternCount").textContent = formatNumber(patterns.length) + " " + localizedText("wzorców");
  byId("voicePatternPageLabel").textContent = currentLocale().startsWith("en")
    ? "Page " + ui.voicePatternPage + " of " + pageCount
    : "Strona " + ui.voicePatternPage + " z " + pageCount;
  byId("voicePatternPageInput").value = String(ui.voicePatternPage);
  byId("voicePatternPageInput").max = String(pageCount);
  byId("voicePatternPrevious").disabled = ui.voicePatternPage <= 1;
  byId("voicePatternNext").disabled = ui.voicePatternPage >= pageCount;
  byId("voicePatternEmpty").hidden = patterns.length > 0;
  list.innerHTML = pagePatterns.map((pattern) => {
    const profile = pattern.voice_reference || {};
    const audit = pattern.voice_reference_audit || pattern.reference_audit || {};
    const audioUrl = pattern.voice_reference_url || pattern.audio_url;
    const missing = !profile.kind || profile.kind === "missing" || !audioUrl;
    const isCustom = pattern.profile_is_custom === true;
    const source = missing ? "Brak wzorca" : profile.kind === "game_pl" ? "Polski dubbing z gry" : isCustom ? profile.kind === "mod" ? "Niestandardowy wzorzec z moda" : "Własny plik audio" : "Domyślny wzorzec z moda";
    const sourceDetail = profile.kind === "game_pl" ? profile.game_resref : audit.strref ? "STRREF " + audit.strref + (audit.resref ? " · " + audit.resref : "") : profile.filename || localizedText(profile.reference_language === "en" ? "Wzorzec EN" : "Wzorzec audio");
    const transcript = String(profile.transcript || "").trim();
    const hasLibraryCopy = Boolean(profile.source_sample_id);
    const isCharacter = pattern.speaker_id !== "narrator";
    const resetButton = isCustom && isCharacter
      ? '<button type="button" class="button button-quiet button-danger" data-reset-voice-pattern="' + escapeHtml(pattern.speaker_id) + '">' + escapeHtml(localizedText("Przywróć domyślny")) + '</button>'
      : "";
    const saveButton = !missing && !hasLibraryCopy && profile.kind !== "game_pl"
      ? '<button type="button" class="button button-quiet" data-save-voice-pattern="' + escapeHtml(pattern.speaker_id) + '">' + escapeHtml(localizedText("Zapisz w próbkach tej postaci")) + '</button>'
      : hasLibraryCopy ? '<span class="voice-pattern-saved">' + escapeHtml(localizedText("W bibliotece próbek")) + '</span>' : "";
    return '<article class="voice-pattern-card" data-source="' + (missing ? "missing" : isCustom ? "custom" : "default") + '"><div class="voice-pattern-heading"><div><strong>' + escapeHtml(pattern.speaker_name || "—") + '</strong><span>' + escapeHtml(pattern.group_name || "Głos specjalny") + '</span></div><span class="voice-pattern-source">' + escapeHtml(localizedText(source)) + '</span></div><div class="voice-pattern-meta"><span>' + escapeHtml(sourceDetail) + '</span><span>' + escapeHtml(localizedText("Język referencji")) + ': ' + escapeHtml(profile.reference_language || "—") + '</span></div>' + (transcript ? '<p class="voice-pattern-transcript">' + escapeHtml(transcript) + '</p>' : '') + '<div class="voice-pattern-audio">' + audioControl(audioUrl, localizedText("Odsłuch wzorca głosu") + " · " + (pattern.speaker_name || "")) + '</div><div class="voice-pattern-actions"><button type="button" class="button button-quiet" data-edit-voice-pattern="' + escapeHtml(pattern.speaker_id) + '">' + escapeHtml(localizedText("Ustawienia głosu")) + '</button>' + saveButton + resetButton + '</div></article>';
  }).join("");
  list.querySelectorAll("[data-edit-voice-pattern]").forEach((button) => button.addEventListener("click", () => openVoicePatternSettings(button.dataset.editVoicePattern)));
  list.querySelectorAll("[data-save-voice-pattern]").forEach((button) => button.addEventListener("click", () => saveActiveVoiceToLibrary(button.dataset.saveVoicePattern, button)));
  list.querySelectorAll("[data-reset-voice-pattern]").forEach((button) => button.addEventListener("click", () => resetVoicePatternToDefault(button.dataset.resetVoicePattern)));
}

function openVoicePatternSettings(speakerId) {
  if (!speakerId) return;
  if (ui.profileSpeakerId !== speakerId) resetVoiceSampleImport();
  ui.profileSpeakerId = speakerId;
  document.querySelector('[data-studio-tab="voices"]').click();
}

async function resetVoicePatternToDefault(speakerId) {
  if (!speakerId || !window.confirm(localizedText("Przywrócić domyślne angielskie nagranie jako wzorzec? Ustawienia głosu i zapisane próbki pozostaną bez zmian."))) return;
  try {
    await api("/api/voices/" + encodeURIComponent(speakerId) + "/reference", { method: "DELETE" });
    await refreshAfterVoiceProfileChange();
    showToast("Przywrócono domyślne nagranie moda jako wzorzec.");
  } catch (error) {
    showToast(error.message, true);
  }
}

async function saveActiveVoiceToLibrary(speakerId, button) {
  if (!speakerId || button.disabled) return;
  button.disabled = true;
  try {
    await runWithProgress("Dodaję aktywny głos do biblioteki próbek…", async () => {
      await api("/api/voices/" + encodeURIComponent(speakerId) + "/samples/current", { method: "POST" });
      await refreshCharacters(undefined, { silent: true });
      showToast("Aktywny głos zapisano w bibliotece. Możesz teraz przełączać go z innymi próbkami.");
    });
  } catch (error) {
    showToast(error.message, true);
    button.disabled = false;
  }
}

function resetVoiceSampleImport() {
  byId("voiceSampleImportFile").value = "";
  byId("voiceSampleImportName").value = "";
  byId("voiceSampleImportName").dataset.autoName = "";
  byId("voiceSampleImportTranscript").value = "";
  byId("voiceSampleImportLanguage").value = "en";
  byId("voiceSampleImportActivate").checked = false;
  populateVoiceSampleImportSpeakers(activeVoiceProfile()?.speaker_id || "narrator");
  byId("voiceSampleImportFileName").textContent = "Nie wybrano pliku · WAV, OGG lub FLAC do 50 MB";
  byId("importVoiceSampleButton").disabled = true;
  byId("importVoiceSampleButton").title = "Wybierz plik WAV, OGG lub FLAC i podaj nazwę próbki.";
}

function populateVoiceSampleImportSpeakers(selectedSpeakerId) {
  const select = byId("voiceSampleImportSpeaker");
  const options = [new Option("Narrator", "narrator"), ...ui.characters.map((character) => new Option(character.speaker_name, character.speaker_id))];
  select.replaceChildren(...options);
  select.value = options.some((option) => option.value === selectedSpeakerId) ? selectedSpeakerId : "narrator";
}

function openVoiceSampleImportDialog() {
  resetVoiceSampleImport();
  byId("voiceSampleImportDialog").showModal();
  byId("voiceSampleImportSpeaker").focus();
}

function updateVoiceSampleImportButton() {
  const ready = Boolean(byId("voiceSampleImportFile").files[0] && byId("voiceSampleImportName").value.trim());
  byId("importVoiceSampleButton").disabled = !ready;
}

function voiceSampleCountLabel(count) {
  if (count === 1) return "próbka";
  const lastDigit = count % 10;
  const lastTwoDigits = count % 100;
  return lastDigit >= 2 && lastDigit <= 4 && (lastTwoDigits < 12 || lastTwoDigits > 14) ? "próbki" : "próbek";
}

function updateVoiceTrimDuration(durationOverride) {
  const audio = byId("voiceTrimAudio");
  const duration = Number.isFinite(durationOverride) ? durationOverride : audio.duration;
  updateVoiceTrimPlaybackProgress(duration);
  if (!Number.isFinite(duration) || duration <= 0) return;
  byId("voiceTrimDuration").textContent = "Czas nagrania: " + duration.toFixed(1) + " s";
  for (const id of ["voiceTrimStartRange", "voiceTrimEndRange"]) byId(id).max = String(duration);
  const endField = byId("voiceTrimEnd");
  endField.max = String(duration);
  if (!endField.value || Number.parseFloat(endField.value) > duration) {
    endField.value = String(Math.min(duration, 30).toFixed(1));
  }
  const startField = byId("voiceTrimStart");
  startField.max = String(Math.max(0, duration - 1));
  if (Number.parseFloat(startField.value) >= duration) startField.value = "0";
  syncTrimRanges("fields");
}

function updateVoiceTrimPlaybackProgress(durationOverride) {
  const audio = byId("voiceTrimAudio");
  const duration = Number.isFinite(durationOverride) ? durationOverride : audio.duration;
  const hasDuration = Number.isFinite(duration) && duration > 0;
  const currentTime = hasDuration && Number.isFinite(audio.currentTime)
    ? Math.min(duration, Math.max(0, audio.currentTime))
    : 0;
  const percentage = hasDuration ? (currentTime / duration) * 100 : 0;
  const progress = byId("voiceTrimPlaybackProgress");
  const progressBar = progress.parentElement.parentElement;
  progress.style.width = percentage + "%";
  progressBar.setAttribute("aria-valuenow", String(Math.round(percentage)));
  progressBar.classList.toggle("is-ready", hasDuration);
  byId("voiceTrimPlaybackTime").textContent = hasDuration
    ? currentTime.toFixed(1).replace(".", ",") + " s / " + duration.toFixed(1).replace(".", ",") + " s"
    : "— / —";
}

function syncTrimRanges(source) {
  const start = byId("voiceTrimStart");
  const end = byId("voiceTrimEnd");
  const startRange = byId("voiceTrimStartRange");
  const endRange = byId("voiceTrimEndRange");
  if (source !== "start-range") startRange.value = start.value || "0";
  if (source !== "end-range") endRange.value = end.value || endRange.max;
  const duration = Number.parseFloat(endRange.max);
  const minEnd = Math.min(duration, Number.parseFloat(startRange.value) + 1);
  const maxStart = Math.max(0, Number.parseFloat(endRange.value) - 1);
  start.max = String(maxStart);
  end.min = String(minEnd);
  if (source === "fields" && Number.parseFloat(startRange.value) > maxStart) {
    startRange.value = String(maxStart);
  }
  if (source === "fields" && Number.parseFloat(endRange.value) < minEnd) {
    endRange.value = String(minEnd);
  }
  if (source === "start-range" && Number.parseFloat(startRange.value) > maxStart) startRange.value = String(maxStart);
  if (source === "end-range" && Number.parseFloat(endRange.value) < minEnd) endRange.value = String(minEnd);
  start.value = startRange.value;
  end.value = endRange.value;
  byId("voiceTrimStartValue").textContent = Number.parseFloat(start.value).toFixed(1).replace(".", ",") + " s";
  byId("voiceTrimEndValue").textContent = Number.parseFloat(end.value).toFixed(1).replace(".", ",") + " s";
}

async function loadVoiceTrimSources(speakerId, append) {
  return withListLoading(localizedText("Wczytuję nagrania do wycięcia…"), () => loadVoiceTrimSourcesData(speakerId, append));
}

async function loadVoiceTrimSourcesData(speakerId, append) {
  const offset = append ? ui.trimSourceOffset : 0;
  const query = byId("voiceTrimSearch").value.trim();
  const requestId = ++ui.trimSourceRequestId;
  try {
    const result = await api("/api/voices/" + encodeURIComponent(speakerId) + "/reference-options?include_all=true&query=" + encodeURIComponent(query) + "&offset=" + offset + "&limit=60");
    if (activeVoiceProfile()?.speaker_id !== speakerId || requestId !== ui.trimSourceRequestId || byId("voiceTrimSearch").value.trim() !== query) return;
    ui.trimSourceItems = append ? [...ui.trimSourceItems, ...result.options] : result.options;
    ui.trimSourceOffset = offset + result.options.length;
    ui.trimSourceTotal = result.total;
    const select = byId("voiceTrimSource");
    const selected = ui.trimSourceLineId;
    select.innerHTML = '<option value="">Aktywna próbka referencyjna</option>' + ui.trimSourceItems.map((item) => {
      const duration = Number.isFinite(item.duration_seconds) ? " · " + item.duration_seconds.toFixed(1) + " s" : "";
      const sourceSpeaker = speakerId === "narrator" ? " · " + escapeHtml(item.speaker_name || "nieznana postać") : "";
      return '<option value="' + escapeHtml(item.line_id) + '">' + sourceSpeaker + 'STRREF ' + escapeHtml(String(item.strref)) + ' · ' + escapeHtml(item.resref || "bez ResRef") + duration + ' · ' + escapeHtml(item.quality.replaceAll("_", " ")) + '</option>';
    }).join("");
    if (selected && ui.trimSourceItems.some((item) => item.line_id === selected)) select.value = selected;
    else if (selected) selectVoiceTrimSource("");
    byId("voiceTrimMore").hidden = ui.trimSourceOffset >= ui.trimSourceTotal;
    byId("voiceTrimMore").textContent = "Wczytaj więcej · " + formatNumber(Math.max(0, ui.trimSourceTotal - ui.trimSourceOffset)) + " pozostało";
    byId("voiceTrimSourceQuality").textContent = formatNumber(ui.trimSourceTotal) + " nagrań źródłowych. Wyniki oznaczone jako mieszane mogą zawierać narrację.";
  } catch (error) {
    if (requestId !== ui.trimSourceRequestId || byId("voiceTrimSearch").value.trim() !== query || activeVoiceProfile()?.speaker_id !== speakerId) return;
    byId("voiceTrimSourceQuality").textContent = error.message;
  }
}

function trimTranscriptKey(lineId) {
  return lineId || (activeVoiceProfile()?.speaker_id || ui.trimSpeakerId) + ":active";
}

function resizeVoiceTrimTranscript() {
  const transcript = byId("voiceTrimTranscript");
  transcript.style.height = "auto";
  transcript.style.height = (transcript.scrollHeight + 2) + "px";
}

function stopVoiceTrimPreview() {
  ui.trimPreviewRequestId += 1;
  const audio = byId("voiceTrimAudio");
  if (ui.trimStopHandler) {
    audio.removeEventListener("timeupdate", ui.trimStopHandler);
    ui.trimStopHandler = null;
  }
  audio.pause();
}

function seekVoiceTrimAudio(audio, targetTime) {
  if (!audio.seeking && Math.abs(audio.currentTime - targetTime) < 0.03) return Promise.resolve(true);
  return new Promise((resolve) => {
    let timeoutId;
    const finish = (success) => {
      window.clearTimeout(timeoutId);
      audio.removeEventListener("seeked", onSeeked);
      audio.removeEventListener("error", onError);
      resolve(success);
    };
    const onSeeked = () => finish(!audio.seeking && Math.abs(audio.currentTime - targetTime) < 0.08);
    const onError = () => finish(false);
    audio.addEventListener("seeked", onSeeked);
    audio.addEventListener("error", onError);
    timeoutId = window.setTimeout(() => finish(false), 5000);
    try { audio.currentTime = targetTime; }
    catch { finish(false); }
  });
}

function selectVoiceTrimSource(lineId) {
  stopVoiceTrimPreview();
  const audio = byId("voiceTrimAudio");
  const option = ui.trimSourceItems.find((item) => item.line_id === lineId);
  const nextLineId = option?.line_id || "";
  const transcript = byId("voiceTrimTranscript");
  const sourceChanged = ui.trimSourceLineId !== nextLineId;
  if (sourceChanged) {
    const previousKey = trimTranscriptKey(ui.trimSourceLineId);
    ui.trimTranscriptBySource = { ...ui.trimTranscriptBySource, [previousKey]: transcript.value };
    const nextKey = trimTranscriptKey(nextLineId);
    const savedTranscript = ui.trimTranscriptBySource[nextKey];
    transcript.value = savedTranscript ?? option?.suggested_transcript ?? "";
    resizeVoiceTrimTranscript();
    if (savedTranscript === undefined && nextLineId) {
      ui.trimTranscriptBySource = { ...ui.trimTranscriptBySource, [nextLineId]: transcript.value };
    }
  }
  ui.trimSourceLineId = option?.line_id || "";
  if (!option) {
    const character = activeVoiceProfile();
    audio.dataset.sourceUrl = character?.audio_url || "";
    audio.src = character?.audio_url || "";
    byId("voiceTrimSourceQuality").textContent = "Aktywna próbka referencyjna.";
    updateVoiceTrimDuration();
    return;
  }
  audio.dataset.sourceUrl = option.audio_url;
  audio.src = option.audio_url;
  audio.load();
  const statusText = ({clean_dialogue:"Czysta wypowiedź według tekstu EN.", short_dialogue:"Krótka kwestia; odsłuchaj przed wycięciem.", mixed_dialogue:"Ta kwestia może zawierać narrację. Wybierz suwakiem tylko mowę postaci.", no_character_speech:"Tekst nie potwierdza mowy tej postaci. Sprawdź nagranie."})[option.quality] || option.quality_message;
  byId("voiceTrimSourceQuality").textContent = statusText;
  byId("voiceTrimStart").value = "0";
  byId("voiceTrimEnd").value = String(Math.min(option.duration_seconds || 10, 30).toFixed(1));
  updateVoiceTrimDuration(option.duration_seconds);
}

async function previewVoiceTrim() {
  const audio = byId("voiceTrimAudio");
  stopVoiceTrimPreview();
  const requestId = ui.trimPreviewRequestId;
  const start = Number.parseFloat(byId("voiceTrimStart").value);
  const end = Number.parseFloat(byId("voiceTrimEnd").value);
  if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end <= start) {
    byId("voiceTrimStatus").textContent = "Podaj początek i koniec fragmentu.";
    return;
  }
  if (!await waitForVoiceAudioMetadata(audio)) {
    if (requestId !== ui.trimPreviewRequestId) return;
    byId("voiceTrimStatus").textContent = "Nie udało się odczytać długości wybranego audio.";
    return;
  }
  if (requestId !== ui.trimPreviewRequestId) return;
  if (end > audio.duration) {
    byId("voiceTrimStatus").textContent = "Podaj zakres mieszczący się w długości nagrania.";
    return;
  }
  if (!await seekVoiceTrimAudio(audio, start)) {
    if (requestId !== ui.trimPreviewRequestId) return;
    byId("voiceTrimStatus").textContent = "Nie udało się ustawić początku zaznaczonego fragmentu.";
    return;
  }
  if (requestId !== ui.trimPreviewRequestId) return;
  ui.trimStopHandler = () => {
    if (audio.seeking || audio.currentTime < end) return;
    stopVoiceTrimPreview();
  };
  audio.addEventListener("timeupdate", ui.trimStopHandler);
  byId("voiceTrimStatus").textContent = "Odsłuch fragmentu " + start.toFixed(1) + "–" + end.toFixed(1) + " s.";
  try { await audio.play(); }
  catch {
    if (requestId === ui.trimPreviewRequestId) byId("voiceTrimStatus").textContent = "Nie udało się odtworzyć zaznaczonego fragmentu.";
  }
}

function waitForVoiceAudioMetadata(audio) {
  if (Number.isFinite(audio.duration) && audio.duration > 0) return Promise.resolve(true);
  return new Promise((resolve) => {
    let timeoutId;
    const finish = (loaded) => {
      window.clearTimeout(timeoutId);
      audio.removeEventListener("loadedmetadata", onLoaded);
      audio.removeEventListener("error", onError);
      resolve(loaded);
    };
    const onLoaded = () => finish(Number.isFinite(audio.duration) && audio.duration > 0);
    const onError = () => finish(false);
    audio.addEventListener("loadedmetadata", onLoaded, { once: true });
    audio.addEventListener("error", onError, { once: true });
    timeoutId = window.setTimeout(() => finish(false), 10000);
    audio.preload = "metadata";
    audio.load();
  });
}

async function saveVoiceTrim() {
  const character = activeVoiceProfile();
  if (!character) return;
  const start = Number.parseFloat(byId("voiceTrimStart").value);
  const end = Number.parseFloat(byId("voiceTrimEnd").value);
  if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end - start < 1 || end - start > 30) {
    byId("voiceTrimStatus").textContent = "Wycinek musi mieć od 1 do 30 sekund.";
    return;
  }
  const button = byId("saveVoiceTrim");
  button.disabled = true;
  button.textContent = "Zapisuję wycinek…";
  try {
    await runWithProgress("Przygotowuję i zapisuję próbkę głosu…", async () => {
      await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/trim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ start_seconds: start, end_seconds: end, source_line_id: ui.trimSourceLineId || undefined, transcript: byId("voiceTrimTranscript").value, ...voiceControlsPayload() }),
      });
      ui.referenceOptionsSpeakerId = "";
      ui.trimSourceLineId = "";
      ui.trimSpeakerId = "";
      await refreshAfterVoiceProfileChange();
      const speakerLabel = character.speaker_id === "narrator" ? "Narratora" : "postaci";
      showToast("Wycinek został zapisany i zaakceptowany jako próbka głosu " + speakerLabel + ".");
    });
  } catch (error) {
    byId("voiceTrimStatus").textContent = error.message;
    showToast(error.message, true);
  } finally {
    button.disabled = false;
      button.textContent = "Zapisz i zaakceptuj wycinek";
  }
}

function renderVoiceReferenceAudit(audit, isNarrator, isSelected) {
  const confirmedByUser = audit.confirmed_by_user || audit.status === "user_confirmed";
  const panel = byId("voiceReferenceAudit");
  panel.className = "voice-reference-audit is-" + (audit.status || "missing");
  const titles = {
    clean_dialogue: "Czysty dialog postaci · kandydat dobrej jakości",
    short_dialogue: "Krótki dialog postaci · sprawdź odsłuch",
    mixed_dialogue: "Dialog zmieszany z narracją · wymaga kontroli",
    trimmed_accepted: "Wycinek zaakceptowany jako próbka głosu",
    no_character_speech: "Nie wykryto wypowiedzi postaci · próbka niepewna",
    uploaded_unchecked: "Własna próbka · wymaga odsłuchu",
    game_pl: "Polski dubbing z gry · sprawdź odsłuch",
    narrator_mod_reference: "Głos narratora · źródło z moda",
    missing: "Brak dostępnej próbki audio",
    narrator_unassigned: "Narrator nie ma przypisanej referencji",
  };
  const auditTitle = titles[audit.status] || "Ocena próbki niedostępna";
  byId("voiceReferenceAuditTitle").textContent = isSelected
    ? confirmedByUser ? "Próbka potwierdzona po odsłuchu" : audit.status === "trimmed_accepted" ? "Wycinek zaakceptowany jako próbka głosu" : "Próbka wybrana · " + auditTitle.charAt(0).toLocaleLowerCase("pl-PL") + auditTitle.slice(1)
    : auditTitle;
  const selectionMessage = isSelected
    ? confirmedByUser
      ? "Potwierdziłeś odsłuch tej próbki. Jest aktywnym głosem tej postaci. "
      : audit.status === "trimmed_accepted"
      ? "Status próbki: zapisano i zaakceptowano jako aktywny głos. "
      : "Ta próbka jest aktywna w profilu głosu. "
    : "";
  const trimRange = Number.isFinite(audit.source_start_seconds) && Number.isFinite(audit.source_end_seconds)
    ? " · fragment " + audit.source_start_seconds.toFixed(1).replace(".", ",") + "–" + audit.source_end_seconds.toFixed(1).replace(".", ",") + " s"
    : "";
  byId("voiceReferenceAuditMessage").textContent = selectionMessage + (audit.message || "Sprawdź nagranie przed użyciem do klonowania głosu.");
  byId("voiceReferenceAuditSource").textContent = audit.strref
    ? (audit.source_speaker_name ? "Głos źródłowy: " + audit.source_speaker_name + " · " : "") + "STRREF " + audit.strref + (audit.resref ? " · " + audit.resref : "") + (Number.isFinite(audit.duration_seconds) ? " · " + audit.duration_seconds.toFixed(1) + " s" : "")
    : audit.source_strref
      ? (audit.source_speaker_name ? "Źródło: " + audit.source_speaker_name + " · " : "") + "STRREF " + audit.source_strref + (audit.source_resref ? " · " + audit.source_resref : "") + trimRange + (Number.isFinite(audit.duration_seconds) ? " · wycinek " + audit.duration_seconds.toFixed(1) + " s" : "")
      : Number.isFinite(audit.source_start_seconds) && Number.isFinite(audit.source_end_seconds)
        ? "Wycinek z aktywnej próbki · " + audit.source_start_seconds.toFixed(1).replace(".", ",") + "–" + audit.source_end_seconds.toFixed(1).replace(".", ",") + " s"
      : isSelected ? "Aktywna próbka referencyjna. Automatyczna ocena nie zastępuje odsłuchu." : "Automatyczna ocena tekstu nie zastępuje odsłuchu nagrania.";
  const confirmButton = byId("confirmVoiceReference");
  confirmButton.hidden = !isSelected || confirmedByUser || audit.status === "trimmed_accepted";
  confirmButton.disabled = Boolean(ui.jobId);
  byId("showReferenceOptions").hidden = false;
}

async function showVoiceReferenceOptions() {
  const character = activeVoiceProfile();
  if (!character) return;
  const panel = byId("voiceReferenceOptions");
  panel.hidden = false;
  ui.referenceOptionsSpeakerId = character.speaker_id;
  ui.referenceCatalogItems = [];
  ui.referenceCatalogOffset = 0;
  ui.referenceCatalogTotal = 0;
  panel.innerHTML = '<p class="voice-reference-catalog-note">' + (character.speaker_id === "narrator"
    ? "Wybierz dowolne nagranie z moda jako wzorzec barwy narratora. To audio wypowiada postać wskazana przy nagraniu; odsłuchaj je przed wyborem."
    : "Lista zawiera też nagrania mieszane i niepewne. Odsłuchaj je przed użyciem jako próbki głosu.") + '</p><div class="voice-reference-catalog-tools"><label class="search-field voice-reference-search"><span>⌕</span><input type="search" maxlength="160" data-reference-search placeholder="Szukaj po postaci, STRREF, ResRef lub tekście…" aria-label="Szukaj nagrania referencyjnego"></label><small data-reference-count></small><button type="button" class="button button-quiet" data-reference-more hidden>Wczytaj więcej</button></div><div data-reference-results class="voice-reference-results"><div class="loading-card">Wczytuję nagrania z moda…</div></div>';
  panel.oninput = (event) => {
    if (!event.target.matches("[data-reference-search]")) return;
    window.clearTimeout(ui.referenceCatalogTimer);
    panel.querySelector("[data-reference-more]").hidden = true;
    ui.referenceCatalogTimer = window.setTimeout(() => loadVoiceReferenceCatalog(character.speaker_id, false), 240);
  };
  panel.onclick = (event) => {
    const more = event.target.closest("[data-reference-more]");
    const use = event.target.closest("[data-use-reference]");
    const trim = event.target.closest("[data-trim-reference]");
    if (more) loadVoiceReferenceCatalog(character.speaker_id, true);
    if (use) setVoiceReferenceCandidate(character.speaker_id, use.dataset.useReference, use);
    if (trim) chooseVoiceReferenceForTrim(character.speaker_id, ui.referenceCatalogItems.find((option) => option.line_id === trim.dataset.trimReference));
  };
  await loadVoiceReferenceCatalog(character.speaker_id, false);
}

async function loadVoiceReferenceCatalog(speakerId, append) {
  return withListLoading(localizedText("Wczytuję nagrania z moda…"), () => loadVoiceReferenceCatalogData(speakerId, append));
}

async function loadVoiceReferenceCatalogData(speakerId, append) {
  const panel = byId("voiceReferenceOptions");
  const results = panel.querySelector("[data-reference-results]");
  const search = panel.querySelector("[data-reference-search]");
  const query = search?.value.trim() || "";
  const offset = append ? ui.referenceCatalogOffset : 0;
  const requestId = ++ui.referenceCatalogRequestId;
  if (!append) results.innerHTML = '<div class="loading-card">Wczytuję nagrania z moda…</div>';
  try {
    const url = "/api/voices/" + encodeURIComponent(speakerId) + "/reference-options?include_all=true&query=" + encodeURIComponent(query) + "&offset=" + offset + "&limit=60";
    const result = await api(url);
    if (activeVoiceProfile()?.speaker_id !== speakerId || requestId !== ui.referenceCatalogRequestId || panel.querySelector("[data-reference-search]")?.value.trim() !== query) return;
    ui.referenceCatalogItems = append ? [...ui.referenceCatalogItems, ...result.options] : result.options;
    ui.referenceCatalogOffset = offset + result.options.length;
    ui.referenceCatalogTotal = result.total;
    panel.querySelector("[data-reference-count]").textContent = formatNumber(ui.referenceCatalogItems.length) + " z " + formatNumber(ui.referenceCatalogTotal) + " nagrań";
    const more = panel.querySelector("[data-reference-more]");
    more.hidden = ui.referenceCatalogOffset >= ui.referenceCatalogTotal;
    more.textContent = "Wczytaj więcej · " + formatNumber(Math.max(0, ui.referenceCatalogTotal - ui.referenceCatalogOffset)) + " pozostało";
    if (!result.options.length && !append) {
      results.innerHTML = '<div class="loading-card">Nie znaleziono nagrań pasujących do wyszukiwania.</div>';
      return;
    }
    const narrator = speakerId === "narrator";
    const cards = result.options.map((option) => '<article class="voice-reference-option"><div><small>' + (narrator ? "GŁOS ŹRÓDŁOWY: " + escapeHtml(option.speaker_name || "nieznana postać") + " · " : "") + "STRREF " + escapeHtml(String(option.strref)) + " · " + escapeHtml(option.resref || "bez ResRef") + (Number.isFinite(option.duration_seconds) ? " · " + option.duration_seconds.toFixed(1) + " s" : "") + " · " + escapeHtml((option.quality || "nieznana jakość").replaceAll("_", " ")) + '</small><div class="voice-reference-text"><small>ORYGINAŁ · EN</small><p>' + escapeHtml(option.english_text || "—") + '</p></div><div class="voice-reference-text voice-reference-polish"><small>TŁUMACZENIE · PL</small><p' + (option.polish_text ? '' : ' class="voice-reference-missing-translation"') + '>' + escapeHtml(option.polish_text || "Brak polskiego tłumaczenia dla tej kwestii.") + '</p></div>' + audioControl(option.audio_url, "Odsłuch próbki EN " + option.strref) + '</div><div class="voice-reference-actions"><button type="button" class="button button-primary" data-trim-reference="' + escapeHtml(option.line_id) + '">Użyj do wycięcia</button><button type="button" class="button button-quiet" data-use-reference="' + escapeHtml(option.line_id) + '">' + (narrator ? "Ustaw jako głos narratora" : "Ustaw jako referencję") + '</button></div></article>').join("");
    if (append) results.insertAdjacentHTML("beforeend", cards);
    else results.innerHTML = cards;
  } catch (error) {
    if (activeVoiceProfile()?.speaker_id !== speakerId || requestId !== ui.referenceCatalogRequestId) return;
    results.innerHTML = '<div class="loading-card">' + escapeHtml(error.message) + '</div>';
  }
}

function chooseVoiceReferenceForTrim(speakerId, option) {
  if (!option || activeVoiceProfile()?.speaker_id !== speakerId) return;
  ui.trimSourceRequestId += 1;
  ui.trimSourceItems = [option, ...ui.trimSourceItems.filter((item) => item.line_id !== option.line_id)];
  const select = byId("voiceTrimSource");
  let sourceOption = [...select.options].find((item) => item.value === option.line_id);
  if (!sourceOption) {
    sourceOption = document.createElement("option");
    sourceOption.value = option.line_id;
    sourceOption.textContent = (speakerId === "narrator" ? (option.speaker_name || "nieznana postać") + " · " : "") + "STRREF " + option.strref + " · " + (option.resref || "bez ResRef") + " · " + (option.quality || "nieznana jakość").replaceAll("_", " ");
    select.append(sourceOption);
  }
  select.value = option.line_id;
  selectVoiceTrimSource(option.line_id);
  byId("voiceTrimPanel").scrollIntoView({ behavior: "smooth", block: "center" });
  byId("voiceTrimStatus").textContent = "Wybrano nagranie STRREF " + option.strref + ". Zaznacz suwakiem czysty fragment wypowiedzi.";
}

async function setVoiceReferenceCandidate(speakerId, lineId, button) {
  if (ui.referenceAssignmentBusy) return;
  ui.referenceAssignmentBusy = true;
  const originalLabel = button?.textContent || "";
  const options = byId("voiceReferenceOptions");
  const assignmentButtons = [...(options?.querySelectorAll("[data-use-reference]") || [])];
  assignmentButtons.forEach((item) => { item.disabled = true; });
  if (button) {
    button.textContent = localizedText("Ustawiam referencję…");
  }
  try {
    const updatedProfile = await api("/api/voices/" + encodeURIComponent(speakerId) + "/reference", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ line_id: lineId }) });
    if (speakerId === "narrator") {
      ui.narratorProfile = { ...ui.narratorProfile, ...updatedProfile };
    } else {
      ui.characters = ui.characters.map((character) => character.speaker_id === speakerId
        ? {
          ...character,
          voice_reference: updatedProfile.voice_reference,
          voice_reference_url: updatedProfile.audio_url,
          voice_reference_audit: updatedProfile.reference_audit,
          profile_is_custom: updatedProfile.profile_is_custom,
          voice_samples: updatedProfile.voice_samples,
          ...(updatedProfile.audio_counts || {}),
        }
        : character);
    }
    ui.referenceOptionsSpeakerId = "";
    await refreshAfterVoiceProfileChange();
    showToast(speakerId === "narrator" ? "Ustawiono nagranie jako głos narratora." : "Ustawiono odsłuchaną próbkę jako referencję postaci.");
  } catch (error) {
    showToast(error.message, true);
  } finally {
    ui.referenceAssignmentBusy = false;
    if (button?.isConnected && ui.referenceOptionsSpeakerId) {
      button.textContent = originalLabel;
      assignmentButtons.forEach((item) => { item.disabled = false; });
    }
  }
}

function updateVoiceRangeLabels() {
  byId("voiceStepsValue").textContent = byId("voiceSteps").value;
  byId("voiceCfgValue").textContent = Number(byId("voiceCfg").value).toFixed(1);
  byId("voiceRetryCountValue").textContent = byId("voiceRetryCount").value;
  byId("voiceRetryRatioValue").textContent = Number(byId("voiceRetryRatio").value).toFixed(1);
  byId("reverbStepsValue").textContent = byId("reverbSteps").value;
  byId("reverbSpeedValue").textContent = Number(byId("reverbSpeed").value).toLocaleString(currentLocale(), { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "×";
  if (ui.engineId === "reverb") {
    const steps = Math.min(4, Number(byId("reverbSteps").value));
    byId("previewVoiceSample").textContent = "Szybki podgląd · " + steps + (steps === 1 ? " krok" : " kroki");
  }
}

function updateVoiceModeForm(mode) {
  const faithful = mode === "faithful";
  const reverb = ui.engineId === "reverb";
  const narratorProfile = activeVoiceProfile()?.speaker_id === "narrator";
  byId("voiceTranscript").disabled = false;
  byId("voiceTranscript").placeholder = reverb || faithful
    ? "Wymagana dokładna transkrypcja próbki"
    : narratorProfile
    ? "Opcjonalna transkrypcja; VoxCPM2 jej tu nie używa"
    : "Opcjonalna; używana tylko w trybie wiernej referencji";
  ["voiceAccent", "voicePitch", "voiceTimbre", "voiceStyle"].forEach((id) => { byId(id).disabled = faithful; });
  byId("voiceAccent").disabled = faithful || narratorProfile;
  byId("voiceModeHint").textContent = reverb
    ? "Reverb używa transkrypcji próbki i języka oryginalnego nagrania; polski tekst przygotowuje przez Verbalis. Nie stosuje CFG, instrukcji stylu ani ponowień VoxCPM2."
    : narratorProfile
    ? "Dla Narratora wymuszony jest tryb sterowany z polską wymową. Ta sama próbka ustala barwę głosu, a instrukcja prosi model o naturalną polską artykulację bez angielskich wzorców wymowy. Transkrypcja próbki nie jest używana."
    : faithful
    ? "Tryb wierny używa audio i transkrypcji, aby odtworzyć wykonanie. Ustawienia wymowy, tonu, barwy i stylu są w nim pomijane."
    : "Tryb sterowany przekazuje samo audio referencyjne oraz instrukcję głosu; angielski tekst próbki nie kotwiczy wymowy polskiej. Akcent pozostaje zależny od wyniku modelu.";
}

function renderVoiceSamples(samples, speakerId, options = {}) {
  const global = options.global === true;
  const panel = byId(global ? "voiceSamplesGlobal" : "voiceSamples");
  const activateLabel = "Ustaw jako aktywny głos";
  panel.hidden = !samples.length;
  panel.innerHTML = samples.map((sample) => {
    const ownerSpeakerId = sample.owner_speaker_id || speakerId;
    const ownerSpeakerName = sample.owner_speaker_name || "";
    const activeForTarget = global && (
      (options.activeReference?.source_sample_speaker_id === ownerSpeakerId && options.activeReference?.source_sample_id === sample.id)
      || (ownerSpeakerId === speakerId && sample.is_active)
    );
    const sampleEngine = sample.origin === "external" ? "PLIK UŻYTKOWNIKA" : sample.origin === "active-reference" ? "AKTYWNY GŁOS" : sample.engine_id === "omnivoice" ? "OmniVoice" : sample.engine_id === "reverb" ? "Reverb-TTS" : "VoxCPM2";
    const steps = sample.engine_id === "reverb" ? Math.min(4, Number(sample.controls?.reverb_steps || 8)) : 10;
    const sampleLabel = sample.origin === "voice-design" ? "ZAPROJEKTOWANA PRÓBKA · " + sampleEngine : sample.origin === "external" ? "IMPORT AUDIO" : sample.origin === "active-reference" ? "ZAPISANY AKTYWNY GŁOS" : sample.preview ? "SZYBKI PODGLĄD · " + steps + (steps === 1 ? " KROK" : " KROKI") + " · " + sampleEngine : "POLSKA PRÓBKA · " + sampleEngine;
    const activeLabel = activeForTarget
      ? '<span class="voice-sample-active">AKTYWNY GŁOS WYBRANEJ POSTACI</span>'
      : sample.is_active ? '<span class="voice-sample-active">AKTYWNY GŁOS · ' + escapeHtml(ownerSpeakerName || "GENERATOR") + '</span>' : "";
    const activateAction = activeForTarget || (!global && sample.is_active)
      ? '<button class="button button-quiet" disabled>Używana przez generator</button>'
      : global && ownerSpeakerId !== speakerId
        ? '<button class="button button-primary" data-assign-sample="' + escapeHtml(sample.id) + '" data-sample-owner="' + escapeHtml(ownerSpeakerId) + '" data-sample-target="' + escapeHtml(speakerId) + '"' + (!speakerId ? " disabled" : "") + '>' + escapeHtml(localizedText("Ustaw głos dla:")) + ' ' + escapeHtml(speakerId ? activeVoiceProfile()?.speaker_name || "Narrator" : localizedText("wybranej postaci")) + '</button>'
        : '<button class="button button-quiet" data-activate-sample="' + escapeHtml(sample.id) + '" data-sample-speaker="' + escapeHtml(ownerSpeakerId) + '">' + activateLabel + '</button>';
    const ownerLabel = global ? '<small class="voice-sample-owner">Postać źródłowa: ' + escapeHtml(ownerSpeakerName) + '</small>' : "";
    const removeAction = global || sample.is_active ? "" : '<button class="button button-quiet button-danger" data-delete-sample="' + escapeHtml(sample.id) + '" data-sample-speaker="' + escapeHtml(speakerId) + '">Usuń próbkę</button>';
    const designDetails = sample.origin === "voice-design"
      ? '<small class="voice-design-metadata">' + escapeHtml(localizedText("Wersja modelu:")) + ' ' + escapeHtml(sample.model_version || "2.0.3") + ' · ' + escapeHtml(localizedText("Kroki:")) + ' ' + escapeHtml(String(sample.controls?.inference_steps ?? "—")) + ' · CFG ' + escapeHtml(String(sample.controls?.cfg_value ?? "—")) + '</small><label class="voice-design-transcript"><span class="label">' + escapeHtml(localizedText("TRANSKRYPCJA DLA REVERB")) + ' · ' + escapeHtml(localizedText(sample.transcript_verified ? "POTWIERDZONA" : "WYMAGA ODSŁUCHU I POTWIERDZENIA")) + '</span><textarea rows="2" maxlength="4000" data-design-transcript="' + escapeHtml(sample.id) + '" data-sample-speaker="' + escapeHtml(ownerSpeakerId) + '" placeholder="' + escapeHtml(localizedText("Sprawdź dokładne słowa słyszalne w WAV")) + '">' + escapeHtml(sample.transcript || sample.spoken_text || sample.text || "") + '</textarea><button type="button" class="button button-quiet" data-confirm-design-transcript="' + escapeHtml(sample.id) + '" data-sample-speaker="' + escapeHtml(ownerSpeakerId) + '">' + escapeHtml(localizedText(sample.transcript_verified ? "Zapisz poprawioną transkrypcję" : "Potwierdź transkrypcję")) + '</button></label>'
      : "";
    const sourceDetails = sample.source_kind === "models/voices" || sample.origin === "external"
      ? '<details class="voice-sample-source-details"><summary>' + escapeHtml(localizedText("Ustaw transkrypcję i język")) + '</summary><p>' + escapeHtml(localizedText("Wpisz dokładne słowa z nagrania. Reverb wymaga tekstu i języka próbki.")) + '</p><label><span class="label">' + escapeHtml(localizedText("TRANSKRYPCJA")) + '</span><textarea rows="2" maxlength="4000" data-local-sample-transcript="' + escapeHtml(sample.id) + '" data-sample-speaker="' + escapeHtml(ownerSpeakerId) + '" placeholder="' + escapeHtml(localizedText("Dokładne słowa wypowiedziane w próbce")) + '">' + escapeHtml(sample.text || "") + '</textarea></label><label><span class="label">' + escapeHtml(localizedText("JĘZYK NAGRANIA")) + '</span><select data-local-sample-language="' + escapeHtml(sample.id) + '" data-sample-speaker="' + escapeHtml(ownerSpeakerId) + '">' + [["en", "Angielski · en"], ["pl", "Polski · pl"], ["de", "Niemiecki · de"], ["fr", "Francuski · fr"], ["es", "Hiszpański · es"], ["it", "Włoski · it"], ["pt", "Portugalski · pt"]].map(([value, label]) => '<option value="' + value + '"' + (sample.language === value ? " selected" : "") + '>' + escapeHtml(localizedText(label)) + '</option>').join("") + '</select></label><button type="button" class="button button-quiet" data-save-local-sample="' + escapeHtml(sample.id) + '" data-sample-speaker="' + escapeHtml(ownerSpeakerId) + '">' + escapeHtml(localizedText("Zapisz transkrypcję i język")) + '</button></details>'
      : "";
    const sampleName = sample.name || (sample.filename ? sample.filename.replace(/\.[^.]+$/, "") : "Próbka głosu");
    return '<article class="voice-sample-card' + (sample.origin === "voice-design" ? ' is-designed' : '') + (activeForTarget || sample.is_active ? ' is-active' : '') + '"><div><div class="voice-sample-heading"><span class="label">' + sampleLabel + '</span><small class="voice-sample-created">' + escapeHtml(formatAudioCreatedAt(sample.created_at)) + '</small></div><strong class="voice-sample-name">' + escapeHtml(sampleName) + '</strong>' + ownerLabel + activeLabel + (sample.filename ? '<small class="voice-sample-filename">Plik: ' + escapeHtml(sample.filename) + '</small>' : "") + '<p class="voice-sample-spoken-text">' + escapeHtml(sample.text || "Brak transkrypcji — Reverb-TTS wymaga jej do generowania.") + '</p>' + (sample.origin === "voice-design" ? '<p class="voice-design-description"><strong>Opis głosu:</strong> ' + escapeHtml(sample.description || "") + '</p>' : "") + audioControl(sample.audio_url, "Odsłuch polskiej próbki głosu") + designDetails + sourceDetails + '</div><div class="voice-sample-actions">' + activateAction + removeAction + '</div></article>';
  }).join("");
  panel.querySelectorAll("[data-activate-sample]").forEach((button) => button.addEventListener("click", () => activateVoiceSample(button.dataset.activateSample, button.dataset.sampleSpeaker)));
  panel.querySelectorAll("[data-delete-sample]").forEach((button) => button.addEventListener("click", () => deleteVoiceSample(button.dataset.deleteSample, button.dataset.sampleSpeaker)));
  panel.querySelectorAll("[data-assign-sample]").forEach((button) => button.addEventListener("click", () => assignVoiceSample(button.dataset.sampleOwner, button.dataset.assignSample, button.dataset.sampleTarget)));
  panel.querySelectorAll("[data-confirm-design-transcript]").forEach((button) => button.addEventListener("click", () => confirmDesignTranscript(button.dataset.sampleSpeaker, button.dataset.confirmDesignTranscript, panel.querySelector('[data-design-transcript="' + CSS.escape(button.dataset.confirmDesignTranscript) + '"]')?.value || "")));
  panel.querySelectorAll("[data-save-local-sample]").forEach((button) => button.addEventListener("click", () => confirmDesignTranscript(button.dataset.sampleSpeaker, button.dataset.saveLocalSample, panel.querySelector('[data-local-sample-transcript="' + CSS.escape(button.dataset.saveLocalSample) + '"]')?.value || "", panel.querySelector('[data-local-sample-language="' + CSS.escape(button.dataset.saveLocalSample) + '"]')?.value || "en")));
  panel.querySelectorAll(".voice-sample-source-details").forEach(addSampleTranscriptSuggestion);
}

function addSampleTranscriptSuggestion(details) {
  const transcript = details.querySelector("[data-local-sample-transcript]");
  const language = details.querySelector("[data-local-sample-language]");
  if (!transcript || !language) return;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "button button-quiet";
  button.textContent = localizedText("Zaproponuj transkrypcję · Whisper");
  const status = document.createElement("p");
  status.setAttribute("role", "status");
  button.addEventListener("click", async () => {
    if (transcript.value.trim() && !window.confirm(localizedText("Zastąpić wpisaną transkrypcję propozycją Whispera?"))) return;
    button.disabled = true;
    transcript.disabled = true;
    language.disabled = true;
    status.textContent = localizedText("Whisper rozpoznaje nagranie lokalnie…");
    try {
      const result = await api("/api/voices/" + encodeURIComponent(transcript.dataset.sampleSpeaker) + "/samples/" + encodeURIComponent(transcript.dataset.localSampleTranscript) + "/transcript/suggest", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ language: language.value }) });
      transcript.value = result.text;
      status.textContent = localizedText("Sprawdź propozycję po odsłuchu i zapisz transkrypcję.");
    } catch (error) {
      status.textContent = error.message;
    } finally {
      button.disabled = false;
      transcript.disabled = false;
      language.disabled = false;
    }
  });
  language.closest("label").after(button, status);
}

async function confirmDesignTranscript(speakerId, sampleId, transcript, language = "") {
  if (!speakerId || !sampleId || !transcript.trim()) { showToast("Wpisz dokładną transkrypcję po odsłuchaniu próbki.", true); return; }
  try {
    await api("/api/voices/" + encodeURIComponent(speakerId) + "/samples/" + encodeURIComponent(sampleId) + "/transcript", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ transcript, ...(language ? { language } : {}) }) });
    await refreshAfterVoiceProfileChange();
    showToast("Transkrypcję próbki potwierdzono. Możesz teraz użyć jej z Reverb.");
  } catch (error) { showToast(error.message, true); }
}

async function assignVoiceSample(sourceSpeakerId, sampleId, targetSpeakerId) {
  if (!sourceSpeakerId || !sampleId || !targetSpeakerId) return;
  try {
    await runWithProgress("Przypisuję wspólną próbkę głosu…", async () => {
      await api("/api/voices/" + encodeURIComponent(targetSpeakerId) + "/samples/assign", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source_speaker_id: sourceSpeakerId, sample_id: sampleId }),
      });
      await refreshAfterVoiceProfileChange();
      showToast("Próbkę przypisano bez kopiowania pliku. Jest teraz aktywnym głosem wybranej postaci.");
    });
  } catch (error) {
    showToast(error.message, true);
  }
}

function voiceControlsPayload(inferenceStepsChanged = ui.voiceStepsChanged) {
  return {
    mode: byId("voiceMode").value,
    accent: byId("voiceAccent").value,
    pitch: byId("voicePitch").value,
    timbre: byId("voiceTimbre").value.trim(),
    style: byId("voiceStyle").value.trim(),
    inference_steps: Number.parseInt(byId("voiceSteps").value, 10),
    inference_steps_changed: inferenceStepsChanged,
    cfg_value: Number.parseFloat(byId("voiceCfg").value),
    normalize: byId("voiceNormalize").checked,
    retry_badcase: byId("voiceRetry").checked,
    retry_badcase_max_times: Number.parseInt(byId("voiceRetryCount").value, 10),
    retry_badcase_ratio_threshold: Number.parseFloat(byId("voiceRetryRatio").value),
    reverb_steps: Number.parseInt(byId("reverbSteps").value, 10),
    reverb_speed: Number.parseFloat(byId("reverbSpeed").value),
    reverb_remasking: byId("reverbRemasking").checked,
  };
}

function fastPreviewText(text) {
  if (text.length <= 240) return text;
  const fragment = text.slice(0, 240);
  const sentenceStops = Array.from(fragment.matchAll(/[.!?](?=\s|$)/g), (match) => match.index).filter((index) => index >= 120);
  if (sentenceStops.length) return fragment.slice(0, sentenceStops[sentenceStops.length - 1] + 1).trim();
  const wordBoundary = fragment.lastIndexOf(" ");
  return fragment.slice(0, wordBoundary > 0 ? wordBoundary : 240).trim() + "…";
}

async function saveVoiceSettings() {
  const character = activeVoiceProfile();
  if (!character) return;
  const inferenceStepsChanged = ui.voiceStepsChanged;
  ui.voiceStepsChanged = false;
  try {
    const payload = { ...voiceControlsPayload(inferenceStepsChanged), hifi_prompt_sample_id: byId("hifiPromptSample").value || null, pronunciation_enabled: byId("voicePronunciationEnabled").checked };
    const result = await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/settings", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    if (character.speaker_id === "narrator") ui.narratorProfile = result;
    else ui.characters = ui.characters.map((item) => item.speaker_id === character.speaker_id ? { ...item, voice_reference: result.voice_reference, voice_reference_audit: result.reference_audit, hifi_prompt_sample_id: result.hifi_prompt_sample_id, pronunciation_enabled: result.pronunciation_enabled, voice_samples: result.voice_samples } : item);
    await refreshAfterVoiceProfileChange();
    showToast("Zapisano ustawienia wymowy i głosu.");
  } catch (error) { showToast(error.message, true); }
}

async function previewDialogueSpeechText(lineId, button) {
  const panel = button.closest(".line-synthesis-tools");
  const output = panel?.querySelector("[data-tts-preview-output]");
  if (!output) return;
  const card = button.closest("[data-line], [data-sigil-line]");
  const text = card?.querySelector("[data-translation-text], [data-sigil-translation]")?.value || "";
  const line = ui.items.find((item) => item.id === lineId) || ui.sigilCatalogItems
    .flatMap((item) => item.managed_lines || []).find((item) => item.id === lineId);
  button.disabled = true;
  try {
    if (ui.engineId.startsWith("drama3-")) {
      const result = await api("/api/dialogues/" + encodeURIComponent(lineId) + "/tts-preview");
      output.textContent = (result.segments || []).map((segment, index) => `${index + 1}. ${segment.speaker_id} · ${segment.text}`).join("\n") || result.speech_text;
    } else {
      const result = await api("/api/pronunciation-preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, speaker_id: line?.speaker_id || "narrator" }) });
      output.textContent = result.speech_text || "Brak tekstu do syntezy.";
    }
    output.hidden = false;
  } catch (error) { showToast(error.message, true); }
  finally { button.disabled = false; }
}

function renderAudioCandidates(panel, candidates) {
  const list = panel.querySelector("[data-audio-candidate-list]");
  list.hidden = false;
  list.innerHTML = candidates.length ? candidates.map((candidate, index) => {
    const options = candidate.options || {};
    const stepsLabel = options.inference_timesteps === undefined ? "kroki z profilu postaci" : escapeHtml(String(options.inference_timesteps)) + " kroków";
    const settings = options.engine_id ? escapeHtml(options.engine_id + " · seed " + options.seed) : "CFG " + escapeHtml(String(options.cfg_value ?? "—")) + " · " + stepsLabel;
    return '<article class="audio-candidate-card"><div><strong>Wariant ' + (index + 1) + '</strong><small>' + settings + '</small></div><audio controls preload="none" src="' + escapeHtml(candidate.audio_url) + '" aria-label="Odsłuch wariantu ' + (index + 1) + '"></audio><button type="button" class="button button-quiet" data-promote-audio-candidate="' + escapeHtml(candidate.id) + '">Ustaw jako aktywne audio</button><button type="button" class="button button-quiet button-danger" data-delete-audio-candidate="' + escapeHtml(candidate.id) + '">Usuń wariant</button></article>';
  }).join("") : '<p class="pronunciation-empty">Nie ma jeszcze wariantów. Utwórz je, aby porównać odsłuchem.</p>';
  list.querySelectorAll(".audio-candidate-card").forEach((card, index) => {
    const provenance = candidates[index].options?.drama3_provenance;
    if (provenance) {
      const details = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = "Dane pilotażu · " + provenance.elapsed_seconds + " s";
      const report = document.createElement("pre");
      report.textContent = JSON.stringify(provenance, null, 2);
      details.append(summary, report);
      card.append(details);
    }
    const check = document.createElement("button");
    check.type = "button";
    check.className = "button button-quiet";
    check.textContent = "Sprawdź wymowę · Whisper";
    check.addEventListener("click", async () => {
      check.disabled = true;
      try {
        const result = await api(`/api/dialogues/${encodeURIComponent(panel.dataset.lineId)}/audio-candidates/${encodeURIComponent(candidates[index].id)}/quality`, { method: "POST" });
        const report = document.createElement("p");
        report.textContent = `Whisper: ${result.recognized_text} · WER ${Math.round(result.comparison.wer * 100)}%. Oceń akcent i emocje odsłuchem.`;
        card.append(report);
      } catch (error) { showToast(error.message, true); }
      finally { check.disabled = false; }
    });
    card.append(check);
  });
  list.querySelectorAll("[data-promote-audio-candidate]").forEach((button) => button.addEventListener("click", async () => {
    if (!window.confirm("Ustawić ten wariant jako aktywne audio? Poprzednie nagranie zostanie zachowane, a nowe będzie wymagało odsłuchu i zatwierdzenia.")) return;
    button.disabled = true;
    try {
      await api("/api/dialogues/" + encodeURIComponent(panel.dataset.lineId) + "/audio-candidates/" + encodeURIComponent(button.dataset.promoteAudioCandidate) + "/promote", { method: "POST" });
      const refreshes = [refreshSummary(), refreshCharacters(), refreshPackageReadiness()];
      if (panel.closest("#sigilCatalogList")) refreshes.push(loadSigilCatalog());
      else refreshes.push(refreshDialogues());
      const results = await Promise.allSettled(refreshes);
      const failedRefresh = results.find((result) => result.status === "rejected");
      const refreshError = failedRefresh ? (failedRefresh.reason?.message || String(failedRefresh.reason)) : "";
      const status = refreshError
        ? "Ustawiono wariant. Poprzednie audio zachowano, nowe wymaga zatwierdzenia. Nie udało się odświeżyć wszystkich liczników: " + refreshError
        : "Ustawiono wariant. Poprzednie audio zachowano, nowe wymaga zatwierdzenia.";
      showToast(status, Boolean(refreshError));
    } catch (error) { showToast(error.message, true); button.disabled = false; }
  }));
  list.querySelectorAll("[data-delete-audio-candidate]").forEach((button) => button.addEventListener("click", async () => {
    try {
      await api("/api/dialogues/" + encodeURIComponent(panel.dataset.lineId) + "/audio-candidates/" + encodeURIComponent(button.dataset.deleteAudioCandidate), { method: "DELETE" });
      const result = await api("/api/dialogues/" + encodeURIComponent(panel.dataset.lineId) + "/audio-candidates");
      renderAudioCandidates(panel, result.candidates || []);
      showToast("Usunięto porównawczy wariant audio.");
    } catch (error) { showToast(error.message, true); }
  }));
}

async function createAudioComparison(lineId, button) {
  const panel = button.closest(".line-synthesis-tools");
  const list = panel?.querySelector("[data-audio-candidate-list]");
  if (!panel || !list) return;
  const line = ui.items.find((item) => item.id === lineId) || ui.sigilCatalogItems
    .flatMap((item) => item.managed_lines || []).find((item) => item.id === lineId);
  const draftText = panel.closest("[data-line], [data-sigil-line]")
    ?.querySelector("[data-translation-text], [data-sigil-translation]")?.value || "";
  if (line && draftText !== (line.polish_text || "")) { showToast("Zapisz polski tekst przed porównaniem wariantów.", true); return; }
  button.disabled = true;
  button.textContent = "Generuję warianty…";
  const isDrama = ui.engineId.startsWith("drama3-");
  const cancel = isDrama ? document.createElement("button") : null;
  if (cancel) {
    cancel.type = "button";
    cancel.className = "button button-quiet";
    cancel.textContent = "Anuluj pilotaż";
    button.after(cancel);
    cancel.addEventListener("click", async () => {
      cancel.disabled = true;
      try { await api("/api/drama3/pilot/cancel", { method: "POST" }); }
      catch (error) { showToast(error.message, true); cancel.disabled = false; }
    });
  }
  try {
    const generate = async () => {
      const result = await api("/api/dialogues/" + encodeURIComponent(lineId) + "/audio-candidates", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(ui.engineId.startsWith("drama3-") ? { seeds: [123, 456, 789] } : { variants: [1.5, 2.0, 2.5].map((cfg_value) => ({ cfg_value })) }),
      });
      renderAudioCandidates(panel, result.candidates || []);
      const details = panel.querySelector("[data-audio-candidate-details]");
      details.dataset.loaded = "true";
      list.hidden = false;
      details.open = true;
    };
    if (isDrama) await generate();
    else await runWithProgress("Generuję trzy warianty audio do porównania…", generate);
  } catch (error) { showToast(error.message, true); }
  finally { cancel?.remove(); button.disabled = false; button.textContent = "Porównaj warianty audio"; }
}

async function generateVoiceSample(preview = false) {
  const character = activeVoiceProfile();
  const enteredText = byId("voiceSampleText").value.trim();
  const text = preview ? fastPreviewText(enteredText) : enteredText;
  if (!character || !text) { showToast("Wpisz polski tekst próbki.", true); return; }
  const button = byId(preview ? "previewVoiceSample" : "generateVoiceSample");
  const originalLabel = button.textContent;
  const buttons = [byId("previewVoiceSample"), byId("generateVoiceSample")];
  buttons.forEach((item) => { item.disabled = true; });
  button.textContent = preview ? "Tworzę szybki podgląd…" : "Generuję pełną próbkę…";
  try {
    await runWithProgress(preview ? "Generuję szybki podgląd próbki…" : "Generuję pełną próbkę głosu…", async () => {
      await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/samples", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, preview, ...voiceControlsPayload() }) });
      await refreshCharacters(undefined, { silent: true });
      showToast((preview ? "Szybki podgląd" : "Próbka jakościowa") + " gotowa. Odsłuchaj ją i w razie potrzeby ustaw jako próbkę postaci.");
    });
  } catch (error) { showToast(error.message, true); }
  finally { buttons.forEach((item) => { item.disabled = !character.audio_url; }); button.textContent = originalLabel; }
}

async function designVoiceSample() {
  const character = activeVoiceProfile();
  const description = byId("voiceDesignDescription").value.trim();
  const text = byId("voiceDesignText").value.trim();
  if (!character) { showToast("Wybierz postać lub Narratora przed projektowaniem głosu.", true); return; }
  if (!description || !text) { showToast("Wpisz angielski opis głosu i polski tekst próbki.", true); return; }
  const button = byId("designVoiceSample");
  const originalLabel = button.textContent;
  button.disabled = true;
  button.textContent = "Projektuję próbkę…";
  const status = byId("voiceDesignProgress");
  status.hidden = false;
  const designEngine = ui.engineId === "omnivoice" ? "OmniVoice" : "VoxCPM2";
  status.textContent = "Przygotowuję " + designEngine + ". Po utworzeniu próbki przywrócę poprzedni stan silnika.";
  let polling = true;
  let progressRequestActive = false;
  const pollDesignProgress = async () => {
    if (!polling || progressRequestActive) return;
    progressRequestActive = true;
    try {
      const progress = await api("/api/voice-design/status");
      if (polling && progress.active && progress.message) status.textContent = localizedText(progress.message);
    } catch {
      if (polling) status.textContent = localizedText("Postęp chwilowo niedostępny; generowanie trwa.");
    } finally { progressRequestActive = false; }
  };
  const progressTimer = window.setInterval(pollDesignProgress, 500);
  pollDesignProgress();
  try {
    await runWithProgress("Tymczasowo przygotowuję " + designEngine + " do projektu głosu…", async () => {
      await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/samples/design", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ description, text }) });
      await refreshCharacters(undefined, { silent: true });
      showToast("Próbka WAV gotowa. Odsłuchaj ją; przed użyciem z Reverb potwierdź dokładną transkrypcję.");
      status.textContent = "Próbka zapisana w bibliotece postaci i projektu. Silnik dialogów pozostał bez zmian.";
    });
  } catch (error) {
    status.textContent = error.message;
    showToast(error.message, true);
  } finally {
    polling = false;
    window.clearInterval(progressTimer);
    button.disabled = false;
    button.textContent = originalLabel;
  }
}

async function activateVoiceSample(sampleId, speakerId) {
  if (!speakerId) return;
  try {
    await api("/api/voices/" + encodeURIComponent(speakerId) + "/samples/" + encodeURIComponent(sampleId) + "/activate", { method: "POST" });
    await refreshAfterVoiceProfileChange();
    showToast("Wybrana próbka jest teraz aktywnym głosem generatora dla tej postaci.");
  } catch (error) { showToast(error.message, true); }
}

async function deleteVoiceSample(sampleId, speakerId) {
  if (!speakerId || !window.confirm("Usunąć tę próbkę głosu i jej plik audio? Aktywna próbka postaci nie zostanie zmieniona.")) return;
  try {
    const result = await api("/api/voices/" + encodeURIComponent(speakerId) + "/samples/" + encodeURIComponent(sampleId), { method: "DELETE" });
    await refreshAfterVoiceProfileChange();
    showToast(result.cleanup_warning ? "Próbka usunięta z listy, ale nie udało się skasować pliku audio." : "Usunięto próbkę głosu.", Boolean(result.cleanup_warning));
  } catch (error) { showToast(error.message, true); }
}

async function importVoiceSample() {
  const speakerId = byId("voiceSampleImportSpeaker").value;
  const speaker = speakerId === "narrator" ? { speaker_id: "narrator", speaker_name: "Narrator" } : ui.characters.find((character) => character.speaker_id === speakerId);
  const file = byId("voiceSampleImportFile").files[0];
  const name = byId("voiceSampleImportName").value.trim();
  if (!speaker || !file || !name) return;
  const activate = byId("voiceSampleImportActivate").checked;
  const transcript = byId("voiceSampleImportTranscript").value.trim();
  if (activate && ui.engineId === "reverb" && !transcript) {
    showToast("Dla Reverb wpisz dokładną transkrypcję, zanim ustawisz tę próbkę jako aktywny głos.", true);
    return;
  }
  const button = byId("importVoiceSampleButton");
  button.disabled = true;
  button.textContent = "Importuję…";
  const body = new FormData();
  body.append("file", file);
  body.append("sample_name", name);
  body.append("activate", String(activate));
  body.append("transcript", transcript);
  body.append("reference_language", byId("voiceSampleImportLanguage").value);
  try {
    await runWithProgress("Importuję plik audio do biblioteki głosów…", async () => {
      await api("/api/voices/" + encodeURIComponent(speakerId) + "/samples/import", { method: "POST", body });
      await refreshAfterVoiceProfileChange();
      byId("voiceSampleImportDialog").close();
      showToast(activate ? localizedText("Dodano próbkę i ustawiono ją jako aktywny głos: ") + speaker.speaker_name + "." : localizedText("Dodano próbkę „") + name + localizedText("” do biblioteki postaci: ") + speaker.speaker_name + ".");
    });
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.textContent = "Dodaj próbkę";
    updateVoiceSampleImportButton();
  }
}

async function refreshDialogues(onProgress) {
  return withListLoading(localizedText("Wczytuję kwestie dialogowe…"), () => refreshDialoguesData(onProgress));
}

function dialogueFilterQuery() {
  const query = new URLSearchParams();
  if (ui.speakerId) query.set("speaker_id", ui.speakerId);
  if (ui.groupId) query.set("group_id", ui.groupId);
  if (ui.search.trim()) query.set("q", ui.search.trim());
  if (ui.missingOnly) query.set("missing_only", "true");
  if (ui.hidePolishAudio) query.set("hide_polish_audio", "true");
  if (ui.longResrefOnly) query.set("long_resref_only", "true");
  if (ui.audioStatus) query.set("audio_status", ui.audioStatus);
  if (byId("voiceStructureFilter").value) query.set("voice_structure", byId("voiceStructureFilter").value);
  if (byId("dubbingFilter").value) query.set("dubbing", byId("dubbingFilter").value);
  return query;
}

function cancelDialogueBuffer() {
  ui.dialogueBuffer?.controller.abort();
  ui.dialogueBuffer = null;
  const status = byId("dialogueBufferStatus");
  if (status) status.textContent = "";
}

function bufferedDialoguePage(buffer, page) {
  if (!buffer || buffer.key !== dialogueFilterQuery().toString()) return null;
  const start = (page - 1) * DIALOGUE_PAGE_SIZE;
  const count = Math.min(DIALOGUE_PAGE_SIZE, buffer.total - start);
  if (count <= 0) return [];
  const items = buffer.items.slice(start, start + count);
  return items.length === count && items.every(Boolean) ? items : null;
}

function showDialogueBufferStatus(buffer) {
  const status = byId("dialogueBufferStatus");
  if (!status || !buffer) return;
  if (buffer.failed) {
    status.textContent = "Bufor listy przerwany · odśwież, aby ponowić";
    return;
  }
  status.textContent = buffer.complete
    ? "Bufor listy gotowy · " + formatNumber(buffer.total) + " kwestii"
    : "Bufor listy · " + formatNumber(buffer.loadedCount) + " / " + formatNumber(buffer.total);
}

function seedDialogueBuffer(buffer, start, items) {
  items.forEach((item, index) => {
    const position = start + index;
    if (!buffer.items[position]) buffer.loadedCount += 1;
    buffer.items[position] = item;
  });
  showDialogueBufferStatus(buffer);
}

function startDialogueBuffer(query, key, initialResult, initialPage) {
  cancelDialogueBuffer();
  if (!initialResult.total) return;
  const controller = new AbortController();
  const buffer = {
    key,
    items: new Array(initialResult.total),
    total: initialResult.total,
    loadedCount: 0,
    complete: false,
    failed: false,
    controller,
  };
  ui.dialogueBuffer = buffer;
  seedDialogueBuffer(buffer, (initialPage - 1) * DIALOGUE_PAGE_SIZE, initialResult.items);
  void (async () => {
    const pageCount = Math.ceil(buffer.total / DIALOGUE_BUFFER_PAGE_SIZE);
    for (let page = 1; page <= pageCount; page += 1) {
      if (ui.dialogueBuffer !== buffer || controller.signal.aborted) return;
      const batchQuery = new URLSearchParams(query);
      batchQuery.set("page", String(page));
      batchQuery.set("page_size", String(DIALOGUE_BUFFER_PAGE_SIZE));
      try {
        const result = await api("/api/dialogues?" + batchQuery.toString(), { signal: controller.signal });
        if (ui.dialogueBuffer !== buffer || controller.signal.aborted) return;
        seedDialogueBuffer(buffer, (page - 1) * DIALOGUE_BUFFER_PAGE_SIZE, result.items);
      } catch (error) {
        if (error.name === "AbortError" || ui.dialogueBuffer !== buffer) return;
        buffer.failed = true;
        showDialogueBufferStatus(buffer);
        return;
      }
    }
    if (ui.dialogueBuffer !== buffer) return;
    buffer.complete = true;
    showDialogueBufferStatus(buffer);
  })();
}

async function refreshDialoguesData(onProgress) {
  const keepBuffer = ui.dialoguePageNavigation;
  ui.dialoguePageNavigation = false;
  if (!keepBuffer) cancelDialogueBuffer();
  ui.dialogueRequestController?.abort();
  const filters = dialogueFilterQuery();
  const filterKey = filters.toString();
  if (keepBuffer) {
    const cachedItems = bufferedDialoguePage(ui.dialogueBuffer, ui.page);
    if (cachedItems) {
      ui.items = cachedItems;
      ui.total = ui.dialogueBuffer.total;
      ui.pages = Math.max(1, Math.ceil(ui.total / DIALOGUE_PAGE_SIZE));
      renderDialogues();
      return;
    }
  }
  const requestController = new AbortController();
  ui.dialogueRequestController = requestController;
  const query = new URLSearchParams(filters);
  query.set("page", String(ui.page));
  query.set("page_size", String(DIALOGUE_PAGE_SIZE));
  let result;
  try {
    result = await api("/api/dialogues?" + query.toString(), { signal: requestController.signal }, onProgress);
  } catch (error) {
    if (error.name === "AbortError") return;
    throw error;
  }
  if (ui.dialogueRequestController !== requestController) return;
  if (ui.page > result.pages) {
    ui.page = result.pages;
    return refreshDialogues(onProgress);
  }
  ui.items = result.items;
  ui.pages = result.pages;
  ui.total = result.total;
  renderDialogues();
  if (ui.dialogueBuffer?.key === filterKey) seedDialogueBuffer(ui.dialogueBuffer, (ui.page - 1) * DIALOGUE_PAGE_SIZE, result.items);
  else startDialogueBuffer(filters, filterKey, result, ui.page);
  onProgress?.(100);
}

function audioControl(url, label) {
  if (!url) return '<span class="audio-empty">brak nagrania</span>';
  return '<audio controls preload="none" src="' + escapeHtml(url) + '" aria-label="' + escapeHtml(label) + '"></audio>';
}

function gameDubbingControl(line) {
  if (!line.original_dubbing) return "";
  const code = line.original_dubbing;
  const player = audioControl("/api/game-voices/" + encodeURIComponent(code) + "/audio",
    localizedText("Polski dubbing z gry") + " · " + line.speaker_name + " · " + code);
  const title = line.dubbing_protected ? "Chroniony dubbing" : "Zastąpienie AI dozwolone";
  const collapsed = originalDubbingCollapsedPreference();
  return '<details class="original-dubbing" data-original-dubbing' + (collapsed ? "" : " open") + '><summary><span><strong>' + escapeHtml(localizedText(title)) + '</strong> · '
    + escapeHtml(code) + '</span><small>Odsłuch oryginału i opcje dubbingu hybrydowego</small></summary><div class="original-dubbing-content"><div class="original-dubbing-info"><small>Odsłuchaj oryginał. Nagranie może obejmować tylko część kwestii.</small></div>'
    + player + '<div class="original-dubbing-actions"><label><input type="checkbox" data-replace-original="' + escapeHtml(line.id) + '"'
    + (line.replace_original ? " checked" : "") + '><span>Zezwól AI na zastąpienie tej kwestii</span></label>'
    + '<button type="button" class="button button-quiet" data-open-hybrid-studio="' + escapeHtml(line.id) + '">Otwórz w Dubbingu hybrydowym</button></div>'
    + renderHybridDubbingControl(line) + '</div></details>';
}

function originalDubbingCollapsedPreference() {
  try {
    return localStorage.getItem(ORIGINAL_DUBBING_COLLAPSED_STORAGE_KEY) === "true";
  } catch (error) {
    return false;
  }
}

function renderHybridDubbingControl(line, headingLevel = 3) {
  const reviewHeading = headingLevel === 4 ? "h4" : "h3";
  const record = line.hybrid_dubbing;
  const progress = ui.hybridJob?.line_id === line.id ? ui.hybridJob : null;
  const statusText = progress
    ? progress.message || "Przetwarzanie…"
    : record?.state === "needs_review" ? "Sprawdź transkrypcję i źródło każdego fragmentu."
      : record?.state === "ready" ? "Podział potwierdzony. Możesz wygenerować brakujące fragmenty."
        : record?.state === "candidate" ? "Kandydat gotowy. Odsłuchaj go przed użyciem."
          : record?.state === "promoted" ? "Kandydat jest aktywnym wariantem; zatwierdź go standardową kontrolą audio."
            : record?.state === "error" ? record.error || "Wystąpił błąd zadania."
              : "";
  const jobHtml = progress
    ? '<div class="hybrid-progress" role="status"><div><span>' + escapeHtml(statusText) + '</span><b>' + (Number(progress.percent) || 0) + '%</b></div><div class="hybrid-progress-track"><span style="width:' + Math.max(0, Math.min(100, Number(progress.percent) || 0)) + '%"></span></div><button class="button button-quiet" data-hybrid-cancel="' + escapeHtml(progress.id) + '"' + (["cancelling", "cancelled"].includes(progress.state) ? " disabled" : "") + '>Anuluj</button></div>'
    : record?.state ? '<small class="hybrid-status" role="status">' + escapeHtml(statusText) + '</small>' : "";
  let reviewHtml = "";
  if (["needs_review", "ready"].includes(record?.state) && Array.isArray(record.segments)) {
    const segments = record.segments.map((segment, index) => {
      const source = segment.source === "game" ? "game" : "ai";
      const timeInputs = '<div class="hybrid-times"' + (source === "game" ? "" : " hidden") + '><label>Początek (s)<input type="number" min="0" max="' + escapeHtml(record.duration || 60) + '" step="0.01" data-hybrid-start="' + index + '" value="' + escapeHtml(segment.start ?? 0) + '"></label><label>Koniec (s)<input type="number" min="0" max="' + escapeHtml(record.duration || 60) + '" step="0.01" data-hybrid-end="' + index + '" value="' + escapeHtml(segment.end ?? 0) + '"></label></div>';
      return '<article class="hybrid-segment" data-hybrid-segment="' + index + '"><header class="hybrid-segment-header"><strong>Fragment ' + (index + 1) + '</strong><label><span>Źródło</span><select data-hybrid-source="' + index + '"><option value="game"' + (source === "game" ? " selected" : "") + '>Dubbing z gry</option><option value="ai"' + (source === "ai" ? " selected" : "") + '>Wygeneruje AI</option></select></label><label><span>Głos</span><select data-hybrid-role="' + index + '"><option value="narrator"' + (segment.role === "narrator" ? " selected" : "") + '>Narrator</option><option value="character"' + (segment.role === "character" ? " selected" : "") + '>' + escapeHtml(line.speaker_name) + '</option></select></label></header><label class="hybrid-segment-text"><span>Tekst fragmentu</span><textarea rows="3" maxlength="1200" data-hybrid-text="' + index + '" aria-label="Tekst fragmentu ' + (index + 1) + '">' + escapeHtml(segment.text) + '</textarea></label>' + timeInputs + '</article>';
    }).join("");
    const coverage = formatNumber(record.matched_words || 0) + " / " + formatNumber(record.target_words || 0) + " słów tekstu znalezionych w nagraniu";
    const unmatchedSourceWords = Array.isArray(record.unmatched_source_words) ? record.unmatched_source_words : [];
    const sourceMismatchHtml = unmatchedSourceWords.length || record.unmatched_source_words_unknown
      ? '<aside class="hybrid-source-mismatch" role="note"><strong>' + (record.unmatched_source_words_unknown ? "To starsze rozpoznanie nie zawiera pełnej analizy słów" : "W nagraniu są słowa spoza polskiego tekstu") + '</strong><p>' + (record.unmatched_source_words_unknown ? "Nie mogę sprawdzić, czy cały oryginalny dialog znalazł się w podziale. Ponownie rozpoznaj nagranie albo odsłuchaj oryginał przed potwierdzeniem." : escapeHtml(unmatchedSourceWords.map((word) => word.text).join(" · "))) + '</p><label><input type="checkbox" data-hybrid-ack-unmatched' + (record.unmatched_source_words_acknowledged ? " checked" : "") + '> Po odsłuchu oryginału potwierdzam, że podział można wykorzystać.</label></aside>'
      : "";
    reviewHtml = '<section class="hybrid-review"><div class="hybrid-review-step"><div><span class="label">ETAP 1</span><' + reviewHeading + '>Sprawdź rozpoznany tekst</' + reviewHeading + '></div><span class="hybrid-coverage">' + escapeHtml(coverage) + '</span></div>' + sourceMismatchHtml + '<label class="hybrid-transcript-label"><span>Transkrypcja · popraw, jeśli rozpoznanie się pomyliło</span><textarea rows="4" maxlength="4000" data-hybrid-transcript>' + escapeHtml(record.transcript || "") + '</textarea></label><section class="hybrid-segment-review"><div class="hybrid-review-step"><div><span class="label">ETAP 2</span><' + reviewHeading + '>Sprawdź podział i źródło każdego fragmentu</' + reviewHeading + '></div><p>Wybierz, które słowa zachować z nagrania gry, a które wygenerować głosem AI.</p></div><div class="hybrid-segments">' + segments + '</div></section><div class="hybrid-actions"><button class="button button-quiet" data-hybrid-save="' + escapeHtml(line.id) + '" data-confirm="true">Zapisz podział</button><button class="button button-quiet" data-hybrid-save="' + escapeHtml(line.id) + '" data-confirm="false">Zapisz jako roboczy</button></div></section>';
  }
  const candidateHtml = record?.candidate_url
    ? '<div class="hybrid-candidate"><strong>' + (record.state === "candidate" ? "Kandydat mieszany · do odsłuchu" : "Poprzedni kandydat · tylko podgląd") + '</strong>' + audioControl(record.candidate_url, "Kandydat mieszany STRREF " + line.strref) + (record.state === "candidate" ? '<button class="button button-quiet" data-hybrid-promote="' + escapeHtml(line.id) + '">Użyj jako aktywne nagranie</button><small>Oryginał pozostaje zachowany. Po przejęciu zatwierdź nagranie w zwykłym procesie odsłuchu.</small>' : '<small>Wynik nie został aktywowany. Możesz go odsłuchać albo usunąć.</small>') + '<button class="button button-quiet" data-hybrid-delete="' + escapeHtml(line.id) + '">Usuń kandydata</button></div>' : "";
  const legacyCandidateWarning = record?.state === "candidate" && record.unmatched_source_words_unknown
    ? '<aside class="hybrid-source-mismatch" role="note"><strong>Ten kandydat powstał ze starszego rozpoznania</strong><p>Nie da się potwierdzić, czy podział zawiera całą transkrypcję. Przed aktywacją ponownie rozpoznaj nagranie, sprawdź podział i wygeneruj nowego kandydata.</p></aside>'
    : "";
  const canStart = !progress && (!["needs_review", "ready", "candidate"].includes(record?.state) || record?.unmatched_source_words_unknown === true);
  const asrReady = !ui.hybridLoaded || byId("hybridModelState")?.dataset.ready === "true";
  const controls = '<div class="hybrid-actions">' + (canStart
    ? '<button class="button button-quiet" data-hybrid-transcribe="' + escapeHtml(line.id) + '"' + (asrReady ? "" : ' disabled title="Brakuje lokalnego modelu Whisper."') + '>Rozpoznaj dubbing lokalnie</button>'
    : "") + (record?.state === "ready" && !progress
      ? '<button class="button button-primary" data-hybrid-compose="' + escapeHtml(line.id) + '">Wygeneruj brakujące fragmenty</button>' : "") + '</div>';
  return '<details class="hybrid-dubbing"><summary><span class="hybrid-dubbing-title">Zachowaj dubbing i dograj braki</span><span class="hybrid-local-badge">Lokalnie</span></summary><div class="hybrid-dubbing-content"><p class="hybrid-dubbing-intro">Rozpoznanie działa na tym komputerze. Oryginał pozostaje bez zmian, a wynik najpierw powstaje jako osobny kandydat.</p>' + jobHtml + controls + reviewHtml + legacyCandidateWarning + candidateHtml + '</div></details>';
}

const hybridStatusLabels = {
  all: "Wszystkie", unprocessed: "Do rozpoznania", queued: "W kolejce", running: "W toku",
  needs_review: "Do sprawdzenia", ready: "Gotowe do generowania", candidate: "Kandydat do odsłuchu",
  promoted: "Aktywne · czeka na zatwierdzenie audio", stale: "Nieaktualne", error: "Błąd",
};

async function initializeHybridStudio() {
  if (!byId("hybridDubbingView")) return;
  if (byId("hybridSpeakerFilter").options.length === 1) {
    ui.characters.forEach((character) => {
      const option = document.createElement("option");
      option.value = character.speaker_id;
      option.textContent = character.speaker_name;
      byId("hybridSpeakerFilter").append(option);
    });
    const groups = new Map(ui.characters.map((character) => [character.group_id, character.group_name]).filter(([id]) => id));
    groups.forEach((name, id) => {
      const option = document.createElement("option");
      option.value = id;
      option.textContent = name;
      byId("hybridGroupFilter").append(option);
    });
  }
  const requests = [refreshHybridQueue(), refreshAsrModel()];
  if (!ui.hybridLoaded) requests.push(refreshHybridLines());
  await Promise.all(requests);
}

const asrModelStateLabels = {
  missing: "Brak modelu", downloading: "Pobieranie", cancelling: "Anulowanie…", downloaded: "Gotowy do wczytania",
  loading: "Wczytywanie…", loaded: "Załadowany", transcribing: "Rozpoznaje audio…", unloading: "Zwalnianie pamięci…",
  cancelled: "Pobieranie anulowane", error: "Błąd",
};

function renderRevoicedCoverageItem(item) {
  const categories = {
    dialogue: localizedText("Dialogi z DLG"), restored_dialogue: localizedText("Dialog przywrócony / poza DLG"),
    examine: localizedText("Examine i opisy obiektów"), journal: localizedText("Dziennik"), quest: localizedText("Zadania"),
    biography: localizedText("Biografie"), bestiary: localizedText("Bestiariusz"), item: localizedText("Przedmioty"), spell: localizedText("Zaklęcia"),
    other: localizedText("Pozostałe"), unclassified: localizedText("Do sklasyfikowania"),
  };
  const scopeLabel = item.scope === "dialogue"
    ? localizedText("DLG · dialog")
    : item.scope === "read_aloud_candidate" ? localizedText("Poza DLG · do klasyfikacji") : localizedText("Zakres nieustalony");
  const statusLabels = {
    matched: localizedText("Tekst pasuje"),
    mixed: localizedText("Część wariantów pasuje"),
    text_differs: localizedText("STRREF jest, tekst różni się"),
    missing: localizedText("Brak w naszym manifeście"),
    project_only: localizedText("Tylko w naszym manifeście"),
  };
  const compatibilityLabels = {
    matches_game_and_project: localizedText("EN2, gra i nasz tekst są zgodne"),
    matches_game_text_differs_project: localizedText("EN2 zgadza się z grą, nasz tekst różni się"),
    source_matches_project_game_differs: localizedText("EN2 i nasz tekst są zgodne, gra ma inny tekst"),
    game_and_source_differ: localizedText("Tekst EN2 i TLK gry są różne"),
    matches_game_missing_project_entry: localizedText("EN2 zgadza się z grą, brakuje u nas"),
    source_and_game_differ_missing_project_entry: localizedText("EN2 i gra różnią się; brakuje wpisu projektu"),
    missing_project_entry_game_unknown: localizedText("Brak wpisu projektu i tekstu EN TLK"),
    project_matches_game_unknown: localizedText("Manifest pasuje do EN2; brak tekstu EN TLK do porównania"),
    mixed_project_game_unknown: localizedText("Warianty projektu mieszane; brak tekstu EN TLK"),
    project_differs_game_unknown: localizedText("Tekst projektu różni się od EN2; brak tekstu EN TLK"),
    matches_game_mixed_project_variants: localizedText("Gra i EN2 pasują; warianty naszego manifestu są mieszane"),
    source_matches_mixed_project_game_differs: localizedText("EN2 pasuje do gry; warianty projektu są mieszane"),
    game_text_unknown: localizedText("Brak tekstu EN TLK do porównania"),
    project_only: localizedText("Tylko w naszym manifeście"),
  };
  const sourceText = item.source === "revoiced" ? item.source_english_text : "";
  const sourceLabel = item.source === "revoiced" ? "PST REVOICED · EN2" : localizedText("Źródło: tylko nasz manifest");
  const selected = ui.revoicedBatchSelection.has(item.strref);
  const needsCategory = item.scope !== "dialogue" && item.category === "unclassified";
  const missingPolishText = !String(item.polish_text || "").trim();
  const en2AudioIgnored = Boolean(item.en2_audio_ignored);
  const revoicedExportEligible = item.scope === "dialogue" && item.matches_game_tlk === true && item.project_coverage === "missing";
  const quotedText = /(?:„[^”]+”|“[^”]+”|«[^»]+»|"[^"]+")/u.test(String(item.polish_text || ""));
  const routeSpeakerId = item.voice_route || ui.revoicedSelectedSpeakerId || "narrator";
  const routeControl = quotedText
    ? `<label class="revoiced-card-voice"><span class="label">${localizedText("GŁOS W CUDZYSŁOWIE")}</span><select data-revoiced-voice="${item.strref}">${revoicedVoiceOptions(routeSpeakerId)}</select><small>${localizedText("Tekst poza cudzysłowem czyta Narrator.")}</small></label>`
    : `<small class="revoiced-card-voice-note">${localizedText("Bez cudzysłowu · czyta Narrator")}</small>`;
  const selectionControl = item.source === "revoiced" ? `<label class="revoiced-coverage-select"><input type="checkbox" data-revoiced-select="${item.strref}"${selected ? " checked" : ""}${ui.revoicedBatchRunning || needsCategory || missingPolishText || en2AudioIgnored ? " disabled" : ""}>${localizedText(en2AudioIgnored ? "EN ma pierwszeństwo" : needsCategory ? "Najpierw wybierz kategorię" : missingPolishText ? "Uzupełnij polski tekst" : "Do kolejki")}</label>` : "";
  const projectVariants = (item.project_variants || []).map((variant) => `<article class="revoiced-coverage-variant"><small>${escapeHtml(variant.speaker_id || localizedText("Mówca nieustalony"))} · ${escapeHtml(variant.id || "")}</small><p>${escapeHtml(variant.english_text || "")}</p><p class="revoiced-coverage-polish">${escapeHtml(variant.polish_text || "")}</p></article>`).join("");
  const dlgRefs = (item.dialog_resources || []).length ? item.dialog_resources.join(", ") : localizedText("brak w indeksie DLG");
  const polishAudio = (item.polish_audio || []).map((sample) => {
    const sourceStrref = sample.source_kind === "project_audio" && Number.isInteger(sample.source_strref) && sample.source_strref !== item.strref
      ? ` · STRREF źródłowy ${formatNumber(sample.source_strref)}`
      : "";
    const sourceResref = sample.source_kind === "project_audio" && sample.source_resref
      ? ` · ResRef ${escapeHtml(sample.source_resref)}`
      : "";
    const projectAudioStatus = sample.approved ? localizedText("ZATWIERDZONE AUDIO PROJEKTU") : localizedText("AUDIO PROJEKTU · DO ODSŁUCHU");
    const audioStatus = sample.source_kind === "project_audio"
      ? `${sourceStrref}${sourceResref} · ${localizedText("dopasowanie tekstu EN + PL")} · ${projectAudioStatus}`
      : sample.approved && revoicedExportEligible
        ? ` · ${localizedText("ZATWIERDZONE DO MODA")}`
        : sample.approved
          ? ` · ${localizedText("ZATWIERDZONE, BEZ POTWIERDZONEGO DLG")}`
          : ` · ${localizedText("DO ODSŁUCHU")}`;
    const trimControls = sample.source_kind === "project_audio" ? `<button type="button" class="button button-quiet" data-revoiced-trim-open="${escapeHtml(sample.id)}">${localizedText("Wytnij próbkę głosu")}</button><div class="revoiced-trim-panel" data-revoiced-trim-panel="${escapeHtml(sample.id)}" hidden><label><span class="label">${localizedText("POCZĄTEK · S")}</span><input type="number" min="0" step="0.1" value="0" data-revoiced-trim-start="${escapeHtml(sample.id)}"></label><label><span class="label">${localizedText("KONIEC · S")}</span><input type="number" min="1" step="0.1" value="5" data-revoiced-trim-end="${escapeHtml(sample.id)}"></label><label class="revoiced-trim-transcript"><span class="label">${localizedText("TEKST PRÓBKI")}</span><input type="text" maxlength="4000" value="${escapeHtml(sample.text || item.polish_text || "")}" data-revoiced-trim-text="${escapeHtml(sample.id)}"></label><button type="button" class="button button-primary" data-revoiced-trim-save="${escapeHtml(sample.id)}" data-revoiced-audio-id="${escapeHtml(sample.id)}" data-revoiced-audio-speaker="${escapeHtml(sample.speaker_id || "narrator")}" data-revoiced-strref="${item.strref}">${localizedText("Zapisz próbkę dla głosu kwestii")}</button></div>` : "";
    return `<div class="revoiced-polish-player"><small>${escapeHtml(sample.speaker_name || sample.speaker_id || localizedText("Mówca nieustalony"))} · ${escapeHtml(sample.source_label || "")} ${sample.engine_id ? ` · ${escapeHtml(sample.engine_id)}` : ""}${audioStatus}</small><audio controls preload="none" src="${escapeHtml(sample.audio_url)}"></audio>${trimControls}${revoicedExportEligible && sample.source_kind !== "project_audio" ? `<button type="button" class="button button-quiet" data-revoiced-approval="${item.strref}" data-revoiced-sample="${escapeHtml(sample.id)}" data-approved="${sample.approved ? "true" : "false"}">${localizedText(sample.approved ? "Cofnij zatwierdzenie" : "Zatwierdź do moda")}</button>` : ""}</div>`;
  }).join("");
  const categorySelect = item.scope === "dialogue" ? `<span class="revoiced-coverage-category">${escapeHtml(categories.dialogue)}</span>` : `<label class="revoiced-category-select"><span class="label">${localizedText("KATEGORIA EN2")}</span><select data-revoiced-category="${item.strref}">${Object.entries(categories).filter(([key]) => key !== "dialogue").map(([key, label]) => `<option value="${key}"${item.category === key ? " selected" : ""}>${escapeHtml(label)}</option>`).join("")}</select></label>`;
  const englishAudio = item.source === "revoiced" && !en2AudioIgnored ? `<audio controls preload="none" src="/api/revoiced/${item.strref}/audio" aria-label="${localizedText("Odsłuch angielskiego audio EN2")}"></audio>` : en2AudioIgnored ? `<small>${localizedText("EN ma pierwszeństwo. Audio EN2 pominięte.")}</small>` : "";
  const polishTextSourceButton = item.polish_text ? `<button type="button" class="button button-quiet" data-use-game-polish="${item.strref}">${localizedText("Użyj tłumaczenia z polskiego TLK")}</button>` : "";
  const polishEditor = item.source === "revoiced" ? `<section class="revoiced-polish-work"><label><span class="label">${localizedText("TEKST DO POLSKIEGO AUDIO")}</span><textarea rows="2" data-revoiced-text="${item.strref}">${escapeHtml(item.polish_text || "")}</textarea>${polishTextSourceButton}</label><div class="revoiced-polish-result">${routeControl}${polishAudio || `<small>${localizedText("Brak wygenerowanego polskiego audio")}</small>`}<button type="button" class="button button-primary" data-generate-revoiced="${item.strref}"${needsCategory || missingPolishText || en2AudioIgnored ? " disabled" : ""}>${localizedText(en2AudioIgnored ? "EN ma pierwszeństwo" : needsCategory ? "Najpierw przypisz kategorię" : missingPolishText ? "Uzupełnij polski tekst" : "Generuj polskie audio")}</button><span data-revoiced-generation-status="${item.strref}" role="status"></span></div></section>` : "";
  return `<article class="revoiced-coverage-card" data-revoiced-card="${item.strref}"><header><div class="revoiced-coverage-card-title">${selectionControl}<strong>STRREF ${formatNumber(item.strref)}</strong><span class="revoiced-coverage-scope">${scopeLabel}</span><span class="revoiced-coverage-status" data-status="${escapeHtml(item.project_coverage)}">${statusLabels[item.project_coverage] || localizedText("Nieustalony")}</span></div><small>${escapeHtml(item.resref || "")}${item.polish_text_status === "missing" ? ` · ${localizedText("brak polskiego tekstu")}` : ""}</small></header><div class="revoiced-coverage-columns"><section><span class="label">${sourceLabel}</span><p>${escapeHtml(sourceText || localizedText("Brak wpisu PST Revoiced"))}</p>${englishAudio}</section><section><span class="label">${localizedText("ANGIELSKI TLK GRY")}</span><p>${escapeHtml(item.game_english_text || localizedText("Brak tekstu w EN TLK"))}</p></section><section><span class="label">${localizedText("POLSKI TLK GRY")}</span><p class="revoiced-coverage-polish">${escapeHtml(item.polish_text || localizedText("Brak tekstu w PL TLK"))}</p></section></div><div class="revoiced-coverage-category-row">${categorySelect}<span class="revoiced-coverage-dlg">${localizedText("DLG")}: ${escapeHtml(dlgRefs)}</span></div>${polishEditor}${projectVariants ? `<details class="revoiced-coverage-project"><summary>${localizedText("Wpisy naszego manifestu")} · ${item.project_variants.length}</summary>${projectVariants}</details>` : ""}<footer><span>${localizedText("EN2 ↔ gra")}: ${escapeHtml(compatibilityLabels[item.english_compatibility] || localizedText("nieustalone"))}</span></footer></article>`;
}

function revoicedVoiceOptions(selectedSpeakerId = "narrator") {
  const profiles = sigilVoiceProfiles();
  return profiles.map((profile) => `<option value="${escapeHtml(profile.speaker_id)}"${profile.speaker_id === selectedSpeakerId ? " selected" : ""}>${escapeHtml(sigilVoiceDisplayName(profile))}</option>`).join("");
}

function sigilVoiceDisplayName(profile) {
  const englishName = String(profile.speaker_name || profile.speaker_id);
  const polishName = String(profile.polish_name || "").trim();
  return polishName && polishName.toLocaleLowerCase("pl-PL") !== englishName.toLocaleLowerCase("pl-PL")
    ? `${englishName} · ${polishName}`
    : englishName;
}

function sigilVoiceProfiles() {
  const profiles = [
    { speaker_id: "narrator", speaker_name: localizedText("Narrator"), polish_name: "Narrator" },
    { speaker_id: "nameless", speaker_name: "Nameless One", polish_name: "Bezimienny" },
    ...(ui.characters || []).map((item) => ({
      speaker_id: item.speaker_id,
      speaker_name: item.speaker_name || item.speaker_id,
      polish_name: item.polish_name || localizedCharacterNames?.[item.speaker_id] || "",
    })),
  ];
  return [...new Map(profiles.map((profile) => [profile.speaker_id, profile])).values()];
}

function sigilVoiceSearchValues() {
  const profiles = sigilVoiceProfiles();
  const aliases = profiles.flatMap((profile) => [...new Set([profile.speaker_name, profile.polish_name, profile.speaker_id])]
    .filter((name) => typeof name === "string" && name.trim())
    .map((name) => ({ speaker_id: profile.speaker_id, name: name.trim() })));
  const counts = aliases.reduce((result, alias) => {
    const key = alias.name.toLocaleLowerCase("pl-PL");
    return { ...result, [key]: (result[key] || 0) + 1 };
  }, {});
  return [...new Map(aliases.map((alias) => {
    const key = alias.name.toLocaleLowerCase("pl-PL");
    const value = counts[key] > 1 ? `${alias.name} · ${alias.speaker_id}` : alias.name;
    return [value.toLocaleLowerCase("pl-PL"), { ...alias, value }];
  })).values()];
}

function renderSigilVoiceSearch(strref, scope) {
  return `<span class="sigil-voice-search"><span class="label">WYSZUKAJ GŁOS</span><input type="search" list="sigilVoiceOptions" data-sigil-voice-search="${scope}" data-strref="${Number(strref)}" placeholder="Wpisz nazwę po polsku lub angielsku" autocomplete="off" aria-label="Wyszukaj nazwę głosu"></span>`;
}

function renderSigilVoiceSearchOptions() {
  let datalist = byId("sigilVoiceOptions");
  if (!datalist) {
    datalist = document.createElement("datalist");
    datalist.id = "sigilVoiceOptions";
    document.body.append(datalist);
  }
  datalist.innerHTML = sigilVoiceSearchValues()
    .map((option) => `<option value="${escapeHtml(option.value)}"></option>`).join("");
}

function sigilCatalogVoiceOptions(selectedSpeakerId = "narrator", expanded = false) {
  if (expanded) return revoicedVoiceOptions(selectedSpeakerId);
  const profile = sigilVoiceProfiles()
    .find((item) => item.speaker_id === selectedSpeakerId);
  return `<option value="${escapeHtml(selectedSpeakerId)}">${escapeHtml(profile ? sigilVoiceDisplayName(profile) : selectedSpeakerId)}</option>`;
}

function defaultSigilBiographySpeaker(item) {
  if (Number(item.strref) === 38787) return "nameless";
  const aliases = {
    namelessone: "nameless",
    namelessbio: "nameless",
    thenamelessone: "nameless",
    morte: "morte",
    annah: "annah",
    dakkon: "dakkon",
    fallfromgrace: "grace",
    ignus: "ignus",
    nordom: "nordom",
    vhailor: "vhail",
  };
  const biography = (item.contexts?.biographies || []).find((context) => context.character_name);
  const characterName = biography?.character_name;
  if (!characterName) return "narrator";
  const normalizedName = String(characterName).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase("en-US").replace(/[^a-z0-9]/g, "");
  return aliases[normalizedName] || "narrator";
}

function defaultSigilCatalogSpeaker(item, route) {
  const isJournal = (item.categories || []).includes("journal")
    || item.custom_category === "journal"
    || (item.contexts?.journal_entries || []).length > 0;
  const isQuest = (item.categories || []).includes("quest") || item.custom_category === "quest"
    || (item.contexts?.runtime_quests || []).length > 0;
  if ((isJournal || isQuest) && (!route || route === "narrator")) return "nameless";
  if (route) return route;
  const isBiography = (item.categories || []).includes("biography") || (item.contexts?.biographies || []).length > 0;
  if (isBiography) return defaultSigilBiographySpeaker(item);
  return item.speakers?.[0]?.speaker_id || "narrator";
}

function renderRevoicedVoiceProfiles() {
  const select = byId("revoicedSpeaker");
  const profiles = [
    { speaker_id: "narrator", speaker_name: localizedText("Narrator") },
    { speaker_id: "nameless", speaker_name: "Bezimienny" },
    ...ui.characters.map((item) => ({ speaker_id: item.speaker_id, speaker_name: item.speaker_name })),
  ];
  select.innerHTML = revoicedVoiceOptions(ui.revoicedSelectedSpeakerId);
  if (!profiles.some((profile) => profile.speaker_id === ui.revoicedSelectedSpeakerId)) ui.revoicedSelectedSpeakerId = profiles[0]?.speaker_id || "narrator";
  select.value = ui.revoicedSelectedSpeakerId;
  refreshRevoicedVoiceStatus();
}

async function refreshRevoicedVoiceStatus() {
  const status = byId("revoicedVoiceStatus");
  try {
    const profile = await api(`/api/voices/${encodeURIComponent(ui.revoicedSelectedSpeakerId)}`);
    const reference = profile.voice_reference;
    status.textContent = reference ? `${localizedText("Aktywne źródło")}: ${reference.kind === "upload" ? localizedText("własna próbka") : reference.kind === "mod" ? localizedText("angielska próbka z gry") : reference.kind === "game_pl" ? localizedText("polska próbka z gry") : localizedText("próbka profilu")}. ${localizedText("Generowanie użyje tego głosu.")}` : localizedText("Ten profil nie ma aktywnej próbki. Wybierz audio EN2 albo wgraj własną próbkę.");
  } catch (error) {
    status.textContent = error.message;
  }
}

function selectRevoicedItem(strref) {
  const item = ui.revoicedCoverageItems.find((entry) => entry.source === "revoiced" && entry.strref === Number(strref));
  ui.revoicedSelectedItem = item || null;
  const referenceButton = byId("revoicedUseEnglishReference");
  referenceButton.disabled = !ui.revoicedSelectedItem || Boolean(ui.revoicedSelectedItem.en2_audio_ignored);
  referenceButton.textContent = ui.revoicedSelectedItem?.en2_audio_ignored
    ? `${localizedText("EN ma pierwszeństwo. Audio EN2 pominięte.")}`
    : ui.revoicedSelectedItem
    ? `${localizedText("Użyj audio EN2 dla STRREF")} ${formatNumber(ui.revoicedSelectedItem.strref)} ${localizedText("jako próbki głosu")}`
    : localizedText("Wybierz wpis, aby użyć jego audio EN2 jako próbki głosu");
  document.querySelectorAll("[data-revoiced-card]").forEach((card) => card.classList.toggle("is-selected", Number(card.dataset.revoicedCard) === Number(strref)));
}

async function useRevoicedEnglishReference() {
  const item = ui.revoicedSelectedItem;
  if (!item) return;
  const speakerId = ui.revoicedSelectedSpeakerId;
  const message = localizedText("Ta operacja zastąpi aktywną próbkę głosu wybranego profilu. Kontynuować?");
  if (!window.confirm(message)) return;
  const status = byId("revoicedVoiceStatus");
  status.textContent = localizedText("Przygotowuję angielską próbkę EN2…");
  try {
    const response = await fetch(`/api/revoiced/${item.strref}/audio`);
    if (!response.ok) throw new Error(localizedText("Nie udało się odczytać audio EN2."));
    const file = new File([await response.blob()], `${item.resref || `VV${item.strref}`}.wav`, { type: "audio/wav" });
    const form = new FormData();
    form.append("file", file);
    form.append("transcript", item.source_english_text || "");
    form.append("reference_language", "en");
    await api(`/api/voices/${encodeURIComponent(speakerId)}/upload`, { method: "POST", body: form });
    if (ui.revoicedSelectedSpeakerId === speakerId) await refreshRevoicedVoiceStatus();
    showToast(localizedText("Ustawiono audio EN2 jako aktywną próbkę wybranego profilu."));
  } catch (error) {
    status.textContent = error.message;
    showToast(error.message, true);
  }
}

async function uploadRevoicedOwnReference(file) {
  const status = byId("revoicedVoiceStatus");
  const form = new FormData();
  form.append("file", file);
  form.append("transcript", byId("revoicedOwnReferenceTranscript").value.trim());
  form.append("reference_language", byId("revoicedReferenceLanguage").value);
  status.textContent = localizedText("Zapisuję własną próbkę głosu…");
  try {
    await api(`/api/voices/${encodeURIComponent(ui.revoicedSelectedSpeakerId)}/upload`, { method: "POST", body: form });
    await refreshRevoicedVoiceStatus();
    showToast(localizedText("Ustawiono własną próbkę jako aktywne źródło profilu."));
  } catch (error) {
    status.textContent = error.message;
    showToast(error.message, true);
  }
}

async function generateRevoicedPolishAudio(strref, button) {
  if (ui.revoicedBatchRunning) return;
  const card = button.closest("[data-revoiced-card]");
  const text = card?.querySelector(`[data-revoiced-text="${strref}"]`)?.value.trim() || "";
  const speakerId = card?.querySelector(`[data-revoiced-voice="${strref}"]`)?.value || "narrator";
  const status = card?.querySelector(`[data-revoiced-generation-status="${strref}"]`);
  if (!text) {
    showToast(localizedText("Wpisz polski tekst przed generowaniem."), true);
    return;
  }
  button.disabled = true;
  if (status) status.textContent = localizedText("Generuję…");
  try {
    await api(`/api/revoiced/${strref}/polish-audio`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ speaker_id: speakerId, text }),
    });
    if (status) status.textContent = localizedText("Zapisano polskie audio.");
    await loadRevoicedCoverage({ force: true });
  } catch (error) {
    if (status) status.textContent = error.message;
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

async function saveRevoicedVoiceRoute(strref, speakerId, select) {
  select.disabled = true;
  try {
    await api(`/api/revoiced/${strref}/voice-route`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ speaker_id: speakerId }),
    });
    const item = ui.revoicedCoverageItems.find((entry) => entry.strref === Number(strref));
    if (item) item.voice_route = speakerId;
    const selected = ui.revoicedBatchSelection.get(Number(strref));
    if (selected) ui.revoicedBatchSelection.set(Number(strref), { ...selected, speaker_id: speakerId });
    showToast(localizedText("Zapisano głos dla tej kwestii."));
  } catch (error) {
    showToast(error.message, true);
  } finally {
    select.disabled = false;
  }
}

async function saveRevoicedTrim(button) {
  const sampleId = button.dataset.revoicedAudioId;
  const card = button.closest("[data-revoiced-card]");
  const speakerId = card?.querySelector(`[data-revoiced-voice="${button.dataset.revoicedStrref}"]`)?.value || button.dataset.revoicedAudioSpeaker || "narrator";
  const start = Number.parseFloat(card?.querySelector(`[data-revoiced-trim-start="${sampleId}"]`)?.value);
  const end = Number.parseFloat(card?.querySelector(`[data-revoiced-trim-end="${sampleId}"]`)?.value);
  const transcript = card?.querySelector(`[data-revoiced-trim-text="${sampleId}"]`)?.value.trim() || "";
  button.disabled = true;
  try {
    await api(`/api/voices/${encodeURIComponent(speakerId)}/trim`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source_audio_id: sampleId, start_seconds: start, end_seconds: end, transcript }),
    });
    showToast(localizedText("Wycinek zapisano jako próbkę aktywnego profilu."));
    await loadRevoicedCoverage({ force: true });
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

function useGamePolishText(button) {
  const strref = Number(button.dataset.useGamePolish);
  const item = ui.revoicedCoverageItems.find((entry) => entry.strref === strref);
  const card = button.closest("[data-revoiced-card]");
  const textarea = card?.querySelector(`[data-revoiced-text="${strref}"]`);
  if (!item || !textarea || !item.polish_text) return;
  if (textarea.value.trim() && textarea.value.trim() !== item.polish_text.trim() && !window.confirm(localizedText("Zastąpić tekst ręczny tłumaczeniem z polskiego TLK?"))) return;
  textarea.value = item.polish_text;
  textarea.dispatchEvent(new Event("input", { bubbles: true }));
}

async function setRevoicedPolishAudioApproval(strref, sampleId, approved, button = null) {
  const previousText = button?.textContent || "";
  if (button) {
    button.disabled = true;
    button.textContent = localizedText("Zatwierdzam…");
  }
  try {
    await api(`/api/revoiced/${strref}/polish-audio/${encodeURIComponent(sampleId)}/approval`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved }),
    });
    showToast(approved ? localizedText("Zatwierdzono nagranie do eksportu moda.") : localizedText("Cofnięto zatwierdzenie nagrania."));
    void refreshAfterRevoicedApproval().catch((error) => {
      showToast(`Zapisano zatwierdzenie, ale odświeżenie widoku nie powiodło się: ${error.message}`, true);
    });
  } catch (error) {
    showToast(error.message, true);
    if (button?.isConnected) {
      button.disabled = false;
      button.textContent = previousText;
    }
  }
}

async function refreshAfterRevoicedApproval() {
  const refreshes = [refreshSummary()];
  refreshes.push(ui.dialogueSource === "sigil" ? loadSigilCatalog() : loadRevoicedCoverage({ force: true }));
  const results = await Promise.allSettled(refreshes);
  const failedRefresh = results.find((result) => result.status === "rejected");
  if (failedRefresh) throw failedRefresh.reason;
}

async function refreshAfterRevoicedChange() {
  const refreshes = [
    refreshSummary(),
    refreshCharacters(),
    refreshDialogues(),
    refreshPackageReadiness(),
    refreshNameless(),
    loadRevoicedCoverage({ force: true }),
  ];
  if (ui.dialogueSource === "sigil") refreshes.push(loadSigilCatalog());
  const results = await Promise.allSettled(refreshes);
  const failedRefresh = results.find((result) => result.status === "rejected");
  if (failedRefresh) {
    const reason = failedRefresh.reason?.message || String(failedRefresh.reason);
    throw new Error("Zmiana audio EN2 została zapisana, ale nie udało się odświeżyć wszystkich liczników: " + reason);
  }
}

async function refreshAfterSigilCatalogAudioChange() {
  const refreshes = [
    refreshSummary(),
    refreshCharacters(),
    refreshDialogues(),
    refreshNameless(),
    refreshPackageReadiness(),
    loadSigilCatalog(),
  ];
  if (byId("sigilCatalogAudioHistory").open) refreshes.push(loadSigilCatalogAudioHistory());
  const results = await Promise.allSettled(refreshes);
  const failedRefresh = results.find((result) => result.status === "rejected");
  if (failedRefresh) {
    const reason = failedRefresh.reason?.message || String(failedRefresh.reason);
    throw new Error("Zmiana została zapisana, ale nie udało się odświeżyć wszystkich widoków: " + reason);
  }
}

function renderRevoicedCoverage(result) {
  const summary = result.summary || {};
  const summaryValues = [
    [localizedText("Wpisy EN2"), summary.revoiced_lines],
    [localizedText("Wspólne STRREF-y"), summary.shared_strrefs],
    [localizedText("Tylko EN2"), summary.revoiced_only_strrefs],
    [localizedText("Tylko nasz manifest"), summary.project_only_strrefs],
    [localizedText("Zgodny tekst EN"), summary.english_text_matches],
    [localizedText("Tekst EN różny"), summary.english_text_differs],
  ];
  byId("revoicedCoverageSummary").innerHTML = summaryValues.map(([label, value]) => `<article><span class="label">${escapeHtml(label)}</span><strong>${formatNumber(Number(value) || 0)}</strong></article>`).join("");
  byId("revoicedCoverageAdditionalSummary").textContent = `${localizedText("Tylko w EN2: DLG")}: ${formatNumber(summary.source_only_dialogue_strrefs || 0)} · ${localizedText("poza DLG")}: ${formatNumber(summary.source_only_read_aloud_candidates || 0)} · ${localizedText("kandydaci poza DLG z polskim tekstem")}: ${formatNumber(summary.source_only_read_aloud_with_polish_text || 0)} · ${localizedText("dodatkowe DLG z polskim tekstem")}: ${formatNumber(summary.source_only_dialogue_with_polish_text || 0)}.`;
  byId("revoicedCoverageCount").textContent = `${formatNumber(result.total || 0)} ${localizedText("wpisów")}`;
  byId("revoicedCoveragePage").textContent = `${localizedText("Strona")} ${result.page || 1} / ${result.pages || 1}`;
  byId("revoicedCoveragePageInput").max = String(result.pages || 1);
  byId("revoicedCoveragePageInput").value = String(result.page || 1);
  byId("revoicedCoveragePrevious").disabled = (result.page || 1) <= 1;
  byId("revoicedCoverageNext").disabled = (result.page || 1) >= (result.pages || 1);
  const list = byId("revoicedCoverageList");
  updateRevoicedDialogResourceOptions(result.dialog_groups || []);
  if (result.error) {
    list.innerHTML = `<div class="revoiced-coverage-empty" role="status">${escapeHtml(result.error)}</div>`;
    return;
  }
  if (!result.dialogue_index_complete) {
    list.innerHTML = `<div class="revoiced-coverage-warning" role="status">${localizedText("Manifest nie zawiera pełnego indeksu DLG. Uruchom ponownie Voice Studio, aby przebudować manifest i uzyskać pełne dopasowanie DLG.")}</div>` + (result.items || []).map(renderRevoicedCoverageItem).join("");
  } else {
    list.innerHTML = (result.items || []).map(renderRevoicedCoverageItem).join("");
  }
  if (!result.items?.length) list.innerHTML += `<div class="revoiced-coverage-empty">${localizedText("Brak wpisów dla tych filtrów.")}</div>`;
  updateRevoicedBulkControls();
}

function updateRevoicedDialogResourceOptions(groups) {
  const select = byId("revoicedCoverageDialogResource");
  const selected = select.value;
  select.innerHTML = `<option value="all">${localizedText("Wszystkie dialogi")}</option>` + groups.map(({ resource, count }) => `<option value="${escapeHtml(resource)}">${escapeHtml(resource)} · ${formatNumber(count)}</option>`).join("");
  select.value = groups.some((group) => group.resource === selected) ? selected : "all";
}

function updateRevoicedBulkControls() {
  const selectable = (item) => {
    if (item.source !== "revoiced" || (item.scope !== "dialogue" && item.category === "unclassified")) return false;
    const card = byId("revoicedCoverageList").querySelector(`[data-revoiced-card="${item.strref}"]`);
    return Boolean(card?.querySelector(`[data-revoiced-text="${item.strref}"]`)?.value.trim() || item.polish_text?.trim());
  };
  byId("revoicedSelectedCount").textContent = formatNumber(ui.revoicedBatchSelection.size);
  byId("revoicedGenerateSelected").disabled = ui.revoicedBatchRunning || !ui.revoicedBatchSelection.size;
  byId("revoicedSelectPage").disabled = ui.revoicedBatchRunning || !ui.revoicedCoverageItems.some(selectable);
  byId("revoicedSelectFiltered").disabled = ui.revoicedBatchRunning || !ui.revoicedCoverageTotal;
  byId("revoicedSelectMissingPage").disabled = ui.revoicedBatchRunning || !ui.revoicedCoverageItems.some((item) => selectable(item) && !item.polish_audio?.length);
  byId("revoicedSelectAllMissing").disabled = ui.revoicedBatchRunning || !ui.revoicedCoverageTotal;
  byId("revoicedClearSelection").disabled = ui.revoicedBatchRunning || !ui.revoicedBatchSelection.size;
  byId("revoicedSpeaker").disabled = ui.revoicedBatchRunning;
}

async function selectAllFilteredRevoiced(audioStatus = byId("revoicedCoverageAudio").value, buttonId = "revoicedSelectFiltered") {
  if (ui.revoicedBatchRunning) return;
  const params = new URLSearchParams({
    scope: byId("revoicedCoverageScope").value,
    compatibility: byId("revoicedCoverageStatus").value,
    group: byId("revoicedCoverageGroup").value,
    voice_use: byId("revoicedCoverageVoiceUse").value,
    quote_structure: byId("revoicedCoverageQuoteStructure").value,
    dialog_resource: byId("revoicedCoverageDialogResource").value,
    audio_status: audioStatus,
    q: byId("revoicedCoverageSearch").value.trim(),
  });
  const button = byId(buttonId);
  button.disabled = true;
  button.textContent = localizedText("Pobieram wyniki filtra…");
  try {
    const result = await api(`/api/revoiced/coverage/selectable?${params.toString()}`);
    const nextSelection = new Map(ui.revoicedBatchSelection);
    for (const item of result.items || []) nextSelection.set(item.strref, { ...item, speaker_id: item.speaker_id || ui.revoicedSelectedSpeakerId || "narrator" });
    ui.revoicedBatchSelection = nextSelection;
    updateRevoicedBulkControls();
    showToast(`Dodano ${formatNumber(result.total || 0)} tekstów do kolejki. Pominięto bez polskiego tekstu: ${formatNumber(result.skipped_missing_polish_text || 0)}; do sklasyfikowania: ${formatNumber(result.skipped_unclassified || 0)}.`);
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.textContent = localizedText(buttonId === "revoicedSelectAllMissing" ? "Zaznacz wszystkie bez audio" : "Zaznacz wszystkie wyniki filtra");
    updateRevoicedBulkControls();
  }
}

function selectRevoicedCoverageItems(items) {
  const nextSelection = new Map(ui.revoicedBatchSelection);
  for (const item of items) {
    const card = byId("revoicedCoverageList").querySelector(`[data-revoiced-card="${item.strref}"]`);
    const text = card?.querySelector(`[data-revoiced-text="${item.strref}"]`)?.value.trim() || item.polish_text || "";
    if (item.source !== "revoiced" || (item.scope !== "dialogue" && item.category === "unclassified") || !text.trim()) continue;
    nextSelection.set(item.strref, { strref: item.strref, text, speaker_id: item.voice_route || ui.revoicedSelectedSpeakerId || "narrator" });
  }
  ui.revoicedBatchSelection = nextSelection;
  renderRevoicedCoverage({ items: ui.revoicedCoverageItems, page: ui.revoicedCoveragePage, pages: ui.revoicedCoveragePages, total: ui.revoicedCoverageTotal });
}

async function generateSelectedRevoiced() {
  if (ui.revoicedBatchRunning) return;
  const items = [...ui.revoicedBatchSelection.values()];
  if (!items.length || !window.confirm(`Wygenerować polskie audio dla ${formatNumber(items.length)} zaznaczonych tekstów?`)) return;
  ui.revoicedBatchRunning = true;
  ui.revoicedBatchStopRequested = false;
  const progress = byId("revoicedBatchProgress");
  progress.hidden = false;
  byId("revoicedStopBatch").hidden = false;
  byId("revoicedStopBatch").disabled = false;
  const failures = [];
  let completed = 0;
  updateRevoicedBulkControls();
  for (const item of items) {
    if (ui.revoicedBatchStopRequested) break;
    const card = byId("revoicedCoverageList").querySelector(`[data-revoiced-card="${item.strref}"]`);
    const text = card?.querySelector(`[data-revoiced-text="${item.strref}"]`)?.value.trim() || item.text;
    const percent = Math.round((completed / items.length) * 100);
    byId("revoicedBatchStatus").textContent = `Generuję STRREF ${formatNumber(item.strref)} · ${formatNumber(completed)} / ${formatNumber(items.length)}`;
    byId("revoicedBatchPercent").textContent = `${percent}%`;
    byId("revoicedBatchBar").style.width = `${percent}%`;
    try {
      if (!text) throw new Error("Brak polskiego tekstu.");
      await api(`/api/revoiced/${item.strref}/polish-audio`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ speaker_id: item.speaker_id || item.voice_route || ui.revoicedSelectedSpeakerId || "narrator", text }),
      });
      const nextSelection = new Map(ui.revoicedBatchSelection);
      nextSelection.delete(item.strref);
      ui.revoicedBatchSelection = nextSelection;
    } catch (error) {
      failures.push(`STRREF ${item.strref}: ${error.message}`);
    }
    completed += 1;
    byId("revoicedBatchSummary").textContent = `Gotowe: ${formatNumber(completed)} / ${formatNumber(items.length)} · błędy: ${formatNumber(failures.length)}${ui.revoicedBatchStopRequested ? " · zatrzymuję kolejkę" : ""}`;
    updateRevoicedBulkControls();
  }
  ui.revoicedBatchRunning = false;
  const stopped = ui.revoicedBatchStopRequested && completed < items.length;
  byId("revoicedBatchStatus").textContent = stopped ? "Kolejka zatrzymana" : failures.length ? "Generowanie zakończone z błędami" : "Generowanie zakończone";
  byId("revoicedBatchPercent").textContent = `${Math.round((completed / items.length) * 100)}%`;
  byId("revoicedBatchBar").style.width = `${Math.round((completed / items.length) * 100)}%`;
  byId("revoicedBatchSummary").textContent = `Wygenerowano: ${formatNumber(completed - failures.length)} · błędy: ${formatNumber(failures.length)} · pozostało w kolejce: ${formatNumber(ui.revoicedBatchSelection.size)}${failures.length ? ` · ${failures.slice(0, 3).join(" · ")}` : ""}`;
  byId("revoicedStopBatch").hidden = true;
  await loadRevoicedCoverage({ force: true });
  updateRevoicedBulkControls();
}

async function loadRevoicedCoverage({ force = false } = {}) {
  if ((!force && ui.revoicedCoverageLoading) || (ui.revoicedCoverageLoaded && !force)) return;
  ui.revoicedCoverageLoading = true;
  const requestId = ++ui.revoicedCoverageRequestId;
  byId("revoicedCoverageList").innerHTML = `<div class="loading-state">${localizedText("Wczytuję porównanie EN2…")}</div>`;
  const params = new URLSearchParams({
    page: String(ui.revoicedCoveragePage),
    page_size: "50",
    group: byId("revoicedCoverageGroup").value,
    scope: byId("revoicedCoverageScope").value,
    compatibility: byId("revoicedCoverageStatus").value,
    voice_use: byId("revoicedCoverageVoiceUse").value,
    quote_structure: byId("revoicedCoverageQuoteStructure").value,
    dialog_resource: byId("revoicedCoverageDialogResource").value,
    audio_status: byId("revoicedCoverageAudio").value,
    q: byId("revoicedCoverageSearch").value.trim(),
  });
  try {
    const result = await api("/api/revoiced/coverage?" + params.toString());
    if (requestId !== ui.revoicedCoverageRequestId) return;
    ui.revoicedCoverageLoaded = true;
    ui.revoicedCoverageSummary = result.summary || {};
    ui.revoicedCoverageItems = result.items || [];
    ui.revoicedCoveragePages = result.pages || 1;
    ui.revoicedCoverageTotal = result.total || 0;
    renderRevoicedVoiceProfiles();
    renderRevoicedCoverage(result);
  } catch (error) {
    if (requestId === ui.revoicedCoverageRequestId) {
      byId("revoicedCoverageList").innerHTML = `<div class="revoiced-coverage-empty" role="alert">${escapeHtml(error.message)}</div>`;
    }
  } finally {
    if (requestId === ui.revoicedCoverageRequestId) ui.revoicedCoverageLoading = false;
  }
}

function renderAsrModel(model) {
  const state = model.state || (model.ready ? "downloaded" : "missing");
  const stateElement = byId("hybridModelState");
  stateElement.dataset.state = state;
  stateElement.dataset.ready = model.ready ? "true" : "false";
  stateElement.textContent = asrModelStateLabels[state] || state;
  byId("hybridModelSummary").textContent = state === "loaded"
    ? `Model działa lokalnie${model.device ? " · " + model.device : ""}. Audio nie opuszcza komputera.`
    : state === "transcribing" ? "Whisper rozpoznaje teraz lokalne nagranie."
      : model.dependencies_ready === false ? "Brakuje wymaganych pakietów w środowisku aplikacji."
        : model.ready ? "Model jest zapisany lokalnie. Wczytaj go, aby rozpocząć pracę."
          : "Pobierz lokalne wagi Whisper. Ta czynność wymaga internetu tylko podczas jednorazowej instalacji.";
  byId("hybridModelPath").textContent = model.path || "Katalog modelu nieznany";
  const free = Number(model.free_bytes);
  byId("hybridModelDevice").textContent = model.device || (state === "loading" ? "Wczytywanie…" : "Automatyczny wybór po wczytaniu");
  byId("hybridModelInstalled").textContent = model.ready
    ? model.loaded ? "Zainstalowane · wczytane" : "Zainstalowane lokalnie"
    : ["downloading", "cancelling"].includes(state) ? `Pobieranie · ${Math.max(0, Math.min(100, Number(model.progress?.percent) || 0))}%` : "Brak · pobierz model";
  const approximateBytes = Number(model.approximate_bytes);
  byId("hybridModelSize").textContent = Number.isFinite(approximateBytes)
    ? `${(approximateBytes / 1_000_000_000).toLocaleString("pl-PL", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} GB`
    : "Około 1,62 GB";
  const revision = String(model.revision || "");
  byId("hybridModelRevision").textContent = revision ? revision.slice(0, 12) : "—";
  byId("hybridModelRevision").title = revision;
  byId("hybridModelDisk").textContent = Number.isFinite(free) ? `${(free / 1_073_741_824).toLocaleString("pl-PL", { maximumFractionDigits: 1 })} GB` : "—";
  const error = byId("hybridModelError");
  error.textContent = model.error || (model.dependencies_ready === false ? "Brak pakietów: " + (model.missing_dependencies || []).join(", ") : "");
  error.hidden = !error.textContent;
  const progress = model.progress || {};
  const showProgress = ["downloading", "cancelling"].includes(state);
  byId("hybridModelProgressWrap").hidden = !showProgress;
  const percent = Math.max(0, Math.min(100, Number(progress.percent) || 0));
  byId("hybridModelProgressLabel").textContent = progress.current_file || "Pobieranie modelu…";
  byId("hybridModelProgressValue").textContent = percent + "% · " + (Number(progress.downloaded_bytes || 0) / 1_048_576).toFixed(0) + " MB";
  byId("hybridModelProgressBar").style.width = percent + "%";
  byId("hybridModelProgressBar").closest("[role=progressbar]").setAttribute("aria-valuenow", String(percent));
  const busy = ["downloading", "cancelling", "loading", "transcribing", "unloading"].includes(state);
  byId("hybridModelInstall").hidden = model.ready || ["downloading", "cancelling", "loading", "unloading", "transcribing"].includes(state);
  byId("hybridModelInstall").disabled = busy || model.dependencies_ready === false;
  byId("hybridModelCancel").hidden = !["downloading", "cancelling"].includes(state);
  byId("hybridModelCancel").disabled = state === "cancelling";
  byId("hybridModelLoad").hidden = !model.ready || model.loaded || busy;
  byId("hybridModelLoad").disabled = model.dependencies_ready === false;
  byId("hybridModelUnload").hidden = !model.loaded || busy;
  byId("hybridModelUnload").disabled = busy;
  byId("hybridTranscribeSelected").disabled = !ui.hybridSelectedIds.size || !model.ready;
  window.clearTimeout(ui.hybridModelTimer);
  if (busy && ui.activeTab === "hybrid-dubbing") ui.hybridModelTimer = window.setTimeout(refreshAsrModel, 900);
  const previousReady = stateElement.dataset.previousReady;
  stateElement.dataset.previousReady = model.ready ? "true" : "false";
  if (previousReady !== undefined && previousReady !== stateElement.dataset.previousReady && ui.hybridDetailLineId) renderHybridDetail();
}

async function refreshAsrModel() {
  try {
    const result = await api("/api/game-dubbing/status");
    renderAsrModel(result.asr_model || {});
    return result.asr_model;
  } catch (error) {
    const state = byId("hybridModelState")?.dataset.state;
    if (["downloading", "cancelling", "loading", "transcribing", "unloading"].includes(state) || ui.hybridQueue.active?.operation === "transcribe" || ["loading_model", "transcription"].includes(ui.hybridJob?.stage)) {
      window.clearTimeout(ui.hybridModelTimer);
      ui.hybridModelTimer = window.setTimeout(() => refreshAsrModel().catch(() => {}), 1500);
      return null;
    }
    throw error;
  }
}

async function changeAsrModel(action) {
  const button = byId(`hybridModel${action[0].toUpperCase()}${action.slice(1)}`);
  button.disabled = true;
  try {
    const result = await api(`/api/game-dubbing/model/${action}`, { method: "POST" });
    renderAsrModel(result.model || {});
    if (!result.accepted && result.state === "error") showToast(result.model?.error || "Nie udało się wykonać operacji na modelu.", true);
    if (action === "install" && result.accepted) showToast("Rozpoczęto pobieranie modelu Whisper. Możesz obserwować postęp w tym panelu.");
    await refreshAsrModel();
  } catch (error) {
    showToast(error.message, true);
    await refreshAsrModel().catch(() => {});
  }
}

async function refreshHybridLines() {
  const requestId = ++ui.hybridRequestId;
  const params = new URLSearchParams({ page: String(ui.hybridPage), page_size: "50", status: ui.hybridStatusFilter, sort: byId("hybridSortFilter").value });
  if (ui.hybridSpeakerFilter) params.set("speaker_id", ui.hybridSpeakerFilter);
  if (ui.hybridGroupFilter) params.set("group_id", ui.hybridGroupFilter);
  if (ui.hybridSearch.trim()) params.set("q", ui.hybridSearch.trim());
  byId("hybridLineList").setAttribute("aria-busy", "true");
  try {
    const result = await api("/api/game-dubbing/lines?" + params.toString());
    if (requestId !== ui.hybridRequestId) return;
    ui.hybridLines = result.items || [];
    ui.hybridLoaded = true;
    ui.hybridTotal = result.total || 0;
    ui.hybridPages = result.pages || 1;
    if (ui.hybridPage > ui.hybridPages) {
      ui.hybridPage = ui.hybridPages;
      await refreshHybridLines();
      return;
    }
    renderHybridStudio(result);
    if (ui.hybridDetailLineId) renderHybridDetail();
  } catch (error) {
    if (requestId === ui.hybridRequestId) byId("hybridLineList").innerHTML = '<div class="hybrid-empty">' + escapeHtml(error.message) + '</div>';
    throw error;
  } finally {
    if (requestId === ui.hybridRequestId) byId("hybridLineList").removeAttribute("aria-busy");
  }
}

function renderHybridStudio(result) {
  const model = result.model || {};
  renderAsrModel(model);
  const counts = result.status_counts || {};
  byId("hybridStudioMetrics").innerHTML = [
    [result.total || 0, "kwestii z polskim dubbingiem gry"],
    [counts.unprocessed || 0, "do rozpoznania"],
    [counts.needs_review || 0, "do sprawdzenia"],
    [counts.ready || 0, "gotowych do generowania"],
    [(counts.candidate || 0) + (counts.promoted || 0), "kandydatów lub aktywnych do kontroli"],
  ].map(([value, label]) => '<div class="hybrid-metric"><strong>' + formatNumber(value) + '</strong><span>' + escapeHtml(label) + '</span></div>').join("");
  byId("hybridResultsCount").textContent = formatNumber(ui.hybridTotal) + " kwestii";
  byId("hybridPageLabel").textContent = `Strona ${ui.hybridPage} z ${ui.hybridPages}`;
  byId("hybridPageInput").value = String(ui.hybridPage);
  byId("hybridPageInput").max = String(ui.hybridPages);
  byId("hybridPreviousPage").disabled = ui.hybridPage <= 1;
  byId("hybridNextPage").disabled = ui.hybridPage >= ui.hybridPages;
  renderHybridRows();
}

function renderHybridRows() {
  const selectedVisible = ui.hybridLines.filter((line) => ui.hybridSelectedIds.has(line.id));
  byId("hybridSelectedCount").textContent = `${ui.hybridSelectedIds.size} zaznaczonych`;
  byId("hybridSelectPage").checked = ui.hybridLines.length > 0 && selectedVisible.length === ui.hybridLines.length;
  byId("hybridClearSelection").disabled = !ui.hybridSelectedIds.size;
  byId("hybridTranscribeSelected").disabled = !ui.hybridSelectedIds.size || byId("hybridModelState").dataset.ready !== "true";
  byId("hybridComposeSelected").disabled = !ui.hybridSelectedIds.size;
  if (!ui.hybridLines.length) {
    byId("hybridLineList").innerHTML = '<p class="hybrid-empty">Brak kwestii w tym widoku.</p>';
    return;
  }
  const sorted = [...ui.hybridLines].sort((a, b) => {
    const sort = byId("hybridSortFilter").value;
    if (sort === "strref") return Number(a.strref) - Number(b.strref);
    if (sort === "character") return String(a.speaker_name).localeCompare(String(b.speaker_name)) || Number(a.strref) - Number(b.strref);
    if (sort === "review") {
      const priority = { needs_review: 0, stale: 1, error: 2, unprocessed: 3, ready: 4, candidate: 5, promoted: 6 };
      return (priority[a.hybrid_status] ?? 99) - (priority[b.hybrid_status] ?? 99);
    }
    return Number(a.strref) - Number(b.strref);
  });
  byId("hybridLineList").innerHTML = sorted.map(renderHybridLineRow).join("");
  byId("hybridLineList").querySelectorAll("[data-hybrid-select]").forEach((input) => input.addEventListener("change", () => {
    const next = new Set(ui.hybridSelectedIds);
    if (input.checked && next.size >= 250) {
      input.checked = false;
      showToast("Jedna kolejka może zawierać maksymalnie 250 kwestii.", true);
      return;
    }
    if (input.checked) next.add(input.dataset.hybridSelect); else next.delete(input.dataset.hybridSelect);
    ui.hybridSelectedIds = next;
    renderHybridRows();
  }));
  byId("hybridLineList").querySelectorAll("[data-hybrid-open]").forEach((button) => button.addEventListener("click", () => openHybridDetail(button.dataset.hybridOpen)));
}

function renderHybridLineRow(line) {
  const status = line.hybrid_status || "unprocessed";
  const record = line.hybrid_dubbing || {};
  const match = record.matched_words && record.target_words
    ? `${formatNumber(record.matched_words)} / ${formatNumber(record.target_words)} słów`
    : "Dopasowanie nieocenione";
  const excerpt = line.polish_text || line.source_polish_text || "Brak polskiego tekstu.";
  const gameSegments = (record.segments || []).filter((segment) => segment.source === "game").length;
  const aiSegments = (record.segments || []).filter((segment) => segment.source === "ai").length;
  const audio = audioControl(line.original_dubbing_url, `Oryginalne audio gry · STRREF ${line.strref} · ${line.speaker_name || "nieznana postać"}`);
  return `<article class="hybrid-line-row" data-hybrid-row="${escapeHtml(line.id)}">
    <label class="hybrid-line-check"><input type="checkbox" data-hybrid-select="${escapeHtml(line.id)}"${ui.hybridSelectedIds.has(line.id) ? " checked" : ""} aria-label="Zaznacz STRREF ${line.strref}"></label>
    <div class="hybrid-line-identity"><strong>STRREF ${line.strref}</strong><span>${escapeHtml(ORIGINAL_RESREF_LABEL(line))} · ${escapeHtml(line.speaker_name || "—")}</span></div>
    <div class="hybrid-line-copy"><p>${escapeHtml(excerpt)}</p><div class="hybrid-line-audio"><span class="label">ORYGINALNE AUDIO Z GRY</span>${audio}</div><small>${gameSegments} z gry · ${aiSegments} AI</small></div>
    <span class="hybrid-status-chip" data-state="${escapeHtml(status)}">${escapeHtml(hybridStatusLabels[status] || status)}</span>
    <span class="hybrid-line-match">${escapeHtml(match)}</span>
    <button type="button" class="button button-quiet" data-hybrid-open="${escapeHtml(line.id)}">Otwórz szczegóły</button>
  </article>`;
}

function changeHybridPage(page) {
  if (!Number.isInteger(page) || page < 1 || page > ui.hybridPages) return;
  ui.hybridPage = page;
  refreshHybridLines().catch((error) => showToast(error.message, true));
}

function ORIGINAL_RESREF_LABEL(line) {
  const match = String(line.original_dubbing_url || "").match(/\/([^/]+)\/audio(?:\?|$)/);
  return match ? match[1].toUpperCase() : "polski dubbing";
}

function hybridLineFromAnyList(lineId) {
  return ui.hybridLines.find((line) => line.id === lineId)
    || ui.items.find((line) => line.id === lineId)
    || ui.sigilCatalogItems.flatMap((item) => item.managed_lines || []).find((line) => line.id === lineId);
}

function openHybridDetail(lineId) {
  ui.hybridDetailLineId = lineId;
  renderHybridDetail();
  byId("hybridDetailPanel").scrollIntoView({ behavior: "smooth", block: "start" });
}

function openHybridStudioForLine(lineId) {
  const line = hybridLineFromAnyList(lineId);
  ui.hybridDetailLineId = lineId;
  ui.hybridPage = 1;
  ui.hybridStatusFilter = "all";
  ui.hybridSpeakerFilter = "";
  ui.hybridGroupFilter = "";
  ui.hybridSearch = line ? String(line.strref) : "";
  ui.hybridLoaded = false;
  byId("hybridSearch").value = ui.hybridSearch;
  byId("hybridStatusFilter").value = "all";
  byId("hybridSpeakerFilter").value = "";
  byId("hybridGroupFilter").value = "";
  document.querySelector('[data-studio-tab="hybrid-dubbing"]')?.click();
}

function renderHybridDetail() {
  const panel = byId("hybridDetailPanel");
  const line = hybridLineFromAnyList(ui.hybridDetailLineId);
  if (!line) { panel.hidden = true; panel.innerHTML = ""; return; }
  const resref = ORIGINAL_RESREF_LABEL(line);
  panel.hidden = false;
  panel.innerHTML = '<header class="hybrid-detail-header"><div><span class="label">SZCZEGÓŁY · ' + escapeHtml(resref) + '</span><h3 id="hybridDetailHeading">STRREF ' + line.strref + ' · ' + escapeHtml(line.speaker_name) + '</h3></div><button type="button" class="button button-quiet" data-hybrid-close>Szczegóły ✓</button></header><div class="hybrid-detail-source"><div class="hybrid-detail-audio"><span class="label">ORYGINALNY POLSKI DUBBING · ' + escapeHtml(resref) + '</span><audio controls preload="none" src="' + escapeHtml(line.original_dubbing_url || "") + '" aria-label="Odsłuch oryginalnego dubbingu STRREF ' + line.strref + '"></audio></div><div><span class="label">TEKST POLSKI · CEL DOPASOWANIA</span><p>' + escapeHtml(line.polish_text || "Brak polskiego tekstu.") + '</p></div></div><article data-line="' + escapeHtml(line.id) + '">' + renderHybridDubbingControl(line, 4) + '</article>';
  panel.querySelector("[data-hybrid-close]").addEventListener("click", () => { ui.hybridDetailLineId = ""; panel.hidden = true; });
  bindHybridDetailActions(panel);
}

function bindHybridDetailActions(container) {
  container.querySelectorAll("[data-hybrid-transcribe]").forEach((button) => button.addEventListener("click", () => runHybridJob(button.dataset.hybridTranscribe, "/api/game-dubbing/" + encodeURIComponent(button.dataset.hybridTranscribe) + "/transcribe")));
  container.querySelectorAll("[data-hybrid-compose]").forEach((button) => button.addEventListener("click", () => runHybridJob(button.dataset.hybridCompose, "/api/game-dubbing/" + encodeURIComponent(button.dataset.hybridCompose) + "/compose")));
  container.querySelectorAll("[data-hybrid-save]").forEach((button) => button.addEventListener("click", () => saveHybridSegments(button)));
  container.querySelectorAll("[data-hybrid-promote]").forEach((button) => button.addEventListener("click", () => performHybridAction(button, "/api/game-dubbing/" + encodeURIComponent(button.dataset.hybridPromote) + "/promote")));
  container.querySelectorAll("[data-hybrid-delete]").forEach((button) => button.addEventListener("click", () => performHybridAction(button, "/api/game-dubbing/" + encodeURIComponent(button.dataset.hybridDelete) + "/candidate", "DELETE")));
  container.querySelectorAll("[data-hybrid-cancel]").forEach((button) => button.addEventListener("click", () => cancelHybridLineJob(button.dataset.hybridCancel)));
}

async function showHybridPreflight(operation) {
  const ids = [...ui.hybridSelectedIds].slice(0, 250);
  if (!ids.length) return;
  try {
    const result = await api("/api/game-dubbing/preflight", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ operation, line_ids: ids }) });
    ui.hybridPreflight = { operation, items: result.items || [] };
    const eligible = result.items.filter((item) => item.eligible).length;
    const blocked = result.items.filter((item) => !item.eligible);
    byId("hybridPreflightPanel").hidden = false;
    byId("hybridPreflightPanel").innerHTML = '<strong>' + (operation === "transcribe" ? "Sprawdzenie przed rozpoznaniem" : "Sprawdzenie przed generowaniem") + '</strong><span>' + eligible + ' gotowych · ' + blocked.length + ' pominiętych z wyjaśnieniem.</span>' + (blocked.length ? '<ul>' + blocked.slice(0, 30).map((item) => '<li>STRREF ' + item.strref + ': ' + escapeHtml(item.reason || "niedostępne") + '</li>').join("") + (blocked.length > 30 ? '<li>…i ' + (blocked.length - 30) + ' kolejnych</li>' : "") + '</ul>' : "") + '<div class="hybrid-preflight-actions"><button type="button" class="button button-quiet" data-hybrid-preflight-cancel>Wróć</button><button type="button" class="button button-primary" data-hybrid-preflight-confirm' + (eligible ? "" : " disabled") + '>Dodaj gotowe (' + eligible + ') do kolejki</button></div>';
    byId("hybridPreflightPanel").querySelector("[data-hybrid-preflight-cancel]").addEventListener("click", () => { ui.hybridPreflight = null; byId("hybridPreflightPanel").hidden = true; });
    byId("hybridPreflightPanel").querySelector("[data-hybrid-preflight-confirm]").addEventListener("click", enqueueHybridPreflight);
  } catch (error) { showToast(error.message, true); }
}

async function enqueueHybridPreflight() {
  const preflight = ui.hybridPreflight;
  if (!preflight) return;
  const lineIds = preflight.items.filter((item) => item.eligible).map((item) => item.line_id);
  try {
    await api("/api/game-dubbing/queue", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ operation: preflight.operation, line_ids: lineIds }) });
    ui.hybridSelectedIds = new Set();
    ui.hybridPreflight = null;
    byId("hybridPreflightPanel").hidden = true;
    await refreshHybridQueue();
    renderHybridRows();
    showToast("Dodano kwestie do lokalnej kolejki.");
  } catch (error) { showToast(error.message, true); await refreshHybridQueue(); }
}

async function refreshHybridQueue() {
  try {
    ui.hybridQueue = await api("/api/game-dubbing/queue");
    renderHybridQueue();
  } catch (error) {
    const message = '<p class="hybrid-empty">' + escapeHtml(error.message) + '</p>';
    byId("hybridQueueContent").innerHTML = message;
    byId("sigilCatalogHybridQueueContent").innerHTML = message;
  }
}

async function showSigilHybridPreflight(operation) {
  const lineIds = [...new Set(ui.sigilCatalogSelectedLineIds)];
  const panel = byId("sigilCatalogHybridPreflight");
  if (!lineIds.length || lineIds.length > 250) return;
  const buttons = byId("sigilCatalogHybridTools").querySelectorAll("[data-sigil-hybrid-operation]");
  buttons.forEach((button) => { button.disabled = true; });
  panel.hidden = false;
  panel.textContent = "Sprawdzam zaznaczone kwestie…";
  try {
    const result = await api("/api/game-dubbing/preflight", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ operation, line_ids: lineIds }),
    });
    ui.sigilHybridPreflight = { operation, items: result.items || [] };
    const eligible = ui.sigilHybridPreflight.items.filter((item) => item.eligible).length;
    const blocked = ui.sigilHybridPreflight.items.filter((item) => !item.eligible);
    panel.innerHTML = '<strong>' + (operation === "transcribe" ? "Sprawdzenie przed rozpoznaniem" : "Sprawdzenie przed generowaniem") + '</strong><span>' + eligible + ' gotowych · ' + blocked.length + ' pominiętych z wyjaśnieniem.</span>' + (blocked.length ? '<ul>' + blocked.slice(0, 30).map((item) => '<li>STRREF ' + Number(item.strref) + ': ' + escapeHtml(item.reason || "niedostępne") + '</li>').join("") + (blocked.length > 30 ? '<li>…i ' + (blocked.length - 30) + ' kolejnych</li>' : "") + '</ul>' : "") + '<div class="hybrid-preflight-actions"><button type="button" class="button button-quiet" data-sigil-hybrid-preflight-cancel>Wróć</button><button type="button" class="button button-primary" data-sigil-hybrid-preflight-confirm' + (eligible ? "" : " disabled") + '>Dodaj gotowe (' + eligible + ') do kolejki</button></div>';
  } catch (error) {
    panel.textContent = error.message;
  } finally {
    buttons.forEach((button) => { button.disabled = ui.sigilCatalogSelectedLineIds.length === 0 || ui.sigilCatalogSelectedLineIds.length > 250; });
  }
}

async function enqueueSigilHybridPreflight() {
  const preflight = ui.sigilHybridPreflight;
  if (!preflight) return;
  const lineIds = preflight.items.filter((item) => item.eligible).map((item) => item.line_id);
  try {
    await api("/api/game-dubbing/queue", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ operation: preflight.operation, line_ids: lineIds }),
    });
    ui.sigilHybridPreflight = null;
    byId("sigilCatalogHybridPreflight").hidden = true;
    await refreshHybridQueue();
    showToast("Dodano kwestie do lokalnej kolejki dubbingu hybrydowego.");
  } catch (error) {
    showToast(error.message, true);
    await refreshHybridQueue();
  }
}

function renderHybridQueue() {
  const jobs = ui.hybridQueue.jobs || [];
  const content = jobs.length ? jobs.map((job) => {
    const rows = (job.items || []).map((item) => '<li data-state="' + escapeHtml(item.state) + '"><strong>STRREF ' + item.strref + '</strong><span>' + escapeHtml(item.message || item.error || item.stage || item.state) + '</span><span>' + (item.state === "completed" ? "GOTOWE" : item.state === "failed" ? "BŁĄD" : item.state === "skipped" ? "POMINIĘTO" : item.state === "running" ? (item.percent || 0) + "%" : item.state.toUpperCase()) + '</span></li>').join("");
    return '<article class="hybrid-queue-job"><div class="hybrid-queue-job-heading"><strong>' + (job.operation === "transcribe" ? "Rozpoznawanie lokalne" : "Generowanie brakujących fragmentów") + ' · ' + escapeHtml(job.state.toUpperCase()) + '</strong><span>' + escapeHtml(job.message || "") + '</span></div><div class="hybrid-queue-progress-heading"><span>' + formatNumber(job.completed || 0) + ' / ' + formatNumber(job.total || job.items?.length || 0) + ' zakończonych · ' + formatNumber(job.failed || 0) + ' błędów · ' + formatNumber(job.skipped || 0) + ' pominiętych</span><strong>' + (job.percent || 0) + '%</strong></div><div class="hybrid-progress-track" role="progressbar" aria-label="Postęp kolejki" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + (job.percent || 0) + '"><span style="width:' + Math.max(0, Math.min(100, Number(job.percent) || 0)) + '%"></span></div><ul class="hybrid-queue-item-list">' + rows + '</ul></article>';
  }).join("") : '<p class="hybrid-empty">Brak zadań w kolejce. Najpierw rozpoznaj nagrania, sprawdź podział, a potem dodaj gotowe kwestie do generowania.</p>';
  byId("hybridQueueContent").innerHTML = content;
  byId("sigilCatalogHybridQueueContent").innerHTML = content;
  const active = ui.hybridQueue.active;
  byId("hybridCancelCurrent").hidden = !active || active.state !== "running";
  byId("hybridCancelQueue").hidden = !active;
  const retryable = jobs.find((job) => ["partial", "failed", "cancelled", "interrupted"].includes(job.state) && job.items?.some((item) => ["failed", "cancelled", "interrupted", "queued"].includes(item.state)));
  byId("hybridRetryQueue").hidden = !retryable;
  byId("hybridRetryQueue").dataset.hybridRetry = retryable?.id || "";
  byId("sigilCatalogHybridTools").querySelector("[data-sigil-hybrid-cancel-current]").hidden = !active || active.state !== "running";
  byId("sigilCatalogHybridTools").querySelector("[data-sigil-hybrid-cancel-queue]").hidden = !active;
  const sigilRetry = byId("sigilCatalogHybridTools").querySelector("[data-sigil-hybrid-retry]");
  sigilRetry.hidden = !retryable;
  sigilRetry.dataset.sigilHybridRetry = retryable?.id || "";
  if (active?.operation === "transcribe") refreshAsrModel().catch(() => {});
  window.clearTimeout(ui.hybridQueueTimer);
  const sigilQueueVisible = !byId("sigilCatalogView").hidden && byId("sigilCatalogHybridTools").open;
  if (active && (ui.activeTab === "hybrid-dubbing" || sigilQueueVisible)) ui.hybridQueueTimer = window.setTimeout(refreshHybridQueue, 1000);
}

async function cancelHybridBatch(mode) {
  const job = ui.hybridQueue.active;
  if (!job) return;
  try {
    await api(`/api/game-dubbing/queue/${encodeURIComponent(job.id)}/cancel`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode }) });
    await refreshHybridQueue();
  } catch (error) { showToast(error.message, true); }
}

async function retryHybridBatch(jobId) {
  try {
    await api(`/api/game-dubbing/queue/${encodeURIComponent(jobId)}/retry`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    await refreshHybridQueue();
  } catch (error) { showToast(error.message, true); }
}

async function runHybridJob(lineId, endpoint) {
  try {
    const started = await api(endpoint, { method: "POST" });
    ui.hybridJob = { id: started.job_id, line_id: lineId, state: "queued", percent: 0, message: "Zadanie w kolejce…" };
    if (byId("sigilCatalogList").querySelector(`[data-sigil-line="${CSS.escape(lineId)}"]`)) await loadSigilCatalog();
    else renderDialogues();
    renderHybridDetail();
    await watchHybridJob(ui.hybridJob);
  } catch (error) {
    ui.hybridJob = null;
    if (byId("sigilCatalogList").querySelector(`[data-sigil-line="${CSS.escape(lineId)}"]`)) await loadSigilCatalog();
    else renderDialogues();
    renderHybridDetail();
    showToast(error.message, true);
  }
}

async function cancelHybridLineJob(jobId) {
  try {
    const lineId = ui.hybridJob?.line_id;
    const job = await api("/api/game-dubbing/jobs/" + encodeURIComponent(jobId) + "/cancel", { method: "POST" });
    ui.hybridJob = job;
    if (lineId && byId("sigilCatalogList").querySelector(`[data-sigil-line="${CSS.escape(lineId)}"]`)) await loadSigilCatalog();
    else renderDialogues();
    renderHybridDetail();
  } catch (error) { showToast(error.message, true); }
}

async function watchHybridJob(initialJob) {
  const jobId = initialJob?.id;
  const lineId = initialJob?.line_id;
  if (!jobId || !lineId) return;
  ui.hybridJob = initialJob;
  renderDialogues();
  renderHybridDetail();
  while (ui.hybridJob?.id === jobId) {
      await new Promise((resolve) => window.setTimeout(resolve, 900));
      const job = await api("/api/game-dubbing/jobs/" + encodeURIComponent(jobId));
      ui.hybridJob = job;
      if (["loading_model", "transcription"].includes(job.stage)) refreshAsrModel().catch(() => {});
      const card = [...byId("dialogueList").querySelectorAll("[data-line]")].find((item) => item.dataset.line === lineId)
        || [...byId("sigilCatalogList").querySelectorAll("[data-sigil-line]")].find((item) => item.dataset.sigilLine === lineId)
        || [...byId("hybridDetailPanel").querySelectorAll("[data-line]")].find((item) => item.dataset.line === lineId);
      const progress = card?.querySelector(".hybrid-progress");
      if (progress) {
        progress.querySelector("div span").textContent = job.message || "Przetwarzanie…";
        progress.querySelector("div b").textContent = (Number(job.percent) || 0) + "%";
        progress.querySelector(".hybrid-progress-track span").style.width = Math.max(0, Math.min(100, Number(job.percent) || 0)) + "%";
      }
      if (["completed", "failed", "cancelled"].includes(job.state)) {
        ui.hybridJob = null;
        if (job.state === "failed") showToast(job.message || "Zadanie nie powiodło się.", true);
        const refreshes = [refreshHybridLines()];
        if (byId("sigilCatalogList").querySelector(`[data-sigil-line="${CSS.escape(lineId)}"]`)) refreshes.push(loadSigilCatalog());
        else refreshes.push(refreshDialogues());
        await Promise.all(refreshes);
        renderHybridDetail();
        return;
      }
  }
}

async function restoreActiveHybridDubbing() {
  const status = await api("/api/game-dubbing/status");
  if (!status.active) return null;
  ui.hybridJob = status.active;
  return status.active;
}

async function saveHybridSegments(button) {
  const card = button.closest("[data-line], [data-sigil-line]");
  const lineId = card.dataset.line || card.dataset.sigilLine;
  const line = hybridLineFromAnyList(lineId) || { speaker_id: card.dataset.speakerId };
  const segments = [...card.querySelectorAll("[data-hybrid-segment]")].map((element) => {
    const source = element.querySelector("[data-hybrid-source]").value;
    const segment = {
      source,
      text: element.querySelector("[data-hybrid-text]").value,
      speaker_id: "",
      role: element.querySelector("[data-hybrid-role]").value,
      start: source === "game" ? Number(element.querySelector("[data-hybrid-start]").value) : null,
      end: source === "game" ? Number(element.querySelector("[data-hybrid-end]").value) : null,
    };
    segment.speaker_id = segment.role === "narrator" ? "narrator" : line?.canonical_speaker_id || line?.speaker_id;
    return segment;
  });
  button.disabled = true;
  try {
    await api("/api/game-dubbing/" + encodeURIComponent(lineId) + "/transcription", {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        transcript: card.querySelector("[data-hybrid-transcript]").value,
        segments,
        confirm_segments: button.dataset.confirm === "true",
        acknowledge_unmatched_source_words: Boolean(card.querySelector("[data-hybrid-ack-unmatched]")?.checked),
      }),
    });
    const refreshes = [refreshHybridLines()];
    if (card.closest("#sigilCatalogList")) refreshes.push(loadSigilCatalog());
    else refreshes.push(refreshDialogues());
    await Promise.all(refreshes);
  } catch (error) {
    button.disabled = false;
    showToast(error.message, true);
  }
}

async function performHybridAction(button, path, method = "POST") {
  button.disabled = true;
  try {
    await api(path, { method });
    const refreshes = [refreshHybridLines(), refreshSummary(), refreshCharacters(), refreshPackageReadiness()];
    if (button.closest("#sigilCatalogList")) refreshes.push(loadSigilCatalog());
    else refreshes.push(refreshDialogues());
    const results = await Promise.allSettled(refreshes);
    const failedRefresh = results.find((result) => result.status === "rejected");
    const refreshError = failedRefresh ? (failedRefresh.reason?.message || String(failedRefresh.reason)) : "";
    const message = "Zapisano zmianę dubbingu hybrydowego.";
    showToast(refreshError ? message + " Nie udało się odświeżyć wszystkich liczników: " + refreshError : message, Boolean(refreshError));
  } catch (error) {
    button.disabled = false;
    showToast(error.message, true);
  }
}

async function changeOriginalProtection(input) {
  const replacing = input.checked;
  const card = input.closest(".dialogue-card, .sigil-catalog-row");
  card?.classList.toggle("has-original-dubbing-override", replacing);
  input.disabled = true;
  try {
    await api("/api/dialogues/" + encodeURIComponent(input.dataset.replaceOriginal) + "/translation", {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ replace_original: replacing }),
    });
  } catch (error) {
    input.checked = !replacing;
    card?.classList.toggle("has-original-dubbing-override", !replacing);
    input.disabled = false;
    showToast(error.message, true);
    return;
  }
  input.disabled = false;
  scheduleProjectMetricsRefresh();
  if (!input.closest("#sigilCatalogList")) refreshDialogues().catch((error) => showToast(error.message, true));
}

function updateOriginalDubbingBulkButtons() {
  const dubbingFilter = byId("dubbingFilter").value;
  const disabled = ui.dubbingBulkUpdateBusy || Boolean(ui.jobId || ui.hybridJob) || !ui.total || dubbingFilter === "none";
  byId("allowOriginalDubbingOverrideButton").disabled = disabled || dubbingFilter === "override";
  byId("protectOriginalDubbingButton").disabled = disabled || dubbingFilter === "protected";
}

async function setOriginalDubbingForFilteredResults(replacing) {
  if (ui.dubbingBulkUpdateBusy) return;
  ui.dubbingBulkUpdateBusy = true;
  updateOriginalDubbingBulkButtons();
  const query = byId("dialogueSearch").value.trim();
  ui.search = query;
  const payload = {
    replace_original: replacing,
    speaker_id: ui.speakerId,
    group_id: ui.groupId,
    q: query,
    missing_only: ui.missingOnly,
    hide_polish_audio: ui.hidePolishAudio,
    long_resref_only: ui.longResrefOnly,
    audio_status: ui.audioStatus,
    dubbing: byId("dubbingFilter").value,
    voice_structure: byId("voiceStructureFilter").value,
  };
  try {
    const result = await runWithProgress(
      localizedText(replacing ? "Zezwalam AI na zastąpienie oryginalnego dubbingu…" : "Przywracam ochronę oryginalnego dubbingu…"),
      async () => {
        const response = await api("/api/dialogues/dubbing-protection", {
          method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
        });
        ui.selected = response.selected;
        renderSelectionCount();
        await Promise.all([refreshDialogues(), refreshCharacters(), refreshSummary(), refreshPackageReadiness()]);
        return response;
      },
    );
    showToast(localizedText(replacing ? "Zezwolono AI na zastąpienie dubbingu w kwestiach: " : "Przywrócono ochronę dubbingu w kwestiach: ") + formatNumber(result.updated) + " / " + formatNumber(result.matched) + ".");
  } catch (error) {
    showToast(error.message, true);
  } finally {
    ui.dubbingBulkUpdateBusy = false;
    updateOriginalDubbingBulkButtons();
  }
}

function scheduleProjectMetricsRefresh() {
  window.clearTimeout(ui.projectMetricsRefreshTimer);
  ui.projectMetricsRefreshTimer = window.setTimeout(async () => {
    const refreshes = [refreshSummary(), refreshPackageReadiness()];
    if (ui.activeTab === "dialogues" && ui.dialogueSource === "sigil" && !byId("sigilCatalogView").hidden) {
      refreshes.push(loadSigilCatalog());
    }
    const results = await Promise.allSettled(refreshes);
    const failedResult = results.find((result) => result.status === "rejected");
    if (failedResult) showToast(failedResult.reason.message || String(failedResult.reason), true);
  }, 180);
}

function selectablePageLines() {
  return ui.items.filter((line) => !line.polish_text_missing && !line.excluded && !line.silent_audio);
}

function renderDialoguePageControls() {
  byId("resultCount").textContent = formatNumber(ui.total) + " kwestii";
  byId("pageLabel").textContent = "Strona " + ui.page + " z " + ui.pages;
  byId("dialoguePageInput").value = String(ui.page);
  byId("dialoguePageInput").max = String(ui.pages);
  byId("previousPage").disabled = ui.page <= 1;
  byId("nextPage").disabled = ui.page >= ui.pages;
  const selectable = selectablePageLines();
  byId("selectPageButton").disabled = !selectable.length;
  byId("selectPageButton").textContent = selectable.length && selectable.every((item) => item.selected) ? "Odznacz stronę" : "Zaznacz stronę";
  byId("selectAllResultsButton").disabled = !ui.total || Boolean(ui.jobId) || Boolean(ui.selectionBulkInProgress);
  byId("selectPendingAudioButton").disabled = Boolean(ui.selectionBulkInProgress);
}

function renderActingDirectionPanel(line, expandedLines) {
  if (!line.voice_segments?.length) return "";
  const isExpanded = expandedLines.has(line.id) ? " open" : "";
  const intentLabels = {
    neutral: "Domyślne", happy: "Radośnie", sad: "Smutno", angry: "Gniewnie", afraid: "Przestraszenie",
    ironic: "Ironicznie", tender: "Czule", curious: "Z ciekawością", reluctant: "Z niechęcią", disgusted: "Z obrzydzeniem", determined: "Stanowczo",
  };
  const deliveryLabels = {
    neutral: "Domyślne", whisper: "Szept", hiss: "Sycząco", raised: "Podniesiony głos", calm: "Spokojnie", firm: "Stanowczo",
    trembling: "Drżąco", breathy: "Lekko oddechowo", crying: "Płaczliwie", laughing: "Z uśmiechem w głosie", slow: "Wolniej", quick: "Szybciej",
  };
  const cueSummary = (cue) => [
    cue.intent && cue.intent !== "neutral" ? localizedText(intentLabels[cue.intent] || cue.intent) : "",
    cue.delivery && cue.delivery !== "neutral" ? localizedText(deliveryLabels[cue.delivery] || cue.delivery) : "",
  ].filter(Boolean).join(" · ");
  const automaticCues = line.voice_segments.map((segment) => segment.source_acting_cue).filter(Boolean);
  const summary = automaticCues.length
    ? localizedText("Automatycznie:") + " " + automaticCues.map(cueSummary).filter(Boolean).join(" / ")
    : localizedText("Domyślne wykonanie");
  const segments = line.voice_segments.map((segment) => {
    const direction = segment.acting_direction || { intent: "neutral", delivery: "neutral", custom_instruction: "" };
    const disabled = segment.acting_direction_supported ? "" : " disabled";
    const sourceCue = segment.source_acting_cue
      ? '<p class="acting-direction-note acting-source-cue">' + escapeHtml(localizedText("Automatycznie z narracji EN:")) + ' ' + escapeHtml(cueSummary(segment.source_acting_cue) || localizedText("neutralnie")) + '. ' + escapeHtml(localizedText("Ręczne ustawienia wykonania zastępują tę podpowiedź.")) + '</p>'
      : "";
    const option = (value, label, selected) => '<option value="' + value + '"' + (selected ? " selected" : "") + '>' + escapeHtml(localizedText(label)) + "</option>";
    const intentOptions = Object.entries(intentLabels).map(([value, label]) => option(value, label, direction.intent === value)).join("");
    const deliveryOptions = Object.entries(deliveryLabels).map(([value, label]) => option(value, label, direction.delivery === value)).join("");
    return '<section class="acting-direction-segment" data-acting-segment="' + segment.segment_index + '">' +
      '<div class="acting-direction-segment-heading"><strong>' + escapeHtml(segment.speaker_name) + '</strong><span>' + escapeHtml((segment.text || "").slice(0, 115)) + ((segment.text || "").length > 115 ? "…" : "") + '</span></div>' +
      '<div class="acting-direction-fields"><label>' + escapeHtml(localizedText("Intencja wypowiedzi")) + '<select data-acting-intent' + disabled + '>' + intentOptions + '</select></label>' +
      '<label>' + escapeHtml(localizedText("Sposób mówienia")) + '<select data-acting-delivery' + disabled + '>' + deliveryOptions + '</select></label>' +
      '<label class="acting-direction-custom">' + escapeHtml(localizedText("Dodatkowa instrukcja · maks. 240 znaków")) + '<textarea data-acting-custom maxlength="240" rows="2"' + disabled + '>' + escapeHtml(direction.custom_instruction || "") + '</textarea></label></div>' +
      sourceCue +
      (!segment.acting_direction_supported ? '<p class="acting-direction-note">' + escapeHtml(localizedText("Sterowanie ekspresją działa dla VoxCPM2 w trybie kontrolowanym. W trybie wiernym lub Reverb wykonanie wynika z próbki referencyjnej.")) + '</p>' : '') +
      '<div class="acting-direction-actions"><button class="button button-quiet" data-save-acting="' + escapeHtml(line.id) + '" data-segment-index="' + segment.segment_index + '"' + disabled + '>' + escapeHtml(localizedText("Zapisz wykonanie")) + '</button></div></section>';
  }).join("");
  return '<details class="acting-direction" data-acting-panel-line="' + escapeHtml(line.id) + '"' + isExpanded + '><summary>' + escapeHtml(localizedText("Kierunek wykonania")) + '<span class="acting-cue-summary">' + escapeHtml(summary) + '</span></summary><div class="acting-direction-content">' + segments + '</div></details>';
}

function renderInlineVoiceStyleTools(text, supported) {
  const styles = [
    ["szept", "Szept"], ["syk", "Sycząco"], ["krzyk", "Krzyk"], ["spokojnie", "Spokojnie"], ["stanowczo", "Stanowczo"],
    ["radośnie", "Radośnie"], ["smutno", "Smutno"], ["gniewnie", "Gniewnie"], ["przestraszenie", "Przestraszenie"],
    ["ironicznie", "Ironicznie"], ["czule", "Czule"], ["ciekawie", "Z ciekawością"], ["niechętnie", "Z niechęcią"], ["obrzydliwie", "Z obrzydzeniem"],
    ["drżąco", "Drżąco"], ["płaczliwie", "Płaczliwie"], ["rozbawienie", "Z uśmiechem w głosie"], ["wolno", "Wolniej"], ["szybko", "Szybciej"],
  ];
  const hasMarker = /<(?:szept|syk|krzyk|spokojnie|stanowczo|radośnie|smutno|gniewnie|przestraszenie|ironicznie|czule|ciekawie|niechętnie|obrzydliwie|drżąco|płaczliwie|rozbawienie|wolno|szybko)>/i.test(text || "");
  const summary = localizedText(hasMarker ? "Znaczniki ekspresji w tekście" : "Dodaj znacznik do zaznaczonego fragmentu");
  const controls = styles.map(([style, label]) => `<button class="button button-quiet" type="button" data-wrap-voice-style="${style}"${supported ? "" : " disabled"}>${escapeHtml(localizedText(label))}</button>`).join("");
  return `<details class="inline-voice-tools"${hasMarker ? ' data-has-inline-marker="true"' : ""}><summary>${escapeHtml(summary)}<span>${escapeHtml(localizedText("VoxCPM2 · tryb kontrolowany"))}</span></summary><div>${controls}</div><small>${escapeHtml(localizedText("Zaznacz fragment tekstu, wybierz sposób wykonania i zapisz polski tekst. Znaczniki nie trafią do moda."))}</small></details>`;
}

function renderDialogues() {
  renderDialoguePageControls();
  updateOriginalDubbingBulkButtons();
  const list = byId("dialogueList");
  const expandedActingLines = new Set(Array.from(list.querySelectorAll("[data-acting-panel-line][open]"), (panel) => panel.dataset.actingPanelLine));
  if (!ui.items.length) {
    renderDialogueListHtml(list, '<div class="loading-card card-surface">Brak kwestii dla wybranych filtrów.</div>');
    return;
  }
  const cardsHtml = ui.items.map((line) => {
    const statusLabels = { waiting: "OCZEKUJE", queued: "W KOLEJCE", generating: "GENEROWANIE", generated: "GOTOWE", stale: "NIEAKTUALNE", approved: "ZATWIERDZONE", error: "BŁĄD", silent: "CISZA" };
    const status = line.status || "waiting";
    const statusTitle = line.approved_with_old_settings
      ? ' title="' + escapeHtml(localizedText("To zatwierdzone audio zachowano, ale powstało przy wcześniejszych ustawieniach wykonania.")) + '"'
      : status === "stale" ? ' title="Zachowane audio różni się od aktualnego podpisu tekstu lub ustawień. Po odsłuchu możesz je zatwierdzić i użyć w paczce."' : "";
    const conflict = line.mapping_conflict ? '<span class="conflict-tag" title="Do paczki trafi ResRef ' + escapeHtml(line.canonical_resref || "brak") + ', ostatnio przypisany w TP2 moda EN.">STRREF WSPÓŁDZIELONY · ' + escapeHtml(line.canonical_speaker_id || "brak wyboru") + ' / ' + escapeHtml(line.canonical_resref || "brak") + '</span>' : "";
    const longResref = line.resref_exceeds_limit ? '<span class="long-resref-tag" title="Oryginalny ResRef moda EN: ' + escapeHtml(line.resref) + '. Do paczki zostanie użyty bezkolizyjny ResRef: ' + escapeHtml(line.package_resref) + '.">RESREF ŹRÓDŁOWY ' + escapeHtml(line.resref) + ' → PACZKA ' + escapeHtml(line.package_resref) + '</span>' : "";
    const translationStatus = line.dubbing_protected && !line.manually_excluded ? "" : line.excluded ? '<span class="conflict-tag">WYKLUCZONA Z PACZKI</span>' : line.silent_audio ? '<span class="group-tag">PUSTY WĘZEŁ · KROPKA · CISZA</span>' : line.polish_text_missing ? '<span class="conflict-tag">BRAK POLSKIEGO TEKSTU</span>' : line.translation_overridden ? '<span class="group-tag">TEKST POPRAWIONY</span>' : "";
    const selectedDisabled = line.polish_text_missing || line.excluded || line.silent_audio;
    const translationValue = line.polish_text_missing ? "" : line.polish_text || "";
    const translationPlaceholder = line.polish_text_missing ? ' placeholder="Wpisz brakujące polskie tłumaczenie…"' : "";
    const translationClass = line.polish_text_missing ? " missing-translation" : "";
    const exclusionLabel = localizedText(line.excluded ? "Przywróć do paczki" : "Wyklucz z paczki");
    const exclusionControl = line.dubbing_protected ? "" : '<button class="button dialogue-action package-exclusion-button ' + (line.excluded ? "is-restore" : "is-exclude") + '" data-exclude="' + escapeHtml(line.id) + '" data-excluded="' + (line.excluded ? "true" : "false") + '" aria-label="' + escapeHtml(exclusionLabel + " · STRREF " + line.strref) + '" title="' + escapeHtml(exclusionLabel) + '"><span aria-hidden="true">' + (line.excluded ? "↻" : "⊘") + '</span> ' + escapeHtml(exclusionLabel) + '</button>';
    const group = '<span class="group-tag">' + escapeHtml(line.group_name) + '</span>';
    const voiceRoute = line.voice_segments?.length > 1 || line.voice_segments?.some((segment) => segment.role === "narrator")
      ? '<span class="voice-route-tag" title="Głosy używane w kolejności podczas generowania">GŁOSY · ' + escapeHtml(line.voice_segments.map((segment) => segment.speaker_name).join(" → ")) + '</span>'
      : "";
    const useVoice = '<button class="button button-quiet dialogue-action voice-use-compact" data-voice-line="' + escapeHtml(line.id) + '" aria-label="' + escapeHtml(localizedText("Ustaw nagranie jako próbkę głosu dla")) + ' ' + escapeHtml(line.speaker_name) + '" title="' + escapeHtml(localizedText("Ustaw próbkę głosu dla:")) + ' ' + escapeHtml(line.speaker_name) + '"><span aria-hidden="true">♪</span> ' + escapeHtml(localizedText("Ustaw jako próbkę")) + '</button>';
    const approveLabel = status === "approved" ? "Cofnij zatwierdzenie" : status === "stale" ? "Zatwierdź zapisane audio" : "Zatwierdź tę próbkę";
    const canApprove = !line.dubbing_protected && (status === "approved" || (line.reviewable_audio && status !== "queued" && status !== "generating"));
    const approve = canApprove ? '<button class="button dialogue-action audio-approval-button' + (status === "approved" ? " is-approved" : "") + '" data-review="' + escapeHtml(line.id) + '" data-approved="' + (status === "approved") + '" aria-label="' + escapeHtml(localizedText(approveLabel) + " · STRREF " + line.strref) + '" title="' + escapeHtml(localizedText(approveLabel)) + '"><span aria-hidden="true">' + (status === "approved" ? "↶" : "✓") + '</span> ' + escapeHtml(localizedText(approveLabel)) + '</button>' : "";
    const inlineVoiceTools = renderInlineVoiceStyleTools(translationValue, line.inline_voice_markup_supported);
    const translationControls = '<div class="translation-editor"><textarea class="translation-input' + translationClass + '" data-translation-text="' + escapeHtml(line.id) + '" rows="2" maxlength="4000" aria-label="Tekst polski dla StrRef ' + line.strref + '"' + translationPlaceholder + '>' + escapeHtml(translationValue) + '</textarea>' + inlineVoiceTools + '<div class="translation-editor-actions"><button class="button button-quiet" data-save-translation="' + escapeHtml(line.id) + '">Zapisz polski tekst</button><div class="translation-decision-actions">' + exclusionControl + approve + '</div></div></div>';
    const actingDirection = renderActingDirectionPanel(line, expandedActingLines);
    const canRegenerate = line.reviewable_audio && !line.polish_text_missing && !line.excluded && !line.silent_audio;
    const regenerate = canRegenerate ? '<button class="regenerate-button" data-regenerate-line="' + escapeHtml(line.id) + '" aria-label="Wygeneruj ponownie polskie audio dla STRREF ' + line.strref + '" title="Wygeneruj ponownie. Zastąpi zapisane audio po udanej syntezie."' + (ui.jobId ? " disabled" : "") + '>Ponów</button>' : "";
    const polishAudioCellClass = canRegenerate ? "audio-cell has-regenerate-button" : "audio-cell";
    const original = line.original_audio_url ? audioControl(line.original_audio_url, "Oryginalne audio: " + line.speaker_name) : '<span class="audio-empty">brak oryginalnego audio</span>';
    const generated = line.generated_audio_url ? audioControl(line.generated_audio_url, (status === "stale" ? "Zapisane polskie audio (nieaktualne): " : "Polskie audio: ") + line.speaker_name) : line.silent_audio ? '<span class="audio-empty">cisza · plik powstanie w paczce</span>' : '<span class="audio-empty">nie wygenerowano</span>';
    const qualityReport = ui.audioQualityReports[line.id];
    const qualityBusy = ui.audioQualityBusy.has(line.id);
    const qualityUnavailable = ui.audioQualityBusy.size > 0 || Boolean(ui.jobId);
    const qualityControl = line.reviewable_audio && !line.silent_audio
      ? '<section class="audio-quality-check"><button class="button button-quiet" data-audio-quality="' + escapeHtml(line.id) + '"' + (qualityUnavailable ? " disabled" : "") + (qualityBusy ? ' aria-busy="true"' : "") + '>' + escapeHtml(localizedText(qualityBusy ? "Sprawdzam jakość lokalnie…" : "Sprawdź wymowę i jakość")) + '</button><div class="audio-quality-report" data-audio-quality-report="' + escapeHtml(line.id) + '" aria-live="polite">' + (qualityReport ? renderAudioQualityReport(qualityReport) : '') + '</div></section>'
      : "";
    const modelAudio = '<details class="audio-candidate-details" data-model-audio="' + escapeHtml(line.id) + '"><summary>Nagrania według modelu</summary><div class="audio-candidate-list" data-model-audio-list aria-live="polite"></div></details>';
    const synthesisTools = '<section class="line-synthesis-tools" data-line-id="' + escapeHtml(line.id) + '"><div class="line-synthesis-actions"><button type="button" class="button button-quiet" data-tts-preview="' + escapeHtml(line.id) + '">Podgląd tekstu dla TTS</button>' + ( (ui.engineId === "voxcpm2" || ui.engineId.startsWith("drama3-")) ? '<button type="button" class="button button-quiet" data-audio-compare="' + escapeHtml(line.id) + '"' + (ui.jobId ? " disabled" : "") + '>Porównaj warianty audio</button>' : '') + '</div><output data-tts-preview-output hidden></output>' + modelAudio + ((ui.engineId === "voxcpm2" || ui.engineId.startsWith("drama3-")) ? '<details class="audio-candidate-details" data-audio-candidate-details><summary>Zapisane warianty porównawcze</summary><div class="audio-candidate-list" data-audio-candidate-list hidden></div></details>' : '') + '</section>';
    const dubbingOverrideClass = line.replace_original ? " has-original-dubbing-override" : "";
    return '<article class="dialogue-card card-surface' + dubbingOverrideClass + '" data-line="' + escapeHtml(line.id) + '">' +
      '<div class="dialogue-card-top"><input class="row-check" type="checkbox" aria-label="Zaznacz kwestię ' + line.strref + '" data-select="' + escapeHtml(line.id) + '" ' + (line.selected ? "checked" : "") + (selectedDisabled ? " disabled" : "") + '><span class="strref">STRREF ' + line.strref + '</span><span class="speaker-tag">' + escapeHtml(line.speaker_name) + '</span>' + group + voiceRoute + conflict + longResref + translationStatus + '<span class="status-tag ' + status + '"' + statusTitle + '>' + (statusLabels[status] || status) + '</span>' + useVoice + '</div>' +
      '<div class="dialogue-columns"><section class="text-panel original"><div class="text-head"><span class="label">ORYGINALNY TEKST Z MODA · EN</span></div><div class="line-text">' + escapeHtml(line.english_text || "—") + '</div></section><section class="text-panel polish"><div class="text-head"><span class="label">TEKST ŹRÓDŁOWY · pl_PL/dialog.tlk</span></div><div class="line-text">' + escapeHtml(line.source_polish_text || "Brak tekstu dla tego StrRef.") + '</div></section></div>' + actingDirection + translationControls +
      '<div class="audio-row"><div class="audio-cell"><span class="label">MOD EN</span>' + original + '</div><div class="' + polishAudioCellClass + '"><span class="label">POLSKI PODGLĄD</span>' + generated + regenerate + '</div></div>' + synthesisTools + qualityControl + gameDubbingControl(line) + '</article>';
  }).join("");
  renderDialogueListHtml(list, cardsHtml);
  list.querySelectorAll("[data-select]").forEach((checkbox) => checkbox.addEventListener("change", () => updateSelection([checkbox.dataset.select], checkbox.checked)));
  list.querySelectorAll("[data-voice-line]").forEach((button) => button.addEventListener("click", () => setVoiceFromLine(button.dataset.voiceLine)));
  list.querySelectorAll("[data-review]").forEach((button) => button.addEventListener("click", () => reviewLine(button.dataset.review, button.dataset.approved !== "true", button)));
  list.querySelectorAll("[data-regenerate-line]").forEach((button) => button.addEventListener("click", () => startGeneration([button.dataset.regenerateLine])));
  list.querySelectorAll("[data-audio-quality]").forEach((button) => button.addEventListener("click", () => checkAudioQuality(button)));
  list.querySelectorAll("[data-tts-preview]").forEach((button) => button.addEventListener("click", () => previewDialogueSpeechText(button.dataset.ttsPreview, button)));
  list.querySelectorAll("[data-audio-compare]").forEach((button) => button.addEventListener("click", () => createAudioComparison(button.dataset.audioCompare, button)));
  list.querySelectorAll("[data-model-audio]").forEach((details) => details.addEventListener("toggle", () => {
    if (details.open) loadModelAudio(details);
  }));
  list.querySelectorAll("[data-save-translation]").forEach((button) => button.addEventListener("click", () => saveTranslation(button.dataset.saveTranslation)));
  list.querySelectorAll("[data-translation-text]").forEach((field) => field.addEventListener("input", () => clearAudioQualityReport(field.dataset.translationText)));
  list.querySelectorAll("[data-wrap-voice-style]").forEach((button) => button.addEventListener("click", () => wrapSelectedVoiceText(button)));
  list.querySelectorAll("[data-save-acting]").forEach((button) => button.addEventListener("click", () => saveActingDirection(button)));
  list.querySelectorAll("[data-replace-original]").forEach((input) => input.addEventListener("change", () => changeOriginalProtection(input)));
  list.querySelectorAll("[data-original-dubbing]").forEach((section) => section.addEventListener("toggle", () => {
    try { localStorage.setItem(ORIGINAL_DUBBING_COLLAPSED_STORAGE_KEY, String(!section.open)); } catch (error) { /* Keep the section usable when browser storage is unavailable. */ }
  }));
  list.querySelectorAll("[data-open-hybrid-studio]").forEach((button) => button.addEventListener("click", () => openHybridStudioForLine(button.dataset.openHybridStudio)));
  list.querySelectorAll("[data-exclude]").forEach((button) => button.addEventListener("click", () => excludeTranslation(button.dataset.exclude, button.dataset.excluded !== "true")));
  list.querySelectorAll("[data-hybrid-transcribe]").forEach((button) => button.addEventListener("click", () => runHybridJob(button.dataset.hybridTranscribe, "/api/game-dubbing/" + encodeURIComponent(button.dataset.hybridTranscribe) + "/transcribe")));
  list.querySelectorAll("[data-hybrid-compose]").forEach((button) => button.addEventListener("click", () => runHybridJob(button.dataset.hybridCompose, "/api/game-dubbing/" + encodeURIComponent(button.dataset.hybridCompose) + "/compose")));
  list.querySelectorAll("[data-hybrid-save]").forEach((button) => button.addEventListener("click", () => saveHybridSegments(button)));
  list.querySelectorAll("[data-hybrid-promote]").forEach((button) => button.addEventListener("click", () => performHybridAction(button, "/api/game-dubbing/" + encodeURIComponent(button.dataset.hybridPromote) + "/promote")));
  list.querySelectorAll("[data-hybrid-delete]").forEach((button) => button.addEventListener("click", () => performHybridAction(button, "/api/game-dubbing/" + encodeURIComponent(button.dataset.hybridDelete) + "/candidate", "DELETE")));
  list.querySelectorAll("[data-hybrid-cancel]").forEach((button) => button.addEventListener("click", () => performHybridAction(button, "/api/game-dubbing/jobs/" + encodeURIComponent(button.dataset.hybridCancel) + "/cancel")));
  list.querySelectorAll("[data-hybrid-source]").forEach((select) => select.addEventListener("change", () => {
    const times = select.closest("[data-hybrid-segment]")?.querySelector(".hybrid-times");
    if (times) times.hidden = select.value !== "game";
  }));
}

function renderAudioQualityReport(report) {
  const comparison = report.comparison || {};
  const waveform = report.waveform || {};
  const percent = (value) => Number.isFinite(Number(value)) ? Math.round(Number(value) * 100) + "%" : "—";
  const list = (items) => Array.isArray(items) && items.length
    ? '<span>' + escapeHtml(items.join(", ")) + '</span>'
    : '<span>' + escapeHtml(localizedText("brak")) + '</span>';
  const warnings = Array.isArray(waveform.warnings) && waveform.warnings.length
    ? '<ul>' + waveform.warnings.map((warning) => '<li>' + escapeHtml(localizedText(warning)) + '</li>').join("") + '</ul>'
    : '<p>' + escapeHtml(localizedText("Nie wykryto podstawowych problemów sygnału.")) + '</p>';
  return '<div class="audio-quality-report-heading"><strong>' + escapeHtml(localizedText("Wynik kontroli · informacyjny")) + '</strong><span>WER ' + escapeHtml(percent(comparison.wer)) + ' · CER ' + escapeHtml(percent(comparison.cer)) + '</span></div>' +
    '<div class="audio-quality-report-transcript"><span class="label">' + escapeHtml(localizedText("WHISPER ROZPOZNAŁ")) + '</span><p>' + escapeHtml(report.recognized_text || localizedText("Brak rozpoznanej mowy.")) + '</p></div>' +
    '<div class="audio-quality-report-differences"><div><span class="label">' + escapeHtml(localizedText("MOŻLIWE RÓŻNICE · BRAKUJĄCE LUB ZMIENIONE")) + '</span>' + list(comparison.missing_words) + '</div><div><span class="label">' + escapeHtml(localizedText("MOŻLIWE DODATKOWE SŁOWA")) + '</span>' + list(comparison.extra_words) + '</div></div>' +
    '<div class="audio-quality-report-repeat"><span class="label">' + escapeHtml(localizedText("POWTÓRZONE SŁOWA")) + '</span>' + list(comparison.repeated_words) + '</div>' +
    '<div class="audio-quality-report-signal"><span>' + escapeHtml(localizedText("Audio")) + ': ' + Number(waveform.duration_seconds || 0).toFixed(1) + ' s · ' + Number(waveform.sample_rate || 0).toLocaleString() + ' Hz</span>' + warnings + '</div>' +
    '<p class="audio-quality-report-note">' + escapeHtml(localizedText("Whisper może się mylić. Odsłuchaj nagranie; raport niczego nie zatwierdza ani nie podmienia.")) + '</p>';
}

async function checkAudioQuality(button) {
  const lineId = button.dataset.audioQuality;
  const reportElement = button.closest(".audio-quality-check")?.querySelector("[data-audio-quality-report]");
  if (!lineId || !reportElement || ui.audioQualityBusy.has(lineId)) return;
  ui.audioQualityBusy = new Set([...ui.audioQualityBusy, lineId]);
  document.querySelectorAll("[data-audio-quality]").forEach((item) => { item.disabled = true; });
  button.setAttribute("aria-busy", "true");
  button.textContent = localizedText("Sprawdzam jakość lokalnie…");
  reportElement.textContent = localizedText("Lokalny Whisper analizuje nagranie. Pierwsze użycie może chwilę potrwać.");
  try {
    const report = await api("/api/audio/" + encodeURIComponent(lineId) + "/quality-check", { method: "POST" });
    ui.audioQualityReports = { ...ui.audioQualityReports, [lineId]: report };
    reportElement.innerHTML = renderAudioQualityReport(report);
  } catch (error) {
    reportElement.textContent = error.message;
  } finally {
    ui.audioQualityBusy = new Set([...ui.audioQualityBusy].filter((item) => item !== lineId));
    document.querySelectorAll("[data-audio-quality]").forEach((item) => { item.disabled = Boolean(ui.jobId); });
    button.removeAttribute("aria-busy");
    button.textContent = localizedText("Sprawdź wymowę i jakość");
  }
}

async function checkSigilCatalogAudioQuality(button) {
  const strref = Number(button.dataset.sigilContentQuality);
  const sampleId = button.dataset.sampleId;
  const qualityKey = `sigil-content-${strref}-${sampleId}`;
  const card = button.closest(`[data-sigil-content="${strref}"]`);
  const reportElement = card?.querySelector(`[data-sigil-content-quality-report="${CSS.escape(sampleId)}"]`);
  if (!Number.isInteger(strref) || !sampleId || !reportElement || ui.audioQualityBusy.has(qualityKey)) return;
  ui.audioQualityBusy = new Set([...ui.audioQualityBusy, qualityKey]);
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  button.textContent = "Sprawdzam jakość lokalnie…";
  reportElement.textContent = "Lokalny Whisper analizuje nagranie. Pierwsze użycie może chwilę potrwać.";
  try {
    const report = await api(`/api/sigil/catalog/${strref}/polish-audio/${encodeURIComponent(sampleId)}/quality-check`, { method: "POST" });
    ui.audioQualityReports = { ...ui.audioQualityReports, [qualityKey]: report };
    reportElement.innerHTML = renderAudioQualityReport(report);
  } catch (error) {
    reportElement.textContent = error.message;
  } finally {
    ui.audioQualityBusy = new Set([...ui.audioQualityBusy].filter((item) => item !== qualityKey));
    button.disabled = false;
    button.removeAttribute("aria-busy");
    button.textContent = "Sprawdź wymowę i jakość";
  }
}

function clearAudioQualityReport(lineId) {
  const { [lineId]: _discarded, ...reports } = ui.audioQualityReports;
  ui.audioQualityReports = reports;
  const reportElement = byId("dialogueList")?.querySelector('[data-audio-quality-report="' + CSS.escape(lineId) + '"]');
  if (reportElement) reportElement.textContent = "";
}

function wrapSelectedVoiceText(button) {
  const field = button.closest(".translation-editor, .sigil-managed-line")?.querySelector("[data-translation-text], [data-sigil-translation]");
  if (!field) return;
  const start = field.selectionStart;
  const end = field.selectionEnd;
  const selected = field.value.slice(start, end);
  const style = button.dataset.wrapVoiceStyle;
  const opening = "<" + style + ">";
  const closing = "</" + style + ">";
  const replacement = selected ? opening + selected + closing : opening + closing;
  field.value = field.value.slice(0, start) + replacement + field.value.slice(end);
  const selectionStart = start + opening.length;
  const selectionEnd = selected ? selectionStart + selected.length : selectionStart;
  field.focus();
  field.setSelectionRange(selectionStart, selectionEnd);
}

function renderDialogueListHtml(list, html) {
  const playersBySource = new Map();
  const preservedPlayers = new Set();
  list.querySelectorAll("audio[src]").forEach((player) => {
    const source = player.getAttribute("src");
    const players = playersBySource.get(source) || [];
    players.push(player);
    playersBySource.set(source, players);
  });
  list.innerHTML = html;
  list.querySelectorAll("[data-audio-candidate-details]").forEach((details) => {
    details.addEventListener("toggle", () => {
      if (details.open && details.dataset.loaded !== "true") loadAudioCandidates(details);
    });
  });
  list.querySelectorAll("audio[src]").forEach((replacement) => {
    const source = replacement.getAttribute("src");
    const existing = playersBySource.get(source)?.shift();
    if (existing) {
      const ariaLabel = replacement.getAttribute("aria-label");
      if (ariaLabel) existing.setAttribute("aria-label", ariaLabel);
      else existing.removeAttribute("aria-label");
      replacement.replaceWith(existing);
      preservedPlayers.add(existing);
    }
  });
  playersBySource.forEach((players) => players.forEach((player) => {
    if (!preservedPlayers.has(player) && !player.paused) player.pause();
  }));
}

async function loadAudioCandidates(details) {
  const panel = details.closest(".line-synthesis-tools");
  if (!panel) return;
  try {
    const result = await api("/api/dialogues/" + encodeURIComponent(panel.dataset.lineId) + "/audio-candidates");
    renderAudioCandidates(panel, result.candidates || []);
    details.dataset.loaded = "true";
  } catch (error) {
    showToast(error.message, true);
    details.open = false;
  }
}

function renderSelectionCount() {
  byId("selectionCount").textContent = formatNumber(ui.selected);
  byId("selectedLabel").textContent = formatNumber(ui.selected);
  byId("generateButton").disabled = ui.selected === 0 || Boolean(ui.jobId);
  byId("clearAllSelectionButton").hidden = ui.selected === 0;
  byId("selectionBar").classList.toggle("visible", ui.selected > 0);
  updateOriginalDubbingBulkButtons();
  renderCharacterSelectionButton();
  renderBulkReviewControls();
}

function renderBulkReviewControls() {
  const allPendingButton = byId("approveAllPendingAudioButton");
  allPendingButton.disabled = Boolean(ui.jobId) || ui.reviewBulkInProgress;
  allPendingButton.title = "Zatwierdza wszystkie zapisane nagrania oczekujące na odsłuch w projekcie. Pominie nagrania już zatwierdzone, brakujące i aktualnie generowane.";

  const selectedButton = byId("approveSelectedButton");
  selectedButton.hidden = ui.selected === 0;
  selectedButton.disabled = ui.selected === 0 || Boolean(ui.jobId) || ui.reviewBulkInProgress;
  selectedButton.textContent = "Zatwierdź wszystkie zaznaczone (" + formatNumber(ui.selected) + ")";
  selectedButton.title = "Zatwierdza każde zaznaczone nagranie z zapisanym audio; kwestie bez pliku lub aktualnie generowane zostaną pominięte.";

  const scopeButton = byId("approveScopeButton");
  const character = activeCharacter();
  const groupStats = ui.summary?.group_stats?.find((item) => item.id === ui.groupId);
  const scope = character
    ? { type: "speaker", id: character.speaker_id, name: character.speaker_name, toReview: character.to_review }
    : groupStats
      ? { type: "group", id: groupStats.id, name: groupStats.name, toReview: groupStats.to_review }
      : null;
  scopeButton.hidden = !scope;
  if (!scope) return;
  const pending = scope.toReview || 0;
  scopeButton.dataset.reviewScope = scope.type;
  scopeButton.dataset.reviewScopeId = scope.id;
  scopeButton.textContent = "Zatwierdź " + (scope.type === "speaker" ? "postać: " : "grupę: ") + scope.name + " (" + formatNumber(pending) + ")";
  scopeButton.disabled = pending === 0 || Boolean(ui.jobId) || ui.reviewBulkInProgress;
  scopeButton.title = "Zatwierdza tylko aktualne nagrania oczekujące na odsłuch; pozostałe kwestie zostaną pominięte.";
}

async function updateSelection(ids, selected, speakerId, progressMessage) {
  return runWithProgress(progressMessage || (selected ? "Zaznaczam dialogi…" : "Aktualizuję zaznaczenie…"), async () => {
    const payload = speakerId ? { speaker_id: speakerId, selected } : { ids, selected };
    const result = await api("/api/selection", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    ui.selected = result.selected;
    for (const [speakerId, counts] of Object.entries(result.character_selection || {})) {
      ui.characters = ui.characters.map((character) => character.speaker_id === speakerId ? { ...character, ...counts } : character);
    }
    renderSelectionCount();
    renderCharacters();
    renderCharacterSelectionButton();
    await refreshDialogues();
  });
}

async function selectAllFilteredResults(audioStatus = ui.audioStatus, pendingAudioOnly = false) {
  if (ui.selectionBulkInProgress) return;
  ui.selectionBulkInProgress = true;
  renderDialoguePageControls();
  try {
    return await runWithProgress("Zaznaczam wszystkie wyniki filtrów…", async (reportProgress) => {
    const query = byId("dialogueSearch").value.trim();
    const payload = {
      speaker_id: ui.speakerId,
      group_id: ui.groupId,
      q: query,
      missing_only: ui.missingOnly,
      hide_polish_audio: pendingAudioOnly ? false : ui.hidePolishAudio,
      long_resref_only: ui.longResrefOnly,
      audio_status: audioStatus,
      voice_structure: byId("voiceStructureFilter").value,
      dubbing: byId("dubbingFilter").value,
      selected: true,
    };
    reportProgress("Stosuję filtry na serwerze · bez pobierania stron dialogów.", 10);
    let result;
    try {
      result = await api("/api/selection/filtered", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
    } catch (error) {
      if (error.status === 404 && error.message === "Not Found") {
        throw new Error("Szybkie zaznaczanie listy wymaga ponownego uruchomienia serwera aplikacji.");
      }
      throw error;
    }
    ui.selected = result.selected;
    renderSelectionCount();
    if (result.character_selection) {
      ui.characters = ui.characters.map((character) => result.character_selection[character.speaker_id]
        ? { ...character, ...result.character_selection[character.speaker_id] }
        : character);
      renderCharacters();
      renderCharacterSelectionButton();
    }
    reportProgress("Odświeżam widoczne kwestie…", 96);
    if (result.character_selection) {
      await refreshDialogues();
    } else {
      await Promise.all([refreshDialogues(), refreshCharacters()]);
    }
    const skippedMessage = result.skipped ? "; " + localizedText("pominięto ") + formatNumber(result.skipped) + localizedText(" kwestii niedostępnych dla paczki") : "";
    showToast(localizedText("Zaznaczono ") + formatNumber(result.selected_in_scope) + localizedText(" z ") + formatNumber(result.matched) + localizedText(" wyników filtra") + skippedMessage + ".");
    });
  } finally {
    ui.selectionBulkInProgress = false;
    renderDialoguePageControls();
  }
}

async function selectWithoutPolishAudio(voiceStructure = "") {
  return runWithProgress("Szukam dialogów bez polskiego audio…", async () => {
    ui.search = byId("dialogueSearch").value.trim();
    const filters = {
      speaker_id: ui.speakerId,
      group_id: ui.groupId,
      q: ui.search.trim(),
      missing_only: ui.missingOnly,
      long_resref_only: ui.longResrefOnly,
      audio_status: ui.audioStatus,
      voice_structure: voiceStructure || byId("voiceStructureFilter").value,
      dubbing: byId("dubbingFilter").value,
    };
    const result = await api("/api/selection/without-audio", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(filters),
    });
    ui.selected = result.selected;
    renderSelectionCount();
    await Promise.all([refreshDialogues(), refreshCharacters()]);
    showToast(voiceStructure
      ? localizedText("Zaznaczono") + " " + formatNumber(result.matched) + " " + localizedText("mieszanych kwestii bez polskiego audio. Chronione dubbingi pominięto.")
      : "Zaznaczono " + formatNumber(result.matched) + " kwestii bez polskiego audio w bieżącym zakresie.");
  });
}

async function updateCharacterSelection(selected) {
  const character = activeCharacter();
  if (!character) return;
  await runWithProgress("Zaznaczam kwestie postaci: " + character.speaker_name + "…", async (reportProgress) => {
    const selectable = Number(character.package_selectable || character.character_selectable || 0);
    reportProgress("Wysyłam zaznaczenie dla " + formatNumber(selectable) + " kwalifikujących się kwestii do serwera.", null);
    const result = await api("/api/selection", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ speaker_id: character.speaker_id, selected }) });
    ui.selected = result.selected;
    for (const [speakerId, counts] of Object.entries(result.character_selection || {})) {
      ui.characters = ui.characters.map((item) => item.speaker_id === speakerId ? { ...item, ...counts } : item);
    }
    renderSelectionCount();
    renderCharacters();
    renderCharacterSelectionButton();
    reportProgress("Zaznaczono " + formatNumber(result.character_selection?.[character.speaker_id]?.package_selected || result.selected) + " kwestii · odświeżam listę.", 92);
    await refreshDialogues();
  });
  const latest = activeCharacter();
  showToast(selected
    ? "Zaznaczono " + formatNumber(latest?.package_selected || 0) + " kwestii postaci do paczki."
    : "Odznaczono kwestie postaci.");
}

async function clearAllSelection() {
  return runWithProgress("Czyszczę zaznaczenie…", async () => {
    const result = await api("/api/selection", { method: "DELETE" });
    ui.selected = result.selected;
    renderSelectionCount();
    await Promise.all([refreshDialogues(), refreshCharacters()]);
  });
}

async function saveTranslation(lineId) {
  const field = document.querySelector('[data-translation-text="' + CSS.escape(lineId) + '"]');
  try {
    await api("/api/dialogues/" + encodeURIComponent(lineId) + "/translation", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: field.value }) });
    clearAudioQualityReport(lineId);
    refreshDialogues().catch((error) => showToast(error.message, true));
    scheduleProjectMetricsRefresh();
    showToast("Zapisano tekst dla tego StrRef; przypisanie obejmuje wszystkie jego wystąpienia.");
  } catch (error) { showToast(error.message, true); }
}

async function saveActingDirection(button) {
  const lineId = button.dataset.saveActing;
  const segment = button.closest("[data-acting-segment]");
  if (!lineId || !segment) return;
  const payload = {
    segment_index: Number(button.dataset.segmentIndex),
    intent: segment.querySelector("[data-acting-intent]").value,
    delivery: segment.querySelector("[data-acting-delivery]").value,
    custom_instruction: segment.querySelector("[data-acting-custom]").value,
  };
  const controls = Array.from(segment.querySelectorAll("select, textarea"));
  controls.forEach((control) => { control.disabled = true; });
  button.disabled = true;
  let saved = false;
  try {
    const updatedLine = await api("/api/dialogues/" + encodeURIComponent(lineId) + "/acting-direction", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const itemIndex = ui.items.findIndex((item) => item.id === lineId);
    if (itemIndex >= 0) ui.items = ui.items.map((item, index) => index === itemIndex ? updatedLine : item);
    saved = true;
    if (button.closest("#sigilCatalogList")) await loadSigilCatalog();
    else renderDialogues();
    showToast(localizedText("Zapisano kierunek wykonania dla segmentu."));
  } catch (error) {
    showToast(error.message, true);
  } finally {
    if (!saved) {
      controls.forEach((control) => { control.disabled = false; });
      button.disabled = false;
    }
  }
}

async function excludeTranslation(lineId, excluded) {
  try {
    await api("/api/dialogues/" + encodeURIComponent(lineId) + "/translation", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ excluded }) });
    scheduleProjectMetricsRefresh();
    const sigilLine = ui.dialogueSource === "sigil"
      ? byId("sigilCatalogList").querySelector(`[data-sigil-line="${CSS.escape(lineId)}"]`)
      : null;
    if (!sigilLine) refreshDialogues().catch((error) => showToast(error.message, true));
  } catch (error) { showToast(error.message, true); }
}

async function setVoiceFromLine(lineId, targetSpeakerId = "") {
  const line = ui.items.find((item) => item.id === lineId) || ui.sigilCatalogItems
    .flatMap((item) => item.managed_lines || [])
    .find((item) => item.id === lineId);
  const speakerId = targetSpeakerId || ui.speakerId || line?.speaker_id || "";
  if (!speakerId) return;
  try {
    await api("/api/voices/" + encodeURIComponent(speakerId) + "/reference", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ line_id: lineId }) });
    await refreshAfterVoiceProfileChange();
    showToast("Ustawiono nagranie jako próbkę dla „" + (line?.speaker_name || speakerId) + "”.");
  } catch (error) { showToast(error.message, true); }
}

async function refreshAfterVoiceProfileChange() {
  const refreshes = [
    refreshCharacters(undefined, { silent: true }),
    refreshSummary(),
    refreshPackageReadiness(),
  ];
  if (ui.activeTab === "dialogues") {
    const sigilVisible = ui.dialogueSource === "sigil" && !byId("sigilCatalogView").hidden;
    refreshes.push(sigilVisible ? loadSigilCatalog() : refreshDialogues());
  }
  await Promise.all(refreshes);
}

async function saveVoiceTranscript() {
  const character = activeVoiceProfile();
  if (!character || !character.voice_reference) return;
  const profile = character.voice_reference;
  const game = profile.kind === "game_pl";
  const payload = game
    ? { id: profile.game_resref, transcript: byId("voiceTranscript").value }
    : profile.kind === "upload"
    ? { filename: profile.filename, transcript: byId("voiceTranscript").value, reference_language: byId("referenceLanguage").value }
    : { line_id: profile.line_id, transcript: byId("voiceTranscript").value, reference_language: byId("referenceLanguage").value };
  try {
    await api("/api/voices/" + encodeURIComponent(character.speaker_id) + (game ? "/game-reference" : "/reference"), { method: game ? "POST" : "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    const updatedReference = { ...profile, transcript: payload.transcript.trim(), reference_language: game ? "pl" : payload.reference_language };
    if (character.speaker_id === "narrator") ui.narratorProfile = { ...ui.narratorProfile, voice_reference: updatedReference };
    else ui.characters = ui.characters.map((item) => item.speaker_id === character.speaker_id ? { ...item, voice_reference: updatedReference } : item);
    await refreshAfterVoiceProfileChange();
    ui.voiceTranscriptSuggestionPending = false;
    const status = byId("voiceTranscriptSuggestionStatus");
    if (!status.hidden) status.textContent = localizedText("Tekst zapisany jako transkrypcja referencji.");
    showToast("Zapisano tekst próbki referencyjnej.");
  } catch (error) { showToast(error.message, true); }
}

async function suggestVoiceTranscript() {
  const character = activeVoiceProfile();
  const button = byId("suggestVoiceTranscript");
  const status = byId("voiceTranscriptSuggestionStatus");
  if (!character) { showToast("Najpierw wybierz postać lub Narratora.", true); return; }
  button.disabled = true;
  status.hidden = false;
  status.textContent = localizedText("Whisper rozpoznaje polską próbkę lokalnie…");
  try {
    const result = await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/transcript/suggest", { method: "POST" });
    byId("voiceTranscript").value = result.text;
    ui.voiceTranscriptSuggestionPending = true;
    status.textContent = localizedText("Propozycja Whisper. Odsłuchaj i popraw tekst, a potem wybierz „Zapisz tekst”.");
  } catch (error) {
    status.textContent = error.message;
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

async function uploadVoice(file) {
  const character = activeVoiceProfile();
  if (!character || !file) return;
  const body = new FormData();
  body.append("file", file);
  body.append("transcript", byId("voiceTranscript").value);
  body.append("reference_language", byId("referenceLanguage").value);
  Object.entries(voiceControlsPayload()).forEach(([key, value]) => body.append(key, value));
  try {
    await runWithProgress("Wczytuję i przypisuję próbkę głosu…", async () => {
      await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/upload", { method: "POST", body });
      await refreshAfterVoiceProfileChange();
      showToast("Nowa próbka została przypisana do " + character.speaker_name + ".");
    });
  } catch (error) { showToast(error.message, true); }
  byId("voiceUpload").value = "";
}

async function reviewLine(lineId, approved, button) {
  if (button?.disabled) return;
  if (button) {
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
  }
  try {
    const result = await api("/api/review/" + encodeURIComponent(lineId), { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approved }) });
    applyReviewResult(lineId, result, button);
    scheduleProjectMetricsRefresh();
  } catch (error) {
    if (button?.isConnected) {
      button.disabled = false;
      button.removeAttribute("aria-busy");
    }
    showToast(error.message, true);
  }
}

function applyReviewResult(lineId, result, reviewButton = null) {
  const itemIndex = ui.items.findIndex((item) => item.id === lineId);
  const item = itemIndex >= 0 ? ui.items[itemIndex] : null;
  if (item) {
    ui.items = ui.items.map((current) => current.id === lineId
      ? { ...current, approved: result.approved, status: result.status }
      : current);
  }
  applyReviewSummaryDelta(result.summary_delta);
  applyReviewCharacterCounts(result);
  if (reviewButton?.closest("#sigilCatalogList")) {
    const statusLabels = { waiting: "OCZEKUJE", generated: "GOTOWE", approved: "ZATWIERDZONE", stale: "NIEAKTUALNE", error: "BŁĄD" };
    const status = reviewButton.closest(".sigil-managed-line")?.querySelector("header span");
    if (status) status.textContent = statusLabels[result.status] || result.status;
    reviewButton.dataset.approved = String(result.approved);
    reviewButton.textContent = result.approved ? "Cofnij akceptację" : "Zatwierdź audio";
    reviewButton.disabled = false;
    reviewButton.removeAttribute("aria-busy");
  }
  if (!item) return;
  const leavesAudioFilter = (ui.audioStatus === "review" && result.approved)
    || (ui.audioStatus === "approved" && !result.approved);
  const card = [...byId("dialogueList").querySelectorAll("[data-line]")].find((node) => node.dataset.line === lineId);
  if (leavesAudioFilter) {
    card?.remove();
    ui.items = ui.items.filter((current) => current.id !== lineId);
    ui.total = Math.max(0, ui.total - 1);
    ui.pages = Math.max(1, Math.ceil(ui.total / 35));
    if (ui.page > ui.pages) {
      ui.page = ui.pages;
      refreshDialogues().catch((error) => showToast(error.message, true));
      return;
    }
    if (!ui.items.length && ui.total > 0) {
      refreshDialogues().catch((error) => showToast(error.message, true));
      return;
    }
    if (!ui.items.length) byId("dialogueList").innerHTML = '<div class="loading-card card-surface">Brak kwestii dla wybranych filtrów.</div>';
    renderDialoguePageControls();
    return;
  }
  updateDialogueReviewControls(card, item, result);
}

function applyReviewSummaryDelta(delta) {
  if (!ui.summary || !delta) return;
  ui.summary = {
    ...ui.summary,
    approved: ui.summary.approved + delta.approved,
    generated: ui.summary.generated + delta.generated,
    completed: ui.summary.completed + delta.completed,
    to_review: ui.summary.to_review + delta.to_review,
    group_stats: ui.summary.group_stats.map((group) => group.id === delta.group_id
      ? { ...group, approved: group.approved + delta.approved, generated: group.generated + delta.generated, to_review: group.to_review + delta.to_review }
      : group),
  };
  renderSummaryData(ui.summary);
}

function applyReviewCharacterCounts(result) {
  if (!result.speaker_id || !result.audio_counts) return;
  ui.characters = ui.characters.map((character) => character.speaker_id === result.speaker_id
    ? { ...character, ...result.audio_counts }
    : character);
  renderCharacters();
}

function updateDialogueReviewControls(card, item, result) {
  const statusTag = card?.querySelector(".status-tag");
  const statusLabels = { waiting: "OCZEKUJE", queued: "W KOLEJCE", generating: "GENEROWANIE", generated: "GOTOWE", stale: "NIEAKTUALNE", approved: "ZATWIERDZONE", error: "BŁĄD", silent: "CISZA" };
  if (statusTag) {
    statusTag.className = "status-tag " + result.status;
    statusTag.textContent = statusLabels[result.status] || result.status;
    statusTag.title = result.status === "stale" ? "Zachowane audio różni się od aktualnego podpisu tekstu lub ustawień. Po odsłuchu możesz je zatwierdzić i użyć w paczce." : "";
  }
  const button = card?.querySelector("[data-review]");
  if (button) {
    const label = result.approved ? "Cofnij zatwierdzenie" : result.status === "stale" ? "Zatwierdź zapisane audio" : "Zatwierdź tę próbkę";
    button.dataset.approved = String(result.approved);
    button.classList.toggle("is-approved", result.approved);
    button.setAttribute("aria-label", localizedText(label) + " · STRREF " + item.strref);
    button.title = localizedText(label);
    button.querySelector("span").textContent = result.approved ? "↶" : "✓";
    button.lastChild.textContent = " " + localizedText(label);
    button.disabled = false;
    button.removeAttribute("aria-busy");
  }
}

async function refreshAfterBulkReview() {
  const refreshes = [refreshSummary(), refreshDialogues(), refreshCharacters(), refreshPackageReadiness()];
  if (ui.dialogueSource === "sigil") refreshes.push(loadSigilCatalog());
  const results = await Promise.allSettled(refreshes);
  const failedRefresh = results.find((result) => result.status === "rejected");
  return failedRefresh ? (failedRefresh.reason?.message || String(failedRefresh.reason)) : "";
}

async function reviewBulk(scope, id, label) {
  if (ui.reviewBulkInProgress) return;
  ui.reviewBulkInProgress = true;
  const payload = scope === "selected" || scope === "all" ? { scope }
    : scope === "ids" ? { scope, line_ids: id }
      : { scope, [scope === "speaker" ? "speaker_id" : "group_id"]: id };
  byId("approveAllPendingAudioButton").disabled = true;
  byId("approveSelectedButton").disabled = true;
  byId("approveScopeButton").disabled = true;
  try {
    await runWithProgress("Zatwierdzam nagrania" + (label ? ": " + label : "…"), async (reportProgress) => {
      const started = await api("/api/review/bulk", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...payload, track_progress: true }),
      });
      let job;
      while (true) {
        job = await api("/api/review/bulk/" + encodeURIComponent(started.operation_id));
        const total = formatNumber(job.total || 0);
        const approved = formatNumber(job.approved || 0);
        const detail = job.phase === "checking"
          ? "Sprawdzam " + formatNumber(job.processed || 0) + " / " + total + " · kwalifikuje się " + formatNumber(job.eligible_total || 0)
          : "Zatwierdzono " + approved + " / " + formatNumber(job.eligible_total || 0) + " · sprawdzono " + total;
        reportProgress(detail, job.progress);
        if (job.status === "completed") break;
        if (job.status === "failed") {
          const refreshError = await refreshAfterBulkReview();
          const message = job.error || "Nie udało się zatwierdzić nagrań.";
          throw new Error(refreshError ? message + " Liczniki wymagają odświeżenia: " + refreshError : message);
        }
        await new Promise((resolve) => window.setTimeout(resolve, 300));
      }
      const result = job.result;
      const refreshError = await refreshAfterBulkReview();
      const message = result.approved
        ? "Zatwierdzono " + formatNumber(result.approved) + " nagrań. Pominięto " + formatNumber(result.skipped) + " bez aktualnego statusu „do odsłuchu”."
        : "Brak aktualnych nagrań oczekujących na odsłuch w tym zakresie.";
      const completeMessage = message + (result.failed ? " Błędy zapisu: " + formatNumber(result.failed) + "." : "");
      const refreshMessage = refreshError ? " Zatwierdzenie zostało zapisane, ale nie udało się odświeżyć wszystkich widoków: " + refreshError : "";
      showToast(completeMessage + refreshMessage, Boolean(result.failed || refreshError));
    });
  } catch (error) { showToast(error.message, true); }
  finally {
    ui.reviewBulkInProgress = false;
    renderBulkReviewControls();
  }
}

async function startGeneration(ids = null) {
  if (ui.jobId) return;
  (ids || ui.items.map((item) => item.id)).forEach(clearAudioQualityReport);
  unlockGenerationCompletionAudio();
  try {
    const payload = ids ? { ids } : {};
    const result = await api("/api/generation", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    ui.jobId = result.job_id;
    ui.currentGenerationKind = "dialogue";
    saveActiveGenerationId(ui.jobId);
    byId("jobPanel").hidden = false;
    byId("jobPanel").classList.remove("done");
    byId("sigilCatalogGenerateActiveSelected").disabled = true;
    updateCancelGenerationButton("queued");
    const engineName = selectedEngineName(ui.engineId);
    byId("jobLabel").textContent = ids ? "Ponownie generuję polskie audio…" : "Uruchamiam " + engineName + " na lokalnym GPU…";
    byId("jobFoot").textContent = "W kolejce: " + formatNumber(result.total) + " kwestii" + (ids ? " · ponowne generowanie" : "");
    renderSelectionCount();
    try { await refreshDialogues(); }
    catch (error) { showToast("Zadanie działa, ale nie udało się odświeżyć statusów kwestii: " + error.message, true); }
    pollJob();
  } catch (error) { showToast(error.message, true); }
}

async function restoreActiveGeneration(onProgress) {
  const savedJobId = readActiveGenerationId();
  if (!ui.supportsGenerationRecovery) return restoreGenerationId(savedJobId);

  let job;
  try {
    ({ job } = await api("/api/generation/active", undefined, onProgress));
  } catch (error) {
    if (error.status === 404) return restoreGenerationId(savedJobId);
    throw error;
  }
  if (!job) {
    saveActiveGenerationId("");
    return false;
  }
  return restoreGenerationId(job.id);
}

function restoreGenerationId(jobId) {
  if (!jobId) return false;
  ui.jobId = jobId;
  saveActiveGenerationId(jobId);
  updateNamelessSelection();
  updateNamelessFileSelection();
  byId("jobPanel").hidden = false;
  byId("jobPanel").classList.remove("done");
  updateCancelGenerationButton("queued");
  renderSelectionCount();
  return true;
}

function updateCancelGenerationButton(state) {
  const button = byId("cancelGenerationButton");
  const isActive = ["queued", "running", "cancelling"].includes(state);
  button.hidden = !isActive;
  button.disabled = state === "cancelling";
  button.textContent = state === "cancelling" ? "Przerywanie…" : "Przerwij generowanie";
}

function unlockGenerationCompletionAudio() {
  if (!byId("generationCompletionSoundEnabled").checked) return;
  const AudioContextConstructor = window.AudioContext || window.webkitAudioContext;
  if (!AudioContextConstructor) return;
  try {
    generationCompletionAudioContext ||= new AudioContextConstructor();
    if (generationCompletionAudioContext.state !== "running") generationCompletionAudioContext.resume().catch(() => {});
  } catch (error) {
    generationCompletionAudioContext = null;
  }
}

function playGenerationCompletionSound(jobId, state) {
  if (!byId("generationCompletionSoundEnabled").checked || !generationCompletionAudioContext) return;
  if (ui.notifiedGenerationJobIds.has(jobId)) return;
  ui.notifiedGenerationJobIds.add(jobId);
  const play = () => {
    const context = generationCompletionAudioContext;
    if (!context || context.state !== "running") return;
    const notes = state === "completed" ? [659.25, 830.61, 987.77] : [587.33, 440];
    notes.forEach((frequency, index) => {
      const startAt = context.currentTime + index * 0.16;
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      oscillator.type = "sine";
      oscillator.frequency.setValueAtTime(frequency, startAt);
      gain.gain.setValueAtTime(0.0001, startAt);
      gain.gain.linearRampToValueAtTime(0.055, startAt + 0.025);
      gain.gain.exponentialRampToValueAtTime(0.0001, startAt + 0.19);
      oscillator.connect(gain);
      gain.connect(context.destination);
      oscillator.start(startAt);
      oscillator.stop(startAt + 0.2);
    });
  };
  if (generationCompletionAudioContext.state === "running") play();
  else generationCompletionAudioContext.resume().then(play).catch(() => {});
}

function restoreGenerationCompletionSoundPreference() {
  try {
    const preference = localStorage.getItem(GENERATION_COMPLETION_SOUND_STORAGE_KEY);
    if (preference === "false") byId("generationCompletionSoundEnabled").checked = false;
  } catch (error) {
    // Completion sound remains enabled by default when browser storage is unavailable.
  }
}

async function cancelGeneration() {
  if (!ui.jobId) return;
  const jobId = ui.jobId;
  ui.jobPollToken += 1;
  window.clearTimeout(ui.jobTimer);
  const button = byId("cancelGenerationButton");
  button.disabled = true;
  button.textContent = "Wysyłam…";
  try {
    const result = await api("/api/generation/" + encodeURIComponent(jobId) + "/cancel", { method: "POST" });
    if (ui.jobId !== jobId) return;
    updateCancelGenerationButton(result.state);
    if (result.state === "cancelling") byId("jobLabel").textContent = ui.currentGenerationKind?.startsWith("sigil_")
      ? "Przerywanie… bieżąca synteza dokończy się przed zatrzymaniem."
      : "Przerywanie… bieżąca nieukończona kwestia zostanie odrzucona.";
    await pollJob();
  } catch (error) {
    if (ui.jobId !== jobId) return;
    button.disabled = false;
    button.textContent = "Przerwij generowanie";
    scheduleJobPoll(1000);
    showToast(error.message, true);
  }
}

function scheduleJobPoll(delay) {
  window.clearTimeout(ui.jobTimer);
  ui.jobTimer = window.setTimeout(pollJob, delay);
}

async function pollJob() {
  if (!ui.jobId) return;
  const jobId = ui.jobId;
  const pollToken = ++ui.jobPollToken;
  try {
    const job = await api("/api/generation/" + encodeURIComponent(jobId));
    if (ui.jobId !== jobId || ui.jobPollToken !== pollToken) return;
    ui.currentGenerationKind = job.kind || "dialogue";
    await refreshGenerationLogRate(jobId);
    if (ui.jobId !== jobId || ui.jobPollToken !== pollToken) return;
    const percent = job.total ? Math.round((job.completed / job.total) * 100) : 0;
    byId("jobFill").style.width = percent + "%";
    byId("jobPercent").textContent = percent + "%";
    byId("jobLabel").textContent = job.state === "cancelling"
      ? job.kind?.startsWith("sigil_") ? "Przerywanie… bieżąca synteza dokończy się przed zatrzymaniem." : "Przerywanie… bieżąca nieukończona kwestia zostanie odrzucona."
      : job.state === "cancelled"
        ? "Generowanie przerwane."
        : job.kind?.startsWith("sigil_") && job.current !== null
          ? (job.kind?.startsWith("sigil_revoiced") ? "Generuję audio EN2 · STRREF " : "Generuję audio katalogu · STRREF ") + formatNumber(job.current)
        : job.preparing_reference ? "Przygotowuję transkrypcję próbki · " + job.preparing_reference + "…"
        : job.current ? "Generuję polski głos…" : (job.state === "queued" ? "Zadanie oczekuje w kolejce…" : "Przetwarzanie zakończone");
    updateCancelGenerationButton(job.state);
    byId("jobItemsMetric").textContent = formatNumber(job.completed) + " / " + formatNumber(job.total);
    byId("jobRemainingMetric").textContent = formatNumber(job.remaining_items ?? Math.max(0, job.total - job.completed));
    byId("jobTokensMetric").textContent = job.kind?.startsWith("sigil_")
      ? "—"
      : job.total_text_tokens === null || job.total_text_tokens === undefined
        ? "Obliczam…"
        : formatNumber(job.completed_text_tokens) + " / " + formatNumber(job.total_text_tokens);
    byId("jobElapsedMetric").textContent = formatDuration(job.elapsed_seconds);
    byId("jobEtaMetric").textContent = job.eta_seconds === null ? "Obliczam…" : formatDuration(job.eta_seconds);
    byId("jobFoot").textContent = job.kind?.startsWith("sigil_")
      ? "Pominięte: " + formatNumber(job.failed) + (job.current !== null ? " · aktualny STRREF " + formatNumber(job.current) : "")
      : "Błędy: " + formatNumber(job.failed) + (job.current ? " · aktualna kwestia „" + (ui.items.find((line) => line.id === job.current)?.speaker_name || "") + "”" : "") + " · Licznik dotyczy tokenów tekstu wejściowego wybranego silnika.";
    if (["completed", "completed_with_errors", "failed", "cancelled"].includes(job.state)) {
      window.clearTimeout(ui.jobTimer);
      ui.jobId = "";
      ui.currentGenerationKind = "";
      saveActiveGenerationId("");
      updateNamelessSelection();
      updateNamelessFileSelection();
      byId("jobPanel").classList.add("done");
      if (job.state !== "cancelled") playGenerationCompletionSound(jobId, job.state);
      if (job.completed > 0) markAudioLibraryStale();
      if (job.kind?.startsWith("sigil_")) {
        renderSigilCatalogBulkResults(
          job.kind?.startsWith("sigil_revoiced") ? "Generowanie audio EN2" : "Generowanie audio katalogu",
          job.generated?.length || 0, job.skipped || [], true, job.kind,
        );
      }
      const refreshes = [refreshSummary(), refreshCharacters(), refreshDialogues(), refreshPackageReadiness()];
      if (ui.dialogueSource === "sigil") refreshes.push(loadSigilCatalog());
      if (job.kind?.startsWith("sigil_revoiced")) refreshes.push(loadRevoicedCoverage({ force: true }));
      if (job.completed > 0 && ui.activeTab === "mod-build") refreshes.push(refreshPackageModelVersions());
      await Promise.all(refreshes);
      if (ui.activeTab === "nameless" || ui.dialogueSource === "sigil") await refreshNameless();
      if (ui.jobId) return;
      renderSelectionCount();
      showToast(
        job.kind?.startsWith("sigil_")
          ? job.state === "cancelled" ? `Generowanie ${job.kind?.startsWith("sigil_revoiced") ? "audio EN2" : "audio katalogu"} przerwane. Pominięte wpisy można ponowić.`
            : job.state === "completed" ? `Generowanie ${job.kind?.startsWith("sigil_revoiced") ? "audio EN2" : "audio katalogu"} zakończone.`
              : `Generowanie ${job.kind?.startsWith("sigil_revoiced") ? "audio EN2" : "audio katalogu"} zakończone z pominiętymi wpisami.`
          : job.state === "cancelled" ? "Generowanie przerwane. Nieukończona kwestia nie została zapisana."
            : job.state === "completed" ? "Generowanie zakończone." : "Zadanie zakończone z błędami.",
        job.state !== "cancelled" && (job.failed > 0 || job.state === "failed"),
      );
      if (job.errors?.length) byId("jobFoot").textContent += " · " + job.errors.slice(0, 3).map((error) => error.message).join(" | ");
      return;
    }
    await refreshSummary();
    if (ui.jobId === jobId && ui.jobPollToken === pollToken) scheduleJobPoll(1000);
  } catch (error) {
    if (ui.jobId !== jobId || ui.jobPollToken !== pollToken) return;
    if (error.status === 404) {
      window.clearTimeout(ui.jobTimer);
      ui.jobId = "";
      saveActiveGenerationId("");
      updateNamelessSelection();
      updateNamelessFileSelection();
      byId("jobLabel").textContent = "Nie można wznowić śledzenia zadania. Serwer nie ma już jego stanu.";
      updateCancelGenerationButton("failed");
      byId("jobPanel").classList.add("done");
      renderSelectionCount();
      return;
    }
    scheduleJobPoll(3000);
  }
}

async function refreshGenerationLogRate(jobId) {
  if (ui.generationRateRefreshInProgress) return;
  ui.generationRateRefreshInProgress = true;
  try {
    const result = await api("/api/server/logs?limit=100");
    if (ui.jobId !== jobId) return;
    const prefix = "Generowanie " + jobId + ": ";
    const generationEntries = (Array.isArray(result.entries) ? result.entries : []).filter((entry) => entry.message?.startsWith(prefix));
    const progressRates = generationEntries.flatMap((entry) => {
      const match = /\d+(?:\.\d+)?%\|.*?\|\s*\d+\/\d+\s+\[[^\]]*,\s*(\d+(?:\.\d+)?)\s*(it\/s|s\/it)\]/.exec(entry.message);
      const displayedRate = match ? Number.parseFloat(match[1]) : 0;
      const rate = match?.[2] === "s/it" ? 1 / displayedRate : displayedRate;
      return Number.isFinite(rate) && rate > 0 ? [rate] : [];
    }).slice(-10);
    const durations = generationEntries.flatMap((entry) => {
      if (!entry.message?.startsWith(prefix)) return [];
      const match = /— gotowe, audio \d+(?:\.\d+)? s, czas (\d+(?:\.\d+)?) s/.exec(entry.message);
      const duration = match ? Number.parseFloat(match[1]) : 0;
      return Number.isFinite(duration) && duration > 0 ? [duration] : [];
    }).slice(-10);
    const elapsed = durations.reduce((total, duration) => total + duration, 0);
    const rate = progressRates.length
      ? progressRates.reduce((total, value) => total + value, 0) / progressRates.length
      : elapsed > 0 ? durations.length / elapsed : null;
    byId("jobItemsRateMetric").textContent = rate === null
      ? "—"
      : new Intl.NumberFormat(currentLocale(), { minimumFractionDigits: 3, maximumFractionDigits: 3 }).format(rate) + " it/s";
    byId("jobItemsRateMetric").title = progressRates.length
      ? "Średnia z " + progressRates.length + " ostatnich odczytów tqdm; wartość odświeżana co sekundę."
      : durations.length
        ? "Brak paska tqdm — tempo z " + durations.length + " ostatnich ukończonych kwestii."
        : "Oczekiwanie na pierwsze logi postępu generowania.";
  } catch {
    if (ui.jobId === jobId) {
      byId("jobItemsRateMetric").textContent = "—";
      byId("jobItemsRateMetric").title = "Nie udało się odczytać bieżących logów generowania.";
    }
  } finally {
    ui.generationRateRefreshInProgress = false;
  }
}

async function refreshServerLogs() {
  const panel = byId("serverLogPreview");
  if (!panel.open) return;
  window.clearTimeout(ui.serverLogTimer);
  const output = byId("serverLogOutput");
  const wasNearBottom = output.scrollHeight - output.scrollTop - output.clientHeight < 24;
  try {
    const result = await api("/api/server/logs?limit=80");
    if (!panel.open) return;
    const entries = Array.isArray(result.entries)
      ? result.entries.filter((entry) => /^(Generowanie |Zadanie )/.test(entry.message || ""))
      : [];
    byId("serverLogCount").textContent = formatNumber(entries.length) + " wpisów";
    output.textContent = entries.length
      ? entries.map((entry) => [entry.time, entry.level, entry.logger + ":", entry.message.replace(/[\r\n]+/g, " ⏎ ")].join(" ")).join("\n")
      : "Brak wpisów generowania w buforze serwera.";
    if (wasNearBottom) output.scrollTop = output.scrollHeight;
  } catch (error) {
    if (panel.open) output.textContent = "Nie udało się pobrać logów: " + error.message;
  }
  if (panel.open) ui.serverLogTimer = window.setTimeout(refreshServerLogs, 1000);
}

async function buildPackage() {
  try {
    const releaseType = byId("packageReleaseType").value;
    const payload = {
      client_request_id: createPackageRequestId(),
      version: byId("packageVersion").value.trim(),
      package_scope: byId("packageScope").value,
      package_sections: selectedPackageSections(),
      release_type: releaseType,
      audio_source: byId("packageAudioSource").value,
      nameless_preview: byId("packageNamelessPreview").checked,
      game_strref_toggle: byId("packageGameStrrefToggle").checked,
      include_weidu_exe: byId("packageIncludeWeiduExe").checked,
      base_release_id: releaseType === "update" ? byId("packageBaseRelease").value : null,
      notes: byId("packageReleaseNotes").value.trim(),
    };
    byId("packageProgress").hidden = false;
    byId("packageProgress").dataset.state = "queued";
    byId("packageStage").textContent = localizedText("Uruchamiam kompilację…");
    byId("packageCurrent").textContent = localizedText("Przyjmuję zadanie i uruchamiam worker.");
    byId("packageStatus").textContent = localizedText("Przygotowuję zadanie kompilacji…");
    byId("packagePercent").textContent = "0%";
    byId("packageFill").style.width = "0%";
    byId("packageBuildLog").replaceChildren();
    ui.packageLogSequence = 0;
    renderPackageBuildLog({ events: [{ id: 1, time: new Date().toLocaleTimeString(currentLocale()), level: "info", message: "Wysyłam zadanie kompilacji do serwera." }], event_count: 1 });
    byId("buildPackageButton").disabled = true;
    const result = await api("/api/package/build", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    ui.packageJobId = result.job_id;
    ui.packageLogSequence = 0;
    byId("packageBuildLog").replaceChildren();
    byId("packageLogCount").textContent = "0 " + localizedText("zdarzeń");
    byId("packageCurrent").textContent = localizedText("Oczekuję na bieżący etap…");
    byId("packageProgress").hidden = false;
    byId("packageStage").textContent = "Przygotowuję wydanie…";
    byId("packagePercent").textContent = "0%";
    const scopeLabel = { full: "pełny mod · postacie + Bezimienny + Sigil V2", characters: "same postacie", nameless: "sam Bezimienny", sigil: "Sigil V2 · odczyt tekstów" }[payload.package_scope] || "pełny zakres projektu";
    byId("packageStatus").textContent = "Wersja " + payload.version + " · " + scopeLabel;
    byId("packageDownload").hidden = true;
    updatePackageReleaseControls();
    void refreshPackageBuildJobs();
    await pollPackageBuild();
  } catch (error) {
    if (!ui.packageJobId) {
      if (!error.status) {
        byId("packageProgress").dataset.state = "queued";
        byId("packageStage").textContent = localizedText("Utracono połączenie z serwerem");
        byId("packageCurrent").textContent = localizedText("Sprawdzam, czy serwer przyjął zadanie kompilacji…");
        byId("packageStatus").textContent = localizedText("Oczekuję na odpowiedź serwera; nie uruchamiaj ponownie kompilacji.");
        renderPackageBuildLog({ events: [{ id: 2, time: new Date().toLocaleTimeString(currentLocale()), level: "warning", message: "Utracono odpowiedź serwera. Sprawdzam, czy kompilacja została przyjęta." }], event_count: 2 });
        const recoveredJob = await recoverPackageBuildRequest(payload.client_request_id);
        if (recoveredJob) {
          ui.packageJobId = recoveredJob.id;
          ui.packageLogSequence = 0;
          byId("packageBuildLog").replaceChildren();
          updatePackageReleaseControls();
          await pollPackageBuild();
          return;
        }
        byId("packageProgress").dataset.state = "unknown";
        byId("packageStage").textContent = localizedText("Nie potwierdzono statusu kompilacji");
        byId("packageCurrent").textContent = error.message;
        byId("packageStatus").textContent = localizedText("Po przywróceniu serwera sprawdź listę zadań przed ponowną kompilacją.");
        renderPackageBuildLog({ events: [{ id: 3, time: new Date().toLocaleTimeString(currentLocale()), level: "warning", message: "Nie udało się potwierdzić statusu zadania. Sprawdź listę kompilacji po przywróceniu serwera." }], event_count: 3 });
      } else {
        byId("packageProgress").dataset.state = "failed";
        byId("packageStage").textContent = localizedText("Nie udało się uruchomić kompilacji");
        byId("packageCurrent").textContent = error.message;
        byId("packageStatus").textContent = localizedText("Serwer odrzucił żądanie kompilacji.");
        renderPackageBuildLog({ events: [{ id: 2, time: new Date().toLocaleTimeString(currentLocale()), level: "error", message: error.message }], event_count: 2 });
      }
      updatePackageReleaseControls();
    }
    showToast(error.message, true);
  }
}

function createPackageRequestId() {
  if (window.crypto?.randomUUID) return window.crypto.randomUUID().replaceAll("-", "");
  const bytes = new Uint8Array(16);
  window.crypto.getRandomValues(bytes);
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function recoverPackageBuildRequest(requestId) {
  for (let attempt = 0; attempt < 6; attempt += 1) {
    try {
      const query = new URLSearchParams({ request_id: requestId });
      const result = await api("/api/package/jobs?" + query.toString());
      const job = (result.jobs || []).find((item) => item.client_request_id === requestId);
      if (job) return job;
    } catch (error) {
      if (error.status) return null;
    }
    await new Promise((resolve) => window.setTimeout(resolve, 1000));
  }
  return null;
}

async function pollPackageBuild() {
  if (!ui.packageJobId) return;
  try {
    const job = await api("/api/package/build/" + encodeURIComponent(ui.packageJobId));
    const buildPercent = job.total ? Math.round((job.completed / job.total) * 90) : 0;
    const namelessTotal = Number(job.nameless_total || 0);
    const namelessProgress = namelessTotal > 0
      ? 90 + Math.round((Number(job.nameless_completed || 0) / namelessTotal) * 2)
      : 90;
    const stageProgress = { queued: 0, preparing: 0, building: buildPercent, nameless: Math.min(92, namelessProgress), manifest: 92, archiving: 96, verifying: 99, verified: 100 };
    const percent = job.state === "completed" ? 100 : stageProgress[job.stage] ?? 0;
    byId("packageProgress").dataset.state = job.state;
    byId("packageProgress").dataset.stage = job.stage || job.state;
    byId("packageFill").style.width = percent + "%";
    byId("packagePercent").textContent = percent + "%";
    const stageLabels = { queued: "Oczekuję na kompilację…", starting: "Uruchamiam worker i wczytuję dane projektu…", preparing: "Sprawdzam snapshot wydania…", building: "Przygotowuję audio i pliki WeiDU…", manifest: "Weryfikuję manifest wydania…", archiving: "Archiwizuję pliki…", verifying: "Weryfikuję archiwum…", verified: "Wydanie gotowe" };
    const stageLabel = localizedText(job.state === "cancelling" ? "Anulowanie kompilacji…" : stageLabels[job.stage] || stageLabels[job.state] || "Kompiluję paczkę…");
    byId("packageStage").textContent = localizedText(job.stage === "nameless" ? "Dodaję audio Bezimiennego…" : stageLabel);
    if (Number.isInteger(job.protected_originals)) byId("protectedOriginals").textContent = formatNumber(job.protected_originals);
    const namelessStatus = namelessTotal > 0
      ? ` · ${localizedText("Odpowiedzi Bezimiennego audio")} ${formatNumber(job.nameless_completed || 0)} / ${formatNumber(namelessTotal)}`
      : "";
    byId("packageStatus").textContent = formatNumber(job.completed || 0) + " / " + formatNumber(job.total || 0) + " kwestii" + namelessStatus + " · v" + escapeHtml(job.version || "");
    const current = job.current;
    byId("packageCurrent").textContent = current?.strref
      ? `${localizedText("Aktualnie przetwarzam:")} ${localizedText(String(current.group || ""))} · ${current.speaker} · STRREF ${current.strref} · ${current.resref}`
      : `${localizedText("Etap:")} ${stageLabel}`;
    renderPackageBuildLog(job);
    if (job.state === "completed") {
      ui.packageJobId = "";
      byId("packageStage").textContent = "Wydanie gotowe";
      byId("packageStatus").textContent = job.archive + " · SHA-256 " + String(job.sha256 || "").slice(0, 16) + "…";
      byId("packageDownload").href = job.download_url;
      byId("packageDownload").textContent = "Pobierz v" + job.version + " · " + job.archive;
      byId("packageDownload").hidden = false;
      showToast("Zbudowano wydanie moda v" + job.version + ".");
      await refreshPackageReadiness();
      await refreshPackageReleases();
      await refreshPackageBuildJobs();
      return;
    }
    if (job.state === "failed") {
      ui.packageJobId = "";
      byId("packageStage").textContent = "Kompilacja nie powiodła się";
      byId("packageStatus").textContent = "Błąd kompilacji: " + job.error;
      await refreshPackageReadiness();
      await refreshPackageBuildJobs();
      return;
    }
    if (job.state === "cancelled") {
      ui.packageJobId = "";
      byId("packageStage").textContent = "Kompilacja anulowana";
      byId("packageStatus").textContent = "Nieukończone pliki robocze zostały posprzątane.";
      updatePackageReleaseControls();
      await refreshPackageBuildJobs();
      return;
    }
    ui.packageTimer = window.setTimeout(pollPackageBuild, 500);
  } catch (error) {
    if (error.status === 404) {
      ui.packageJobId = "";
      byId("packageProgress").dataset.state = "failed";
      byId("packageStage").textContent = localizedText("Nie znaleziono zadania kompilacji");
      byId("packageCurrent").textContent = localizedText("Zadanie kompilacji nie istnieje już. Nie można odzyskać jego postępu; uruchom budowanie ponownie.");
      byId("packageStatus").textContent = localizedText("Poprzednie zadanie nie ma zapisanego wyniku.");
      updatePackageReleaseControls();
      showToast("Zadanie kompilacji nie istnieje już. Uruchom budowanie ponownie.", true);
      return;
    }
    byId("packageCurrent").textContent = localizedText("Połączenie przerwane — ponawiam odczyt postępu…");
    ui.packageTimer = window.setTimeout(pollPackageBuild, 1200);
    showToast(error.message, true);
  }
}

function renderPackageBuildLog(job) {
  const entries = Array.isArray(job.events) ? job.events : [];
  const list = byId("packageBuildLog");
  const newEntries = entries.filter((entry) => Number(entry.id) > ui.packageLogSequence);
  for (const entry of newEntries) {
    list.querySelector(".package-build-log-empty")?.remove();
    const item = document.createElement("li");
    item.className = "package-build-log-entry" + (entry.level === "error" ? " is-error" : "");
    const time = document.createElement("time");
    time.textContent = entry.time || "";
    const message = document.createElement("span");
    message.textContent = localizedText(String(entry.message || ""));
    item.append(time, message);
    list.append(item);
    ui.packageLogSequence = Math.max(ui.packageLogSequence, Number(entry.id) || 0);
  }
  while (list.children.length > 50) list.firstElementChild?.remove();
  byId("packageLogCount").textContent = formatNumber(job.event_count || ui.packageLogSequence) + " " + localizedText("zdarzeń");
  if (newEntries.length) list.scrollTop = list.scrollHeight;
}

function setGroup(groupId) {
  ui.groupId = groupId;
  ui.speakerId = "";
  ui.page = 1;
  document.querySelectorAll(".group-chip[data-group]").forEach((button) => {
    const selected = button.dataset.group === groupId;
    button.classList.toggle("active", selected);
    button.setAttribute("aria-pressed", String(selected));
  });
  updateClearFiltersButton();
  renderCharacters();
  renderVoiceProfile();
  refreshDialogues().catch((error) => showToast(error.message, true));
}

byId("groupFilters").addEventListener("click", (event) => {
  const reviewButton = event.target.closest("[data-reference-review]");
  if (reviewButton) {
    ui.referenceReviewOnly = !ui.referenceReviewOnly;
    renderCharacters();
    return;
  }
  const button = event.target.closest("[data-group]");
  if (button) setGroup(button.dataset.group);
});
byId("characterSearch").addEventListener("input", (event) => { ui.characterSearch = event.target.value; renderCharacters(); });
byId("dialogueSearch").addEventListener("input", (event) => {
  updateClearFiltersButton();
  window.clearTimeout(ui.searchTimer);
  ui.searchTimer = window.setTimeout(() => { ui.search = event.target.value; ui.page = 1; updateClearFiltersButton(); refreshDialogues().catch((error) => showToast(error.message, true)); }, 250);
});
byId("missingFilterButton").addEventListener("click", () => {
  ui.missingOnly = !ui.missingOnly;
  ui.page = 1;
  updateMissingFilterButton();
  updateClearFiltersButton();
  refreshDialogues().catch((error) => showToast(error.message, true));
});
byId("polishAudioFilterButton").addEventListener("click", () => {
  ui.hidePolishAudio = !ui.hidePolishAudio;
  ui.page = 1;
  updatePolishAudioFilterButton();
  updateClearFiltersButton();
  refreshDialogues().catch((error) => showToast(error.message, true));
});
byId("longResrefFilterButton").addEventListener("click", () => {
  ui.longResrefOnly = !ui.longResrefOnly;
  ui.page = 1;
  updateLongResrefFilterButton();
  updateClearFiltersButton();
  refreshDialogues().catch((error) => showToast(error.message, true));
});
document.querySelectorAll("[data-audio-filter]").forEach((button) => {
  button.addEventListener("click", () => {
    ui.audioStatus = ui.audioStatus === button.dataset.audioFilter ? "" : button.dataset.audioFilter;
    ui.page = 1;
    updateAudioFilterCards();
    updateClearFiltersButton();
    renderCharacters();
    refreshDialogues().catch((error) => showToast(error.message, true));
  });
});
byId("dubbingFilter").addEventListener("change", () => {
  ui.page = 1;
  updateClearFiltersButton();
  updateOriginalDubbingBulkButtons();
  refreshDialogues().catch((error) => showToast(error.message, true));
});
byId("allowOriginalDubbingOverrideButton").addEventListener("click", () => setOriginalDubbingForFilteredResults(true));
byId("protectOriginalDubbingButton").addEventListener("click", () => setOriginalDubbingForFilteredResults(false));
byId("voiceStructureFilter").addEventListener("change", () => {
  ui.page = 1;
  updateClearFiltersButton();
  refreshDialogues().catch((error) => showToast(error.message, true));
});
byId("clearFiltersButton").addEventListener("click", () => {
  byId("dubbingFilter").value = "";
  byId("voiceStructureFilter").value = "";
  window.clearTimeout(ui.searchTimer);
  ui.speakerId = "";
  ui.groupId = "";
  ui.referenceReviewOnly = false;
  ui.search = "";
  ui.characterSearch = "";
  ui.missingOnly = false;
  ui.hidePolishAudio = false;
  ui.longResrefOnly = false;
  ui.audioStatus = "";
  ui.page = 1;
  byId("dialogueSearch").value = "";
  byId("characterSearch").value = "";
  document.querySelectorAll(".group-chip[data-group]").forEach((button) => {
    const active = button.dataset.group === "";
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  updateMissingFilterButton();
  updatePolishAudioFilterButton();
  updateLongResrefFilterButton();
  updateAudioFilterCards();
  renderCharacters();
  renderVoiceProfile();
  updateClearFiltersButton();
  refreshDialogues().catch((error) => showToast(error.message, true));
  showToast("Wyczyszczono filtry. Zaznaczenie kwestii do generowania pozostało bez zmian.");
});
byId("selectPageButton").addEventListener("click", () => {
  const selectable = selectablePageLines();
  const selected = !selectable.every((item) => item.selected);
  updateSelection(selectable.map((item) => item.id), selected).catch((error) => showToast(error.message, true));
});
byId("selectAllResultsButton").addEventListener("click", () => selectAllFilteredResults().catch((error) => showToast(error.message, true)));
byId("selectPendingAudioButton").addEventListener("click", () => selectAllFilteredResults("review", true).catch((error) => showToast(error.message, true)));
byId("selectWithoutAudioButton").addEventListener("click", () => selectWithoutPolishAudio().catch((error) => showToast(error.message, true)));
byId("selectMixedWithoutAudioButton").addEventListener("click", () => selectWithoutPolishAudio("mixed").catch((error) => showToast(error.message, true)));
byId("selectCharacterButton").addEventListener("click", () => {
  updateCharacterSelection(byId("selectCharacterButton").dataset.selected === "true").catch((error) => showToast(error.message, true));
});
byId("clearAllSelectionButton").addEventListener("click", () => clearAllSelection().catch((error) => showToast(error.message, true)));
byId("clearSelectionButton").addEventListener("click", () => clearAllSelection().catch((error) => showToast(error.message, true)));
byId("generateButton").addEventListener("click", () => startGeneration());
byId("cancelGenerationButton").addEventListener("click", cancelGeneration);
byId("runtimeCollapseButton").addEventListener("click", (event) => {
  setRuntimePanelCollapsed(event.currentTarget.getAttribute("aria-expanded") === "true", true);
});
byId("generationCompletionSoundEnabled").addEventListener("change", (event) => {
  try {
    localStorage.setItem(GENERATION_COMPLETION_SOUND_STORAGE_KEY, String(event.currentTarget.checked));
  } catch (error) {
    // The preference still applies until the page is closed.
  }
  if (event.currentTarget.checked) unlockGenerationCompletionAudio();
});
window.addEventListener("pointerdown", unlockGenerationCompletionAudio, { once: true });
window.addEventListener("keydown", unlockGenerationCompletionAudio, { once: true });
byId("loadModelButton").addEventListener("click", () => changeModelState(true));
byId("unloadModelButton").addEventListener("click", () => changeModelState(false));
byId("modelLoadDialogHide").addEventListener("click", () => {
  const dialog = byId("modelLoadDialog");
  dialog.dataset.dismissed = "true";
  dialog.close();
});
byId("modelLoadDialog").addEventListener("cancel", () => {
  byId("modelLoadDialog").dataset.dismissed = "true";
});
byId("engineSelector").addEventListener("change", (event) => changeSelectedEngine(event.target.value));
byId("omnivoiceInstall").addEventListener("click", installOmniVoiceModel);
byId("omnivoiceCancel").addEventListener("click", cancelOmniVoiceInstallation);
byId("omnivoiceValidate").addEventListener("click", validateOmniVoiceModel);
byId("omnivoiceDelete").addEventListener("click", deleteOmniVoiceModel);
byId("omnivoiceAdapterImportForm").addEventListener("submit", importOmniVoiceAdapter);
byId("voxcpm2AdapterImportForm").addEventListener("submit", importVoxCPM2Adapter);
byId("voxcpm2UseBase").addEventListener("click", useVoxCPM2BaseModel);
byId("omnivoiceCopyPath").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(byId("omnivoiceModelPath").textContent);
    showToast("Skopiowano ścieżkę modelu OmniVoice.");
  } catch (error) {
    showToast("Nie udało się skopiować ścieżki. Zaznacz i skopiuj ją ręcznie.", true);
  }
});
byId("omnivoiceOpenFolder").addEventListener("click", async () => {
  try {
    await api("/api/omnivoice/model/open-folder", { method: "POST" });
  } catch (error) {
    showToast(error.message, true);
  }
});
byId("approveSelectedButton").addEventListener("click", (event) => reviewBulk("selected", undefined, event.currentTarget.textContent));
byId("approveAllPendingAudioButton").addEventListener("click", (event) => reviewBulk("all", undefined, event.currentTarget.textContent));
byId("approveScopeButton").addEventListener("click", (event) => {
  const button = event.currentTarget;
  reviewBulk(button.dataset.reviewScope, button.dataset.reviewScopeId, button.textContent);
});
byId("buildPackageButton").addEventListener("click", buildPackage);
byId("packageVersion").addEventListener("input", () => {
  byId("packageVersion").dataset.touched = "true";
  updatePackageReleaseControls();
});
byId("packageReleaseType").addEventListener("change", updatePackageReleaseControls);
byId("packageScopeTiles").addEventListener("click", (event) => {
  const tile = event.target.closest("[data-package-scope]");
  if (!tile) return;
  byId("packageScope").value = tile.dataset.packageScope;
  byId("packageScope").dispatchEvent(new Event("change", { bubbles: true }));
});
byId("packageScope").addEventListener("change", () => {
  setPackageSectionsForScope(byId("packageScope").value);
  if (byId("packageScope").value === "nameless") {
    if (!byId("packageNamelessPreview").dataset.touched) byId("packageNamelessPreview").checked = true;
  }
  if (!byId("packageVersion").dataset.touched) {
    byId("packageVersion").value = nextPackageVersion(ui.packageReleases.filter((release) => (release.package_scope || "full") === byId("packageScope").value));
  }
  updatePackageReleaseControls(false);
  void refreshPackageReadiness().catch((error) => showToast(error.message, true));
});
byId("packageSections").addEventListener("change", () => {
  byId("packageScope").value = packageScopeForSections(selectedPackageSections());
  renderPackageReleaseHistory();
  updatePackageReleaseControls(false);
  void refreshPackageReadiness().catch((error) => showToast(error.message, true));
});
byId("packageNamelessPreview").addEventListener("change", () => { byId("packageNamelessPreview").dataset.touched = "true"; });
byId("packageGameStrrefToggle").addEventListener("change", () => {
  updatePackageReleaseControls(false);
});
byId("packageIncludeWeiduExe").addEventListener("change", () => {
  updatePackageReleaseControls(false);
  void refreshPackageReadiness().catch((error) => showToast(error.message, true));
});
byId("packageAudioSource").addEventListener("change", () => {
  ui.packageReady = false;
  updatePackageReleaseControls(false);
  byId("packageReadiness").textContent = localizedText("Sprawdzam nagrania wybranego modelu…");
  refreshPackageReadiness().catch((error) => showToast(error.message, true));
});
byId("packageBaseRelease").addEventListener("change", updatePackageReleaseControls);
byId("packageHistoryFilter").addEventListener("change", renderPackageReleaseHistory);
byId("packageHistoryClearFilter").addEventListener("click", () => {
  byId("packageHistoryFilter").value = "all";
  renderPackageReleaseHistory();
});
byId("refreshPackageReleases").addEventListener("click", () => refreshPackageReleases().catch((error) => showToast(error.message, true)));
byId("refreshPackageBuildJobs").addEventListener("click", () => refreshPackageBuildJobs());
byId("previousPage").addEventListener("click", () => { ui.page = Math.max(1, ui.page - 1); ui.dialoguePageNavigation = true; refreshDialogues().catch((error) => showToast(error.message, true)); });
byId("nextPage").addEventListener("click", () => { ui.page = Math.min(ui.pages, ui.page + 1); ui.dialoguePageNavigation = true; refreshDialogues().catch((error) => showToast(error.message, true)); });
bindPageJump("dialoguePageInput", "dialoguePageGo", () => ui.pages, () => ui.page, (page) => {
  window.clearTimeout(ui.searchTimer);
  ui.search = byId("dialogueSearch").value.trim();
  ui.page = page;
  ui.dialoguePageNavigation = true;
  updateClearFiltersButton();
  refreshDialogues().catch((error) => showToast(error.message, true));
});
byId("voiceUpload").addEventListener("change", (event) => uploadVoice(event.target.files[0]));
byId("confirmVoiceReference").addEventListener("click", async () => {
  const character = activeVoiceProfile();
  const button = byId("confirmVoiceReference");
  if (!character?.speaker_id || button.disabled) return;
  button.disabled = true;
  try {
    await api("/api/voices/" + encodeURIComponent(character.speaker_id) + "/reference/confirm", { method: "POST" });
    await refreshCharacters();
    renderVoiceProfile();
    showToast("Potwierdzono próbkę po odsłuchu.");
  } catch (error) {
    button.disabled = false;
    showToast(error.message, true);
  }
});
byId("voiceSampleImportFile").addEventListener("change", (event) => {
  const selectedFile = event.target.files[0];
  const nameInput = byId("voiceSampleImportName");
  const nextAutoName = selectedFile?.name.replace(/\.[^.]+$/, "") || "";
  if (selectedFile && (!nameInput.value.trim() || nameInput.value === nameInput.dataset.autoName)) nameInput.value = nextAutoName;
  nameInput.dataset.autoName = nextAutoName;
  byId("voiceSampleImportFileName").textContent = selectedFile?.name || "Nie wybrano pliku · WAV, OGG lub FLAC do 50 MB";
  byId("importVoiceSampleButton").title = selectedFile?.name || "Wybierz plik WAV, OGG lub FLAC.";
  updateVoiceSampleImportButton();
});
byId("voiceSampleImportName").addEventListener("input", updateVoiceSampleImportButton);
byId("importVoiceSampleButton").addEventListener("click", importVoiceSample);
document.querySelectorAll("[data-open-sample-import]").forEach((button) => button.addEventListener("click", openVoiceSampleImportDialog));
byId("closeVoiceSampleImport").addEventListener("click", () => byId("voiceSampleImportDialog").close());
byId("cancelVoiceSampleImport").addEventListener("click", () => byId("voiceSampleImportDialog").close());
byId("voiceSampleImportDialog").addEventListener("close", resetVoiceSampleImport);
byId("voiceLibrarySearch").addEventListener("input", renderVoiceLibrary);
byId("voiceLibraryClearFilters").addEventListener("click", () => {
  byId("voiceLibrarySearch").value = "";
  renderVoiceLibrary();
});
document.querySelectorAll("[data-voice-library-panel]").forEach((button) => {
  button.addEventListener("click", () => setVoiceLibraryPanel(button.dataset.voiceLibraryPanel));
});
byId("voiceLocalFilesRefresh").addEventListener("click", () => loadLocalVoiceFiles(true).catch((error) => {
  byId("voiceLocalFilesStatus").textContent = localizedText("Nie udało się wczytać plików: ") + error.message;
  showToast(error.message, true);
}));
byId("voiceLocalFilesSearch").addEventListener("input", renderLocalVoiceFiles);
byId("voiceLocalFilesOwner").addEventListener("change", renderLocalVoiceFiles);
byId("voiceLocalFilesClearFilters").addEventListener("click", () => {
  byId("voiceLocalFilesSearch").value = "";
  byId("voiceLocalFilesOwner").value = "";
  renderLocalVoiceFiles();
});
byId("voiceLocalFilesList").addEventListener("change", (event) => {
  const checkbox = event.target.closest("[data-local-voice-select]");
  if (!checkbox) return;
  const next = new Set(ui.voiceLocalFilesSelected);
  if (checkbox.checked) next.add(checkbox.dataset.localVoiceSelect);
  else next.delete(checkbox.dataset.localVoiceSelect);
  ui.voiceLocalFilesSelected = next;
  renderLocalVoiceFiles();
});
byId("voiceLocalFilesList").addEventListener("click", (event) => {
  const renameButton = event.target.closest("[data-local-voice-rename]");
  if (renameButton) return openLocalVoiceRename(renameButton.dataset.localVoiceRename);
  const button = event.target.closest("[data-local-voice-import]");
  if (button) importLocalVoiceFiles([button.dataset.localVoiceImport]);
  const deleteButton = event.target.closest("[data-local-voice-delete]");
  if (deleteButton) deleteLocalVoiceFile(deleteButton.dataset.localVoiceDelete);
});
byId("voiceLocalFileRenameForm").addEventListener("submit", saveLocalVoiceRename);
byId("closeVoiceLocalFileRename").addEventListener("click", () => byId("voiceLocalFileRenameDialog").close());
byId("cancelVoiceLocalFileRename").addEventListener("click", () => byId("voiceLocalFileRenameDialog").close());
byId("voiceLocalFilesSelectVisible").addEventListener("change", (event) => {
  const query = byId("voiceLocalFilesSearch").value.trim().toLocaleLowerCase(currentLocale());
  const ownerId = byId("voiceLocalFilesOwner").value;
  const visible = ui.voiceLocalFiles.filter((file) => file.speaker_id && !file.imported
    && (!ownerId || file.speaker_id === ownerId)
    && (!query || `${file.filename} ${file.speaker_name || ""}`.toLocaleLowerCase(currentLocale()).includes(query)));
  const next = new Set(ui.voiceLocalFilesSelected);
  visible.forEach((file) => event.target.checked ? next.add(file.filename) : next.delete(file.filename));
  ui.voiceLocalFilesSelected = next;
  renderLocalVoiceFiles();
});
byId("voiceLocalFilesClearSelection").addEventListener("click", () => {
  ui.voiceLocalFilesSelected = new Set();
  renderLocalVoiceFiles();
});
byId("voiceLocalFilesImportSelected").addEventListener("click", () => importLocalVoiceFiles([...ui.voiceLocalFilesSelected]));
byId("voicePatternSearch").addEventListener("input", () => { ui.voicePatternPage = 1; renderVoiceReferencePatterns(); });
byId("voicePatternGroup").addEventListener("change", () => { ui.voicePatternPage = 1; renderVoiceReferencePatterns(); });
byId("voicePatternCharacterSearch").addEventListener("change", () => { ui.voicePatternPage = 1; renderVoiceReferencePatterns(); });
byId("voicePatternSource").addEventListener("change", () => { ui.voicePatternPage = 1; renderVoiceReferencePatterns(); });
byId("voicePatternClearFilters").addEventListener("click", () => {
  byId("voicePatternSearch").value = "";
  byId("voicePatternCharacterSearch").value = "";
  byId("voicePatternGroup").value = "";
  byId("voicePatternSource").value = "";
  ui.voicePatternPage = 1;
  renderVoiceReferencePatterns();
});
byId("voicePatternPrevious").addEventListener("click", () => { ui.voicePatternPage = Math.max(1, ui.voicePatternPage - 1); renderVoiceReferencePatterns(); });
byId("voicePatternNext").addEventListener("click", () => { ui.voicePatternPage += 1; renderVoiceReferencePatterns(); });
bindPageJump("voicePatternPageInput", "voicePatternPageGo", () => ui.voicePatternPages, () => ui.voicePatternPage, (page) => { ui.voicePatternPage = page; renderVoiceReferencePatterns(); });
byId("showReferenceOptions").addEventListener("click", showVoiceReferenceOptions);
byId("voiceAudio").addEventListener("loadedmetadata", updateVoiceTrimDuration);
const voiceTrimAudio = byId("voiceTrimAudio");
voiceTrimAudio.addEventListener("loadedmetadata", () => updateVoiceTrimDuration());
voiceTrimAudio.addEventListener("durationchange", () => updateVoiceTrimDuration());
["timeupdate", "seeking", "seeked", "play", "pause", "ended", "emptied"].forEach((eventName) => {
  voiceTrimAudio.addEventListener(eventName, () => updateVoiceTrimPlaybackProgress());
});
byId("voiceTrimSource").addEventListener("change", (event) => selectVoiceTrimSource(event.target.value));
byId("voiceTrimTranscript").addEventListener("input", (event) => {
  const key = trimTranscriptKey(ui.trimSourceLineId);
  ui.trimTranscriptBySource = { ...ui.trimTranscriptBySource, [key]: event.target.value };
  resizeVoiceTrimTranscript();
});
if ("ResizeObserver" in window) {
  let transcriptWidth = 0;
  const transcriptObserver = new ResizeObserver(([entry]) => {
    const nextWidth = entry?.contentRect.width || 0;
    if (nextWidth && nextWidth !== transcriptWidth) {
      transcriptWidth = nextWidth;
      resizeVoiceTrimTranscript();
    }
  });
  transcriptObserver.observe(byId("voiceTrimTranscript").parentElement);
} else {
  window.addEventListener("resize", resizeVoiceTrimTranscript);
}
byId("voiceTrimBrowse").addEventListener("click", async () => {
  await showVoiceReferenceOptions();
  byId("voiceReferenceOptions").querySelector(".voice-reference-catalog-note")?.scrollIntoView({ behavior: "smooth", block: "start" });
});
byId("voiceTrimSearch").addEventListener("input", () => {
  window.clearTimeout(ui.trimSourceTimer);
  ui.trimSourceTimer = window.setTimeout(() => loadVoiceTrimSources(ui.trimSpeakerId, false), 220);
});
byId("voiceTrimClearFilters").addEventListener("click", () => {
  window.clearTimeout(ui.trimSourceTimer);
  byId("voiceTrimSearch").value = "";
  loadVoiceTrimSources(ui.trimSpeakerId, false);
});
byId("voiceTrimMore").addEventListener("click", () => loadVoiceTrimSources(ui.trimSpeakerId, true));
byId("voiceTrimStartRange").addEventListener("input", () => { stopVoiceTrimPreview(); syncTrimRanges("start-range"); });
byId("voiceTrimEndRange").addEventListener("input", () => { stopVoiceTrimPreview(); syncTrimRanges("end-range"); });
byId("voiceTrimStart").addEventListener("input", () => { stopVoiceTrimPreview(); syncTrimRanges("fields"); });
byId("voiceTrimEnd").addEventListener("input", () => { stopVoiceTrimPreview(); syncTrimRanges("fields"); });
byId("previewVoiceTrim").addEventListener("click", () => previewVoiceTrim());
byId("saveVoiceTrim").addEventListener("click", () => saveVoiceTrim());
byId("saveAudioSettings").addEventListener("click", saveAudioOutputSettings);
byId("applySourceAudioProfile").addEventListener("click", applySourceAudioProfile);
byId("refreshAudioLibrary").addEventListener("click", () => {
  ui.namelessAudioStale = true;
  void loadNamelessAudioLibrary();
  loadAudioLibrary({ refreshAudioStatus: true });
});
byId("namelessAudioSearch").addEventListener("input", () => {
  window.clearTimeout(ui.namelessAudioTimer);
  ui.namelessAudioTimer = window.setTimeout(() => { ui.namelessAudioPage = 1; void loadNamelessAudioLibrary(); }, 180);
});
byId("namelessAudioStatus").addEventListener("change", () => { ui.namelessAudioPage = 1; void loadNamelessAudioLibrary(); });
byId("namelessAudioPrevious").addEventListener("click", () => { if (ui.namelessAudioPage > 1) { ui.namelessAudioPage -= 1; void loadNamelessAudioLibrary(); } });
byId("namelessAudioNext").addEventListener("click", () => { if (ui.namelessAudioPage < ui.namelessAudioPages) { ui.namelessAudioPage += 1; void loadNamelessAudioLibrary(); } });
byId("namelessAudioPageGo").addEventListener("click", () => {
  const page = Number.parseInt(byId("namelessAudioPageInput").value, 10);
  if (Number.isInteger(page) && page >= 1 && page <= ui.namelessAudioPages && page !== ui.namelessAudioPage) {
    ui.namelessAudioPage = page;
    void loadNamelessAudioLibrary();
  }
});
byId("namelessAudioSelectPage").addEventListener("click", () => {
  selectNamelessAudioVersions(ui.namelessAudioItems.flatMap((item) => (item.versions || []).map((version) => ({
    strref: item.strref, version: version.id, engine: version.engine || "", current: Boolean(version.current), approved: Boolean(version.approved),
  }))));
});
byId("namelessAudioSelectFiltered").addEventListener("click", () => selectFilteredNamelessAudioVersions("all"));
byId("namelessAudioSelectMissingOgg").addEventListener("click", () => selectFilteredNamelessAudioVersions("missing_ogg"));
byId("namelessAudioSelectWithOgg").addEventListener("click", () => selectFilteredNamelessAudioVersions("has_ogg"));
byId("namelessAudioClearSelection").addEventListener("click", () => {
  ui.namelessAudioSelection = new Map();
  renderNamelessAudioRows(ui.namelessAudioItems);
});
byId("namelessAudioConvertSelected").addEventListener("click", convertSelectedNamelessAudioToOgg);
byId("namelessAudioApproveSelected").addEventListener("click", approveSelectedNamelessAudioVersions);
byId("namelessAudioDeleteSelected").addEventListener("click", () => deleteSelectedNamelessAudioVersions([...ui.namelessAudioSelection.values()]));
byId("namelessAudioList").addEventListener("change", (event) => {
  const checkbox = event.target.closest("[data-nameless-audio-select]");
  if (!checkbox) return;
  const key = namelessAudioSelectionKey(checkbox.dataset.strref, checkbox.dataset.version);
  const next = new Map(ui.namelessAudioSelection);
  if (checkbox.checked) next.set(key, {
    strref: Number(checkbox.dataset.strref), version: checkbox.dataset.version, engine: checkbox.dataset.engine,
    current: checkbox.dataset.current === "true", approved: checkbox.dataset.approved === "true",
  });
  else next.delete(key);
  ui.namelessAudioSelection = next;
  checkbox.closest(".audio-nameless-version")?.classList.toggle("is-selected", checkbox.checked);
  updateNamelessAudioControls();
});
byId("openNamelessAudioManager").addEventListener("click", () => {
  ui.namelessReturnTab = "audio-tools";
  activateStudioView("nameless");
});
byId("namelessAudioList").addEventListener("click", (event) => {
  if (event.target.closest("#retryNamelessAudioLibrary")) void loadNamelessAudioLibrary();
  const approve = event.target.closest("[data-nameless-audio-approve]");
  if (approve) {
    const { strref, version } = approve.dataset;
    api(`/api/nameless/review/${encodeURIComponent(strref)}/${encodeURIComponent(version)}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approved: true }) })
      .then(() => loadNamelessAudioLibrary()).catch((error) => showToast(error.message, true));
    return;
  }
  const remove = event.target.closest("[data-nameless-audio-delete]");
  if (remove) void deleteSelectedNamelessAudioVersions([{ strref: Number(remove.dataset.strref), version: remove.dataset.version }]);
});
document.querySelectorAll("[data-audio-open-view]").forEach((button) => {
  button.addEventListener("click", () => activateStudioView(button.dataset.audioOpenView));
});
byId("audioLibraryClearFilters").addEventListener("click", () => {
  window.clearTimeout(ui.audioLibraryTimer);
  byId("audioLibrarySearch").value = "";
  byId("audioLibrarySpeaker").value = "";
  byId("audioLibraryGroup").value = "";
  byId("audioLibraryFormat").value = "";
  byId("audioLibrarySort").value = "default";
  ui.audioLibraryPage = 1;
  loadAudioLibrary();
});
window.addEventListener("localechange", () => renderAudioLibraryRows(ui.audioLibraryItems));
window.addEventListener("localechange", () => renderNamelessAudioRows(ui.namelessAudioItems));
window.addEventListener("localechange", () => renderCharacters());
byId("audioLibrarySpeaker").addEventListener("change", () => { ui.audioLibraryPage = 1; loadAudioLibrary(); });
byId("audioLibraryGroup").addEventListener("change", () => { ui.audioLibraryPage = 1; loadAudioLibrary(); });
byId("audioLibraryFormat").addEventListener("change", () => { ui.audioLibraryPage = 1; loadAudioLibrary(); });
byId("audioLibrarySort").addEventListener("change", () => { ui.audioLibraryPage = 1; loadAudioLibrary(); });
byId("audioLibrarySearch").addEventListener("input", () => {
  window.clearTimeout(ui.audioLibraryTimer);
  ui.audioLibraryTimer = window.setTimeout(() => { ui.audioLibraryPage = 1; loadAudioLibrary(); }, 220);
});
byId("audioLibraryPrevious").addEventListener("click", () => { ui.audioLibraryPage = Math.max(1, ui.audioLibraryPage - 1); loadAudioLibrary(); });
byId("audioLibraryNext").addEventListener("click", () => { ui.audioLibraryPage = Math.min(ui.audioLibraryPages, ui.audioLibraryPage + 1); loadAudioLibrary(); });
bindPageJump("audioLibraryPageInput", "audioLibraryPageGo", () => ui.audioLibraryPages, () => ui.audioLibraryPage, (page) => {
  window.clearTimeout(ui.audioLibraryTimer);
  ui.audioLibraryPage = page;
  loadAudioLibrary();
});
byId("audioSelectAll").addEventListener("click", () => selectAllAudioFiles());
byId("audioSelectExceptFormat").addEventListener("click", () => selectAllAudioFiles(byId("audioSelectionExcludeFormat").value));
byId("audioSelectPage").addEventListener("click", () => {
  ui.audioLibraryItems.forEach((item) => ui.audioLibrarySelected.add(item.id));
  renderAudioLibraryRows(ui.audioLibraryItems);
  updateAudioSelectionCount();
});
byId("audioClearSelection").addEventListener("click", () => {
  ui.audioLibrarySelected.clear();
  renderAudioLibraryRows(ui.audioLibraryItems);
  updateAudioSelectionCount();
});
byId("audioLibraryList").addEventListener("change", (event) => {
  const versionCheckbox = event.target.closest("[data-audio-version-select]");
  if (versionCheckbox) {
    const key = audioVersionSelectionKey(versionCheckbox.dataset.lineId, versionCheckbox.dataset.filename);
    const nextSelection = new Map(ui.audioVersionSelected);
    if (versionCheckbox.checked) {
      const line = ui.audioLibraryItems.find((item) => item.id === versionCheckbox.dataset.lineId);
      const variant = line?.variants?.find((item) => item.filename === versionCheckbox.dataset.filename);
      if (variant && !variant.active) nextSelection.set(key, { line_id: line.id, filename: variant.filename, size_bytes: variant.size_bytes });
    } else {
      nextSelection.delete(key);
    }
    ui.audioVersionSelected = nextSelection;
    versionCheckbox.closest(".audio-variant-card")?.classList.toggle("is-selected", versionCheckbox.checked);
    updateAudioVersionSelectionControls();
    return;
  }
  const checkbox = event.target.closest("[data-audio-select]");
  if (!checkbox) return;
  if (checkbox.checked) ui.audioLibrarySelected.add(checkbox.dataset.audioSelect);
  else ui.audioLibrarySelected.delete(checkbox.dataset.audioSelect);
  updateAudioSelectionCount();
});
byId("audioLibraryList").addEventListener("click", async (event) => {
  const deleteVersionButton = event.target.closest("[data-audio-version-delete]");
  if (deleteVersionButton) {
    const { lineId, filename } = deleteVersionButton.dataset;
    const line = ui.audioLibraryItems.find((item) => item.id === lineId);
    const variant = line?.variants?.find((item) => item.filename === filename);
    if (variant && !variant.active) await startAudioVersionDeletion([{ line_id: lineId, filename, size_bytes: variant.size_bytes }], false);
    return;
  }
  const button = event.target.closest("[data-audio-set-active]");
  if (!button) return;
  if (button.getAttribute("aria-pressed") === "true") return;
  const lineId = button.dataset.audioSetActive;
  const filename = button.dataset.audioFilename;
  if (!filename || ui.audioActiveSwitching.has(lineId)) return;
  const previousItem = ui.audioLibraryItems.find((item) => item.id === lineId);
  const selectedVariant = previousItem?.variants?.find((variant) => variant.filename === filename);
  if (!previousItem || !selectedVariant || selectedVariant.active) return;
  const previousLineSelections = [...ui.audioVersionSelected].filter(([, selected]) => selected.line_id === lineId);
  ui.audioActiveSwitching.add(lineId);
  updateActiveAudioVariant(lineId, filename, { active_file: filename, format: selectedVariant.format });
  renderAudioLibraryRowInPlace(lineId);
  let activeAudioSaved = false;
  try {
    const result = await api(`/api/audio/${encodeURIComponent(lineId)}/active`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ filename }) });
    updateActiveAudioVariant(lineId, filename, result);
    activeAudioSaved = true;
    const refreshVisibleCounts = ui.dialogueSource === "sigil" ? loadSigilCatalog() : refreshDialogues();
    await Promise.all([refreshSummary(), refreshCharacters(), refreshPackageReadiness(), refreshVisibleCounts]);
    showToast("Ustawiono aktywny wariant audio.");
  } catch (error) {
    if (activeAudioSaved) {
      showToast("Aktywny wariant został zapisany, ale nie udało się odświeżyć wszystkich liczników: " + error.message, true);
    } else {
      ui.audioLibraryItems = ui.audioLibraryItems.map((item) => item.id === lineId ? previousItem : item);
      const restoredSelection = new Map([...ui.audioVersionSelected].filter(([, selected]) => selected.line_id !== lineId));
      previousLineSelections.forEach(([key, selected]) => restoredSelection.set(key, selected));
      ui.audioVersionSelected = restoredSelection;
      updateAudioVersionSelectionControls();
      showToast(error.message, true);
    }
  } finally {
    ui.audioActiveSwitching.delete(lineId);
    renderAudioLibraryRowInPlace(lineId);
  }
});
byId("audioVersionSelectInactive").addEventListener("click", selectInactiveAudioVersionsOnPage);
byId("audioVersionSelectProjectInactive").addEventListener("click", selectInactiveAudioVersionsInProject);
byId("audioVersionClearSelection").addEventListener("click", clearAudioVersionSelection);
byId("audioVersionDeleteSelected").addEventListener("click", () => startAudioVersionDeletion([...ui.audioVersionSelected.values()], true));
document.querySelectorAll("[data-audio-convert-scope]").forEach((button) => button.addEventListener("click", () => startAudioConversion(button.dataset.audioConvertScope)));
byId("cancelAudioConversion").addEventListener("click", async () => {
  if (!ui.audioConversionJobId) return;
  try {
    await api(`/api/audio/conversions/${encodeURIComponent(ui.audioConversionJobId)}/cancel`, { method: "POST" });
    pollAudioConversion(ui.audioConversionJobId);
  } catch (error) {
    showToast(error.message, true);
  }
});
function updateUiState(patch) {
  ui = { ...ui, ...patch };
}

function syncSigilHybridBrowserMount() {
  const content = byId("hybridBrowserContent");
  const home = byId("hybridBrowserHome");
  const mount = byId("sigilCatalogHybridBrowserMount");
  const details = byId("sigilCatalogHybridBrowser");
  if (!content || !home || !mount || !details) return;
  const inSigil = ui.activeTab === "dialogues" && ui.dialogueSource === "sigil" && details.open;
  const target = inSigil ? mount : home;
  if (content.parentElement !== target) target.append(content);
}

function syncSigilEn2BrowserMount() {
  const content = byId("revoicedCoverageView");
  const home = byId("revoicedCoverageHome");
  const mount = byId("sigilCatalogEn2BrowserMount");
  const details = byId("sigilCatalogEn2Browser");
  if (!content || !home || !mount || !details) return;
  const inSigil = ui.activeTab === "dialogues" && ui.dialogueSource === "sigil" && details.open;
  const target = inSigil ? mount : home;
  if (content.parentElement !== target) target.append(content);
  content.hidden = !inSigil && ui.dialogueSource !== "revoiced";
}

function setDialogueSource(source) {
  const previousSource = ui.dialogueSource;
  const isRevoiced = source === "revoiced";
  const isSigil = source === "sigil";
  updateUiState({ dialogueSource: isRevoiced ? "revoiced" : isSigil ? "sigil" : "dialogues" });
  byId("dialogueCanonicalView").hidden = isRevoiced || isSigil;
  byId("sigilCatalogView").hidden = !isSigil;
  byId("rosterPanel").classList.toggle("sigil-mode", isSigil);
  byId("sigilCatalogSidebar").hidden = !isSigil;
  if (isSigil) renderSigilCatalogActiveView();
  syncSigilHybridBrowserMount();
  syncSigilEn2BrowserMount();
  document.querySelectorAll("[data-dialogue-source]").forEach((button) => {
    const active = button.dataset.dialogueSource === ui.dialogueSource;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  byId("dialogueSourceDescription").textContent = isRevoiced
    ? localizedText("Wspólne profile głosów; dialogi, dziennik, zadania i opisy są rozdzielone kategoriami.")
    : isSigil ? "Indeks źródeł gry i audio EN, EN2 oraz polskiego projektu."
      : localizedText("Kwestie gry, głosy postaci i odpowiedzi Bezimiennego.");
  if (isRevoiced) loadRevoicedCoverage({ force: previousSource !== "revoiced" }).catch((error) => showToast(error.message, true));
  if (isSigil) loadSigilCatalog().catch((error) => showToast(error.message, true));
  if (previousSource !== "dialogues" && ui.dialogueSource === "dialogues") {
    refreshDialogues().catch((error) => showToast(error.message, true));
  }
}

function openMissingSigilCatalogForCurrentSpeaker() {
  byId("sigilCatalogSearch").value = "";
  byId("sigilCatalogCategory").value = "npc_dialogue";
  byId("sigilCatalogProjectLink").value = "missing";
  for (const id of [
    "sigilCatalogPolishAudio", "sigilCatalogEnAudio", "sigilCatalogEn2Audio", "sigilCatalogModAudio", "sigilCatalogStatus",
    "sigilCatalogTextStatus", "sigilCatalogResrefLength", "sigilCatalogSourceMatch",
    "sigilCatalogVoiceStructure", "sigilCatalogDubbing", "sigilCatalogType",
  ]) byId(id).value = "all";
  updateUiState({
    sigilCatalogPage: 0,
    sigilCatalogSpeakerId: ui.speakerId,
    sigilGameNpcDialog: "",
  });
  document.querySelectorAll("[data-sigil-category]").forEach((button) => {
    const active = button.dataset.sigilCategory === "npc_dialogue";
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  renderSigilCatalogActiveView();
  renderSigilCharacters();
  renderSigilGameNpcRoster();
  setDialogueSource("sigil");
}

function setSigilCatalogLoading(isLoading, message = "Wczytuję katalog…") {
  const loading = byId("sigilCatalogLoading");
  loading.hidden = !isLoading;
  byId("sigilCatalogLoadingText").textContent = message;
  byId("sigilCatalogView").setAttribute("aria-busy", String(isLoading));
}

async function loadSigilCatalog() {
  sigilCatalogRequestController?.abort();
  const requestId = ++sigilCatalogRequestId;
  const requestController = new AbortController();
  sigilCatalogRequestController = requestController;
  setSigilCatalogLoading(true, "Wczytuję listę kwestii i podsumowanie katalogu…");
  const params = new URLSearchParams({
    query: byId("sigilCatalogSearch").value.trim(),
    category: byId("sigilCatalogCategory").value,
    project_link: byId("sigilCatalogProjectLink").value,
    polish_audio: byId("sigilCatalogPolishAudio").value,
    en_audio: byId("sigilCatalogEnAudio").value,
    en2_audio: byId("sigilCatalogEn2Audio").value,
    mod_audio: byId("sigilCatalogModAudio").value,
    status: byId("sigilCatalogStatus").value,
    text_status: byId("sigilCatalogTextStatus").value,
    resref_length: byId("sigilCatalogResrefLength").value,
    source_match: byId("sigilCatalogSourceMatch").value,
    voice_structure: byId("sigilCatalogVoiceStructure").value,
    dubbing: byId("sigilCatalogDubbing").value,
    content_type: byId("sigilCatalogType").value,
    speaker_id: ui.sigilCatalogSpeakerId,
    include_game_npcs: String(!ui.sigilGameNpcs.length),
    game_dlg: ui.sigilGameNpcDialog,
    offset: String(ui.sigilCatalogPage * 50),
    limit: "50",
  });
  try {
    const result = await api(`/api/sigil/catalog?${params}`, { signal: requestController.signal });
    if (requestId !== sigilCatalogRequestId) return null;
    updateUiState({
      sigilCatalogLoaded: result.ready,
      sigilCatalogLanguage: (result.project_language || "pl_PL").split("_")[0].toUpperCase(),
      sigilCatalogItems: result.items || [],
      sigilCatalogCharacters: result.characters || ui.sigilCatalogCharacters,
      sigilGameNpcs: result.game_npcs?.length ? result.game_npcs : ui.sigilGameNpcs,
      sigilCatalogTotal: result.total || 0,
      sigilCatalogPages: Math.max(1, Math.ceil((result.total || 0) / 50)),
      sigilCatalogSummary: result.summary || {},
    });
    renderSigilVoiceSearchOptions();
    renderSigilCatalog(result);
    if (byId("sigilCatalogAudioHistory").open) {
      loadSigilCatalogAudioHistory().catch((error) => showToast(error.message, true));
    }
    return result;
  } catch (error) {
    if (requestController.signal.aborted) return null;
    throw error;
  } finally {
    if (sigilCatalogRequestController === requestController) {
      sigilCatalogRequestController = null;
      setSigilCatalogLoading(false);
    }
  }
}

function renderSigilCatalog(result) {
  const summary = result.summary && Object.keys(result.summary).length ? result.summary : ui.sigilCatalogSummary;
  renderSigilCatalogActiveView();
  const itemDescriptionStrrefs = Number(summary.item_description_strrefs || 0);
  byId("sigilCatalogGameRoot").textContent = result.game_root ? `Lokalizacja gry: ${result.game_root}` : "Wskaż lokalizację gry w ustawieniach przed budową katalogu.";
  const runtimeNotice = byId("sigilQuestRuntimeNotice");
  runtimeNotice.hidden = !result.ready;
  runtimeNotice.textContent = summary.runtime_catalog_imported === true
    ? `${localizedText("Eksport PST Forever wczytany.")} ${formatNumber(summary.runtime_quest_records)} ${localizedText("zadań")} · ${formatNumber(summary.runtime_quest_entry_count)} ${localizedText("wpisów zadań")}.`
    : localizedText("Pełna lista zadań wymaga eksportu runtime PST Forever. W grze otwórz Dziennik → „Sigil: eksport katalogu”, a potem wczytaj wygenerowany log. Bez eksportu kategoria Zadania pozostaje pusta; wpisy dziennika zostają w Dzienniku.");
  byId("sigilCatalogSummary").innerHTML = result.ready
    ? `<div><strong>${Number(summary.total_strrefs || 0).toLocaleString("pl-PL")}</strong><span>Wpisy katalogu · STRREF-y</span></div><div><strong>${Number(summary.npc_dialogue_strrefs || 0).toLocaleString("pl-PL")}</strong><span>Dialogi NPC</span></div><div><strong>${Number(summary.player_response_strrefs || 0).toLocaleString("pl-PL")}</strong><span>Odpowiedzi Bezimiennego</span></div><div><strong>${Number(summary.project_active_audio_files || 0).toLocaleString("pl-PL")}</strong><span>Aktywne pliki audio projektu</span><small>${Number(summary.strrefs_with_project_polish_audio || 0).toLocaleString("pl-PL")} STRREF-ów z audio · ${Number(summary.project_line_count || 0).toLocaleString("pl-PL")} kwestii projektu</small><small>${Number(summary.all_sigil_catalog_audio_files || 0).toLocaleString("pl-PL")} próbek katalogu · ${itemDescriptionStrrefs.toLocaleString("pl-PL")} opisów przedmiotów</small></div>`
    : `<div class="sigil-catalog-empty"><strong>Nie ma jeszcze indeksu dla tej lokalizacji.</strong><span>Uruchom skan, aby odczytać TLK, konteksty DLG i dopasowania źródeł audio.</span></div>`;
  byId("sigilCatalogSidebarCount").textContent = Number(summary.total_strrefs || 0).toLocaleString("pl-PL");
  const setStrrefCount = (id, value) => {
    byId(id).textContent = Number(value || 0).toLocaleString("pl-PL");
  };
  setStrrefCount("sigilCountAll", summary.total_strrefs);
  setStrrefCount("sigilCountNpc", summary.npc_dialogue_strrefs);
  setStrrefCount("sigilCountCompanions", summary.companion_strrefs);
  setStrrefCount("sigilCountKeyNpcs", summary.key_npc_strrefs);
  setStrrefCount("sigilCountSideNpcs", summary.side_npc_strrefs);
  setStrrefCount("sigilCountMinorNpcs", summary.minor_npc_strrefs);
  setStrrefCount("sigilCountPlayer", summary.player_response_strrefs);
  setStrrefCount("sigilCountItems", summary.item_description_strrefs);
  setStrrefCount("sigilCountSpells", summary.spell_strrefs);
  setStrrefCount("sigilCountJournal", summary.journal_strrefs);
  setStrrefCount("sigilCountQuests", summary.quest_strrefs);
  setStrrefCount("sigilCountExamine", summary.examine_strrefs);
  setStrrefCount("sigilCountBiography", summary.biography_strrefs);
  setStrrefCount("sigilCountBestiary", summary.bestiary_strrefs);
  setStrrefCount("sigilCountCharacterHelp", summary.character_help_strrefs);
  setStrrefCount("sigilCountMissingPolish", summary.missing_polish_strrefs);
  setStrrefCount("sigilCountModOnly", summary.mod_only_strrefs);
  setStrrefCount("sigilCountOther", summary.unclassified_strrefs);
  const statusFields = {
    All: "all", Npc: "npc_dialogue", Companions: "companions", KeyNpcs: "key_npcs",
    SideNpcs: "side_npcs", MinorNpcs: "minor_npcs", Player: "player_response",
    Items: "item_description", Spells: "spell", Journal: "journal", Quests: "quest",
    Examine: "examine", Biography: "biography", Bestiary: "bestiary", CharacterHelp: "character_help",
    ModOnly: "mod_only", MissingPolish: "missing_polish", Other: "unclassified",
  };
  const statusTotalFields = {
    All: "total_strrefs", Npc: "npc_dialogue_strrefs", Companions: "companion_strrefs",
    KeyNpcs: "key_npc_strrefs", SideNpcs: "side_npc_strrefs", MinorNpcs: "minor_npc_strrefs",
    Player: "player_response_strrefs", Items: "item_description_strrefs", Spells: "spell_strrefs",
    Journal: "journal_strrefs", Quests: "quest_strrefs", Examine: "examine_strrefs",
    Biography: "biography_strrefs", Bestiary: "bestiary_strrefs", CharacterHelp: "character_help_strrefs",
    ModOnly: "mod_only_strrefs", MissingPolish: "missing_polish_strrefs",
    Other: "unclassified_strrefs",
  };
  Object.entries(statusFields).forEach(([suffix, key]) => {
    const generated = Number(summary[`${key}_generated_strrefs`] || 0).toLocaleString("pl-PL");
    const approved = Number(summary[`${key}_approved_strrefs`] || 0).toLocaleString("pl-PL");
    const projectLines = Number(summary[`${key}_project_lines`] || 0).toLocaleString("pl-PL");
    const activeFiles = Number(summary[`${key}_active_audio_files`] || 0).toLocaleString("pl-PL");
    const approvedLines = Number(summary[`${key}_approved_project_lines`] || 0).toLocaleString("pl-PL");
    const revoicedAudio = Number(summary[`${key}_revoiced_audio_files`] || 0).toLocaleString("pl-PL");
    const revoicedApproved = Number(summary[`${key}_approved_revoiced_audio_files`] || 0).toLocaleString("pl-PL");
    const catalogAudio = Number(summary[`${key}_sigil_catalog_audio_files`] || 0).toLocaleString("pl-PL");
    const catalogApproved = Number(summary[`${key}_approved_sigil_catalog_audio_files`] || 0).toLocaleString("pl-PL");
    const sourceAudioFiles = (source) => Number.isFinite(Number(summary[`${key}_${source}_source_audio_files`]))
      ? Number(summary[`${key}_${source}_source_audio_files`]).toLocaleString("pl-PL")
      : "—";
    const sourceAudioStatus = `EN/EN2-only: ${sourceAudioFiles("en")}/${sourceAudioFiles("en2")}`;
    const sourceCount = summary[`${key}_source_strrefs`];
    const manualDelta = Number(summary[`${key}_manual_delta`] || 0);
    const categoryButton = byId(`sigilCount${suffix}`).closest("[data-sigil-category]");
    const categoryTotal = suffix === "Player"
      ? Number(summary.player_response_text_strrefs ?? summary[statusTotalFields[suffix]] ?? 0)
      : Number(summary[statusTotalFields[suffix]] || 0);
    const generatedTotal = Number(summary[`${key}_generated_strrefs`] || 0);
    const approvedTotal = Number(summary[`${key}_approved_strrefs`] || 0);
    const audioState = categoryTotal > 0 && approvedTotal >= categoryTotal
      ? "approved"
      : categoryTotal > 0 && generatedTotal >= categoryTotal ? "generated_complete"
        : generatedTotal > 0 ? "generated_partial" : "missing";
    const audioStateLabel = audioState === "approved"
      ? localizedText("Audio zatwierdzone")
      : audioState === "generated_complete" ? localizedText("Wygenerowano audio dla wszystkich kwestii")
        : audioState === "generated_partial" ? localizedText("Wygenerowano audio dla części kwestii")
          : localizedText("Brak polskiego audio");
    const classificationNote = Number.isFinite(Number(sourceCount))
      ? `Baza katalogu: ${Number(sourceCount).toLocaleString("pl-PL")} STRREF-ów. Kwestie projektu: ${projectLines}, audio PL: ${activeFiles}, zaakceptowane: ${approvedLines}, ${sourceAudioStatus}. Ręczna zmiana netto: ${manualDelta > 0 ? "+" : ""}${manualDelta.toLocaleString("pl-PL")}. Pliki EN2 są liczone tylko dla STRREF-ów bez źródła EN. Audio próbek PL: EN2 ${revoicedAudio}/${revoicedApproved}, katalog ${catalogAudio}/${catalogApproved}.`
      : "";
    const categoryStatus = `${localizedText("Wyg.")} ${generated} · ${localizedText("zaak.")} ${approved}`;
    if (categoryButton) {
      categoryButton.dataset.audioState = audioState;
      const description = [categoryStatus, classificationNote, `${localizedText("Stan audio:")} ${audioStateLabel}`].filter(Boolean).join(" · ");
      categoryButton.title = description;
      categoryButton.setAttribute("aria-description", description);
    }
    const runtimeStatus = suffix === "Quests"
      ? summary.runtime_catalog_imported === true
        ? `${localizedText("Runtime gry · zadania:")} ${formatNumber(summary.runtime_quest_records)} · ${localizedText("wpisy:")} ${formatNumber(summary.runtime_quest_entry_count)}`
        : localizedText("Runtime: brak eksportu · lista niepełna")
      : suffix === "Bestiary"
        ? summary.runtime_catalog_imported === true
          ? `${localizedText("Runtime gry · bestiariusz:")} ${formatNumber(summary.runtime_bestiary_records)} · ${localizedText("opisy:")} ${formatNumber(summary.runtime_bestiary_description_count)}`
          : localizedText("Runtime: brak eksportu · lista niepełna")
        : suffix === "CharacterHelp"
          ? `${localizedText("UI.MENU · cechy:")} ${formatNumber(summary.ui_menu_character_help_strrefs)} · ${summary.runtime_catalog_imported === true
            ? `${localizedText("runtime biegłości i umiejętności:")} ${formatNumber(summary.runtime_character_help_entry_count)}`
            : localizedText("biegłości i umiejętności: brak eksportu runtime · lista niepełna")}`
        : "";
    byId(`sigilStatus${suffix}`).textContent = runtimeStatus ? `${categoryStatus} · ${runtimeStatus}` : categoryStatus;
  });
  renderSigilCharacters(summary);
  renderSigilGameNpcRoster();
  byId("sigilCatalogList").innerHTML = result.ready && ui.sigilCatalogItems.length
    ? ui.sigilCatalogItems.map(renderSigilCatalogItem).join("")
    : `<div class="loading-card">${result.ready ? "Brak wpisów pasujących do filtrów." : "Katalog nie został jeszcze zbudowany."}</div>`;
  bindSigilManagedLineSynthesisControls(byId("sigilCatalogList"));
  setSigilCatalogContentEditorsDisabled(Boolean(ui.jobId));
  byId("sigilCatalogPageLabel").textContent = `Strona ${ui.sigilCatalogPage + 1} z ${ui.sigilCatalogPages} · ${ui.sigilCatalogTotal.toLocaleString("pl-PL")} wpisów`;
  byId("sigilCatalogPageInput").max = String(ui.sigilCatalogPages);
  byId("sigilCatalogPageInput").value = String(ui.sigilCatalogPage + 1);
  byId("sigilCatalogPrevious").disabled = ui.sigilCatalogPage <= 0;
  byId("sigilCatalogNext").disabled = ui.sigilCatalogPage + 1 >= ui.sigilCatalogPages;
  byId("sigilCatalogSelectedCount").textContent = ui.sigilCatalogSelectedRefs.length.toLocaleString("pl-PL");
  byId("sigilCatalogSelectionSummary").textContent = `${ui.sigilCatalogSelectedRefs.length.toLocaleString("pl-PL")} wpisów · ${ui.sigilCatalogSelectedLineIds.length.toLocaleString("pl-PL")} kwestii projektu · ${ui.sigilCatalogSelectedNamelessRefs.length.toLocaleString("pl-PL")} odpowiedzi Bezimiennego`;
  const bulkVoiceSelect = byId("sigilCatalogBulkSpeaker");
  const selectedBulkSpeaker = bulkVoiceSelect.value || "narrator";
  bulkVoiceSelect.innerHTML = sigilCatalogVoiceOptions(selectedBulkSpeaker, true);
  bulkVoiceSelect.value = selectedBulkSpeaker;
  const bulkVoiceOverLimit = ui.sigilCatalogSelectedRefs.length > 20000;
  const bulkVoiceButton = byId("sigilCatalogAssignSpeakerSelected");
  bulkVoiceButton.disabled = ui.sigilCatalogSelectedRefs.length === 0 || bulkVoiceOverLimit || Boolean(ui.jobId || ui.reviewBulkInProgress);
  bulkVoiceButton.title = bulkVoiceOverLimit
    ? "Przypisuje wybrany profil głosu zaznaczonym wpisom odczytu. Limit wynosi 20 000 wpisów; zmniejsz wybór filtrem katalogu."
    : "Przypisuje wybrany profil głosu zaznaczonym wpisom odczytu. Nie generuje audio; pomija odpowiedzi Bezimiennego i wpisy bez obsługi odczytu.";
  byId("sigilCatalogAssignDefaultVoices").disabled = Boolean(ui.jobId || ui.reviewBulkInProgress);
  byId("sigilCatalogSelectMissingReadAloud").disabled = Boolean(ui.jobId || ui.reviewBulkInProgress);
  const projectGenerationButton = byId("sigilCatalogGenerateSelected");
  projectGenerationButton.textContent = `${localizedText("Generuj zaznaczone kwestie projektu")} (${formatNumber(ui.sigilCatalogSelectedLineIds.length)})`;
  projectGenerationButton.disabled = ui.sigilCatalogSelectedLineIds.length === 0 || Boolean(ui.jobId);
  const catalogGenerationButton = byId("sigilCatalogGenerateContentSelected");
  catalogGenerationButton.textContent = `${localizedText("Generuj audio katalogu")} (${formatNumber(ui.sigilCatalogSelectedRefs.length)})`;
  catalogGenerationButton.disabled = ui.sigilCatalogSelectedRefs.length === 0 || Boolean(ui.jobId);
  catalogGenerationButton.title = "Generuje polskie audio katalogu dla zaznaczonych STRREF-ów. Korzysta z polskiego tekstu katalogu; próbkę trzeba osobno odsłuchać, zatwierdzić i aktywować.";
  const revoicedGenerationButton = byId("sigilCatalogGenerateRevoicedSelected");
  revoicedGenerationButton.textContent = `${localizedText("Generuj polskie audio EN2")} (${formatNumber(ui.sigilCatalogSelectedRefs.length)})`;
  revoicedGenerationButton.disabled = ui.sigilCatalogSelectedRefs.length === 0 || ui.sigilCatalogSelectedRefs.length > 20000 || Boolean(ui.jobId);
  revoicedGenerationButton.title = ui.sigilCatalogSelectedRefs.length > 20000
    ? "Generuje polskie audio z tekstów EN2. Limit partii wynosi 20 000 wpisów; wpisy z odpowiednikiem EN są pomijane. Zmniejsz wybór filtrem katalogu."
    : "Generuje polskie audio z tekstów EN2 dla zaznaczonych wpisów. Wpisy z odpowiednikiem EN mają pierwszeństwo EN i zostaną pominięte; limit partii wynosi 20 000.";
  byId("sigilCatalogApproveSelected").disabled = ui.sigilCatalogSelectedLineIds.length === 0 || ui.reviewBulkInProgress;
  byId("sigilCatalogApproveContentSelected").disabled = ui.sigilCatalogSelectedRefs.length === 0 || Boolean(ui.jobId || ui.reviewBulkInProgress);
  byId("sigilCatalogRevokeContentSelected").disabled = ui.sigilCatalogSelectedRefs.length === 0 || Boolean(ui.jobId || ui.reviewBulkInProgress);
  byId("sigilCatalogApproveRevoicedSelected").disabled = ui.sigilCatalogSelectedRefs.length === 0 || Boolean(ui.jobId || ui.reviewBulkInProgress);
  byId("sigilCatalogRevokeRevoicedSelected").disabled = ui.sigilCatalogSelectedRefs.length === 0 || Boolean(ui.jobId || ui.reviewBulkInProgress);
  const namelessGenerationButton = byId("sigilCatalogGenerateNamelessSelected");
  namelessGenerationButton.textContent = `${localizedText("Generuj odpowiedzi Bezimiennego")} (${formatNumber(ui.sigilCatalogSelectedNamelessRefs.length)})`;
  namelessGenerationButton.disabled = ui.sigilCatalogSelectedNamelessRefs.length === 0 || Boolean(ui.jobId);
  const generationRoute = byId("sigilCatalogGenerationRoute");
  const routeCounts = {
    dialogue: ui.sigilCatalogSelectedLineIds.length,
    catalog: ui.sigilCatalogSelectedRefs.length,
    en2: ui.sigilCatalogSelectedRefs.length,
    nameless: ui.sigilCatalogSelectedNamelessRefs.length,
  };
  const routeOrder = ["dialogue", "catalog", "en2", "nameless"];
  if (!routeCounts[generationRoute.value]) {
    generationRoute.value = routeOrder.find((route) => routeCounts[route] > 0) || "dialogue";
  }
  const generationCount = routeCounts[generationRoute.value] || 0;
  const generationButton = byId("sigilCatalogGenerateActiveSelected");
  const generationLabels = {
    dialogue: "kwestii projektu",
    catalog: "polskiego tekstu katalogu",
    en2: "tekstów EN2",
    nameless: "odpowiedzi Bezimiennego",
  };
  generationButton.textContent = `Generuj zaznaczone (${formatNumber(generationCount)})`;
  generationButton.disabled = generationCount === 0 || (generationRoute.value === "en2" && generationCount > 20000) || Boolean(ui.jobId);
  generationButton.title = `Generuje ${generationLabels[generationRoute.value]} · liczba oznacza zaznaczone pozycje tej trasy.`;
  if (generationRoute.value === "en2" && generationCount > 20000) {
    generationButton.title = "Limit partii EN2 wynosi 20 000 wpisów. Zmniejsz zaznaczenie przed generowaniem.";
  }
  generationRoute.disabled = Boolean(ui.jobId);
  byId("sigilCatalogApproveNamelessSelected").disabled = ui.sigilCatalogSelectedNamelessRefs.length === 0 || Boolean(ui.jobId);
  byId("sigilCatalogAllowDubbingOverride").disabled = ui.sigilCatalogSelectedRefs.length === 0 || ui.sigilDubbingBulkBusy || Boolean(ui.jobId || ui.hybridJob);
  byId("sigilCatalogProtectDubbing").disabled = ui.sigilCatalogSelectedRefs.length === 0 || ui.sigilDubbingBulkBusy || Boolean(ui.jobId || ui.hybridJob);
  byId("sigilCatalogBulkClearSelection").disabled = ui.sigilCatalogSelectedRefs.length === 0;
  const hybridCount = ui.sigilCatalogSelectedLineIds.length;
  const hybridSelectionInvalid = hybridCount === 0 || hybridCount > 250;
  byId("sigilCatalogHybridSelectedCount").textContent = hybridCount > 250
    ? `${hybridCount.toLocaleString("pl-PL")} kwestii projektu · zmniejsz wybór do 250`
    : `${hybridCount.toLocaleString("pl-PL")} kwestii projektu`;
  byId("sigilCatalogHybridTools").querySelectorAll("[data-sigil-hybrid-operation]").forEach((button) => {
    button.disabled = hybridSelectionInvalid;
    button.title = hybridCount > 250 ? "Kolejka przyjmuje maksymalnie 250 kwestii w jednej partii." : "";
  });
}

function renderSigilCatalogActiveView() {
  const category = byId("sigilCatalogCategory").value || "all";
  const categoryButton = [...document.querySelectorAll("[data-sigil-category]")]
    .find((button) => button.dataset.sigilCategory === category);
  byId("sigilCatalogActiveCategory").textContent = categoryButton?.querySelector(".sigil-category-name")?.textContent.trim() || "Wszystkie wpisy";
  const selectedCharacter = ui.sigilCatalogCharacters.find((character) => character.speaker_id === ui.sigilCatalogSpeakerId);
  const details = [];
  if (selectedCharacter) details.push(`Postać: ${selectedCharacter.speaker_name}`);
  if (ui.sigilGameNpcDialog) details.push(`Dialog gry: ${ui.sigilGameNpcDialog}`);
  const scope = byId("sigilCatalogActiveScope");
  scope.textContent = details.join(" · ");
  scope.hidden = details.length === 0;
}

function bindSigilManagedLineSynthesisControls(list) {
  list.querySelectorAll("[data-wrap-voice-style]").forEach((button) => {
    button.addEventListener("click", () => wrapSelectedVoiceText(button));
  });
  list.querySelectorAll("[data-audio-candidate-details]").forEach((details) => {
    details.addEventListener("toggle", () => {
      if (details.open && details.dataset.loaded !== "true") loadAudioCandidates(details);
    });
  });
}

function renderSigilCatalogBulkResults(title, completedCount, skippedRows = [], retryable = false, retryKind = "sigil_catalog") {
  const resultElement = byId("sigilCatalogBulkResults");
  const skipped = Array.isArray(skippedRows) ? skippedRows : [];
  const rows = skipped.map((item) => `<li class="sigil-bulk-skipped" data-sigil-skipped-strref="${Number(item.strref)}">STRREF ${formatNumber(item.strref)} · ${escapeHtml(item.reason || "nie podano powodu")}</li>`).join("");
  resultElement.hidden = false;
  const retry = retryable && skipped.length ? `<button type="button" class="button button-quiet" data-sigil-retry-skipped data-sigil-retry-kind="${escapeHtml(retryKind)}">Wybierz pominięte do ponowienia</button>` : "";
  resultElement.innerHTML = `<details open><summary>${escapeHtml(title)} · wykonano ${formatNumber(completedCount)} · pominięto ${formatNumber(skipped.length)}</summary>${rows ? `<ul>${rows}</ul>${retry}` : "<p>Wszystkie wybrane wpisy zakończyły się powodzeniem.</p>"}</details>`;
}

function setSigilCatalogContentEditorsDisabled(disabled) {
  byId("sigilCatalogList").querySelectorAll(
    "[data-sigil-content-voice], [data-sigil-content-text], [data-sigil-content-intent], [data-sigil-content-delivery], [data-sigil-content-instruction], [data-sigil-content-direction-save], [data-sigil-content-save], [data-sigil-content-generate], [data-sigil-revoiced-voice], [data-sigil-revoiced-text], [data-sigil-revoiced-generate]",
  ).forEach((control) => { control.disabled = disabled || (control.matches("[data-sigil-content-generate]") && !control.closest("[data-sigil-content]")?.querySelector("[data-sigil-content-text]")?.value.trim()); });
}

async function startSigilContentGeneration(strrefs) {
  if (ui.jobId) throw new Error("Poczekaj na zakończenie bieżącego zadania generowania.");
  if (!strrefs.length) throw new Error("Zaznacz co najmniej jeden wpis katalogu do generowania.");
  const overrides = Object.fromEntries(strrefs.flatMap((strref) => {
    const card = byId("sigilCatalogList").querySelector(`[data-sigil-content="${strref}"]`);
    if (!card) return [];
    const text = card.querySelector(`[data-sigil-content-text="${strref}"]`);
    const voice = card.querySelector(`[data-sigil-content-voice="${strref}"]`);
    if (!text || !voice) return [];
    return [[String(strref), { text: text.value.trim(), speaker_id: voice.value }]];
  }));
  unlockGenerationCompletionAudio();
  const result = await api("/api/sigil/catalog/polish-audio/bulk", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ strrefs, overrides }),
  });
  trackSigilContentGeneration(result);
}

async function startSigilRevoicedBatchGeneration(strrefs) {
  if (ui.jobId) throw new Error("Poczekaj na zakończenie bieżącego zadania generowania.");
  if (!strrefs.length || strrefs.length > 20000) throw new Error("Wybierz od 1 do 20 000 wpisów EN2.");
  const overrides = Object.fromEntries([...byId("sigilCatalogList").querySelectorAll("[data-sigil-revoiced]")]
    .map((card) => {
      const strref = Number(card.dataset.sigilRevoiced);
      if (!strrefs.includes(strref)) return null;
      return [String(strref), {
        text: card.querySelector(`[data-sigil-revoiced-text="${strref}"]`)?.value.trim() || "",
        speaker_id: card.querySelector(`[data-sigil-revoiced-voice="${strref}"]`)?.value || "narrator",
      }];
    }).filter(Boolean));
  unlockGenerationCompletionAudio();
  const result = await api("/api/sigil/revoiced/polish-audio/bulk", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ strrefs, overrides }),
  });
  trackSigilContentGeneration(result, "sigil_revoiced_batch");
}

function trackSigilContentGeneration(result, kind = "sigil_catalog") {
  if (!result.job_id) throw new Error("Serwer nie zwrócił identyfikatora zadania katalogu.");
  ui.jobId = result.job_id;
  ui.currentGenerationKind = kind;
  saveActiveGenerationId(ui.jobId);
  byId("jobPanel").hidden = false;
  byId("jobPanel").classList.remove("done");
  const label = kind.startsWith("sigil_revoiced") ? "audio EN2" : "audio katalogu";
  byId("jobLabel").textContent = `Uruchamiam generowanie ${label}…`;
  byId("jobFoot").textContent = "W kolejce: " + formatNumber(result.total) + (kind.startsWith("sigil_revoiced") ? " wpisów EN2" : " wpisów katalogu");
  byId("jobItemsMetric").textContent = "0 / " + formatNumber(result.total);
  byId("jobRemainingMetric").textContent = formatNumber(result.total);
  byId("jobPercent").textContent = "0%";
  byId("jobFill").style.width = "0%";
  updateCancelGenerationButton("queued");
  setSigilCatalogContentEditorsDisabled(true);
  [
    "sigilCatalogGenerateActiveSelected", "sigilCatalogGenerateSelected", "sigilCatalogGenerateContentSelected", "sigilCatalogGenerateRevoicedSelected", "sigilCatalogApproveSelected",
    "sigilCatalogApproveContentSelected", "sigilCatalogRevokeContentSelected", "sigilCatalogApproveRevoicedSelected", "sigilCatalogRevokeRevoicedSelected", "sigilCatalogGenerateNamelessSelected",
    "sigilCatalogApproveNamelessSelected", "sigilCatalogAllowDubbingOverride", "sigilCatalogProtectDubbing",
  ].forEach((id) => { byId(id).disabled = true; });
  if (ui.sigilCatalogLoaded) {
    renderSigilCatalog({ ready: true, items: ui.sigilCatalogItems, total: ui.sigilCatalogTotal, summary: ui.sigilCatalogSummary });
  }
  pollJob();
}

async function setSigilDubbingProtection(replacing) {
  const strrefs = [...new Set(ui.sigilCatalogSelectedRefs.map(Number))];
  if (!strrefs.length || ui.sigilDubbingBulkBusy) return;
  if (strrefs.length > 20000) {
    showToast("Zaznaczono ponad 20 000 wpisów. Zmniejsz wybór przed zmianą ochrony dubbingu.", true);
    return;
  }
  updateUiState({ sigilDubbingBulkBusy: true });
  renderSigilCatalog({ ready: ui.sigilCatalogLoaded, items: ui.sigilCatalogItems, total: ui.sigilCatalogTotal, summary: {} });
  try {
    const result = await api("/api/sigil/catalog/dubbing-protection", {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ strrefs, replace_original: replacing }),
    });
    showToast(`${replacing ? "Zezwolono na zastąpienie" : "Przywrócono ochronę"} dla ${formatNumber(result.updated || 0)} STRREF-ów z oryginalnym dubbingiem.`);
    await loadSigilCatalog();
    scheduleProjectMetricsRefresh();
  } catch (error) {
    showToast(error.message, true);
  } finally {
    updateUiState({ sigilDubbingBulkBusy: false });
    renderSigilCatalog({ ready: ui.sigilCatalogLoaded, items: ui.sigilCatalogItems, total: ui.sigilCatalogTotal, summary: {} });
  }
}

function renderSigilCatalogItem(item) {
  const isSelected = ui.sigilCatalogSelectedRefs.includes(Number(item.strref));
  const en2Ignored = Boolean(item.en2_audio_ignored);
  const categories = (item.categories || []).map((category) => ({ npc_dialogue: "Dialog NPC", character_name: "Nazwa postaci", player_response: "Bezimienny", item_description: "Opis przedmiotu", missing_polish: "Brak polskiego tekstu", en2_only: "Tylko EN2 poza grą", mod_only: "Tekst moda poza TLK", unclassified: "Do klasyfikacji", empty: "Pusty wpis", journal: "Dziennik", quest: "Zadanie", examine: "Opis obiektu", biography: "Biografia", bestiary: "Bestiariusz", character_help: "Umiejętności i cechy", ui_reference: "Tekst interfejsu i pomocy", item: "Przedmiot", spell: "Zaklęcie", other: "Pozostałe" }[category] || category));
  const sourceSummary = ["en", "en2"].map((source) => {
    const matches = item.sources?.[source] || [];
    const gameTextMatch = item.source_game_text_match?.[source];
    const gameTextStatus = gameTextMatch === true ? ` · ${localizedText("tekst zgodny z TLK EN")}`
      : gameTextMatch === false ? ` · ${localizedText("tekst różni się od TLK EN")}` : "";
    if (source === "en2" && en2Ignored) return `<span class="sigil-source-ignored"><b>EN2</b> ${localizedText("audio pominięte · EN ma pierwszeństwo")}${gameTextStatus}</span>`;
    const available = matches.filter((match) => match.audio?.exists).length;
    const speakers = [...new Set(matches.map((match) => match.speaker_name).filter(Boolean))];
    return `<span><b>${source.toUpperCase()}</b> ${available}/${matches.length} audio${speakers.length ? ` · ${escapeHtml(speakers.join(", "))}` : ""}${gameTextStatus}</span>`;
  }).join("");
  const speakers = (item.speakers || []).map((speaker) => `<span class="sigil-catalog-tag">${escapeHtml(speaker.speaker_name)}${speaker.group_name ? ` · ${escapeHtml(speaker.group_name)}` : ""}</span>`).join("");
  const gameNpcOwners = (item.contexts?.npc_dialogue_owners || []).map((context) => {
    const candidates = context.candidates || [];
    const labels = candidates.map((candidate) => escapeHtml(candidate.name || candidate.cre_resref));
    const ambiguity = candidates.length > 1 ? ` · ${candidates.length} kandydatów` : "";
    return `<span class="sigil-catalog-tag" title="Powiązanie po DLG ${escapeHtml(context.dialog_resref)}">NPC z gry · DLG ${escapeHtml(context.dialog_resref)} · ${labels.join(", ")}${ambiguity}</span>`;
  }).join("");
  const polishCount = (item.project_polish_audio_line_ids?.length || 0)
    + (item.sigil_catalog_audio?.length || 0) + (item.revoiced_polish_audio?.length || 0)
    + (item.nameless_audio_current ? 1 : 0);
  const approvedPolishCount = (item.managed_lines || []).filter((line) => line.generated_audio_url && line.status === "approved").length
    + (item.sigil_catalog_audio || []).filter((sample) => sample.approved_current === true).length
    + (item.revoiced_polish_audio || []).filter((sample) => sample.approved === true).length
    + (item.nameless_audio_approved ? 1 : 0);
  const sourceMatchLabel = { both_equal: "EN i EN2: zgodny tekst", both_different: "EN i EN2: różny tekst · sprawdź", en_only: "Źródło tylko EN", en2_only: "Źródło tylko EN2" }[item.source_match] || "Brak dopasowanego tekstu źródłowego";
  const actionMode = (item.categories || []).includes("player_response") ? "nameless" : polishCount || item.sources?.en?.length ? "dialogue" : "none";
  const manageAction = actionMode === "none" ? "" : actionMode === "nameless"
    ? `<button type="button" class="button button-quiet" data-sigil-open-strref="${Number(item.strref)}" data-sigil-open-mode="nameless">Zarządzaj odpowiedzią</button>`
    : `<button type="button" class="button button-quiet" data-sigil-edit-strref="${Number(item.strref)}">Zarządzaj kwestią w Sigil</button>`;
  const namelessManager = actionMode === "nameless"
    ? `<details class="sigil-nameless-management" data-sigil-nameless-strref="${Number(item.strref)}"><summary>Zarządzaj odpowiedzią, głosem i polskim audio</summary><div data-sigil-nameless-content><p>Otwórz tę sekcję, aby wczytać podgląd tekstu, przypisanie głosu, wykonanie oraz nagrania Bezimiennego.</p></div></details>`
    : "";
  const sourceTexts = ["en", "en2"].map((source) => {
    const matches = item.sources?.[source] || [];
    const gameTextMatch = item.source_game_text_match?.[source];
    const gameTextNote = gameTextMatch === false ? ` · ${localizedText("tekst różni się od oryginału gry")}` : "";
    const note = (source === "en2" && en2Ignored ? ` · ${localizedText("audio pominięte, używane jest EN")}` : "") + gameTextNote;
    return matches.length ? `<section><span class="label">TEKST ŹRÓDŁA ${source.toUpperCase()}${note}</span>${matches.map((match) => `<p><b>${escapeHtml(match.speaker_name || match.resref || "Źródło")}</b>: ${escapeHtml(match.text || "(brak tekstu w pliku źródłowym)")}</p>`).join("")}</section>` : `<section><span class="label">TEKST ŹRÓDŁA ${source.toUpperCase()}</span><p>Brak źródła dla tego STRREF-u.</p></section>`;
  }).join("");
  const managedLines = (item.managed_lines || []).map((line) => renderSigilManagedLine(line, item.strref)).join("");
  const customType = ["journal", "quest", "examine", "biography", "bestiary", "item", "spell", "other", "unclassified"].includes(item.custom_category) ? item.custom_category : "";
  const classify = `<label class="sigil-classification"><span class="label">KLASYFIKACJA TREŚCI</span><select data-sigil-classify="${Number(item.strref)}"><option value="">Bez ręcznej klasyfikacji</option><option value="journal"${customType === "journal" ? " selected" : ""}>Dziennik</option><option value="quest"${customType === "quest" ? " selected" : ""}>Zadanie</option><option value="examine"${customType === "examine" ? " selected" : ""}>Examine / opis obiektu</option><option value="biography"${customType === "biography" ? " selected" : ""}>Biografia</option><option value="bestiary"${customType === "bestiary" ? " selected" : ""}>Bestiariusz</option><option value="spell"${customType === "spell" ? " selected" : ""}>Zaklęcie</option><option value="other"${customType === "other" ? " selected" : ""}>Pozostałe</option><option value="unclassified"${customType === "unclassified" ? " selected" : ""}>Do klasyfikacji</option></select></label>`;
  const contexts = [...(item.contexts?.item_descriptions || []).map((context) => `${context.kind}: ${context.resref}`), ...(item.contexts?.spell_descriptions || []).map((context) => `${context.kind}: ${context.resref}`), ...(item.contexts?.journal_entries || []).map((context) => `${context.kind}: ${context.resref}${Number.isInteger(context.record_index) ? ` · przejście ${context.record_index}` : ""}${context.journal_type ? ` · typ ${context.journal_type}` : ""}`), ...(item.contexts?.runtime_quests || []).map((context) => `Zadanie ${context.quest_index} · ${context.field}${Number.isInteger(context.entry_index) ? ` · wpis ${context.entry_index}` : ""}`), ...(item.contexts?.runtime_bestiary || []).map((context) => `Bestiariusz ${context.bestiary_index} · ${context.field}`), ...(item.contexts?.character_help || []).map((context) => `${{ability: "Cecha", proficiency: "Biegłość", thief_skill: "Umiejętność złodziejska"}[context.kind] || "Tekst pomocy"} ${context.index} · ${{desc: "opis"}[context.field] || context.field}${context.source ? ` (${context.source})` : ""}`), ...(item.contexts?.examine_regions || []).map((context) => `Examine: ${context.resref} · ${context.region_name || "punkt informacji"}`), ...(item.contexts?.biographies || []).map((context) => `Biografia: ${context.character_name}`), ...(item.contexts?.npc_dialogues || []).map((context) => `DLG: ${context}`), ...(item.contexts?.player_responses || []).map((context) => `Odpowiedź: ${context.dialogue || "kontekst DLG"}`), ...(item.contexts?.area_actor_contexts || []).map((context) => `ARE: ${context.area_resref} · ${context.actor_name || "aktor"}${context.cre_resref ? ` · CRE ${context.cre_resref}` : ""}${context.dialog_resref ? ` · DLG ${context.dialog_resref}` : ""}`)];
  const characterNameContexts = (item.contexts?.character_names || []).map((context) => {
    const identity = context.cre_resref ? ` · CRE ${context.cre_resref}` : "";
    const dialogue = context.dialog_resref ? ` · DLG ${context.dialog_resref}` : "";
    return `Nazwa postaci: ${context.character_name}${identity}${dialogue}`;
  });
  contexts.unshift(...characterNameContexts);
  const enSourceText = (item.sources?.en || []).find((source) => String(source.text || "").trim())?.text || "";
  const en2SourceText = (item.sources?.en2 || []).find((source) => String(source.text || "").trim())?.text || "";
  const englishDisplayText = item.english_game_text || enSourceText || en2SourceText || "—";
  const englishDisplayLabel = item.english_game_text ? "ORYGINAŁ EN · TLK"
    : enSourceText ? "TEKST ANGIELSKI · EN"
      : en2SourceText ? "TEKST ANGIELSKI · EN2" : "ORYGINAŁ EN · TLK";
  const noProjectLineMessage = item.sigil_can_generate
    ? "Brak kwestii projektu. Edycja tekstu i generowanie są dostępne w panelu katalogowym powyżej."
    : "Brak tekstu PL lub kategorii do odczytu. Dodaj tekst albo ustaw kategorię treści, aby wygenerować audio.";
  return `<article class="sigil-catalog-row${isSelected ? " selected" : ""}"><header><label class="sigil-row-select"><input type="checkbox" data-sigil-select="${Number(item.strref)}"${isSelected ? " checked" : ""} aria-label="Wybierz kwestię STRREF ${Number(item.strref)}"><strong>STRREF ${Number(item.strref)}</strong></label><div>${categories.map((category) => `<span class="sigil-catalog-tag">${escapeHtml(category)}</span>`).join("")}<span class="sigil-catalog-tag">PL audio ${polishCount ? polishCount : "brak"} · zatwierdzone ${approvedPolishCount}</span></div></header>${speakers ? `<div class="sigil-catalog-speakers" aria-label="Postacie źródeł modów">${speakers}</div>` : ""}${gameNpcOwners ? `<div class="sigil-catalog-speakers" aria-label="Kandydaci postaci z oryginalnych plików gry">${gameNpcOwners}</div>` : ""}<div class="sigil-catalog-texts"><section><span class="label">${escapeHtml(englishDisplayLabel)}</span><p>${escapeHtml(englishDisplayText)}</p></section><section><span class="label">TEKST GRY · ${escapeHtml(resultLanguage())}</span><p>${escapeHtml(item.project_language_game_text || "Brak tekstu")}</p></section></div>${renderSigilQuickActions(item)}<footer><span class="sigil-source-comparison">${escapeHtml(sourceMatchLabel)}</span>${sourceSummary}<small>${contexts.length} kontekstów gry · ${(item.managed_lines || []).length} kwestii projektu</small>${manageAction}</footer>${namelessManager}${classify}<details class="sigil-source-details"><summary>Porównaj źródła i konteksty</summary><div class="sigil-source-detail-grid">${sourceTexts}<section><span class="label">KONTEKST GRY</span><p>${escapeHtml(contexts.join(" · ") || "Brak odczytanego kontekstu zasobu gry")}</p></section></div></details><details class="sigil-manage-details"><summary>Zarządzaj tekstem i audio (${(item.managed_lines || []).length})</summary>${managedLines || `<p>${escapeHtml(noProjectLineMessage)}</p>`}</details></article>`;
}

function sigilPrefersPolskieAudio(item) {
  const hasEnglishSource = (item.sources?.en || []).length > 0;
  const hasEn2Source = (item.sources?.en2 || []).length > 0;
  const polishText = item.revoiced_polish_text || item.project_language_game_text || "";
  return !hasEnglishSource && hasEn2Source && Boolean(String(polishText).trim());
}

function renderSigilQuickActions(item) {
  const prefersPolskieAudio = sigilPrefersPolskieAudio(item);
  const activeSourceNames = item.en2_audio_ignored ? ["en"] : ["en", "en2"];
  const sourceRows = activeSourceNames.flatMap((source) => (item.sources?.[source] || [])
    .filter((row) => row.audio_url)
    .map((row) => `<label class="sigil-audio-preview"><span class="label">AUDIO ${source.toUpperCase()} · ${escapeHtml(row.speaker_name || row.resref || "źródło")}</span><audio controls preload="none" src="${escapeHtml(row.audio_url)}" aria-label="Odsłuch źródła ${source.toUpperCase()} ${escapeHtml(row.resref || "audio")}"></audio></label>`));
  const managedLines = item.managed_lines || [];
  const projectRows = managedLines.map((line) => {
    const lineGenerating = ["queued", "generating"].includes(line.status);
    const disabled = Boolean(ui.jobId) || line.polish_text_missing || line.excluded || line.silent_audio || lineGenerating || prefersPolskieAudio;
    const audio = line.generated_audio_url
      ? `<audio controls preload="none" src="${escapeHtml(line.generated_audio_url)}" aria-label="Polskie audio ${escapeHtml(line.speaker_name || "kwestii")}"></audio>`
      : `<span class="sigil-audio-empty">Brak polskiego audio</span>`;
    const generateLabel = prefersPolskieAudio ? "Użyj sekcji Polskie audio"
      : lineGenerating ? "Generowanie…" : line.generated_audio_url ? "Generuj ponownie" : "Generuj polskie audio";
    const generateTitle = prefersPolskieAudio
      ? ' title="Dla tego STRREF-u generuj z preferowanego panelu Polskie audio."'
      : line.generated_audio_url && !lineGenerating ? ' title="Nowe audio zastąpi obecne po udanej syntezie."' : "";
    return `<section class="sigil-quick-line"><strong>PL · ${escapeHtml(line.speaker_name || "kwestia projektu")}</strong>${audio}<button type="button" class="button button-primary" data-sigil-generate-line="${escapeHtml(line.id)}"${disabled ? " disabled" : ""}${generateTitle}>${generateLabel}</button><button type="button" class="button button-quiet" data-sigil-edit-strref="${Number(item.strref)}">Edytuj tekst</button></section>`;
  }).join("");
  const projectActions = projectRows || `<section class="sigil-quick-line"><span class="sigil-audio-empty">${item.sigil_can_generate ? "Brak kwestii projektu. Polski tekst i audio możesz zarządzać w panelu katalogowym poniżej." : "Brak przypisanej kwestii projektu — generowanie kwestii dialogowej jest niedostępne."}</span></section>`;
  return `<div class="sigil-quick-actions" aria-label="Odsłuch i generowanie audio">${sourceRows.join("")}${projectActions}</div>${renderSigilRevoicedManagement(item)}${renderSigilCatalogContentManagement(item)}`;
}

function renderSigilCatalogContentManagement(item) {
  if (!item.sigil_can_generate) return "";
  const strref = Number(item.strref);
  const selectedSpeaker = defaultSigilCatalogSpeaker(item, item.sigil_voice_route);
  const text = item.sigil_polish_text || "";
  const samples = (item.sigil_catalog_audio || []).map((sample) => {
    const current = sample.text_current === true;
    const approved = sample.approved_current === true;
    const active = sample.active === true;
    const status = !current ? "TEKST ZMIENIONY" : approved ? "ZATWIERDZONE" : "DO ODSŁUCHU";
    const approval = current
      ? `<button type="button" class="button button-quiet" data-sigil-content-approval="${strref}" data-sample-id="${escapeHtml(sample.id)}" data-approved="${approved}">${approved ? "Cofnij zatwierdzenie" : "Zatwierdź audio"}</button>`
      : "<small>Wygeneruj ponownie po zmianie tekstu, aby zatwierdzić.</small>";
    const activeAction = current
      ? `<button type="button" class="button button-quiet" data-sigil-content-active="${strref}" data-sample-id="${escapeHtml(sample.id)}"${active ? " disabled" : ""}>${active ? "Aktywna próbka" : "Ustaw jako aktywną"}</button>`
      : "";
    const qualityKey = `sigil-content-${strref}-${sample.id}`;
    const qualityReport = ui.audioQualityReports[qualityKey];
    const quality = current
      ? `<button type="button" class="button button-quiet" data-sigil-content-quality="${strref}" data-sample-id="${escapeHtml(sample.id)}">Sprawdź wymowę i jakość</button><div class="audio-quality-report" data-sigil-content-quality-report="${escapeHtml(sample.id)}" aria-live="polite">${qualityReport ? renderAudioQualityReport(qualityReport) : ""}</div>`
      : "";
    const remove = `<button type="button" class="button button-danger" data-sigil-content-delete="${strref}" data-sample-id="${escapeHtml(sample.id)}" data-sample-active="${active}" aria-label="Usuń próbkę audio STRREF ${strref}" title="Usuwa tę próbkę z projektu i kasuje jej plik WAV.">Usuń próbkę</button>`;
    return `<div class="sigil-audio-preview"><span class="label">POLSKIE AUDIO · ${escapeHtml(sample.speaker_id || selectedSpeaker)} · ${status}${active ? " · AKTYWNA" : ""}</span><small class="voice-sample-created">Wygenerowano: ${escapeHtml(formatAudioCreatedAt(sample.created_at))}</small><audio controls preload="none" data-sigil-compare-current="${current}" src="${escapeHtml(sample.audio_url)}"></audio>${approval}${activeAction}${quality}${remove}</div>`;
  }).join("");
  const compareButton = (item.sigil_catalog_audio || []).filter((sample) => sample.text_current).length > 1
    ? `<button type="button" class="button button-quiet" data-sigil-compare-variants="${strref}">Odtwórz porównanie</button>` : "";
  const direction = item.sigil_acting_direction || {};
  const intentOptions = { neutral: "Domyślna", happy: "Radośnie", sad: "Smutno", angry: "Gniewnie", afraid: "Przestraszenie", ironic: "Ironicznie", tender: "Czule", curious: "Z ciekawością", reluctant: "Z niechęcią", disgusted: "Z obrzydzeniem", determined: "Stanowczo" };
  const deliveryOptions = { neutral: "Domyślny", whisper: "Szept", hiss: "Sycząco", raised: "Podniesiony głos", calm: "Spokojnie", firm: "Stanowczo", trembling: "Drżąco", breathy: "Oddechowo", crying: "Płaczliwie", laughing: "Z uśmiechem", slow: "Wolniej", quick: "Szybciej" };
  const options = (values, selected) => Object.entries(values).map(([value, label]) => `<option value="${value}"${(selected || "neutral") === value ? " selected" : ""}>${label}</option>`).join("");
  const directionNote = ui.engineId === "omnivoice" || ui.engineId === "voxcpm2"
    ? "OmniVoice przyjmuje instrukcję; VoxCPM2 stosuje ją w trybie kontrolowanym."
    : "Wybrany silnik nie obsługuje tych instrukcji; zapiszą się, ale synteza ich nie zastosuje.";
  return `<section class="sigil-managed-line" data-sigil-content="${strref}"><header><strong>POLSKI TEKST PROJEKTU I AUDIO</strong><span>${(item.sigil_catalog_audio || []).length} nagrań</span></header><label><span class="label">GŁOS DO GENEROWANIA</span>${renderSigilVoiceSearch(strref, "content")}<select data-sigil-content-voice="${strref}" aria-label="Głos do generowania dla STRREF ${strref}">${sigilCatalogVoiceOptions(selectedSpeaker)}</select></label><label><span class="label">TEKST DO POLSKIEGO AUDIO</span><textarea rows="3" data-sigil-content-text="${strref}">${escapeHtml(text)}</textarea></label><div class="sigil-acting-fields"><label>Intencja<select data-sigil-content-intent="${strref}">${options(intentOptions, direction.intent)}</select></label><label>Sposób mówienia<select data-sigil-content-delivery="${strref}">${options(deliveryOptions, direction.delivery)}</select></label><label class="sigil-acting-custom">Dodatkowa instrukcja · maks. 240 znaków<textarea maxlength="240" rows="2" data-sigil-content-instruction="${strref}">${escapeHtml(direction.custom_instruction || "")}</textarea></label><small><span data-sigil-direction-engine-note>${directionNote}</span>${item.sigil_acting_direction_stale ? " Zapisany kierunek dotyczył innego tekstu lub głosu; zapisz go ponownie." : ""}</small><button type="button" class="button button-quiet" data-sigil-content-direction-save="${strref}">Zapisz wykonanie</button></div><div class="sigil-managed-actions"><button type="button" class="button button-quiet" data-sigil-content-save="${strref}">Zapisz polski tekst</button><button type="button" class="button button-quiet" data-sigil-content-tts-preview="${strref}">Podgląd tekstu TTS</button><button type="button" class="button button-primary" data-sigil-content-generate="${strref}"${!text.trim() ? " disabled" : ""}>Generuj polskie audio</button>${compareButton}<small>To próbka projektu do odsłuchu. Wpis nie ma potwierdzonego eksportu do gry.</small><span data-sigil-content-status="${strref}" role="status"></span><output data-sigil-content-tts-preview-output="${strref}" hidden aria-live="polite"></output></div><div class="sigil-quick-actions">${samples || "<small>Brak wygenerowanego polskiego audio katalogu.</small>"}</div></section>`;
}

async function previewSigilContentSpeechText(strref, button) {
  const card = button.closest(`[data-sigil-content="${strref}"]`);
  const output = card?.querySelector(`[data-sigil-content-tts-preview-output="${strref}"]`);
  const text = card?.querySelector(`[data-sigil-content-text="${strref}"]`)?.value || "";
  const speakerId = card?.querySelector(`[data-sigil-content-voice="${strref}"]`)?.value || "narrator";
  if (!output) return;
  if (!text.trim()) {
    output.textContent = "Wpisz polski tekst do podglądu TTS.";
    output.hidden = false;
    return;
  }
  button.disabled = true;
  output.hidden = true;
  try {
    const result = await api("/api/pronunciation-preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, speaker_id: speakerId }),
    });
    output.textContent = result.speech_text || "Brak tekstu do syntezy.";
    output.hidden = false;
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

let sigilCatalogHistoryPage = 1;
let sigilCatalogHistorySearchTimer = 0;
async function loadSigilCatalogAudioHistory() {
  const speakerSelect = byId("sigilCatalogHistorySpeaker");
  if (speakerSelect.options.length === 1) {
    const speakers = [{ speaker_id: "narrator", speaker_name: "Narrator" }, ...(ui.characters || [])];
    speakers.forEach((speaker) => {
      const option = document.createElement("option");
      option.value = speaker.speaker_id;
      option.textContent = speaker.speaker_name || speaker.speaker_id;
      speakerSelect.append(option);
    });
  }
  const search = byId("sigilCatalogHistorySearch").value.trim();
  const speakerId = speakerSelect.value;
  const source = byId("sigilCatalogHistorySource").value;
  const params = new URLSearchParams({ q: search, speaker_id: speakerId, source, page: String(sigilCatalogHistoryPage), page_size: "50" });
  const result = await api(`/api/sigil/catalog/audio-history?${params}`);
  byId("sigilCatalogHistoryList").innerHTML = result.items.length
    ? result.items.map((item) => `<article class="sigil-audio-preview"><span class="label">STRREF ${Number(item.strref)} · ${escapeHtml(item.speaker_name || item.speaker_id)} · ${escapeHtml(item.source_label || "audio")} · ${item.active ? "AKTYWNA" : item.approved_current ? "ZATWIERDZONA" : item.text_current ? "DO ODSŁUCHU" : "TEKST ZMIENIONY"}</span><p>${escapeHtml(item.text || "—")}</p><audio controls preload="none" src="${escapeHtml(item.audio_url)}"></audio><button type="button" class="button button-quiet" data-sigil-history-open="${Number(item.strref)}" data-sigil-history-category="${item.source_kind === "nameless_response" ? "player_response" : "all"}">Otwórz wpis</button></article>`).join("")
    : '<div class="loading-card">Brak próbek pasujących do filtrów.</div>';
  byId("sigilCatalogHistoryPage").textContent = `Strona ${result.page} z ${result.pages} · ${Number(result.total).toLocaleString("pl-PL")} nagrań`;
  byId("sigilCatalogHistoryPrevious").disabled = result.page <= 1;
  byId("sigilCatalogHistoryNext").disabled = result.page >= result.pages;
}

function renderSigilRevoicedManagement(item) {
  const enSources = item.sources?.en || [];
  const en2Sources = item.sources?.en2 || [];
  const canGenerateFromEn2 = !enSources.length && en2Sources.length > 0;
  const hasPolishAudio = (item.revoiced_polish_audio || []).length > 0;
  if (!canGenerateFromEn2 && !hasPolishAudio) return "";
  const text = item.revoiced_polish_text || item.project_language_game_text || "";
  const selectedSpeaker = defaultSigilCatalogSpeaker(item, item.revoiced_voice_route);
  const audio = (item.revoiced_polish_audio || []).map((sample) => {
    const approval = sample.approved === true;
    return `<div class="sigil-audio-preview"><span class="label">POLSKIE AUDIO · ${escapeHtml(sample.speaker_id || selectedSpeaker)} · ${approval ? "ZATWIERDZONE" : "DO ODSŁUCHU"}</span><audio controls preload="none" src="${escapeHtml(sample.audio_url)}"></audio><div class="sigil-quick-actions"><button type="button" class="button button-quiet" data-sigil-revoiced-approval="${Number(item.strref)}" data-sample-id="${escapeHtml(sample.id)}" data-approved="${approval}">${approval ? "Cofnij zatwierdzenie" : "Zatwierdź audio"}</button><button type="button" class="button button-danger" data-sigil-revoiced-delete="${Number(item.strref)}" data-speaker-id="${escapeHtml(sample.speaker_id || selectedSpeaker)}" data-sample-id="${escapeHtml(sample.id)}" title="Usuwa plik audio i wpis nagrania z projektu.">Usuń audio</button></div></div>`;
  }).join("");
  const generationForm = canGenerateFromEn2 ? `<label><span class="label">GŁOS DO GENEROWANIA</span>${renderSigilVoiceSearch(Number(item.strref), "revoiced")}<select data-sigil-revoiced-voice="${Number(item.strref)}">${revoicedVoiceOptions(selectedSpeaker)}</select></label><label><span class="label">TEKST DO POLSKIEGO AUDIO</span><textarea rows="3" data-sigil-revoiced-text="${Number(item.strref)}">${escapeHtml(text)}</textarea></label><div class="sigil-managed-actions"><button type="button" class="button button-primary" data-sigil-revoiced-generate="${Number(item.strref)}"${!text.trim() ? " disabled" : ""}>Generuj polskie audio</button><span data-sigil-revoiced-status="${Number(item.strref)}" role="status"></span></div>` : "";
  return `<section class="sigil-managed-line" data-sigil-revoiced="${Number(item.strref)}"><header><strong>Polskie audio</strong><span>${item.revoiced_polish_audio?.length || 0} nagrań</span></header>${generationForm}<div class="sigil-quick-actions">${audio || "<small>Brak wygenerowanego polskiego audio.</small>"}</div></section>`;
}

function renderSigilManagedLine(line, strref) {
  const approved = line.status === "approved";
  const actionEligible = line.sigil_action_eligible !== false;
  const canApprove = actionEligible && !line.dubbing_protected && line.reviewable_audio && !["queued", "generating"].includes(line.status);
  const actingDirection = renderActingDirectionPanel(line, new Set());
  const inlineVoiceTools = renderInlineVoiceStyleTools(line.polish_text || "", line.inline_voice_markup_supported);
  const audio = line.generated_audio_url ? `<audio controls preload="none" src="${escapeHtml(line.generated_audio_url)}" aria-label="Polskie audio ${escapeHtml(line.speaker_name)}"></audio>` : `<small>Brak polskiego audio.</small>`;
  const qualityReport = ui.audioQualityReports[line.id];
  const qualityBusy = ui.audioQualityBusy.has(line.id);
  const qualityControl = line.reviewable_audio && !line.silent_audio
    ? `<section class="audio-quality-check"><button type="button" class="button button-quiet" data-audio-quality="${escapeHtml(line.id)}"${qualityBusy || ui.audioQualityBusy.size > 0 || ui.jobId ? " disabled" : ""}>${qualityBusy ? "Sprawdzam jakość lokalnie…" : "Sprawdź wymowę i jakość"}</button><div class="audio-quality-report" data-audio-quality-report="${escapeHtml(line.id)}" aria-live="polite">${qualityReport ? renderAudioQualityReport(qualityReport) : ""}</div></section>`
    : "";
  const synthesisTools = `<section class="line-synthesis-tools" data-line-id="${escapeHtml(line.id)}"><div class="line-synthesis-actions"><button type="button" class="button button-quiet" data-tts-preview="${escapeHtml(line.id)}">Podgląd tekstu dla TTS</button>${ui.engineId === "voxcpm2" || ui.engineId.startsWith("drama3-") ? `<button type="button" class="button button-quiet" data-audio-compare="${escapeHtml(line.id)}"${ui.jobId ? " disabled" : ""}>Porównaj warianty audio</button>` : ""}</div><output data-tts-preview-output hidden></output><details class="audio-candidate-details" data-model-audio="${escapeHtml(line.id)}"><summary>Nagrania według modelu</summary><div class="audio-candidate-list" data-model-audio-list aria-live="polite"></div></details>${ui.engineId === "voxcpm2" || ui.engineId.startsWith("drama3-") ? `<details class="audio-candidate-details" data-audio-candidate-details><summary>Zapisane warianty porównawcze</summary><div class="audio-candidate-list" data-audio-candidate-list hidden></div></details>` : ""}</section>`;
  const sampleButton = actionEligible && line.generated_audio_url
    ? `<button type="button" class="button button-quiet" data-sigil-voice-line="${escapeHtml(line.id)}" data-sigil-speaker-id="${escapeHtml(line.speaker_id || "")}">Ustaw jako próbkę dla ${escapeHtml(line.speaker_name || "postaci")}</button>`
    : `<button type="button" class="button button-quiet" disabled title="${actionEligible ? "Najpierw potrzebne jest polskie nagranie tej kwestii." : "Ta kwestia projektu nie odpowiada wybranemu kontekstowi katalogu."}">Ustaw jako próbkę głosu</button>`;
  const packageAction = line.dubbing_protected ? "" : `<button type="button" class="button button-quiet" data-sigil-exclude-line="${escapeHtml(line.id)}" data-excluded="${Boolean(line.excluded)}">${line.excluded ? "Przywróć do paczki" : "Wyklucz z paczki"}</button>`;
  const packageStatus = line.excluded ? '<span class="conflict-tag">WYKLUCZONA Z PACZKI</span>' : "";
  const lineGenerating = ["queued", "generating"].includes(line.status);
  const generateLabel = lineGenerating ? "Generowanie…" : line.generated_audio_url ? "Generuj ponownie" : "Generuj audio";
  const generateTitle = line.generated_audio_url && !lineGenerating ? ' title="Nowe audio zastąpi obecne po udanej syntezie."' : "";
  const generateDisabled = !actionEligible || line.polish_text_missing || line.excluded || line.silent_audio || lineGenerating || Boolean(ui.jobId);
  return `<section class="sigil-managed-line" data-sigil-line="${escapeHtml(line.id)}" data-speaker-id="${escapeHtml(line.speaker_id || "")}"><header><strong>${escapeHtml(line.speaker_name || "Kwestia projektu")}</strong><span>${escapeHtml(line.status || "oczekuje")}</span>${packageStatus}</header>${actingDirection}<label><span class="label">POLSKI TEKST</span><textarea rows="3" data-sigil-translation="${escapeHtml(line.id)}"${line.polish_text_missing ? " placeholder=\"Wpisz polski tekst\"" : ""}>${escapeHtml(line.polish_text || "")}</textarea>${inlineVoiceTools}</label><div class="sigil-managed-actions"><button type="button" class="button button-quiet" data-sigil-save-line="${escapeHtml(line.id)}">Zapisz tekst</button><button type="button" class="button button-primary" data-sigil-generate-line="${escapeHtml(line.id)}"${generateDisabled ? " disabled" : ""}${generateTitle}>${generateLabel}</button>${canApprove ? `<button type="button" class="button button-quiet" data-sigil-review-line="${escapeHtml(line.id)}" data-approved="${approved}">${approved ? "Cofnij akceptację" : "Zatwierdź audio"}</button>` : ""}${sampleButton}${packageAction}<button type="button" class="button button-quiet" data-sigil-edit-strref="${Number(strref)}">Zarządzaj kwestią w Sigil</button></div>${audio}${synthesisTools}${qualityControl}${gameDubbingControl(line)}</section>`;
}

function renderSigilCharacters(summary = ui.sigilCatalogSummary) {
  const query = byId("sigilCharacterSearch").value.trim().toLocaleLowerCase("pl-PL");
  const category = byId("sigilCatalogCategory").value;
  const groupCategories = ["companions", "key_npcs", "side_npcs", "minor_npcs"];
  const groupMatches = ui.sigilCatalogCharacters.filter((character) => {
    if (groupCategories.includes(category)) return character.group_id === category;
    return category === "all" || (character.categories || []).includes(category);
  });
  const matches = groupMatches.filter((character) => !query
    || character.speaker_name.toLocaleLowerCase("pl-PL").includes(query)
    || character.speaker_id.toLocaleLowerCase("pl-PL").includes(query));
  const includeNameless = (category === "all" || category === "player_response")
    && (!query || "bezimienny odpowiedzi dialogowe".includes(query));
  const namelessCount = Number(summary.player_response_text_strrefs ?? summary.player_response_strrefs ?? 0).toLocaleString("pl-PL");
  const namelessSourceCount = Number(summary.player_response_strrefs || 0).toLocaleString("pl-PL");
  const namelessGenerated = Number(summary.player_response_generated_strrefs || 0).toLocaleString("pl-PL");
  const namelessApproved = Number(summary.player_response_approved_strrefs || 0).toLocaleString("pl-PL");
  const namelessAudioFiles = Number(summary.player_response_audio_files_total || 0).toLocaleString("pl-PL");
  const namelessApprovedAudioFiles = Number(summary.player_response_approved_audio_files_total || 0).toLocaleString("pl-PL");
  const namelessProjectLines = Number(summary.player_response_project_lines || 0).toLocaleString("pl-PL");
  const namelessEnAudioFiles = Number(summary.player_response_en_source_audio_files || 0).toLocaleString("pl-PL");
  const namelessEn2AudioFiles = Number(summary.player_response_en2_source_audio_files || 0).toLocaleString("pl-PL");
  const namelessRow = includeNameless
    ? `<button type="button" class="sigil-character-row${category === "player_response" ? " active" : ""}" data-sigil-player-responses aria-pressed="${category === "player_response"}"><span class="sigil-character-content"><span class="sigil-character-heading"><strong>Bezimienny</strong><span>Odpowiedzi dialogowe</span><b class="sigil-character-count">${namelessCount}<small>STRREF-ów</small></b></span><span class="sigil-character-stats"><span><small>${localizedText("Kwestie projektu")}</small><strong>${namelessProjectLines} · audio ${namelessAudioFiles} · zatwierdzone ${namelessApprovedAudioFiles}</strong></span><span><small>Źródła EN / EN2-only</small><strong>${namelessEnAudioFiles} / ${namelessEn2AudioFiles}</strong></span><span><small>${localizedText("Odpowiedzi z tekstem")}</small><strong>${namelessCount}</strong></span><span><small>${localizedText("Wygenerowane / zatwierdzone")}</small><strong>${namelessGenerated} / ${namelessApproved}</strong></span><span><small>${localizedText("Źródłowe STRREF-y")}</small><strong>${namelessSourceCount}</strong></span></span></span></button>`
    : "";
  const allActive = !ui.sigilCatalogSpeakerId;
  byId("sigilCharacterList").innerHTML = `<button type="button" class="group-chip sigil-character-all${allActive ? " active" : ""}" data-sigil-speaker="" aria-pressed="${allActive}">Wszystkie postacie <span>${groupMatches.length + (includeNameless ? 1 : 0)}</span></button>${namelessRow}${matches.length
    ? matches.map(renderSigilCharacterRow).join("")
    : !includeNameless ? `<div class="loading-card">Brak postaci pasujących do wyszukiwania.</div>` : ""}`;
}

function renderSigilCharacterRow(character) {
  const speakerId = escapeHtml(character.speaker_id);
  const speakerName = escapeHtml(character.speaker_name);
  const active = ui.sigilCatalogSpeakerId === character.speaker_id;
  const projectLines = Number(character.project_line_count || 0).toLocaleString("pl-PL");
  const generatedLines = Number(character.generated_project_lines || 0).toLocaleString("pl-PL");
  const approvedLines = Number(character.approved_project_lines || 0).toLocaleString("pl-PL");
  const enAudio = Number(character.en_source_audio_files || 0).toLocaleString("pl-PL");
  const en2Audio = Number(character.en2_source_audio_files || 0).toLocaleString("pl-PL");
  const revoicedAudio = Number(character.revoiced_audio_files || 0).toLocaleString("pl-PL");
  const catalogAudio = Number(character.sigil_catalog_audio_files || 0).toLocaleString("pl-PL");
  const staleAudio = Number(character.stale_audio_files || 0).toLocaleString("pl-PL");
  const generated = Number(character.generated || 0).toLocaleString("pl-PL");
  const approved = Number(character.approved || 0).toLocaleString("pl-PL");
  const total = Number(character.total || 0).toLocaleString("pl-PL");
  const generatedCount = Number(character.generated || 0);
  const approvedCount = Number(character.approved || 0);
  const totalCount = Number(character.total || 0);
  const audioState = totalCount > 0 && approvedCount >= totalCount
    ? "approved"
    : totalCount > 0 && generatedCount >= totalCount
      ? "generated_complete"
      : generatedCount > 0 ? "generated_partial" : "missing";
  return `<div class="sigil-character-entry"><button type="button" class="sigil-character-row${active ? " active" : ""}" data-audio-state="${audioState}" data-sigil-speaker="${speakerId}" aria-pressed="${active}"><span class="sigil-character-content"><span class="sigil-character-heading"><strong>${speakerName}</strong><span>${escapeHtml(character.group_name || "Postać z moda")}</span><b class="sigil-character-count">${total}<small>STRREF-ów</small></b></span><span class="sigil-character-stats"><span><small>${localizedText("Kwestie projektu")}</small><strong>${projectLines} · audio ${generatedLines} · zatwierdzone ${approvedLines}</strong></span><span><small>Źródła EN / EN2-only</small><strong>${enAudio} / ${en2Audio}</strong></span><span><small>${localizedText("Próbki audio")}</small><strong>EN2 ${revoicedAudio} · katalog ${catalogAudio}</strong></span><span><small>${localizedText("STRREF · wygenerowane / zaakceptowane")}</small><strong>${generated} / ${approved}</strong></span><span class="sigil-character-stale"><small>${localizedText("Nieaktualne kwestie")}</small><strong>${staleAudio}</strong></span></span></span></button><span class="sigil-character-actions"><button type="button" class="button button-quiet sigil-character-voice-link" data-sigil-open-profile="${speakerId}" aria-label="Ustawienia głosu dla ${speakerName}">Głos</button><button type="button" class="button button-quiet sigil-character-voice-link" data-sigil-open-samples="${speakerId}" aria-label="Biblioteka próbek głosu dla ${speakerName}">Próbki</button></span></div>`;
}

function renderSigilGameNpcRoster() {
  const search = byId("sigilGameNpcSearch");
  const target = byId("sigilGameNpcList");
  if (!search || !target) return;
  const query = search.value.trim().toLocaleLowerCase("pl-PL");
  const npcs = ui.sigilGameNpcs.filter((npc) => [npc.name, npc.cre_resref, npc.dialog_resref]
    .some((value) => String(value || "").toLocaleLowerCase("pl-PL").includes(query)));
  byId("sigilGameNpcCount").textContent = Number(ui.sigilGameNpcs.length || 0).toLocaleString("pl-PL");
  byId("sigilGameNpcSummary").textContent = `${Number(ui.sigilCatalogSummary.game_npc_dialogue_strrefs_with_candidates || 0).toLocaleString("pl-PL")} dialogowych STRREF-ów z kandydatami · ${Number(ui.sigilCatalogSummary.game_npc_ambiguous_dialogue_resources || 0).toLocaleString("pl-PL")} współdzielonych DLG`;
  target.innerHTML = npcs.length ? npcs.map((npc) => {
    const dialog = String(npc.dialog_resref || "");
    const label = npc.name || npc.cre_resref;
    const active = dialog && dialog === ui.sigilGameNpcDialog;
    if (!dialog) return `<div class="sigil-game-npc-row disabled"><span><strong>${escapeHtml(label)}</strong><small>CRE ${escapeHtml(npc.cre_resref)} · brak DLG</small></span><b>0<small>STRREF-ów</small></b></div>`;
    const profiles = Array.isArray(npc.project_voice_profiles) ? npc.project_voice_profiles : [];
    return `<div class="sigil-game-npc-entry"><button type="button" class="sigil-game-npc-row${active ? " active" : ""}" data-sigil-game-dlg="${escapeHtml(dialog)}" aria-pressed="${Boolean(active)}"><span><strong>${escapeHtml(label)}</strong><small>CRE ${escapeHtml(npc.cre_resref)} · DLG ${escapeHtml(dialog)}</small><small>STRREF: ${Number(npc.dialogue_strref_count || 0).toLocaleString("pl-PL")} · wygenerowane: ${Number(npc.generated_strrefs || 0).toLocaleString("pl-PL")} · zaakceptowane: ${Number(npc.approved_strrefs || 0).toLocaleString("pl-PL")}</small><small>Pliki audio PL: ${Number(npc.polish_audio_files || 0).toLocaleString("pl-PL")} · zaakceptowane: ${Number(npc.approved_audio_files || 0).toLocaleString("pl-PL")} · EN: ${Number(npc.en_source_audio_files || 0).toLocaleString("pl-PL")}</small></span><b>${Number(npc.dialogue_strref_count || 0).toLocaleString("pl-PL")}<small>STRREF-ów</small></b></button>${profiles.length ? `<div class="sigil-game-npc-voice-links">${profiles.map((profile) => `<button type="button" class="button button-quiet" data-sigil-open-profile="${escapeHtml(profile.speaker_id)}">Głos: ${escapeHtml(profile.speaker_name || profile.speaker_id)}</button>`).join("")}</div>` : ""}</div>`;
  }).join("") : '<div class="loading-card">Brak NPC pasujących do wyszukiwania.</div>';
}

function resultLanguage() {
  return ui.sigilCatalogLanguage || "PL";
}

let sigilVoiceWorkspaceRestore = null;

function restoreSigilVoiceWorkspaceView() {
  if (!sigilVoiceWorkspaceRestore) return;
  const { view, parent, nextSibling, opener } = sigilVoiceWorkspaceRestore;
  if (nextSibling?.parentNode === parent) parent.insertBefore(view, nextSibling);
  else parent.append(view);
  view.hidden = true;
  sigilVoiceWorkspaceRestore = null;
  if (opener?.isConnected && !opener.disabled) {
    requestAnimationFrame(() => {
      if (!byId("sigilVoiceWorkspaceDialog").open && opener.isConnected && !opener.disabled) {
        opener.focus({ preventScroll: true });
      }
    });
  }
}

function closeSigilVoiceWorkspace() {
  const dialog = byId("sigilVoiceWorkspaceDialog");
  if (dialog.open) dialog.close();
  restoreSigilVoiceWorkspaceView();
}

function openSigilVoiceWorkspace(kind, speakerId) {
  const dialog = byId("sigilVoiceWorkspaceDialog");
  const viewId = kind === "profile" ? "voiceSettingsView" : "voiceLibraryView";
  const view = byId(viewId);
  const slot = byId("sigilVoiceWorkspaceSlot");
  if (!dialog || !view || !slot || typeof speakerId !== "string" || !speakerId.trim()) return;
  closeSigilVoiceWorkspace();
  const parent = view.parentElement;
  if (!parent) return;
  sigilVoiceWorkspaceRestore = { view, parent, nextSibling: view.nextSibling, opener: document.activeElement };
  if (ui.profileSpeakerId !== speakerId) resetVoiceSampleImport();
  updateUiState({ profileSpeakerId: speakerId });
  const character = [ui.characters, ui.sigilCatalogCharacters].flat().find((item) => item.speaker_id === speakerId);
  const speakerName = character?.speaker_name || (speakerId === "narrator" ? "Narrator" : speakerId);
  byId("sigilVoiceWorkspaceLabel").textContent = kind === "profile" ? "USTAWIENIA GŁOSU · SIGIL" : "BIBLIOTEKA PRÓBEK · SIGIL";
  byId("sigilVoiceWorkspaceTitle").textContent = `${kind === "profile" ? "Głos" : "Próbki głosu"} · ${speakerName}`;
  slot.append(view);
  view.hidden = false;
  dialog.showModal();
  if (kind === "profile") {
    renderVoiceProfile();
    ensureVoiceProfile(speakerId).then(() => renderVoiceProfile()).catch((error) => showToast(error.message, true));
    return;
  }
  setVoiceLibraryPanel("voiceSampleLibrary");
  renderVoiceLibrary();
  Promise.all([ensureVoiceProfile(speakerId), ensureVoiceLibraryData()])
    .then(() => renderVoiceLibrary())
    .catch((error) => showToast(error.message, true));
}

byId("sigilVoiceWorkspaceClose").addEventListener("click", closeSigilVoiceWorkspace);
byId("sigilVoiceWorkspaceDialog").addEventListener("close", () => {
  if (!byId("sigilVoiceWorkspaceDialog").open) restoreSigilVoiceWorkspaceView();
});

function activateStudioView(view) {
    closeSigilVoiceWorkspace();
    ui.activeTab = view;
    syncSigilHybridBrowserMount();
    syncSigilEn2BrowserMount();
    const voicesActive = ui.activeTab === "voices";
    const libraryActive = ui.activeTab === "voice-library";
    const audioToolsActive = ui.activeTab === "audio-tools";
    const hybridActive = ui.activeTab === "hybrid-dubbing";
    const modBuildActive = ui.activeTab === "mod-build";
    const localModelsActive = ui.activeTab === "local-models";
    const namelessActive = ui.activeTab === "nameless";
    byId("namelessView").hidden = !namelessActive;
    byId("namelessOverviewMetrics").hidden = !namelessActive;
    byId("rosterPanel").hidden = localModelsActive;
    byId("dialogueArea").hidden = voicesActive || libraryActive || audioToolsActive || hybridActive || modBuildActive || localModelsActive || namelessActive;
    byId("voiceSettingsView").hidden = !voicesActive;
    byId("voiceLibraryView").hidden = !libraryActive;
    byId("audioToolsView").hidden = !audioToolsActive;
    byId("localModelsView").hidden = !localModelsActive;
    byId("hybridDubbingView").hidden = !hybridActive;
    byId("modBuildView").hidden = !modBuildActive;
    document.querySelectorAll("[data-studio-tab]").forEach((tab) => {
      const active = tab.dataset.studioTab === (namelessActive ? ui.namelessReturnTab : view);
      tab.classList.toggle("active", active);
      if (active) tab.setAttribute("aria-current", "page");
      else tab.removeAttribute("aria-current");
    });
    updateNamelessViewContext();
    renderCharacters();
    renderVoiceProfile();
    renderVoiceLibrary();
    if (voicesActive) ensureVoiceProfile(ui.profileSpeakerId).catch((error) => showToast(error.message, true));
    if (libraryActive) {
      Promise.all([ensureVoiceProfile(ui.profileSpeakerId), ensureVoiceLibraryData()])
        .catch((error) => showToast(error.message, true));
    }
    if (audioToolsActive) initializeAudioTools().catch((error) => showToast(error.message, true));
    if (hybridActive) initializeHybridStudio().catch((error) => showToast(error.message, true));
    if (modBuildActive) initializePackageStudio().catch((error) => showToast(error.message, true));
    if (namelessActive) refreshNameless().catch((error) => showToast(error.message, true));
    if (localModelsActive) {
      renderLocalModelDetail();
      refreshLocalModels().catch((error) => showToast(error.message, true));
      if (ui.localModelId === "whisper") refreshAsrModel().catch((error) => showToast(error.message, true));
    }
}

function updateNamelessViewContext() {
  const fromAudio = ui.activeTab === "nameless" && ui.namelessReturnTab === "audio-tools";
  byId("namelessHeadingLabel").textContent = localizedText(fromAudio ? "PLIKI AUDIO · ODPOWIEDZI BEZIMIENNEGO" : "POSTAĆ GRACZA · ODPOWIEDZI");
  byId("namelessBackToDialogues").textContent = localizedText(fromAudio ? "← Wróć do plików audio" : "← Wróć do kwestii");
}

document.querySelectorAll("[data-studio-tab]").forEach((button) => {
  button.addEventListener("click", () => activateStudioView(button.dataset.studioTab));
});
document.querySelectorAll("[data-dialogue-source]").forEach((button) => {
  button.addEventListener("click", () => setDialogueSource(button.dataset.dialogueSource));
});
byId("openMissingSigilForSpeaker").addEventListener("click", openMissingSigilCatalogForCurrentSpeaker);
byId("sigilCatalogSearch").addEventListener("input", () => {
  updateUiState({ sigilCatalogPage: 0 });
  clearTimeout(ui.sigilCatalogSearchTimer);
  updateUiState({ sigilCatalogSearchTimer: setTimeout(() => loadSigilCatalog().catch((error) => showToast(error.message, true)), 250) });
});
byId("sigilCharacterSearch").addEventListener("input", renderSigilCharacters);
byId("sigilGameNpcSearch").addEventListener("input", renderSigilGameNpcRoster);
byId("sigilCharacterList").addEventListener("click", (event) => {
  if (event.target.closest("[data-sigil-player-responses]")) {
    byId("sigilCatalogCategory").value = "player_response";
    byId("sigilCatalogCategory").dispatchEvent(new Event("change"));
    return;
  }
  const profileButton = event.target.closest("[data-sigil-open-profile]");
  if (profileButton) {
    const speakerId = profileButton.dataset.sigilOpenProfile;
    openSigilVoiceWorkspace("profile", speakerId);
    return;
  }
  const samplesButton = event.target.closest("[data-sigil-open-samples]");
  if (samplesButton) {
    const speakerId = samplesButton.dataset.sigilOpenSamples;
    openSigilVoiceWorkspace("samples", speakerId);
    return;
  }
  const button = event.target.closest("[data-sigil-speaker]");
  if (!button) return;
  updateUiState({ sigilCatalogSpeakerId: button.dataset.sigilSpeaker || "", sigilCatalogPage: 0 });
  renderSigilCatalogActiveView();
  renderSigilCharacters();
  loadSigilCatalog().catch((error) => showToast(error.message, true));
});
byId("sigilGameNpcList").addEventListener("click", (event) => {
  const profileButton = event.target.closest("[data-sigil-open-profile]");
  if (profileButton) {
    openSigilVoiceWorkspace("profile", profileButton.dataset.sigilOpenProfile);
    return;
  }
  const button = event.target.closest("[data-sigil-game-dlg]");
  if (!button) return;
  const dialog = button.dataset.sigilGameDlg;
  const isActive = ui.sigilGameNpcDialog === dialog;
  updateUiState({
    sigilGameNpcDialog: isActive ? "" : dialog,
    sigilCatalogPage: 0,
    sigilCatalogSpeakerId: "",
  });
  byId("sigilCatalogSearch").value = "";
  byId("sigilCatalogCategory").value = isActive ? "all" : "npc_dialogue";
  renderSigilCharacters();
  renderSigilGameNpcRoster();
  byId("sigilCatalogCategory").dispatchEvent(new Event("change"));
});
byId("sigilCatalogCategory").addEventListener("change", () => {
  if (byId("sigilCatalogCategory").value !== "npc_dialogue") updateUiState({ sigilGameNpcDialog: "" });
  updateUiState({ sigilCatalogPage: 0, sigilCatalogSpeakerId: "" });
  renderSigilCharacters();
  renderSigilGameNpcRoster();
  document.querySelectorAll("[data-sigil-category]").forEach((button) => {
    const active = button.dataset.sigilCategory === byId("sigilCatalogCategory").value;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  renderSigilCatalogActiveView();
  loadSigilCatalog().catch((error) => showToast(error.message, true));
});
document.querySelectorAll("[data-sigil-category]").forEach((button) => button.addEventListener("click", () => {
  byId("sigilCatalogCategory").value = button.dataset.sigilCategory;
  byId("sigilCatalogCategory").dispatchEvent(new Event("change"));
}));
["sigilCatalogProjectLink", "sigilCatalogPolishAudio", "sigilCatalogEnAudio", "sigilCatalogEn2Audio", "sigilCatalogModAudio", "sigilCatalogStatus", "sigilCatalogTextStatus", "sigilCatalogResrefLength", "sigilCatalogSourceMatch", "sigilCatalogVoiceStructure", "sigilCatalogDubbing", "sigilCatalogType"].forEach((id) => {
  byId(id).addEventListener("change", () => {
    updateUiState({ sigilCatalogPage: 0 });
    loadSigilCatalog().catch((error) => showToast(error.message, true));
  });
});
byId("sigilCatalogRefresh").addEventListener("click", async () => {
  const button = byId("sigilCatalogRefresh");
  if (button.disabled) return;
  clearTimeout(ui.sigilCatalogSearchTimer);
  button.disabled = true;
  button.textContent = "Odświeżam…";
  updateUiState({ sigilCatalogPage: 0 });
  try {
    await loadSigilCatalog();
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = "Odśwież wyniki";
  }
});
byId("sigilCatalogList").addEventListener("change", (event) => {
  const voiceSearch = event.target.closest("[data-sigil-voice-search]");
  if (voiceSearch) {
    const searchValue = voiceSearch.value.trim().toLocaleLowerCase("pl-PL");
    const match = sigilVoiceSearchValues().find((option) => option.value.toLocaleLowerCase("pl-PL") === searchValue);
    if (!match) {
      if (searchValue) showToast("Wybierz głos z podpowiedzi wyszukiwania.", true);
      return;
    }
    const strref = Number(voiceSearch.dataset.strref);
    const selector = voiceSearch.dataset.sigilVoiceSearch === "content"
      ? `[data-sigil-content-voice="${strref}"]`
      : `[data-sigil-revoiced-voice="${strref}"]`;
    const select = voiceSearch.closest(".sigil-managed-line")?.querySelector(selector);
    if (!select) return;
    select.value = match.speaker_id;
    voiceSearch.value = "";
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return;
  }
  const contentVoice = event.target.closest("[data-sigil-content-voice]");
  if (contentVoice) {
    const speakerId = contentVoice.value;
    api(`/api/sigil/catalog/${contentVoice.dataset.sigilContentVoice}/voice-route`, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ speaker_id: speakerId }),
    }).then(() => showToast("Zapisano głos wpisu katalogu."))
      .catch((error) => showToast(error.message, true));
    return;
  }
  const revoicedVoice = event.target.closest("[data-sigil-revoiced-voice]");
  if (revoicedVoice) {
    api(`/api/revoiced/${revoicedVoice.dataset.sigilRevoicedVoice}/voice-route`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ speaker_id: revoicedVoice.value }),
    }).then(() => showToast("Zapisano głos kwestii EN2."))
      .catch((error) => showToast(error.message, true));
    return;
  }
  const classify = event.target.closest("[data-sigil-classify]");
  if (classify) {
    api("/api/sigil/catalog/categories", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ strref: Number(classify.dataset.sigilClassify), category: classify.value || null }),
    }).then(() => refreshAfterSigilCatalogAudioChange()).catch((error) => showToast(error.message, true));
    return;
  }
  const checkbox = event.target.closest("[data-sigil-select]");
  if (!checkbox) return;
  const strref = Number(checkbox.dataset.sigilSelect);
  const selected = new Set(ui.sigilCatalogSelectedRefs);
  const selectedLineIds = new Set(ui.sigilCatalogSelectedLineIds);
  const item = ui.sigilCatalogItems.find((row) => Number(row.strref) === strref);
  const prefersPolskieAudio = item && sigilPrefersPolskieAudio(item);
  const eligibleLineIds = prefersPolskieAudio ? [] : item?.eligible_line_ids || [];
  const selectedNamelessRefs = new Set(ui.sigilCatalogSelectedNamelessRefs);
  if (checkbox.checked) selected.add(strref);
  else selected.delete(strref);
  eligibleLineIds.forEach((lineId) => checkbox.checked ? selectedLineIds.add(lineId) : selectedLineIds.delete(lineId));
  if (item?.nameless_selectable) {
    if (checkbox.checked) selectedNamelessRefs.add(strref);
    else selectedNamelessRefs.delete(strref);
  }
  updateUiState({
    sigilCatalogSelectedRefs: [...selected].sort((left, right) => left - right),
    sigilCatalogSelectedLineIds: [...selectedLineIds].sort(),
    sigilCatalogSelectedNamelessRefs: [...selectedNamelessRefs].sort((left, right) => left - right),
  });
  renderSigilCatalog({ ready: ui.sigilCatalogLoaded, items: ui.sigilCatalogItems, total: ui.sigilCatalogTotal, summary: {} });
});
byId("sigilCatalogList").addEventListener("focusin", (event) => {
  const contentVoice = event.target.closest("[data-sigil-content-voice]");
  if (!contentVoice || contentVoice.options.length > 1) return;
  const selectedSpeaker = contentVoice.value;
  contentVoice.innerHTML = sigilCatalogVoiceOptions(selectedSpeaker, true);
  contentVoice.value = selectedSpeaker;
});
byId("sigilCatalogList").addEventListener("focusout", (event) => {
  const contentVoice = event.target.closest("[data-sigil-content-voice]");
  if (!contentVoice || contentVoice.options.length <= 1) return;
  const selectedSpeaker = contentVoice.value;
  contentVoice.innerHTML = sigilCatalogVoiceOptions(selectedSpeaker);
});
byId("sigilCatalogList").addEventListener("input", (event) => {
  const contentText = event.target.closest("[data-sigil-content-text]");
  if (contentText) {
    const card = contentText.closest(`[data-sigil-content="${contentText.dataset.sigilContentText}"]`);
    const save = card?.querySelector(`[data-sigil-content-save="${contentText.dataset.sigilContentText}"]`);
    const generate = card?.querySelector(`[data-sigil-content-generate="${contentText.dataset.sigilContentText}"]`);
    if (save) save.disabled = Boolean(ui.jobId);
    if (generate) generate.disabled = !contentText.value.trim() || Boolean(ui.jobId);
    return;
  }
  const text = event.target.closest("[data-sigil-revoiced-text]");
  if (!text) return;
  const button = text.closest("[data-sigil-revoiced]")?.querySelector("[data-sigil-revoiced-generate]");
  if (button) button.disabled = !text.value.trim() || Boolean(ui.jobId);
});
byId("sigilCatalogList").addEventListener("click", async (event) => {
  const contentQuality = event.target.closest("[data-sigil-content-quality]");
  if (contentQuality) {
    checkSigilCatalogAudioQuality(contentQuality);
    return;
  }
  const contentPreview = event.target.closest("[data-sigil-content-tts-preview]");
  if (contentPreview) {
    previewSigilContentSpeechText(Number(contentPreview.dataset.sigilContentTtsPreview), contentPreview);
    return;
  }
  const directionSave = event.target.closest("[data-sigil-content-direction-save]");
  if (directionSave) {
    const strref = Number(directionSave.dataset.sigilContentDirectionSave);
    const card = directionSave.closest(`[data-sigil-content="${strref}"]`);
    const text = card?.querySelector(`[data-sigil-content-text="${strref}"]`)?.value || "";
    const speakerId = card?.querySelector(`[data-sigil-content-voice="${strref}"]`)?.value || "narrator";
    const intent = card?.querySelector(`[data-sigil-content-intent="${strref}"]`)?.value || "neutral";
    const delivery = card?.querySelector(`[data-sigil-content-delivery="${strref}"]`)?.value || "neutral";
    const customInstruction = card?.querySelector(`[data-sigil-content-instruction="${strref}"]`)?.value || "";
    directionSave.disabled = true;
    api(`/api/sigil/catalog/${strref}/acting-direction`, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ speaker_id: speakerId, text, intent, delivery, custom_instruction: customInstruction }),
    }).then(() => showToast(`Zapisano wykonanie STRREF ${strref}.`))
      .catch((error) => showToast(error.message, true))
      .finally(() => { if (directionSave.isConnected) directionSave.disabled = false; });
    return;
  }
  const contentSave = event.target.closest("[data-sigil-content-save]");
  if (contentSave) {
    const strref = Number(contentSave.dataset.sigilContentSave);
    const card = contentSave.closest(`[data-sigil-content="${strref}"]`);
    const text = card?.querySelector(`[data-sigil-content-text="${strref}"]`)?.value || "";
    contentSave.disabled = true;
    api(`/api/sigil/catalog/${strref}/polish-text`, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    }).then(() => showToast(`Zapisano polski tekst STRREF ${strref}.`))
      .catch((error) => showToast(error.message, true))
      .finally(() => { if (contentSave.isConnected) contentSave.disabled = false; });
    return;
  }
  const contentGenerate = event.target.closest("[data-sigil-content-generate]");
  if (contentGenerate) {
    const strref = Number(contentGenerate.dataset.sigilContentGenerate);
    const card = contentGenerate.closest(`[data-sigil-content="${strref}"]`);
    const text = card?.querySelector(`[data-sigil-content-text="${strref}"]`)?.value.trim() || "";
    const speakerId = card?.querySelector(`[data-sigil-content-voice="${strref}"]`)?.value || "narrator";
    if (ui.jobId) {
      showToast("Poczekaj na zakończenie bieżącego zadania generowania.", true);
      return;
    }
    contentGenerate.disabled = true;
    contentGenerate.textContent = "Generuję audio…";
    try {
      const result = await api(`/api/sigil/catalog/${strref}/polish-audio`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ speaker_id: speakerId, text }),
      });
      trackSigilContentGeneration(result);
    } catch (error) {
      if (contentGenerate.isConnected) {
        contentGenerate.disabled = false;
        contentGenerate.textContent = "Generuj polskie audio";
      }
      showToast(error.message, true);
    }
    return;
  }
  const contentApproval = event.target.closest("[data-sigil-content-approval]");
  if (contentApproval) {
    const strref = Number(contentApproval.dataset.sigilContentApproval);
    const approved = contentApproval.dataset.approved === "true";
    api(`/api/sigil/catalog/${strref}/polish-audio/${encodeURIComponent(contentApproval.dataset.sampleId)}/approval`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved: !approved }),
    }).then(() => refreshAfterSigilCatalogAudioChange()).catch((error) => showToast(error.message, true));
    return;
  }
  const contentActive = event.target.closest("[data-sigil-content-active]");
  if (contentActive) {
    const strref = Number(contentActive.dataset.sigilContentActive);
    api(`/api/sigil/catalog/${strref}/polish-audio/${encodeURIComponent(contentActive.dataset.sampleId)}/active`, { method: "PUT" })
      .then(() => refreshAfterSigilCatalogAudioChange())
      .catch((error) => showToast(error.message, true));
  }
  const contentDelete = event.target.closest("[data-sigil-content-delete]");
  if (contentDelete) {
    const strref = Number(contentDelete.dataset.sigilContentDelete);
    const sampleId = contentDelete.dataset.sampleId;
    const activeNotice = contentDelete.dataset.sampleActive === "true"
      ? " Próbka jest aktywna dla tego STRREF-u; aktywne przypisanie zostanie wyczyszczone."
      : "";
    if (!window.confirm(`Usunąć próbkę audio STRREF ${strref}?${activeNotice} Plik WAV zostanie skasowany.`)) return;
    contentDelete.disabled = true;
    api(`/api/sigil/catalog/${strref}/polish-audio/${encodeURIComponent(sampleId)}`, { method: "DELETE" })
      .then(async (result) => {
        await refreshAfterSigilCatalogAudioChange();
        showToast(result.cleanup_warning
          ? `Usunięto próbkę STRREF ${strref} ze stanu, ale plik WAV pozostał na dysku.`
          : `Usunięto próbkę audio STRREF ${strref}.`);
      })
      .catch((error) => {
        showToast(error.message, true);
        if (contentDelete.isConnected) contentDelete.disabled = false;
      });
    return;
  }
  const revoicedGenerate = event.target.closest("[data-sigil-revoiced-generate]");
  if (revoicedGenerate) {
    const strref = Number(revoicedGenerate.dataset.sigilRevoicedGenerate);
    const card = revoicedGenerate.closest(`[data-sigil-revoiced="${strref}"]`);
    const text = card?.querySelector(`[data-sigil-revoiced-text="${strref}"]`)?.value.trim() || "";
    const speakerId = card?.querySelector(`[data-sigil-revoiced-voice="${strref}"]`)?.value || "narrator";
    if (ui.jobId) {
      showToast("Poczekaj na zakończenie bieżącego zadania generowania.", true);
      return;
    }
    revoicedGenerate.disabled = true;
    revoicedGenerate.textContent = "Generuję audio…";
    try {
      const result = await api(`/api/sigil/revoiced/${strref}/polish-audio`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ speaker_id: speakerId, text }),
      });
      trackSigilContentGeneration(result);
    } catch (error) {
      if (revoicedGenerate.isConnected) {
        revoicedGenerate.disabled = false;
        revoicedGenerate.textContent = "Generuj polskie audio";
      }
      showToast(error.message, true);
    }
    return;
  }
  const revoicedApproval = event.target.closest("[data-sigil-revoiced-approval]");
  if (revoicedApproval) {
    const strref = Number(revoicedApproval.dataset.sigilRevoicedApproval);
    const approved = revoicedApproval.dataset.approved === "true";
    setRevoicedPolishAudioApproval(strref, revoicedApproval.dataset.sampleId, !approved, revoicedApproval);
    return;
  }
  const revoicedDelete = event.target.closest("[data-sigil-revoiced-delete]");
  if (revoicedDelete) {
    const strref = Number(revoicedDelete.dataset.sigilRevoicedDelete);
    const speakerId = revoicedDelete.dataset.speakerId;
    const sampleId = revoicedDelete.dataset.sampleId;
    if (!window.confirm(`Usunąć polskie audio dla STRREF ${strref}?`)) return;
    revoicedDelete.disabled = true;
    try {
      await api(`/api/voices/${encodeURIComponent(speakerId)}/samples/${encodeURIComponent(sampleId)}`, { method: "DELETE" });
      await refreshAfterRevoicedChange();
      showToast(`Usunięto polskie audio dla STRREF ${strref}.`);
    } catch (error) {
      showToast(error.message, true);
    } finally {
      if (revoicedDelete.isConnected) revoicedDelete.disabled = false;
    }
    return;
  }
  const namelessRetry = event.target.closest("[data-sigil-nameless-retry]");
  if (namelessRetry) {
    loadSigilNamelessResponse(namelessRetry.closest("details[data-sigil-nameless-strref]"), { force: true });
    return;
  }
  const hybridButton = event.target.closest("[data-hybrid-transcribe], [data-hybrid-compose]");
  if (hybridButton) {
    const lineId = hybridButton.dataset.hybridTranscribe || hybridButton.dataset.hybridCompose;
    const action = hybridButton.hasAttribute("data-hybrid-compose") ? "compose" : "transcribe";
    runHybridJob(lineId, "/api/game-dubbing/" + encodeURIComponent(lineId) + "/" + action);
    return;
  }
  const hybridSave = event.target.closest("[data-hybrid-save]");
  if (hybridSave) {
    saveHybridSegments(hybridSave);
    return;
  }
  const hybridPromote = event.target.closest("[data-hybrid-promote]");
  if (hybridPromote) {
    performHybridAction(hybridPromote, "/api/game-dubbing/" + encodeURIComponent(hybridPromote.dataset.hybridPromote) + "/promote");
    return;
  }
  const hybridDelete = event.target.closest("[data-hybrid-delete]");
  if (hybridDelete) {
    performHybridAction(hybridDelete, "/api/game-dubbing/" + encodeURIComponent(hybridDelete.dataset.hybridDelete) + "/candidate", "DELETE");
    return;
  }
  const hybridCancel = event.target.closest("[data-hybrid-cancel]");
  if (hybridCancel) {
    cancelHybridLineJob(hybridCancel.dataset.hybridCancel);
    return;
  }
  const hybridOpen = event.target.closest("[data-open-hybrid-studio]");
  if (hybridOpen) {
    openHybridStudioForLine(hybridOpen.dataset.openHybridStudio);
    return;
  }
  const qualityButton = event.target.closest("[data-audio-quality]");
  if (qualityButton) {
    checkAudioQuality(qualityButton);
    return;
  }
  const previewButton = event.target.closest("[data-tts-preview]");
  if (previewButton) {
    previewDialogueSpeechText(previewButton.dataset.ttsPreview, previewButton);
    return;
  }
  const compareButton = event.target.closest("[data-audio-compare]");
  if (compareButton) {
    createAudioComparison(compareButton.dataset.audioCompare, compareButton);
    return;
  }
  const actingButton = event.target.closest("[data-save-acting]");
  if (actingButton) {
    saveActingDirection(actingButton);
    return;
  }
  const editButton = event.target.closest("[data-sigil-edit-strref]");
  if (editButton) {
    const details = editButton.closest(".sigil-catalog-row")?.querySelector(".sigil-manage-details");
    if (details) {
      details.open = true;
      details.scrollIntoView({ block: "nearest", behavior: "smooth" });
      details.querySelector("textarea")?.focus({ preventScroll: true });
    }
    return;
  }
  const packageButton = event.target.closest("[data-sigil-exclude-line]");
  if (packageButton) {
    excludeTranslation(packageButton.dataset.sigilExcludeLine, packageButton.dataset.excluded !== "true");
    return;
  }
  const saveButton = event.target.closest("[data-sigil-save-line]");
  if (saveButton) {
    const lineId = saveButton.dataset.sigilSaveLine;
    const text = byId("sigilCatalogList").querySelector(`[data-sigil-translation="${CSS.escape(lineId)}"]`)?.value || "";
    api("/api/dialogues/" + encodeURIComponent(lineId) + "/translation", {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }),
    }).then(() => {
      clearAudioQualityReport(lineId);
      return Promise.all([loadSigilCatalog(), refreshSummary(), refreshCharacters()]);
    }).then(() => showToast("Zapisano polski tekst.")).catch((error) => showToast(error.message, true));
    return;
  }
  const generateButton = event.target.closest("[data-sigil-generate-line]");
  if (generateButton) {
    startGeneration([generateButton.dataset.sigilGenerateLine]).then(() => loadSigilCatalog()).catch((error) => showToast(error.message, true));
    return;
  }
  const reviewButton = event.target.closest("[data-sigil-review-line]");
  if (reviewButton) {
    const lineId = reviewButton.dataset.sigilReviewLine;
    const approved = reviewButton.dataset.approved === "true";
    reviewLine(lineId, !approved, reviewButton);
    return;
  }
  const voiceButton = event.target.closest("[data-sigil-voice-line]");
  if (voiceButton) {
    setVoiceFromLine(voiceButton.dataset.sigilVoiceLine, voiceButton.dataset.sigilSpeakerId)
      .catch((error) => showToast(error.message, true));
    return;
  }
  const button = event.target.closest("[data-sigil-open-strref]");
  if (!button) return;
  const query = `STRREF ${button.dataset.sigilOpenStrref}`;
  if (button.dataset.sigilOpenMode === "nameless") {
    byId("namelessSearch").value = query;
    activateStudioView("nameless");
    refreshNameless().catch((error) => showToast(error.message, true));
    return;
  }
  activateStudioView("dialogues");
  byId("dialogueSearch").value = query;
  updateUiState({ search: query, page: 1 });
  setDialogueSource("dialogues");
});
byId("sigilCatalogList").addEventListener("change", (event) => {
  const replaceOriginal = event.target.closest("[data-replace-original]");
  if (replaceOriginal) {
    changeOriginalProtection(replaceOriginal);
    return;
  }
  const hybridSource = event.target.closest("[data-hybrid-source]");
  if (hybridSource) {
    const times = hybridSource.closest("[data-hybrid-segment]")?.querySelector(".hybrid-times");
    if (times) times.hidden = hybridSource.value !== "game";
  }
});
byId("sigilCatalogSelectPage").addEventListener("click", () => {
  const selected = new Set(ui.sigilCatalogSelectedRefs);
  const selectedLineIds = new Set(ui.sigilCatalogSelectedLineIds);
  const selectedNamelessRefs = new Set(ui.sigilCatalogSelectedNamelessRefs);
  ui.sigilCatalogItems.forEach((item) => {
    selected.add(Number(item.strref));
    (item.eligible_line_ids || []).forEach((lineId) => selectedLineIds.add(lineId));
    if (item.nameless_selectable) selectedNamelessRefs.add(Number(item.strref));
  });
  updateUiState({
    sigilCatalogSelectedRefs: [...selected].sort((left, right) => left - right),
    sigilCatalogSelectedLineIds: [...selectedLineIds].sort(),
    sigilCatalogSelectedNamelessRefs: [...selectedNamelessRefs].sort((left, right) => left - right),
  });
  renderSigilCatalog({ ready: ui.sigilCatalogLoaded, items: ui.sigilCatalogItems, total: ui.sigilCatalogTotal, summary: {} });
});
async function selectSigilCatalogFiltered({ revoicedAudio = "all", polishAudio = null, pageOnly = false } = {}) {
  try {
    const params = new URLSearchParams({
      query: byId("sigilCatalogSearch").value.trim(),
      category: byId("sigilCatalogCategory").value,
      project_link: byId("sigilCatalogProjectLink").value,
      polish_audio: polishAudio || byId("sigilCatalogPolishAudio").value,
      en_audio: byId("sigilCatalogEnAudio").value,
      en2_audio: byId("sigilCatalogEn2Audio").value,
      mod_audio: byId("sigilCatalogModAudio").value,
      status: byId("sigilCatalogStatus").value,
      text_status: byId("sigilCatalogTextStatus").value,
      resref_length: byId("sigilCatalogResrefLength").value,
      source_match: byId("sigilCatalogSourceMatch").value,
      voice_structure: byId("sigilCatalogVoiceStructure").value,
      dubbing: byId("sigilCatalogDubbing").value,
      content_type: byId("sigilCatalogType").value,
      speaker_id: ui.sigilCatalogSpeakerId,
      game_dlg: ui.sigilGameNpcDialog,
    });
    if (revoicedAudio !== "all") params.set("revoiced_audio", revoicedAudio);
    const result = await api(`/api/sigil/catalog/strrefs?${params}`);
    const pageRefs = pageOnly ? new Set(ui.sigilCatalogItems.map((item) => Number(item.strref))) : null;
    const selectedRefs = (result.strrefs || []).filter((strref) => !pageRefs || pageRefs.has(Number(strref)));
    const pageLineIds = pageOnly ? new Set(ui.sigilCatalogItems.flatMap((item) => item.sources?.project_polish_line_ids || []).map(String)) : null;
    const selectedLineIds = (result.line_ids || []).filter((lineId) => !pageLineIds || pageLineIds.has(String(lineId)));
    const selectedNamelessRefs = (result.nameless_refs || []).filter((strref) => !pageRefs || pageRefs.has(Number(strref)));
    updateUiState({
      sigilCatalogSelectedRefs: [...new Set([...ui.sigilCatalogSelectedRefs, ...selectedRefs])].sort((left, right) => left - right),
      sigilCatalogSelectedLineIds: [...new Set([...ui.sigilCatalogSelectedLineIds, ...selectedLineIds])].sort(),
      sigilCatalogSelectedNamelessRefs: [...new Set([...ui.sigilCatalogSelectedNamelessRefs, ...selectedNamelessRefs])].sort((left, right) => left - right),
    });
    renderSigilCatalog({ ready: ui.sigilCatalogLoaded, items: ui.sigilCatalogItems, total: ui.sigilCatalogTotal, summary: {} });
  } catch (error) {
    showToast(error.message, true);
  }
}
byId("sigilCatalogSelectFiltered").addEventListener("click", () => selectSigilCatalogFiltered());
byId("sigilCatalogSelectMissingReadAloud").addEventListener("click", async () => {
  if (ui.jobId || ui.reviewBulkInProgress) return;
  try {
    const result = await api("/api/sigil/catalog/read-aloud/missing");
    updateUiState({
      sigilCatalogSelectedRefs: result.strrefs || [],
      sigilCatalogSelectedLineIds: [],
      sigilCatalogSelectedNamelessRefs: [],
    });
    renderSigilCatalog({ ready: ui.sigilCatalogLoaded, items: ui.sigilCatalogItems, total: ui.sigilCatalogTotal, summary: {} });
    const categories = Object.entries(result.by_category || {})
      .map(([category, count]) => `${category}: ${formatNumber(count)}`).join(" · ");
    showToast(`Zaznaczono ${formatNumber(result.total || 0)} brakujących odczytów${categories ? ` · ${categories}` : ""}.`);
  } catch (error) { showToast(error.message, true); }
});
byId("sigilCatalogSelectAllMissingPolish").addEventListener("click", () => selectSigilCatalogFiltered({ polishAudio: "missing_audio" }));
byId("sigilCatalogSelectMissingPolishPage").addEventListener("click", () => selectSigilCatalogFiltered({ polishAudio: "missing_audio", pageOnly: true }));
byId("sigilCatalogList").addEventListener("toggle", (event) => {
  const details = event.target.closest("[data-model-audio]");
  if (details?.open) loadModelAudio(details);
  const namelessDetails = event.target.closest("details[data-sigil-nameless-strref]");
  if (namelessDetails?.open) loadSigilNamelessResponse(namelessDetails);
}, true);
byId("sigilCatalogAudioHistory").addEventListener("toggle", (event) => {
  if (event.currentTarget.open) loadSigilCatalogAudioHistory().catch((error) => showToast(error.message, true));
});
byId("sigilCatalogHistoryRefresh").addEventListener("click", () => {
  sigilCatalogHistoryPage = 1;
  loadSigilCatalogAudioHistory().catch((error) => showToast(error.message, true));
});
byId("sigilCatalogHistorySearch").addEventListener("input", () => {
  window.clearTimeout(sigilCatalogHistorySearchTimer);
  sigilCatalogHistorySearchTimer = window.setTimeout(() => {
    sigilCatalogHistoryPage = 1;
    if (byId("sigilCatalogAudioHistory").open) loadSigilCatalogAudioHistory().catch((error) => showToast(error.message, true));
  }, 250);
});
byId("sigilCatalogHistorySpeaker").addEventListener("change", () => {
  sigilCatalogHistoryPage = 1;
  loadSigilCatalogAudioHistory().catch((error) => showToast(error.message, true));
});
byId("sigilCatalogHistorySource").addEventListener("change", () => {
  sigilCatalogHistoryPage = 1;
  loadSigilCatalogAudioHistory().catch((error) => showToast(error.message, true));
});
byId("sigilCatalogHistoryPrevious").addEventListener("click", () => {
  sigilCatalogHistoryPage = Math.max(1, sigilCatalogHistoryPage - 1);
  loadSigilCatalogAudioHistory().catch((error) => showToast(error.message, true));
});
byId("sigilCatalogHistoryNext").addEventListener("click", () => {
  sigilCatalogHistoryPage += 1;
  loadSigilCatalogAudioHistory().catch((error) => showToast(error.message, true));
});
byId("sigilCatalogHistoryList").addEventListener("click", (event) => {
  const openButton = event.target.closest("[data-sigil-history-open]");
  if (!openButton) return;
  byId("sigilCatalogSearch").value = String(openButton.dataset.sigilHistoryOpen);
  byId("sigilCatalogCategory").value = openButton.dataset.sigilHistoryCategory || "all";
  updateUiState({ sigilCatalogPage: 0 });
  loadSigilCatalog().catch((error) => showToast(error.message, true));
});
byId("sigilCatalogList").addEventListener("click", async (event) => {
  const compareButton = event.target.closest("[data-sigil-compare-variants]");
  if (!compareButton) return;
  const audios = [...compareButton.closest("[data-sigil-content]").querySelectorAll('audio[data-sigil-compare-current="true"]')];
  const playing = audios.some((audio) => !audio.paused);
  audios.forEach((audio) => audio.pause());
  if (playing) {
    compareButton.textContent = "Odtwórz porównanie";
    return;
  }
  audios.forEach((audio) => { audio.currentTime = 0; });
  await Promise.allSettled(audios.map((audio) => audio.play()));
  compareButton.textContent = "Zatrzymaj porównanie";
});
byId("sigilCatalogGenerateSelected").addEventListener("click", async () => {
  try {
    if (!ui.sigilCatalogSelectedLineIds.length) throw new Error("Wybrane wpisy nie mają powiązanych kwestii projektu do generowania.");
    await startGeneration(ui.sigilCatalogSelectedLineIds);
    await loadSigilCatalog();
  } catch (error) { showToast(error.message, true); }
});
byId("sigilCatalogGenerationRoute").addEventListener("change", (event) => {
  const route = event.currentTarget.value;
  const count = route === "dialogue" ? ui.sigilCatalogSelectedLineIds.length
    : route === "nameless" ? ui.sigilCatalogSelectedNamelessRefs.length
      : ui.sigilCatalogSelectedRefs.length;
  byId("sigilCatalogGenerateActiveSelected").textContent = `Generuj zaznaczone (${formatNumber(count)})`;
  byId("sigilCatalogGenerateActiveSelected").disabled = count === 0 || (route === "en2" && count > 20000) || Boolean(ui.jobId);
  const label = { dialogue: "kwestii projektu", catalog: "polskiego tekstu katalogu", en2: "tekstów EN2", nameless: "odpowiedzi Bezimiennego" }[route];
  byId("sigilCatalogGenerateActiveSelected").title = `Generuje ${label} · liczba oznacza zaznaczone pozycje tej trasy.`;
});
byId("sigilCatalogGenerateActiveSelected").addEventListener("click", async () => {
  const route = byId("sigilCatalogGenerationRoute").value;
  try {
    if (route === "dialogue") await startGeneration([...ui.sigilCatalogSelectedLineIds]);
    else if (route === "catalog") await startSigilContentGeneration([...ui.sigilCatalogSelectedRefs]);
    else if (route === "en2") await startSigilRevoicedBatchGeneration([...ui.sigilCatalogSelectedRefs]);
    else await startNamelessGeneration([...ui.sigilCatalogSelectedNamelessRefs]);
  } catch (error) { showToast(error.message, true); }
});
byId("sigilCatalogApproveSelected").addEventListener("click", async () => {
  try {
    if (!ui.sigilCatalogSelectedLineIds.length) throw new Error("Wybrane wpisy nie mają kwestii projektu do zatwierdzenia.");
    await reviewBulk("ids", ui.sigilCatalogSelectedLineIds, "wybrane wpisy Katalogu Sigil V2");
    await loadSigilCatalog();
  } catch (error) { showToast(error.message, true); }
});
byId("sigilCatalogGenerateContentSelected").addEventListener("click", async () => {
  try {
    await startSigilContentGeneration([...ui.sigilCatalogSelectedRefs]);
  } catch (error) { showToast(error.message, true); }
});
byId("sigilCatalogGenerateRevoicedSelected").addEventListener("click", async () => {
  try { await startSigilRevoicedBatchGeneration([...ui.sigilCatalogSelectedRefs]); }
  catch (error) { showToast(error.message, true); }
});
byId("sigilCatalogBulkResults").addEventListener("click", async (event) => {
  const retryButton = event.target.closest("[data-sigil-retry-skipped]");
  if (!retryButton) return;
  const strrefs = [...new Set([...byId("sigilCatalogBulkResults").querySelectorAll("[data-sigil-skipped-strref]")]
    .map((row) => Number(row.dataset.sigilSkippedStrref)).filter(Number.isInteger))];
  if (!strrefs.length) return;
  updateUiState({ sigilCatalogSelectedRefs: strrefs });
  renderSigilCatalog({ ready: ui.sigilCatalogLoaded, items: ui.sigilCatalogItems, total: ui.sigilCatalogTotal, summary: {} });
  try {
    if (retryButton.dataset.sigilRetryKind?.startsWith("sigil_revoiced")) await startSigilRevoicedBatchGeneration(strrefs);
    else await startSigilContentGeneration(strrefs);
  }
  catch (error) { showToast(error.message, true); }
});
byId("sigilCatalogHybridTools").addEventListener("toggle", (event) => {
  if (event.currentTarget.open) refreshHybridQueue();
});
byId("sigilCatalogHybridBrowser").addEventListener("toggle", (event) => {
  syncSigilHybridBrowserMount();
  if (event.currentTarget.open && ui.activeTab === "dialogues" && ui.dialogueSource === "sigil") {
    initializeHybridStudio().catch((error) => showToast(error.message, true));
  }
});
byId("sigilCatalogEn2Browser").addEventListener("toggle", (event) => {
  syncSigilEn2BrowserMount();
  if (event.currentTarget.open && ui.activeTab === "dialogues" && ui.dialogueSource === "sigil") {
    loadRevoicedCoverage({ force: true }).catch((error) => showToast(error.message, true));
  }
});
byId("sigilCatalogHybridTools").addEventListener("click", (event) => {
  const operationButton = event.target.closest("[data-sigil-hybrid-operation]");
  if (operationButton) {
    showSigilHybridPreflight(operationButton.dataset.sigilHybridOperation);
    return;
  }
  if (event.target.closest("[data-sigil-hybrid-preflight-confirm]")) {
    enqueueSigilHybridPreflight();
    return;
  }
  if (event.target.closest("[data-sigil-hybrid-preflight-cancel]")) {
    ui.sigilHybridPreflight = null;
    byId("sigilCatalogHybridPreflight").hidden = true;
    return;
  }
  if (event.target.closest("[data-sigil-hybrid-cancel-current]")) cancelHybridBatch("current");
  else if (event.target.closest("[data-sigil-hybrid-cancel-queue]")) cancelHybridBatch("all");
  else if (event.target.closest("[data-sigil-hybrid-retry]")) {
    retryHybridBatch(event.target.closest("[data-sigil-hybrid-retry]").dataset.sigilHybridRetry);
  } else if (event.target.closest("[data-sigil-hybrid-refresh]")) refreshHybridQueue();
});
async function assignSigilCatalogVoiceToSelected() {
  const strrefs = [...new Set(ui.sigilCatalogSelectedRefs.map(Number))];
  if (!strrefs.length || strrefs.length > 20000 || ui.jobId || ui.reviewBulkInProgress) return;
  const speakerId = byId("sigilCatalogBulkSpeaker").value;
  try {
    const result = await api("/api/sigil/catalog/voice-route/bulk", {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ strrefs, speaker_id: speakerId }),
    });
    renderSigilCatalogBulkResults("Przypisywanie głosu odczytu", result.updated, result.skipped || []);
    showToast(`Przypisano głos ${formatNumber(result.updated)} wpisom katalogu · pominięto ${formatNumber(result.skipped?.length || 0)}.`);
    await loadSigilCatalog();
  } catch (error) { showToast(error.message, true); }
}
byId("sigilCatalogAssignSpeakerSelected").addEventListener("click", assignSigilCatalogVoiceToSelected);
byId("sigilCatalogAssignDefaultVoices").addEventListener("click", async () => {
  if (ui.jobId || ui.reviewBulkInProgress) return;
  try {
    const result = await api("/api/sigil/catalog/voice-route/defaults", { method: "POST" });
    const skipped = result.skipped || [];
    renderSigilCatalogBulkResults("Przypisywanie głosów domyślnych", result.updated, skipped);
    showToast(`Przypisano ${formatNumber(result.updated)} głosów · zachowano ${formatNumber(result.preserved)} istniejących przypisań${skipped.length ? ` · pominięto ${formatNumber(skipped.length)}` : ""}.`);
    await loadSigilCatalog();
  } catch (error) { showToast(error.message, true); }
});
async function setSigilCatalogContentApproval(approved) {
  try {
    const result = await api("/api/sigil/catalog/polish-audio/approval", {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ strrefs: ui.sigilCatalogSelectedRefs, approved }),
    });
    renderSigilCatalogBulkResults(approved ? "Zatwierdzanie audio katalogu" : "Cofanie akceptacji audio katalogu", result.updated, result.skipped_strrefs);
    const activeStatus = approved
      ? ` · aktywowano ${formatNumber(result.activated || 0)}`
      : ` · wyłączono ${formatNumber(result.deactivated || 0)}`;
    showToast(`${approved ? "Zatwierdzono" : "Cofnięto akceptację"} ${formatNumber(result.updated)} próbek katalogu${activeStatus} · pominięto ${formatNumber(result.skipped)}.`);
    await refreshAfterSigilCatalogAudioChange();
  } catch (error) { showToast(error.message, true); }
}
byId("sigilCatalogApproveContentSelected").addEventListener("click", () => setSigilCatalogContentApproval(true));
byId("sigilCatalogRevokeContentSelected").addEventListener("click", () => setSigilCatalogContentApproval(false));
async function setSigilRevoicedBulkApproval(approved) {
  const strrefs = [...new Set(ui.sigilCatalogSelectedRefs.map(Number))];
  if (!strrefs.length || strrefs.length > 20000) return;
  try {
    const result = await api("/api/sigil/revoiced/polish-audio/approval", {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ strrefs, approved }),
    });
    renderSigilCatalogBulkResults(
      approved ? "Zatwierdzanie polskiego audio" : "Cofanie zatwierdzenia polskiego audio",
      result.updated, result.skipped || [],
    );
    showToast(`${approved ? "Zatwierdzono" : "Cofnięto zatwierdzenie"} ${formatNumber(result.updated)} polskich nagrań · pominięto ${formatNumber(result.skipped?.length || 0)}.`);
    void refreshAfterRevoicedApproval().catch((error) => {
      showToast(`Zapisano zatwierdzenie, ale odświeżenie widoku nie powiodło się: ${error.message}`, true);
    });
  } catch (error) { showToast(error.message, true); }
}
byId("sigilCatalogApproveRevoicedSelected").addEventListener("click", () => setSigilRevoicedBulkApproval(true));
byId("sigilCatalogRevokeRevoicedSelected").addEventListener("click", () => setSigilRevoicedBulkApproval(false));
byId("sigilCatalogGenerateNamelessSelected").addEventListener("click", async () => {
  try {
    if (!ui.sigilCatalogSelectedNamelessRefs.length) throw new Error("Nie wybrano odpowiedzi Bezimiennego do generowania.");
    await startNamelessGeneration(ui.sigilCatalogSelectedNamelessRefs);
    await loadSigilCatalog();
  } catch (error) { showToast(error.message, true); }
});
byId("sigilCatalogApproveNamelessSelected").addEventListener("click", async () => {
  try {
    if (!ui.sigilCatalogSelectedNamelessRefs.length) throw new Error("Nie wybrano odpowiedzi Bezimiennego do zatwierdzenia.");
    const result = await api("/api/nameless/review", {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ strrefs: ui.sigilCatalogSelectedNamelessRefs, approved: true }),
    });
    showToast(`Zatwierdzono ${formatNumber(result.updated || 0)} odpowiedzi · pominięto ${formatNumber(result.skipped || 0)}.`);
    await Promise.all([loadSigilCatalog(), refreshNameless()]);
  } catch (error) { showToast(error.message, true); }
});
byId("sigilCatalogAllowDubbingOverride").addEventListener("click", () => setSigilDubbingProtection(true));
byId("sigilCatalogProtectDubbing").addEventListener("click", () => setSigilDubbingProtection(false));
byId("sigilCatalogBulkClearSelection").addEventListener("click", () => {
  updateUiState({ sigilCatalogSelectedRefs: [], sigilCatalogSelectedLineIds: [], sigilCatalogSelectedNamelessRefs: [] });
  renderSigilCatalog({ ready: ui.sigilCatalogLoaded, items: ui.sigilCatalogItems, total: ui.sigilCatalogTotal, summary: {} });
});
byId("sigilCatalogClearSelection").addEventListener("click", () => {
  updateUiState({ sigilCatalogSelectedRefs: [], sigilCatalogSelectedLineIds: [], sigilCatalogSelectedNamelessRefs: [] });
  renderSigilCatalog({ ready: ui.sigilCatalogLoaded, items: ui.sigilCatalogItems, total: ui.sigilCatalogTotal, summary: {} });
});
byId("sigilCatalogPrevious").addEventListener("click", () => {
  updateUiState({ sigilCatalogPage: Math.max(0, ui.sigilCatalogPage - 1) });
  loadSigilCatalog().catch((error) => showToast(error.message, true));
});
byId("sigilCatalogNext").addEventListener("click", () => {
  updateUiState({ sigilCatalogPage: Math.min(ui.sigilCatalogPages - 1, ui.sigilCatalogPage + 1) });
  loadSigilCatalog().catch((error) => showToast(error.message, true));
});
bindPageJump("sigilCatalogPageInput", "sigilCatalogPageGo", () => ui.sigilCatalogPages, () => ui.sigilCatalogPage + 1, (page) => {
  updateUiState({ sigilCatalogPage: page - 1 });
  loadSigilCatalog().catch((error) => showToast(error.message, true));
});
byId("sigilCatalogRebuild").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  button.textContent = "Buduję katalog…";
  setSigilCatalogLoading(true, "Skanuję pliki gry, dialogi i dostępne źródła audio…");
  updateUiState({ sigilGameNpcs: [], sigilGameNpcDialog: "" });
  byId("sigilCatalogList").innerHTML = '<div class="loading-card">Skanuję katalog gry, DLG i źródła audio. To może potrwać kilka minut.</div>';
  try {
    await api("/api/sigil/catalog/rebuild", { method: "POST" });
    updateUiState({ sigilCatalogPage: 0 });
    await Promise.all([
      loadSigilCatalog(), refreshSummary(), refreshCharacters(), refreshDialogues(),
      loadRevoicedCoverage({ force: true }), refreshNameless(),
    ]);
    showToast("Katalog Sigil V2 został odświeżony.");
  } catch (error) {
    showToast(error.message, true);
  } finally {
    setSigilCatalogLoading(false);
    button.disabled = false;
    button.textContent = "Zbuduj lub odśwież katalog";
  }
});
byId("sigilCatalogRuntimeImport").addEventListener("click", () => byId("sigilCatalogRuntimeFile").click());
byId("sigilCatalogRuntimeFile").addEventListener("change", async (event) => {
  const input = event.currentTarget;
  const file = input.files?.[0];
  const button = byId("sigilCatalogRuntimeImport");
  if (!file) return;
  if (file.size > 20 * 1024 * 1024) {
    showToast("Log eksportu runtime przekracza limit 20 MB.", true);
    input.value = "";
    return;
  }
  button.disabled = true;
  button.textContent = "Importuję i przebudowuję…";
  try {
    const result = await api("/api/sigil/catalog/runtime-import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ log_text: await file.text() }),
    });
    updateUiState({ sigilCatalogPage: 0 });
    await Promise.all([loadSigilCatalog(), refreshSummary()]);
    const imported = result.runtime_import || {};
    showToast(`Import gotowy: ${formatNumber(imported.quests || 0)} zadań, ${formatNumber(imported.quest_entries || 0)} etapów, ${formatNumber(imported.bestiary_entries || 0)} wpisów bestiariusza.`);
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = "Wczytaj eksport PST Forever";
    input.value = "";
  }
});
window.addEventListener("localechange", () => {
  setDialogueSource(ui.dialogueSource);
  updateNamelessViewContext();
});
byId("localModelsRefresh").addEventListener("click", () => refreshLocalModels().catch((error) => showToast(error.message, true)));
byId("revoicedCoverageRefresh").addEventListener("click", () => loadRevoicedCoverage({ force: true }));
byId("revoicedCoverageGroup").addEventListener("change", () => { ui.revoicedCoveragePage = 1; loadRevoicedCoverage({ force: true }); });
byId("revoicedCoverageScope").addEventListener("change", () => { ui.revoicedCoveragePage = 1; loadRevoicedCoverage({ force: true }); });
byId("revoicedCoverageStatus").addEventListener("change", () => { ui.revoicedCoveragePage = 1; loadRevoicedCoverage({ force: true }); });
byId("revoicedCoverageVoiceUse").addEventListener("change", () => { ui.revoicedCoveragePage = 1; loadRevoicedCoverage({ force: true }); });
byId("revoicedCoverageQuoteStructure").addEventListener("change", () => { ui.revoicedCoveragePage = 1; loadRevoicedCoverage({ force: true }); });
byId("revoicedCoverageDialogResource").addEventListener("change", () => { ui.revoicedCoveragePage = 1; loadRevoicedCoverage({ force: true }); });
byId("revoicedCoverageAudio").addEventListener("change", () => { ui.revoicedCoveragePage = 1; loadRevoicedCoverage({ force: true }); });
byId("revoicedAudioFilterButtons").addEventListener("click", (event) => {
  const button = event.target instanceof Element ? event.target.closest("[data-revoiced-audio-filter]") : null;
  if (!button) return;
  const audioFilter = button.dataset.revoicedAudioFilter;
  if (byId("revoicedCoverageAudio").value === audioFilter) return;
  byId("revoicedCoverageAudio").value = audioFilter;
  byId("revoicedCoverageAudio").dispatchEvent(new Event("change", { bubbles: true }));
  byId("revoicedAudioFilterButtons").querySelectorAll("[data-revoiced-audio-filter]").forEach((filterButton) => {
    const active = filterButton.dataset.revoicedAudioFilter === audioFilter;
    filterButton.classList.toggle("active", active);
    filterButton.setAttribute("aria-pressed", String(active));
  });
});
byId("revoicedSpeaker").addEventListener("change", () => {
  ui.revoicedSelectedSpeakerId = byId("revoicedSpeaker").value;
  refreshRevoicedVoiceStatus();
});
byId("revoicedUseEnglishReference").addEventListener("click", useRevoicedEnglishReference);
byId("revoicedOwnReferenceFile").addEventListener("change", (event) => {
  const file = event.currentTarget.files?.[0];
  if (file) uploadRevoicedOwnReference(file).finally(() => { event.currentTarget.value = ""; });
});
byId("revoicedOpenVoiceLibrary").addEventListener("click", () => document.querySelector('[data-studio-tab="voice-library"]').click());
byId("revoicedCoverageList").addEventListener("click", (event) => {
  const card = event.target.closest("[data-revoiced-card]");
  if (card && !event.target.closest("button,select,textarea,audio,input,label")) selectRevoicedItem(card.dataset.revoicedCard);
  const approvalButton = event.target.closest("[data-revoiced-approval]");
  if (approvalButton) {
    setRevoicedPolishAudioApproval(approvalButton.dataset.revoicedApproval, approvalButton.dataset.revoicedSample, approvalButton.dataset.approved !== "true", approvalButton);
    return;
  }
  const gamePolishButton = event.target.closest("[data-use-game-polish]");
  if (gamePolishButton) {
    useGamePolishText(gamePolishButton);
    return;
  }
  const trimOpen = event.target.closest("[data-revoiced-trim-open]");
  if (trimOpen) {
    const panel = trimOpen.parentElement.querySelector(`[data-revoiced-trim-panel="${CSS.escape(trimOpen.dataset.revoicedTrimOpen)}"]`);
    if (panel) panel.hidden = !panel.hidden;
    return;
  }
  const trimSave = event.target.closest("[data-revoiced-trim-save]");
  if (trimSave) {
    saveRevoicedTrim(trimSave);
    return;
  }
  const generateButton = event.target.closest("[data-generate-revoiced]");
  if (generateButton) generateRevoicedPolishAudio(generateButton.dataset.generateRevoiced, generateButton);
});
byId("revoicedCoverageList").addEventListener("change", async (event) => {
  const checkbox = event.target.closest("[data-revoiced-select]");
  if (checkbox) {
    const strref = Number(checkbox.dataset.revoicedSelect);
    if (checkbox.checked) selectRevoicedCoverageItems(ui.revoicedCoverageItems.filter((item) => item.source === "revoiced" && item.strref === strref));
    else {
      const nextSelection = new Map(ui.revoicedBatchSelection);
      nextSelection.delete(strref);
      ui.revoicedBatchSelection = nextSelection;
      updateRevoicedBulkControls();
    }
    return;
  }
  const voiceSelect = event.target.closest("[data-revoiced-voice]");
  if (voiceSelect) {
    await saveRevoicedVoiceRoute(voiceSelect.dataset.revoicedVoice, voiceSelect.value, voiceSelect);
    return;
  }
  const select = event.target.closest("[data-revoiced-category]");
  if (!select) return;
  try {
    await api(`/api/revoiced/${select.dataset.revoicedCategory}/category`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ category: select.value }),
    });
    await loadRevoicedCoverage({ force: true });
  } catch (error) {
    showToast(error.message, true);
  }
});
byId("revoicedCoverageList").addEventListener("input", (event) => {
  const textarea = event.target.closest("[data-revoiced-text]");
  if (!textarea) return;
  const strref = Number(textarea.dataset.revoicedText);
  const card = textarea.closest("[data-revoiced-card]");
  const canGenerate = Boolean(textarea.value.trim()) && !card?.querySelector("[data-revoiced-category] option[value=unclassified]:checked");
  const checkbox = card?.querySelector(`[data-revoiced-select="${strref}"]`);
  const generate = card?.querySelector(`[data-generate-revoiced="${strref}"]`);
  if (checkbox) checkbox.disabled = ui.revoicedBatchRunning || !canGenerate;
  if (generate) generate.disabled = ui.revoicedBatchRunning || !canGenerate;
  const selection = ui.revoicedBatchSelection.get(strref);
  if (selection) ui.revoicedBatchSelection.set(strref, { ...selection, text: textarea.value.trim() });
  updateRevoicedBulkControls();
});
byId("revoicedSelectPage").addEventListener("click", () => selectRevoicedCoverageItems(ui.revoicedCoverageItems));
byId("revoicedSelectFiltered").addEventListener("click", selectAllFilteredRevoiced);
byId("revoicedSelectMissingPage").addEventListener("click", () => selectRevoicedCoverageItems(ui.revoicedCoverageItems.filter((item) => !item.polish_audio?.length)));
byId("revoicedSelectAllMissing").addEventListener("click", () => selectAllFilteredRevoiced("missing", "revoicedSelectAllMissing"));
byId("revoicedClearSelection").addEventListener("click", () => {
  ui.revoicedBatchSelection = new Map();
  renderRevoicedCoverage({ items: ui.revoicedCoverageItems, page: ui.revoicedCoveragePage, pages: ui.revoicedCoveragePages, total: ui.revoicedCoverageTotal });
});
byId("revoicedGenerateSelected").addEventListener("click", generateSelectedRevoiced);
byId("revoicedStopBatch").addEventListener("click", () => {
  ui.revoicedBatchStopRequested = true;
  byId("revoicedStopBatch").disabled = true;
  byId("revoicedBatchStatus").textContent = "Kończę bieżące nagranie…";
});
byId("revoicedCoverageSearch").addEventListener("input", () => {
  window.clearTimeout(ui.revoicedCoverageSearchTimer);
  ui.revoicedCoveragePage = 1;
  ui.revoicedCoverageSearchTimer = window.setTimeout(() => loadRevoicedCoverage({ force: true }), 250);
});
byId("revoicedCoveragePrevious").addEventListener("click", () => {
  ui.revoicedCoveragePage = Math.max(1, ui.revoicedCoveragePage - 1);
  loadRevoicedCoverage({ force: true });
});
byId("revoicedCoverageNext").addEventListener("click", () => {
  ui.revoicedCoveragePage = Math.min(ui.revoicedCoveragePages, ui.revoicedCoveragePage + 1);
  loadRevoicedCoverage({ force: true });
});
byId("revoicedCoveragePageGo").addEventListener("click", () => {
  const requested = Number.parseInt(byId("revoicedCoveragePageInput").value, 10);
  if (!Number.isInteger(requested) || requested < 1) return;
  ui.revoicedCoveragePage = Math.min(ui.revoicedCoveragePages, requested);
  loadRevoicedCoverage({ force: true });
});
byId("revoicedCoveragePageInput").addEventListener("keydown", (event) => {
  if (event.key === "Enter") byId("revoicedCoveragePageGo").click();
});
byId("localModelRootCopy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(byId("localModelRootPath").textContent);
    showToast(localizedText("Skopiowano ścieżkę katalogu modeli."));
  } catch {
    showToast(localizedText("Nie udało się skopiować ścieżki."), true);
  }
});
byId("hybridOpenWhisperManager").addEventListener("click", () => {
  ui.localModelId = "whisper";
  document.querySelector('[data-studio-tab="local-models"]').click();
});
byId("hybridRefreshLines").addEventListener("click", () => refreshHybridLines().catch((error) => showToast(error.message, true)));
byId("hybridClearFilters").addEventListener("click", () => {
  window.clearTimeout(ui.hybridSearchTimer);
  byId("hybridSearch").value = "";
  byId("hybridStatusFilter").value = "all";
  byId("hybridSpeakerFilter").value = "";
  byId("hybridGroupFilter").value = "";
  byId("hybridSortFilter").value = "status";
  ui.hybridSearch = "";
  ui.hybridStatusFilter = "all";
  ui.hybridSpeakerFilter = "";
  ui.hybridGroupFilter = "";
  ui.hybridPage = 1;
  refreshHybridLines().catch((error) => showToast(error.message, true));
});
byId("hybridRefreshQueue").addEventListener("click", refreshHybridQueue);
byId("hybridModelInstall").addEventListener("click", () => changeAsrModel("install"));
byId("hybridModelCancel").addEventListener("click", () => changeAsrModel("cancel"));
byId("hybridModelLoad").addEventListener("click", () => changeAsrModel("load"));
byId("hybridModelUnload").addEventListener("click", () => changeAsrModel("unload"));
byId("hybridSearch").addEventListener("input", () => {
  window.clearTimeout(ui.hybridSearchTimer);
  ui.hybridSearchTimer = window.setTimeout(() => {
    ui.hybridSearch = byId("hybridSearch").value;
    ui.hybridPage = 1;
    refreshHybridLines().catch((error) => showToast(error.message, true));
  }, 220);
});
["hybridStatusFilter", "hybridSpeakerFilter", "hybridGroupFilter"].forEach((id) => byId(id).addEventListener("change", () => {
  ui.hybridStatusFilter = byId("hybridStatusFilter").value;
  ui.hybridSpeakerFilter = byId("hybridSpeakerFilter").value;
  ui.hybridGroupFilter = byId("hybridGroupFilter").value;
  ui.hybridPage = 1;
  refreshHybridLines().catch((error) => showToast(error.message, true));
}));
byId("hybridSortFilter").addEventListener("change", () => {
  ui.hybridPage = 1;
  refreshHybridLines().catch((error) => showToast(error.message, true));
});
byId("hybridPreviousPage").addEventListener("click", () => changeHybridPage(ui.hybridPage - 1));
byId("hybridNextPage").addEventListener("click", () => changeHybridPage(ui.hybridPage + 1));
byId("hybridPageGo").addEventListener("click", () => changeHybridPage(Number(byId("hybridPageInput").value)));
byId("hybridPageInput").addEventListener("keydown", (event) => { if (event.key === "Enter") changeHybridPage(Number(byId("hybridPageInput").value)); });
byId("hybridSelectPage").addEventListener("change", () => {
  const next = new Set(ui.hybridSelectedIds);
  if (byId("hybridSelectPage").checked && next.size + ui.hybridLines.filter((line) => !next.has(line.id)).length > 250) {
    byId("hybridSelectPage").checked = false;
    showToast("Wybierz maksymalnie 250 kwestii na jedną kolejkę.", true);
    return;
  }
  ui.hybridLines.forEach((line) => byId("hybridSelectPage").checked ? next.add(line.id) : next.delete(line.id));
  ui.hybridSelectedIds = next;
  renderHybridRows();
});
byId("hybridClearSelection").addEventListener("click", () => { ui.hybridSelectedIds = new Set(); renderHybridRows(); });
byId("hybridTranscribeSelected").addEventListener("click", () => showHybridPreflight("transcribe"));
byId("hybridComposeSelected").addEventListener("click", () => showHybridPreflight("compose"));
byId("hybridCancelCurrent").addEventListener("click", () => cancelHybridBatch("current"));
byId("hybridCancelQueue").addEventListener("click", () => cancelHybridBatch("all"));
byId("hybridRetryQueue").addEventListener("click", () => retryHybridBatch(byId("hybridRetryQueue").dataset.hybridRetry));
byId("hifiPromptSample").addEventListener("change", saveVoiceSettings);
byId("hifiPromptSample").addEventListener("change", () => { byId("applyPolishHifiPreset").disabled = !byId("hifiPromptSample").value; });
byId("applyPolishHifiPreset").addEventListener("click", applyPolishHifiPreset);
byId("voicePronunciationEnabled").addEventListener("change", saveVoiceSettings);
byId("addPronunciationRule").addEventListener("click", addPronunciationRule);
byId("lookupPolishLexicon").addEventListener("click", lookupPolishLexicon);
byId("previewPronunciationText").addEventListener("click", previewPronunciationText);
byId("voiceTranscript").addEventListener("change", () => { if (!ui.voiceTranscriptSuggestionPending) saveVoiceTranscript(); });
byId("referenceLanguage").addEventListener("change", () => { if (!ui.voiceTranscriptSuggestionPending) saveVoiceTranscript(); });
byId("suggestVoiceTranscript").addEventListener("click", suggestVoiceTranscript);
byId("saveVoiceTranscriptButton").addEventListener("click", saveVoiceTranscript);
byId("voiceMode").addEventListener("change", () => {
  updateVoiceModeForm(byId("voiceMode").value);
  saveVoiceSettings();
});
byId("voiceAccent").addEventListener("change", saveVoiceSettings);
byId("voicePitch").addEventListener("change", saveVoiceSettings);
byId("voiceTimbre").addEventListener("change", saveVoiceSettings);
byId("voiceStyle").addEventListener("change", saveVoiceSettings);
byId("projectVoiceSteps").addEventListener("input", () => {
  byId("projectVoiceStepsValue").textContent = byId("projectVoiceSteps").value;
});
byId("applyProjectVoiceSteps").addEventListener("click", applyProjectVoiceQuality);
byId("applyProjectPolishArticulation").addEventListener("click", applyProjectPolishArticulation);
byId("voiceSteps").addEventListener("input", updateVoiceRangeLabels);
byId("voiceSteps").addEventListener("change", () => {
  ui.voiceStepsChanged = true;
  saveVoiceSettings();
});
["voiceCfg", "voiceRetryCount", "voiceRetryRatio", "reverbSteps", "reverbSpeed"].forEach((id) => {
  byId(id).addEventListener("input", updateVoiceRangeLabels);
  byId(id).addEventListener("change", saveVoiceSettings);
});
byId("voiceNormalize").addEventListener("change", saveVoiceSettings);
byId("voiceRetry").addEventListener("change", saveVoiceSettings);
byId("reverbRemasking").addEventListener("change", saveVoiceSettings);
byId("previewVoiceSample").addEventListener("click", () => generateVoiceSample(true));
byId("generateVoiceSample").addEventListener("click", () => generateVoiceSample(false));
byId("designVoiceSample").addEventListener("click", designVoiceSample);
byId("serverLogPreview").addEventListener("toggle", (event) => {
  window.clearTimeout(ui.serverLogTimer);
  if (event.currentTarget.open) {
    byId("serverLogOutput").textContent = "Pobieram logi serwera…";
    refreshServerLogs();
  }
});
byId("refreshServerLogs").addEventListener("click", () => refreshServerLogs());
byId("localModelRootChange").addEventListener("click", openModelsLocationDialog);
byId("closeModelsLocation").addEventListener("click", () => byId("modelsLocationDialog").close());
byId("closeW4a8Move").addEventListener("click", () => byId("w4a8MoveDialog").close());
byId("cancelW4a8Move").addEventListener("click", () => byId("w4a8MoveDialog").close());
byId("confirmW4a8Move").addEventListener("click", moveW4a8Model);
byId("w4a8MoveDialog").addEventListener("click", (event) => {
  if (event.target === byId("w4a8MoveDialog") && !ui.w4a8MoveJobId) byId("w4a8MoveDialog").close();
});
byId("w4a8MoveDialog").addEventListener("cancel", (event) => {
  if (ui.w4a8MoveJobId) event.preventDefault();
});
byId("validateModelsLocation").addEventListener("click", validateModelsLocation);
byId("saveModelsLocation").addEventListener("click", saveModelsLocation);
byId("modelsLocationPath").addEventListener("input", () => {
  validatedModelsLocation = "";
  byId("saveModelsLocation").disabled = true;
  setModelsLocationStatus("Zmień ścieżkę, a następnie sprawdź folder przed zapisaniem.");
});
byId("modelsLocationDialog").addEventListener("click", (event) => {
  if (event.target === byId("modelsLocationDialog")) byId("modelsLocationDialog").close();
});
byId("openGameLocation").addEventListener("click", openGameLocationDialog);
byId("closeGameLocation").addEventListener("click", () => byId("gameLocationDialog").close());
byId("validateGameLocation").addEventListener("click", validateGameLocation);
byId("saveGameLocation").addEventListener("click", saveGameLocation);
byId("gameLocationPath").addEventListener("input", () => {
  validatedGameLocation = "";
  byId("saveGameLocation").disabled = true;
  setGameLocationStatus("Zmień ścieżkę, a następnie sprawdź katalog przed zapisaniem.");
});
byId("gameLocationDialog").addEventListener("click", (event) => {
  if (event.target === byId("gameLocationDialog")) byId("gameLocationDialog").close();
});

function startupTaskDefinitions() {
  return [
    ["runtime", "status silnika", refreshRuntime],
    ["dialogues", "dialogi", refreshDialogues],
    ["voiceQuality", "jakość głosu", refreshProjectVoiceQuality],
    ["characters", "obsadę i głosy", refreshCharacters],
    ["summary", "podsumowanie", (progress) => refreshSummary(progress, { includeModelCounts: false })],
    ["package", "gotowość paczki", refreshPackageReadiness],
    ["audioLibrary", "bibliotekę audio", initializeAudioTools],
  ];
}

function loadCharacterRosterInBackground() {
  ui.charactersLoading = true;
  ui.characterLoadError = "";
  renderCharacters();
  return refreshCharacters(undefined, { silent: true }).catch((error) => {
    ui.charactersLoading = false;
    ui.characterLoadError = error.message;
    renderCharacters();
    showToast(error.message, true);
  });
}

async function init() {
  const taskDefinitions = startupTaskDefinitions();
  const startupTasks = StartupTaskPolicy.forActiveView(taskDefinitions, ui.activeTab);
  const deferredStartupTasks = StartupTaskPolicy.deferredAfterInitialRender(taskDefinitions);
  const interfaceLoadStepTotal = startupTasks.length + 2;
  if (deferredStartupTasks.some(([key]) => key === "characters")) {
    ui.charactersLoading = true;
    renderCharacters();
  }
  let interfaceLoadStepsCompleted = 0;
  const startupRequestTimeoutMs = 125_000;
  const startupStallWarningMs = 30_000;
  const loadingProgress = byId("interfaceLoadingProgress");
  const loadingSpinner = byId("interfaceLoadingSpinner");
  const loadingHealth = byId("interfaceLoadingHealth");
  const interfaceLoadingStages = [
    { key: "background", label: "zadanie w tle" },
    ...startupTasks.map(([key, label]) => ({ key, label })),
    { key: "task", label: "status zadania" },
  ];
  const loadingStageItems = new Map(interfaceLoadingStages.map(({ key, label }) => {
    const item = document.createElement("li");
    item.dataset.state = "pending";
    const name = document.createElement("span");
    name.className = "interface-loading-log-name";
    name.textContent = localizedText(label);
    const details = document.createElement("span");
    details.className = "interface-loading-log-details";
    const activity = document.createElement("span");
    activity.className = "interface-loading-log-activity";
    const state = document.createElement("span");
    state.className = "interface-loading-log-state";
    state.textContent = localizedText("Oczekuje");
    const percent = document.createElement("span");
    percent.className = "interface-loading-log-percent";
    percent.textContent = "0%";
    const progress = document.createElement("span");
    progress.className = "interface-loading-log-progress";
    progress.setAttribute("role", "progressbar");
    progress.setAttribute("aria-label", localizedText("Postęp modułu") + ": " + localizedText(label));
    progress.setAttribute("aria-valuemin", "0");
    progress.setAttribute("aria-valuemax", "100");
    progress.setAttribute("aria-valuenow", "0");
    const fill = document.createElement("span");
    fill.className = "interface-loading-log-progress-fill";
    progress.append(fill);
    const error = document.createElement("span");
    error.className = "interface-loading-log-error";
    error.hidden = true;
    details.append(state, percent);
    item.append(name, details, activity, progress, error);
    byId("interfaceLoadingLog").append(item);
    return [key, { item, state, percent, activity, progress, fill, error, value: 0, lastProgressAt: 0 }];
  }));
  const setInterfaceLoadingLogProgress = (key, completed, total = 1, detail = "") => {
    const stage = loadingStageItems.get(key);
    if (!stage || stage.item.dataset.state === "error") return;
    const percent = total > 0 ? Math.min(100, Math.round((completed / total) * 100)) : 0;
    stage.value = Math.max(stage.value, percent);
    stage.lastProgressAt = performance.now();
    stage.percent.textContent = stage.value + "%";
    if (detail) stage.activity.textContent = localizedText(detail);
    stage.progress.setAttribute("aria-valuenow", String(stage.value));
    stage.progress.setAttribute("aria-valuetext", stage.value + "%");
    stage.fill.style.width = stage.value + "%";
    updateInterfaceLoadingProgress();
  };
  const setInterfaceLoadingLogState = (key, status, errorMessage = "") => {
    const stage = loadingStageItems.get(key);
    if (!stage) return;
    const statusLabels = { pending: "Oczekuje", loading: "Wczytywanie…", complete: "Gotowe", error: "Błąd" };
    stage.item.dataset.state = status;
    stage.state.textContent = localizedText(statusLabels[status]);
    stage.error.hidden = status !== "error";
    stage.error.textContent = status === "error" ? String(errorMessage || localizedText("Wczytywanie nie powiodło się.")).slice(0, 240) : "";
    if (status === "loading") stage.lastProgressAt = performance.now();
    if (status === "complete") setInterfaceLoadingLogProgress(key, 1);
    updateInterfaceLoadingProgress();
  };
  const setInterfaceLoadingStage = (label) => {
    byId("interfaceLoadingStage").textContent = localizedText(label);
  };
  const updateInterfaceLoadingProgress = () => {
    const totalProgress = [...loadingStageItems.values()].reduce((sum, stage) => sum + stage.value, 0);
    const progressPercent = Math.floor(totalProgress / interfaceLoadStepTotal);
    const progressDescription = progressPercent + "%, ukończono " + interfaceLoadStepsCompleted + " z " + interfaceLoadStepTotal + " etapów";
    loadingProgress.style.setProperty("--loading-progress", progressPercent + "%");
    loadingSpinner.style.setProperty("--loading-progress", progressPercent + "%");
    loadingSpinner.setAttribute("aria-valuenow", String(progressPercent));
    loadingSpinner.setAttribute("aria-valuetext", progressDescription);
    byId("interfaceLoadingPercent").textContent = progressPercent + "%";
  };
  const updateInterfaceLoadingHealth = () => {
    const now = performance.now();
    const staleStages = [...loadingStageItems.values()]
      .filter((stage) => stage.item.dataset.state === "loading" && now - stage.lastProgressAt >= startupStallWarningMs)
      .sort((left, right) => right.lastProgressAt - left.lastProgressAt);
    if (!staleStages.length) {
      loadingHealth.hidden = true;
      return;
    }
    const [stage] = staleStages;
    const elapsed = Math.floor((now - stage.lastProgressAt) / 1000);
    const name = stage.item.querySelector(".interface-loading-log-name").textContent;
    loadingHealth.textContent = elapsed >= 60
      ? localizedText("Brak postępu od ") + elapsed + localizedText(" s · możliwe zawieszenie: ") + name + "."
      : localizedText("Oczekuję na aktualizację od ") + elapsed + localizedText(" s · etap: ") + name + ".";
    loadingHealth.hidden = false;
  };
  const loadingHealthTimer = window.setInterval(updateInterfaceLoadingHealth, 1000);
  const withStartupTimeout = (operation, label) => {
    let timeoutId;
    const timeout = new Promise((resolve, reject) => {
      timeoutId = window.setTimeout(() => reject(new Error(localizedText("Przekroczono limit czasu wczytywania: ") + localizedText(label) + " (125 s).")), startupRequestTimeoutMs);
    });
    return Promise.race([Promise.resolve().then(operation), timeout]).finally(() => window.clearTimeout(timeoutId));
  };
  const advanceInterfaceLoading = (label) => {
    interfaceLoadStepsCompleted = Math.min(interfaceLoadStepTotal, interfaceLoadStepsCompleted + 1);
    byId("interfaceLoadingCount").textContent = interfaceLoadStepsCompleted + " / " + interfaceLoadStepTotal;
    updateInterfaceLoadingProgress();
    setInterfaceLoadingStage(label);
  };
  const hideInterfaceLoading = () => {
    window.clearInterval(loadingHealthTimer);
    loadingHealth.hidden = true;
    byId("pageLoadingBar").hidden = true;
    byId("interfaceLoading").hidden = true;
    byId("interfaceLoading").setAttribute("aria-busy", "false");
  };

  let shouldResumeGenerationPolling = false;
  try {
    setInterfaceLoadingLogState("background", "loading");
    let restoredBackgroundTasks = 0;
    const backgroundRestores = [
      () => restoreActiveGeneration(),
      () => restoreActiveAudioVersionDeletion(),
      () => restoreActiveAudioVersionSelection(),
      () => restoreActiveHybridDubbing(),
    ];
    const generationRestore = await Promise.allSettled(backgroundRestores.map((restore) => withStartupTimeout(restore, "zadanie w tle").finally(() => {
      restoredBackgroundTasks += 1;
      setInterfaceLoadingLogProgress("background", restoredBackgroundTasks, 4);
    })));
    const hasActiveGeneration = generationRestore[0].status === "fulfilled" && generationRestore[0].value;
    const backgroundFailure = generationRestore.find((result) => result.status === "rejected");
    setInterfaceLoadingLogState("background", backgroundFailure ? "error" : "complete", backgroundFailure?.reason?.message);
    advanceInterfaceLoading("Sprawdzono zadanie w tle");
    const startupRequests = await Promise.allSettled(startupTasks.map(async ([key, label, load]) => {
      setInterfaceLoadingLogState(key, "loading");
      setInterfaceLoadingLogProgress(key, 0);
      try { return await withStartupTimeout(() => load((percent, detail) => setInterfaceLoadingLogProgress(key, percent, 100, detail)), label); }
      catch (error) {
        setInterfaceLoadingLogState(key, "error", error.message);
        throw error;
      }
      finally {
        if (loadingStageItems.get(key)?.item.dataset.state !== "error") setInterfaceLoadingLogState(key, "complete");
        advanceInterfaceLoading("Wczytano: " + label);
      }
    }));
    const startupRequestsByKey = new Map(startupTasks.map(([key], index) => [key, startupRequests[index]]));
    const dialoguesRequest = startupRequestsByKey.get("dialogues");
    if (dialoguesRequest.status === "rejected") {
      byId("dialogueList").innerHTML = '<div class="loading-card card-surface">' + escapeHtml(dialoguesRequest.reason.message) + '</div>';
    }
    const failedRequest = startupRequests.find((request) => request.status === "rejected");
    if (failedRequest) showToast(failedRequest.reason.message, true);

    let activeAfterStartup = false;
    setInterfaceLoadingLogState("task", "loading");
    setInterfaceLoadingLogProgress("task", 0);
    setInterfaceLoadingStage("Przywracam status zadania…");
    try { activeAfterStartup = await withStartupTimeout(() => restoreActiveGeneration((percent) => setInterfaceLoadingLogProgress("task", percent, 100)), "status zadania"); }
    catch (error) { setInterfaceLoadingLogState("task", "error", error.message); showToast(error.message, true); }
    finally {
      if (loadingStageItems.get("task")?.item.dataset.state !== "error") setInterfaceLoadingLogState("task", "complete");
      advanceInterfaceLoading("Przywrócono status zadania");
    }
    shouldResumeGenerationPolling = hasActiveGeneration || activeAfterStartup;
  } catch (error) {
    showToast(error.message, true);
  } finally {
    hideInterfaceLoading();
  }
  if (shouldResumeGenerationPolling) pollJob();
  for (const [key, , load] of deferredStartupTasks) {
    if (key === "characters") {
      loadCharacterRosterInBackground();
      continue;
    }
    if (key === "summary") {
      runWithProgress("Wczytuję podsumowanie aplikacji…", (reportProgress) => withStartupTimeout(
        () => load((percent, detail) => reportProgress(
          typeof detail === "string" && detail ? detail : "Obliczam podsumowanie projektu…",
          Number.isFinite(percent) ? percent : null,
        )),
        "podsumowanie",
      )).catch((error) => showToast(error.message, true));
      continue;
    }
    load().catch((error) => {
      showToast(error.message, true);
    });
  }
  if (ui.hybridJob) watchHybridJob(ui.hybridJob).catch((error) => {
    ui.hybridJob = null;
    renderDialogues();
    showToast(error.message, true);
  });
}

window.addEventListener("beforeunload", () => {
  byId("pageLoadingBar").hidden = false;
  byId("interfaceLoadingTitle").textContent = "Odświeżam interfejs…";
  byId("interfaceLoadingDescription").textContent = "Za chwilę ponownie wczytam dane projektu.";
  byId("interfaceLoadingStage").textContent = "Wczytuję dane projektu…";
  const startupStepCount = StartupTaskPolicy.forActiveView(startupTaskDefinitions(), ui.activeTab).length + 2;
  byId("interfaceLoadingCount").textContent = "0 / " + startupStepCount;
  byId("interfaceLoadingProgress").style.setProperty("--loading-progress", "0%");
  byId("interfaceLoadingSpinner").style.setProperty("--loading-progress", "0%");
  byId("interfaceLoadingSpinner").setAttribute("aria-valuenow", "0");
  byId("interfaceLoadingSpinner").setAttribute("aria-valuetext", "0%");
  byId("interfaceLoadingPercent").textContent = "0%";
  byId("interfaceLoading").hidden = false;
  byId("interfaceLoading").setAttribute("aria-busy", "true");
});
window.addEventListener("pageshow", (event) => {
  if (!event.persisted) return;
  byId("pageLoadingBar").hidden = true;
  byId("interfaceLoading").hidden = true;
  byId("interfaceLoading").setAttribute("aria-busy", "false");
});

restoreRuntimePanelState();
moveLocalModelPanels();
restoreGenerationCompletionSoundPreference();
document.addEventListener("input", updateFilterResetButtons);
document.addEventListener("change", updateFilterResetButtons);
document.addEventListener("click", (event) => {
  if (event.target.closest("#hybridClearFilters, #voicePatternClearFilters, #voiceLibraryClearFilters, #voiceLocalFilesClearFilters, #voiceTrimClearFilters, #audioLibraryClearFilters, #packageHistoryClearFilter")) updateFilterResetButtons();
});
updateFilterResetButtons();
init();
showGameLocationControlIfSupported();
