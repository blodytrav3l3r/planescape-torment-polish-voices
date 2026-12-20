"""Protect responsive list refresh and targeted dialogue updates."""
from pathlib import Path
from urllib.parse import urlparse

import pytest

playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


def serve_studio(route):
    path = urlparse(route.request.url).path
    if path == "/":
        return route.fulfill(path=WEB / "index.html")
    if path == "/static/app.js":
        script = (WEB / "app.js").read_text(encoding="utf-8").rsplit("\ninit();", 1)[0]
        return route.fulfill(body=script, content_type="text/javascript")
    if path.startswith("/static/") and (WEB / Path(path).name).is_file():
        return route.fulfill(path=WEB / Path(path).name)
    return route.fulfill(json={"ok": True})


def open_studio(runtime):
    try:
        browser = runtime.chromium.launch(channel="chrome")
    except playwright.Error as error:
        if "not found" in str(error):
            pytest.skip("Chrome is unavailable")
        raise
    page = browser.new_page(viewport={"width": 1366, "height": 900})
    page.set_default_timeout(3000)
    page.route("**/*", serve_studio)
    page.goto("http://studio.local/")
    page.evaluate("byId('interfaceLoading').hidden = true")
    return browser, page


def test_summary_defers_model_version_catalog_by_default():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            const requests = [];
            window.api = async (url) => { requests.push(url); return { total:0 }; };
            window.renderSummaryData = () => {};
            await refreshSummary();
            return requests;
        }""")
        assert result == ["/api/summary?include_model_counts=false"]
        browser.close()


def test_pending_audio_selection_remains_available_during_generation():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            ui.jobId = 'job-1';
            ui.selectionBulkInProgress = false;
            ui.total = 14404;
            window.selectionRequest = null;
            window.api = async (path, options) => {
                window.selectionRequest = {path, body:JSON.parse(options.body)};
                return {selected:2, matched:2, selected_in_scope:2, skipped:0};
            };
            refreshDialogues = async () => {};
            refreshCharacters = async () => {};
            renderDialoguePageControls();
            const pendingDisabled = byId('selectPendingAudioButton').disabled;
            const allResultsDisabled = byId('selectAllResultsButton').disabled;
            byId('selectPendingAudioButton').click();
            const startedAt = performance.now();
            while (!window.selectionRequest && performance.now() - startedAt < 1000) {
                await new Promise(resolve => setTimeout(resolve, 10));
            }
            while (!byId('toast').textContent.includes('Zaznaczono 2') && performance.now() - startedAt < 1000) {
                await new Promise(resolve => setTimeout(resolve, 10));
            }
            return {pendingDisabled, allResultsDisabled, request:window.selectionRequest, toast:byId('toast').textContent};
        }""")
        browser.close()

    assert result["pendingDisabled"] is False, result
    assert result["allResultsDisabled"] is True, result
    assert result["request"]["path"] == "/api/selection/filtered", result
    assert result["request"]["body"]["audio_status"] == "review", result
    assert "Zaznaczono 2" in result["toast"], result


def test_package_entry_refreshes_cached_model_version_catalog():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            const requests = [];
            const freshModels = { omnivoice:{ label:'OmniVoice', saved:3, approved:2, versions:[] } };
            ui.modelAudioCounts = { stale:{ label:'stale', saved:99, approved:0, versions:[] } };
            window.api = async (url) => { requests.push(url); return { models:freshModels }; };
            window.renderPackageModelVersions = (models) => { window.renderedModelCounts = models; };
            const result = await refreshPackageModelVersions();
            return { requests, result, cached:ui.modelAudioCounts, rendered:window.renderedModelCounts };
        }""")
        assert result == {
            "requests": ["/api/audio/model-versions"],
            "result": {"omnivoice": {"label": "OmniVoice", "saved": 3, "approved": 2, "versions": []}},
            "cached": {"omnivoice": {"label": "OmniVoice", "saved": 3, "approved": 2, "versions": []}},
            "rendered": {"omnivoice": {"label": "OmniVoice", "saved": 3, "approved": 2, "versions": []}},
        }
        browser.close()


def test_stale_package_model_version_request_cannot_overwrite_newer_response():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            const pending = [];
            const rendered = [];
            window.api = () => new Promise((resolve) => pending.push(resolve));
            window.renderPackageModelVersions = (models) => rendered.push(models);
            const olderRequest = refreshPackageModelVersions();
            const newerRequest = refreshPackageModelVersions();
            pending[1]({ models:{ fresh:{ label:'fresh', saved:2, approved:1, versions:[] } } });
            await newerRequest;
            pending[0]({ models:{ stale:{ label:'stale', saved:99, approved:0, versions:[] } } });
            await olderRequest;
            return { cached:ui.modelAudioCounts, rendered };
        }""")
        assert result == {
            "cached": {"fresh": {"label": "fresh", "saved": 2, "approved": 1, "versions": []}},
            "rendered": [{"fresh": {"label": "fresh", "saved": 2, "approved": 1, "versions": []}}],
        }
        browser.close()


def test_generation_completion_refreshes_model_counts_when_package_tab_is_visible():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            const requests = [];
            ui.jobId = 'job-1';
            ui.jobPollToken = 0;
            ui.activeTab = 'mod-build';
            window.api = async (url) => {
                requests.push(url);
                if (url === '/api/generation/job-1') return {
                    state:'completed', completed:1, total:1, failed:0,
                    completed_text_tokens:10, total_text_tokens:10, elapsed_seconds:1,
                    eta_seconds:0, errors:[]
                };
                if (url === '/api/audio/model-versions') return { models:{} };
                return {};
            };
            window.refreshGenerationLogRate = async () => {};
            window.refreshSummary = async () => {};
            window.refreshCharacters = async () => {};
            window.refreshDialogues = async () => {};
            window.refreshPackageReadiness = async () => {};
            window.playGenerationCompletionSound = () => {};
            window.markAudioLibraryStale = () => {};
            window.showToast = () => {};
            window.renderSelectionCount = () => {};
            await pollJob();
            return requests;
        }""")
        assert result.count("/api/audio/model-versions") == 1
        browser.close()


def test_dialogue_refresh_finishes_without_waiting_for_audio_and_keeps_player():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            const line = {
                id:'line-1', strref:2846, speaker_id:'ignus', speaker_name:'Ignus',
                group_name:'Towarzysze', english_text:'A line.', polish_text:'Tekst.',
                source_polish_text:'Tekst.', status:'generated', reviewable_audio:true,
                original_audio_url:'/api/media/original/line-1', generated_audio_url:'/api/media/generated/line-1',
                voice_segments:[]
            };
            ui.items = [line];
            ui.page = 1;
            ui.dialogueRequestController = null;
            renderDialogues();
            const player = document.querySelector('#dialogueList audio');
            window.audioPlaying = true;
            Object.defineProperty(player, 'paused', { configurable:true, get:() => !window.audioPlaying });
            Object.defineProperty(player, 'ended', { configurable:true, get:() => false });
            player.pause = () => { window.audioPlaying = false; };
            window.originalPlayer = player;
            window.api = async () => ({ items:[{ ...line, speaker_name:'Ignus po edycji' }], page:1, page_size:35, total:1, pages:1 });
            const completed = await Promise.race([
                refreshDialoguesData().then(() => true),
                new Promise(resolve => setTimeout(() => resolve(false), 80))
            ]);
            const currentPlayer = document.querySelector('#dialogueList audio');
            const preservedDuringRefresh = currentPlayer === originalPlayer && !currentPlayer.paused;
            ui.items = [{ ...line, original_audio_url:null, generated_audio_url:'/api/media/generated/line-2' }];
            renderDialogues();
            return {
                completed,
                samePlayer:preservedDuringRefresh,
                updatedLabel:currentPlayer.getAttribute('aria-label'),
                stoppedWhenLeavingPage:originalPlayer.paused,
                activeSource:document.querySelector('#dialogueList audio').getAttribute('src')
            };
        }""")
        assert result == {
            "completed": True,
            "samePlayer": True,
            "updatedLabel": "Oryginalne audio: Ignus po edycji",
            "stoppedWhenLeavingPage": True,
            "activeSource": "/api/media/generated/line-2",
        }
        browser.close()


def test_changing_dubbing_protection_does_not_reload_the_full_roster():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.rosterRefreshCalls = 0;
            window.dialogueRefreshCalls = 0;
            refreshSummary = async () => {};
            refreshPackageReadiness = async () => {};
            refreshCharacters = async () => { rosterRefreshCalls += 1; };
            refreshDialogues = async () => { dialogueRefreshCalls += 1; };
            showToast = () => {};
            window.api = async () => ({ ok:true });
            const input = document.createElement('input');
            input.checked = true;
            input.dataset.replaceOriginal = 'line-1';
            await changeOriginalProtection(input);
            return { rosterRefreshCalls, dialogueRefreshCalls };
        }""")
        assert result["rosterRefreshCalls"] == 0
        browser.close()


def test_speaker_selection_uses_returned_counts_without_reloading_roster():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.rosterRefreshCalls = 0;
            window.dialogueRefreshCalls = 0;
            ui.characters = [{ speaker_id:'ignus', speaker_name:'Ignus', character_selected:0 }];
            window.api = async () => ({
                selected:2,
                character_selection:{ ignus:{ character_selected:2, package_selected:2 } }
            });
            refreshCharacters = async () => { rosterRefreshCalls += 1; };
            refreshDialogues = async () => { dialogueRefreshCalls += 1; };
            renderSelectionCount = () => {};
            renderCharacters = () => {};
            renderCharacterSelectionButton = () => {};
            await updateSelection([], true, 'ignus', 'Zaznaczam dialogi…');
            return {
                rosterRefreshCalls,
                dialogueRefreshCalls,
                selected:ui.selected,
                characterSelected:ui.characters[0].character_selected
            };
        }""")
        assert result == {
            "rosterRefreshCalls": 0,
            "dialogueRefreshCalls": 1,
            "selected": 2,
            "characterSelected": 2,
        }
        browser.close()


def test_character_roster_renders_in_chunks_and_searches_the_full_roster():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            ui.characters = Array.from({ length: 250 }, (_, index) => ({
                speaker_id:`speaker-${String(index).padStart(3, '0')}`,
                speaker_name:`Speaker ${String(index).padStart(3, '0')}`,
                group_id:'companions', group_name:'Towarzysze', total:1,
                generated:0, approved:0, reference_review:{ status:'clean_dialogue' }
            }));
            ui.groupId = '';
            ui.characterSearch = '';
            ui.referenceReviewOnly = false;
            ui.characterListLimit = 0;
            renderCharacters();
            const initialCount = document.querySelectorAll('#characterList [data-speaker]').length;
            const firstRow = document.querySelector('#characterList [data-speaker]');
            const hasMoreButton = Boolean(document.querySelector('#showMoreCharacters'));
            const showMore = document.querySelector('#showMoreCharacters');
            showMore.focus();
            document.querySelector('#showMoreCharacters')?.click();
            const expandedCount = document.querySelectorAll('#characterList [data-speaker]').length;
            const keptExistingRow = document.querySelector('#characterList [data-speaker]') === firstRow;
            const keptKeyboardFocus = document.activeElement?.id === 'showMoreCharacters';
            document.querySelector('#showMoreCharacters')?.click();
            const secondExpandedCount = document.querySelectorAll('#characterList [data-speaker]').length;
            const uniqueRows = new Set(Array.from(document.querySelectorAll('#characterList [data-speaker]'), (row) => row.dataset.speaker)).size;
            const keptKeyboardFocusAfterSecondChunk = document.activeElement?.id === 'showMoreCharacters';
            ui.characterSearch = 'speaker-249';
            renderCharacters();
            return {
                initialCount,
                hasMoreButton,
                expandedCount,
                keptExistingRow,
                keptKeyboardFocus,
                secondExpandedCount,
                uniqueRows,
                keptKeyboardFocusAfterSecondChunk,
                searchMatches:document.querySelectorAll('#characterList [data-speaker]').length,
                searchResult:document.querySelector('#characterList [data-speaker]')?.dataset.speaker
            };
        }""")
        assert result == {
            "initialCount": 80,
            "hasMoreButton": True,
            "expandedCount": 160,
            "keptExistingRow": True,
            "keptKeyboardFocus": True,
            "secondExpandedCount": 240,
            "uniqueRows": 240,
            "keptKeyboardFocusAfterSecondChunk": True,
            "searchMatches": 1,
            "searchResult": "speaker-249",
        }
        browser.close()


def test_character_roster_shows_and_searches_polish_names_in_both_locales():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            ui.characters = [{
                speaker_id:'trans', speaker_name:'Trans', polish_name:'Istota Wiekuista',
                group_id:'companions', group_name:'Towarzysze', total:1,
                generated:0, approved:0, reference_review:{ status:'clean_dialogue' }
            }];
            ui.groupId = '';
            ui.characterSearch = '';
            ui.referenceReviewOnly = false;
            window.StudioI18n.setLocale('pl');
            renderCharacters();
            const polishName = document.querySelector('#characterList [data-speaker="trans"] .character-name')?.textContent;
            const modName = document.querySelector('#characterList [data-speaker="trans"] .character-localized-name')?.textContent;
            ui.characterSearch = 'istota';
            renderCharacters();
            const aliasSearchCount = document.querySelectorAll('#characterList [data-speaker]').length;
            window.StudioI18n.setLocale('en');
            const englishName = document.querySelector('#characterList [data-speaker="trans"] .character-name')?.textContent;
            const polishAlias = document.querySelector('#characterList [data-speaker="trans"] .character-localized-name')?.textContent;
            return { polishName, modName, aliasSearchCount, englishName, polishAlias };
        }""")
        assert result == {
            "polishName": "Istota Wiekuista",
            "modName": "Nazwa z moda: Trans",
            "aliasSearchCount": 1,
            "englishName": "Trans",
            "polishAlias": "Polish name: Istota Wiekuista",
        }
        browser.close()


def test_initial_interface_is_usable_while_character_roster_loads_in_background():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            ui.supportsGenerationRecovery = false;
            restoreActiveGeneration = async () => false;
            restoreActiveAudioVersionDeletion = async () => false;
            restoreActiveAudioVersionSelection = async () => false;
            restoreActiveHybridDubbing = async () => false;
            refreshRuntime = async () => {};
            refreshDialogues = async () => { document.querySelector('#dialogueList').innerHTML = '<article id="dialoguesReady">Gotowe</article>'; };
            refreshProjectVoiceQuality = async () => {};
            refreshSummary = async () => {};
            const renderRoster = renderCharacters;
            renderCharacters = () => {
                if (ui.characters.length) window.rosterRendered = true;
                renderRoster();
            };
            window.rosterLoadStarted = false;
            window.api = async (path) => {
                if (path !== '/api/characters/roster') throw new Error('Unexpected request: ' + path);
                window.rosterLoadStarted = true;
                return await new Promise((resolve) => {
                    window.releaseRoster = () => resolve({
                        characters: [{speaker_id:'dak',speaker_name:"Dak'kon",group_id:'companions',group_name:'Towarzysze',total:8,generated:0,approved:0,reference_review:{status:'missing',message:'Brak audio.'}}],
                        narrator_review: {status:'narrator_unassigned',message:'Brak próbki.'}
                    });
                });
            };
            window.initPromise = init();
        }""")
        page.wait_for_function("document.querySelector('#interfaceLoading').hidden && document.querySelector('#dialoguesReady') && window.rosterLoadStarted", timeout=5000)
        before_roster = page.evaluate("({loading:ui.charactersLoading,count:ui.characters.length,progress:document.querySelector('#interfaceLoadingCount').textContent})")
        assert before_roster["loading"] is True
        assert before_roster["count"] == 0
        page.evaluate("window.releaseRoster()")
        page.wait_for_function("window.rosterRendered && ui.characters.length === 1 && !ui.charactersLoading", timeout=5000)
        assert page.locator('#characterList [data-speaker="dak"]').count() == 1
        browser.close()


def test_failed_background_roster_load_can_be_retried():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            ui.characters = [];
            ui.charactersLoading = false;
            ui.characterLoadError = '<img src=x onerror=alert(1)> Błąd połączenia.';
            api = async (path) => {
                if (path !== '/api/characters/roster') throw new Error('Unexpected request: ' + path);
                return await new Promise((resolve) => {
                    window.finishRosterRetry = () => resolve({
                        characters: [{speaker_id:'dak',speaker_name:"Dak'kon",group_id:'companions',group_name:'Towarzysze',total:8,generated:0,approved:0,reference_review:{status:'missing',message:'Brak audio.'}}],
                        narrator_review: {status:'narrator_unassigned',message:'Brak próbki.'}
                    });
                });
            };
            refreshCharacters = async () => refreshCharactersData();
            renderCharacters();
        }""")
        assert page.locator('#characterList img').count() == 0
        assert page.locator('#characterList').get_by_text('<img src=x onerror=alert(1)> Błąd połączenia.').count() == 1
        page.locator('#retryCharacterRoster').click()
        page.wait_for_function("ui.charactersLoading && !ui.characterLoadError && document.querySelector('#characterList').textContent.includes('Wczytuję obsadę')", timeout=5000)
        page.evaluate("window.finishRosterRetry()")
        page.wait_for_function("ui.characters.length === 1 && !ui.charactersLoading && !ui.characterLoadError", timeout=5000)
        assert page.locator('#characterList [data-speaker="dak"]').count() == 1
        browser.close()
