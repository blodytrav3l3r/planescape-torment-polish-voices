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
            window.api = async (url) => {
                requests.push(url);
                return { total:0, completed:0, generated:0, approved:0, characters:0, to_review:0, selected:0 };
            };
            window.renderSummaryData = () => {};
            await refreshSummary();
            return requests;
        }""")
        assert result == ["/api/summary?include_model_counts=false"]
        browser.close()


def test_summary_rejects_null_response_with_clear_error():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            let renderCount = 0;
            window.api = async () => null;
            window.renderSummaryData = () => { renderCount += 1; };
            try {
                await refreshSummary();
                return { message: '', renderCount };
            } catch (error) {
                return { message: error.message, renderCount };
            }
        }""")
        browser.close()

    assert result == {"message": "Serwer nie zwrócił prawidłowego podsumowania projektu.", "renderCount": 0}


def test_summary_rejects_missing_core_counts():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            let renderCount = 0;
            window.api = async () => ({});
            window.renderSummaryData = () => { renderCount += 1; };
            try {
                await refreshSummary();
                return { message: '', renderCount };
            } catch (error) {
                return { message: error.message, renderCount };
            }
        }""")
        browser.close()

    assert result == {"message": "Serwer nie zwrócił prawidłowego podsumowania projektu.", "renderCount": 0}


def test_summary_rejects_invalid_core_count_values():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            let renderCount = 0;
            const validCounts = { completed:0, generated:0, approved:0, characters:0, to_review:0, selected:0 };
            const responses = [{ ...validCounts, total:-1 }, { ...validCounts, total:1.5 }];
            window.api = async () => responses.shift();
            window.renderSummaryData = () => { renderCount += 1; };
            const messages = [];
            for (let index = 0; index < 2; index += 1) {
                try { await refreshSummary(); messages.push(''); }
                catch (error) { messages.push(error.message); }
            }
            return { messages, renderCount };
        }""")
        browser.close()

    assert result == {
        "messages": [
            "Serwer nie zwrócił prawidłowego podsumowania projektu.",
            "Serwer nie zwrócił prawidłowego podsumowania projektu.",
        ],
        "renderCount": 0,
    }


def test_sigil_catalog_ignores_out_of_order_filter_response():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            const pending = [];
            window.api = (url, options = {}) => new Promise((resolve) => {
                pending.push({ url, options, resolve });
            });
            const older = loadSigilCatalog();
            const olderRequest = pending[0];
            byId('sigilCatalogCategory').value = 'companions';
            const newer = loadSigilCatalog();
            const newerRequest = pending[1];
            newerRequest.resolve({
                ready: true, items: [], characters: [], total: 2,
                summary: { total_strrefs: 2 },
            });
            await newer;
            olderRequest.resolve({
                ready: true, items: [], characters: [], total: 1,
                summary: { total_strrefs: 1 },
            });
            await older;
            return {
                displayedCount: byId('sigilCatalogPageLabel').textContent,
                summaryCount: byId('sigilCountAll').textContent,
                olderWasAborted: olderRequest.options.signal.aborted,
            };
        }""")
        assert "2 wpisów" in result["displayedCount"]
        assert result["summaryCount"] == "2"
        assert result["olderWasAborted"] is True
        browser.close()


def test_roster_and_voice_library_share_one_cancellable_loading_deadline():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            const originalSetTimeout = window.setTimeout;
            let triggerDeadline;
            window.setTimeout = (callback, delay, ...args) => {
                if (delay === 60000) {
                    triggerDeadline = () => callback(...args);
                    return 60000;
                }
                return originalSetTimeout(callback, delay, ...args);
            };
            const requests = [];
            ui.activeTab = 'voice-library';
            ui.profileSpeakerId = 'narrator';
            window.apiWithProgressStream = async (path, onProgress, options) => {
                requests.push({path, signal:options.signal});
                return {characters:[], narrator_review:{}};
            };
            window.api = (path, options = {}) => new Promise((resolve, reject) => {
                if (path === '/api/characters/localized-names') return resolve({names:{}});
                requests.push({path, signal:options.signal});
                options.signal.addEventListener('abort', () => reject(options.signal.reason), {once:true});
            });
            const refresh = refreshCharacters().then(
                () => ({error:'unexpected success'}),
                (error) => ({error:error.message}),
            );
            await new Promise((resolve) => originalSetTimeout(resolve, 0));
            triggerDeadline();
            const outcome = await refresh;
            window.setTimeout = originalSetTimeout;
            return {
                outcome,
                paths:requests.map((request) => request.path),
                allAborted:requests.every((request) => request.signal?.aborted),
                loadingOperations:ui.listLoadingOperations.length,
            };
        }""")
        browser.close()
    assert result["outcome"]["error"] == "Wczytywanie obsady i biblioteki głosów przekroczyło limit 60 s. Spróbuj ponownie."
    assert result["paths"] == [
        "/api/characters/roster/progress",
        "/api/characters",
        "/api/voices/narrator",
    ]
    assert result["allAborted"] is True
    assert result["loadingOperations"] == 0


def test_sigil_catalog_can_jump_to_a_valid_page_by_enter_or_button():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            const requests = [];
            window.api = async (url) => {
                requests.push(url);
                return {ready:true,items:[],characters:[],total:250,summary:{total_strrefs:250}};
            };
            ui.sigilCatalogLoaded = true;
            ui.sigilCatalogItems = [];
            ui.sigilCatalogCharacters = [];
            ui.sigilCatalogTotal = 250;
            ui.sigilCatalogPages = 5;
            ui.sigilCatalogPage = 0;
            ui.sigilCatalogSummary = {};
            byId('dialogueArea').hidden = false;
            byId('sigilCatalogView').hidden = false;
            renderSigilCatalog({ready:true,items:[],characters:[],total:250,summary:{total_strrefs:250}});
            const input = byId('sigilCatalogPageInput');
            input.value = '4';
            input.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
            await new Promise((resolve) => setTimeout(resolve,0));
            input.value = '2';
            byId('sigilCatalogPageGo').click();
            await new Promise((resolve) => setTimeout(resolve,0));
            return {
                offsets:requests.map((url) => new URL(url,'http://studio.local').searchParams.get('offset')),
                currentPage:ui.sigilCatalogPage,
                label:byId('sigilCatalogPageLabel').textContent,
                inputMax:input.max,
                inputValue:input.value,
            };
        }""")
        page.set_viewport_size({"width":320,"height":800})
        result["mobilePaginationFits"] = page.locator("nav[aria-label='Strony katalogu']").evaluate("nav => nav.scrollWidth <= nav.clientWidth")
        page.set_viewport_size({"width":1366,"height":900})
        result["desktopPaginationFits"] = page.locator("nav[aria-label='Strony katalogu']").evaluate("nav => nav.scrollWidth <= nav.clientWidth")
        browser.close()
    assert result == {
        "offsets":["150","50"],"currentPage":1,
        "label":"Strona 2 z 5 · 250 wpisów","inputMax":"5","inputValue":"2",
        "mobilePaginationFits":True,"desktopPaginationFits":True,
    }


def test_project_summary_distinguishes_questions_from_audio_files():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => renderSummaryData({
            total: 3, completed: 2, generated: 2, approved: 1, saved_polish_audio: 2,
            characters: 1, selected: 0, to_review: 1, silent: 0, group_stats: [], queued: 0,
        })""")
        assert page.locator("#progressText").inner_text() == "2 z 3 kwestii"
        assert page.locator("#savedAudioCount").inner_text() == "2"
        assert "kwestii zatwierdzonych" in page.locator(".progress-foot").inner_text()
        assert "kwestii z zapisanym audio" in page.locator(".progress-foot").inner_text()
        page.set_viewport_size({"width": 320, "height": 800})
        assert page.evaluate("""() => {
            const panel = document.querySelector('.progress-foot');
            return panel.scrollWidth <= panel.clientWidth;
        }""")
        page.evaluate("""async () => {
            ui.sigilCatalogItems = [];
            ui.sigilCatalogCharacters = [];
            ui.sigilCatalogSelectedRefs = [];
            ui.sigilCatalogSelectedLineIds = [];
            ui.sigilCatalogSelectedNamelessRefs = [];
            ui.sigilCatalogPages = 1;
            ui.sigilCatalogPage = 0;
            ui.sigilCatalogTotal = 0;
            renderSigilCatalog({ready:true,items:[],total:0,summary:{
                total_strrefs:3,project_line_count:4,project_active_audio_files:2,strrefs_with_project_polish_audio:2,
                all_generated_strrefs:2,all_approved_strrefs:1,all_project_lines:4,
                all_active_audio_files:2,all_approved_project_lines:1,
                all_source_strrefs:3,all_en_source_audio_files:12,all_en2_source_audio_files:7,
                player_response_strrefs:40,player_response_project_lines:8,
                player_response_text_strrefs:40,
                player_response_generated_strrefs:36,player_response_approved_strrefs:30,
                player_response_nameless_audio_files:37,player_response_nameless_approved_audio_files:31,
                player_response_en_source_audio_files:3,player_response_en2_source_audio_files:2,
                item_strrefs:1,item_description_strrefs:2,item_name_description_strrefs:0,
                item_generated_strrefs:1,item_approved_strrefs:1,
                examine_strrefs:324,examine_source_strrefs:322,examine_manual_delta:2,
                examine_en_source_audio_files:9,examine_en2_source_audio_files:0,
                character_help_strrefs:6,character_help_generated_strrefs:4,character_help_approved_strrefs:3,
            }});
        }""")
        assert page.locator("#sigilStatusAll").inner_text() == "Wyg. 2 · zaak. 1"
        assert page.locator('[data-sigil-category="all"]').get_attribute("data-audio-state") == "generated"
        assert page.locator("#sigilStatusPlayer").inner_text() == "Wyg. 36 · zaak. 30"
        assert page.evaluate("""() => Object.fromEntries(['all','player_response','item','item_description'].map((category) => [
            category, document.querySelector(`[data-sigil-category=\"${category}\"]`).dataset.audioState,
        ]))""") == {
            "all":"generated","player_response":"generated","item":"approved","item_description":"missing",
        }
        assert "zaakceptowane: 1" in page.locator('[data-sigil-category="all"]').get_attribute("aria-description")
        assert "EN/EN2-only: 12/7" in page.locator('[data-sigil-category="all"]').get_attribute("aria-description")
        assert "Źródło audio: EN 3 · EN2-only 2" in page.locator("#sigilCharacterList").inner_text()
        assert page.locator("#sigilCharacterList").evaluate("list => list.scrollWidth <= list.clientWidth")
        assert "aktywne pliki audio projektu" in page.locator("#sigilCatalogSummary").inner_text()
        assert "2 unikalnych STRREF-ów z audio" in page.locator("#sigilCatalogSummary").inner_text()
        assert page.locator("#sigilCountAll").inner_text() == "3"
        assert page.locator("#sigilCountExamine").inner_text() == "324"
        assert page.locator("#sigilCountCharacterHelp").inner_text() == "6"
        assert page.locator("#sigilStatusCharacterHelp").inner_text() == "Wyg. 4 · zaak. 3"
        assert "Przedmioty: 1 nazw + 2 opisów · — STRREF-ów łącznie" in page.locator("#sigilCatalogSummary").inner_text()
        page.evaluate("""() => renderSigilCatalog({ready:true,items:[],total:106953,summary:{
            total_strrefs:106953,game_tlk_entries:106854,en2_only_strrefs:99,
        }})""")
        assert page.locator("#sigilCountAll").inner_text() == "106 953"
        assert page.locator("#sigilCountEn2Only").inner_text() == "99"
        assert page.locator("#sigilCountExamine").inner_text() == "0"
        assert "Przedmioty: 0 nazw + 0 opisów · — STRREF-ów łącznie" in page.locator("#sigilCatalogSummary").inner_text()
        page.evaluate("""() => renderSigilCatalog({ready:true,items:[],total:3,summary:{
            total_strrefs:3,item_strrefs:1,item_description_strrefs:2,item_name_description_strrefs:3,
            examine_strrefs:324,examine_source_strrefs:322,examine_manual_delta:2,
            examine_en_source_audio_files:9,examine_en2_source_audio_files:0,
        }})""")
        assert page.locator("#sigilCountItemNames").inner_text() == "1"
        assert page.locator("#sigilCountItems").inner_text() == "2"
        assert "Przedmioty: 1 nazw + 2 opisów · 3 STRREF-ów łącznie" in page.locator("#sigilCatalogSummary").inner_text()
        assert page.locator("#sigilStatusExamine").inner_text() == "Wyg. 0 · zaak. 0"
        assert "EN/EN2-only: 9/0" in page.locator('[data-sigil-category="examine"]').get_attribute("aria-description")
        assert page.evaluate("""() => {
            const category = document.querySelector('[data-sigil-category="examine"]');
            return category.scrollWidth <= category.clientWidth;
        }""")
        examineDescription = page.locator('[data-sigil-category="examine"]').get_attribute("aria-description")
        assert "Baza katalogu: 322 STRREF-ów" in examineDescription
        assert "EN/EN2-only: 9/0" in examineDescription
        assert "Ręczna zmiana netto: +2" in examineDescription
        assert "Stan audio: Brak polskiego audio" in examineDescription
        page.evaluate("""() => renderSigilCatalog({ready:true,items:[],total:0,summary:{
            player_response_strrefs:40,player_response_text_strrefs:30,
            player_response_generated_strrefs:30,player_response_approved_strrefs:30,
        }})""")
        assert page.locator('[data-sigil-category="player_response"]').get_attribute("data-audio-state") == "approved"
        namelessRow = page.locator("#sigilCharacterList [data-sigil-player-responses]").inner_text()
        assert "Odpowiedzi z tekstem: 30 STRREF" in namelessRow
        assert "Źródłowe STRREF-y: 40" in namelessRow
        browser.close()


def test_package_readiness_shows_sigil_catalog_audio_counts():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""async () => {
            byId('packageAudioSource').value = 'active';
            byId('packageIncludeWeiduExe').checked = false;
            byId('packageScope').value = 'full';
            api = async () => ({
                ready:true,included:12,silent:1,excluded:2,protected_originals:0,
                dialogue_unique_strrefs:12,dialogue_project_lines:15,
                nameless_total:5,nameless_included:5,nameless_missing_audio:0,
                revoiced_included:4,revoiced_read_aloud:1,
                sigil_catalog_included:3,sigil_catalog_read_aloud:2,
                sigil_catalog_read_aloud_candidates:5,sigil_catalog_read_aloud_missing:3,
                read_aloud_categories:[
                    {category:'journal',candidates:2,ready:1},
                    {category:'quest',candidates:1,ready:0},
                    {category:'examine',candidates:1,ready:1},
                    {category:'biography',candidates:0,ready:0},
                    {category:'bestiary',candidates:0,ready:0},
                    {category:'character_help',candidates:0,ready:0},
                    {category:'item',candidates:2,ready:0},
                    {category:'spell',candidates:0,ready:0},
                ],
                missing_audio:0,missing_audio_strrefs:[],blockers:[],
                warnings:[{code:'missing_text',message:'Wpisy bez tekstu będą pominięte',count:31,strrefs:Array.from({length:31},(_,index)=>index+1)}],
            });
            await refreshPackageReadiness();
        }""")
        text = page.locator("#packageReadiness").inner_text()
        assert "Dialogi: 12 unikalnych STRREF-ów / 15 kwestii projektu" in text
        assert "Bezimienny: 5/5 odpowiedzi" in text
        assert "teksty EN2: 4" in text
        assert "próbki katalogu Sigil: 3" in text
        assert "zaakceptowany odczyt: 2/5; bez akceptacji: 3" in text
        assert "kandydaci do odczytu Sigil: 5" in text
        assert "zatwierdzone nagrania odczytu EN2 + Sigil: 3" in text
        assert "W katalogu Sigil nie ma zaakceptowanego odczytu dla 3 wpisów." in text
        warning = page.locator("#packageReadinessWarnings")
        assert warning.evaluate("element => element.hidden") is False
        assert "Pokaż wszystkie STRREF-y (31)" in warning.inner_text()
        assert "31" in warning.locator("details p").inner_text()
        assert page.locator("#packageRuntimeProgressText").inner_text() == "3 / 6 · 50%"
        assert page.locator("#packageRuntimeProgress").get_attribute("aria-valuenow") == "3"
        assert page.locator("#packageRuntimeProgress").get_attribute("aria-valuemax") == "6"
        categories = page.locator("#packageRuntimeCategories").inner_text()
        assert "Dziennik" in categories and "1 / 2" in categories
        assert "Zadania" in categories and "0 / 1" in categories
        assert "Oględziny" in categories and "1 / 1" in categories
        assert "Opisy przedmiotów" in categories and "0 / 2" in categories
        assert "Zaklęcia" in categories and "0 / 0" in categories
        journalProgress = page.locator("#packageRuntimeCategories .package-runtime-category").first.locator("[role=progressbar]")
        assert journalProgress.get_attribute("aria-valuenow") == "1"
        assert journalProgress.get_attribute("aria-valuemax") == "2"
        emptyProgress = page.locator("#packageRuntimeCategories .package-runtime-category").last.locator(".package-runtime-category-progress")
        assert emptyProgress.get_attribute("aria-hidden") == "true"
        assert emptyProgress.get_attribute("role") is None
        page.evaluate("""async () => {
            api = async () => ({ready:true,included:0,silent:0,excluded:0,protected_originals:0,
              dialogue_unique_strrefs:0,dialogue_project_lines:0,nameless_total:0,nameless_included:0,
              revoiced_included:0,revoiced_read_aloud:0,sigil_catalog_included:2870,
              sigil_catalog_read_aloud:2870,sigil_catalog_read_aloud_candidates:2873,
              sigil_catalog_read_aloud_missing:3,
              read_aloud_categories:[{category:'journal',candidates:2873,ready:2870}],
              missing_audio:0,missing_audio_strrefs:[],blockers:[],warnings:[]});
            await refreshPackageReadiness();
        }""")
        assert page.locator("#packageRuntimeProgressText").inner_text() == "2870 / 2873 · 99.9%"
        page.evaluate("""async () => {
            api = async () => ({ready:false,included:12,silent:1,excluded:2,
              dialogue_unique_strrefs:12,dialogue_project_lines:15,nameless_total:5,
                  nameless_included:5,nameless_missing_audio:0,revoiced_included:0,
                  revoiced_read_aloud:0,sigil_catalog_included:0,sigil_catalog_read_aloud:0,
                  sigil_catalog_read_aloud_candidates:0,sigil_catalog_read_aloud_missing:0,
                  missing_audio:0,missing_audio_strrefs:[],blockers:[]});
            await refreshPackageReadiness();
        }""")
        failureText = page.locator("#packageReadiness").inner_text()
        assert "brak audio: 0 dialogów + 0 Bezimiennego" in failureText
        assert "brak audio: 3 dialogów" not in failureText
        assert page.locator("#packageRuntimeProgressText").inner_text() == "0 / 0 · 0%"
        assert page.locator("#packageRuntimeProgress").get_attribute("aria-hidden") == "true"
        assert page.locator("#packageRuntimeProgress").get_attribute("role") is None
        browser.close()


def test_sigil_character_rows_use_category_audio_colors():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        states = page.evaluate("""() => {
            const characters = [
                {speaker_id:'approved',speaker_name:'Approved',total:4,generated:4,approved:4},
                {speaker_id:'complete',speaker_name:'Complete',total:4,generated:4,approved:2},
                {speaker_id:'partial',speaker_name:'Partial',total:4,generated:2,approved:0},
                {speaker_id:'missing',speaker_name:'Missing',total:4,generated:0,approved:0},
            ];
            byId('sigilCharacterList').innerHTML = characters.map(renderSigilCharacterRow).join('');
            return [...byId('sigilCharacterList').querySelectorAll('.sigil-character-row')].map((row) => ({
                state:row.dataset.audioState,
                borderLeftColor:getComputedStyle(row).borderLeftColor,
            }));
        }""")
        assert states == [
            {"state":"approved","borderLeftColor":"rgb(121, 189, 131)"},
            {"state":"generated_complete","borderLeftColor":"rgb(164, 138, 188)"},
            {"state":"generated_partial","borderLeftColor":"rgb(84, 181, 165)"},
            {"state":"missing","borderLeftColor":"rgb(83, 98, 87)"},
        ]
        browser.close()


def test_sigil_v2_package_scope_hides_dialogue_only_choices():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            byId('packageScope').value = 'sigil';
            setPackageSectionsForScope('sigil');
            updatePackageReleaseControls(true);
        }""")
        assert page.locator('#packageScope option[value="sigil"]').count() == 1
        assert page.locator("#packageAudioSource").is_disabled()
        assert page.locator("#packageNamelessPreview").is_disabled()
        assert page.locator("#packageGameStrrefToggle").is_disabled()
        assert "Buduj mod Sigil V2" in page.locator("#buildPackageButton").inner_text()
        assert "Osobny mod zawiera" in page.locator("#packageReleaseTypeHint").inner_text()
        browser.close()


def test_custom_package_scope_tracks_selected_sections_and_nameless_readiness():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            byId('packageScope').value = 'custom';
            byId('packageSections').querySelectorAll('[data-package-section]').forEach((input) => {
                input.checked = ['characters', 'nameless'].includes(input.dataset.packageSection);
            });
            let readinessPath = '';
            api = async (path) => {
                readinessPath = path;
                return {
                    ready:true,included:5,silent:0,excluded:0,protected_originals:0,
                    dialogue_unique_strrefs:2,dialogue_project_lines:2,
                    nameless_total:3,nameless_included:3,nameless_missing_audio:0,
                    revoiced_included:0,revoiced_read_aloud:0,
                    sigil_catalog_included:0,sigil_catalog_read_aloud:0,
                    sigil_catalog_read_aloud_candidates:0,sigil_catalog_read_aloud_missing:0,
                    read_aloud_categories:[],missing_audio:0,missing_audio_strrefs:[],blockers:[],warnings:[],
                };
            };
            await refreshPackageReadiness();
            updatePackageReleaseControls(true);
            return {readinessPath, sections:selectedPackageSections(), previewDisabled:byId('packageNamelessPreview').disabled};
        }""")
        assert result["sections"] == ["characters", "nameless"]
        assert "package_scope=custom" in result["readinessPath"]
        assert "package_sections=characters%2Cnameless" in result["readinessPath"]
        assert result["previewDisabled"] is False
        assert "Odpowiedzi Bezimiennego" in page.locator("#packageReadinessTiles").inner_text()
        assert "Paczka zawiera wybrane sekcje: dialogi postaci, odpowiedzi Bezimiennego" in page.locator("#packageReleaseTypeHint").inner_text()
        browser.close()


def test_mod_build_uses_scope_and_sigil_category_tiles():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        scope_tiles = page.locator("#packageScopeTiles [data-package-scope]")
        assert scope_tiles.count() == 4
        assert page.locator('#packageScopeTiles [data-package-scope="sigil"]').inner_text().find("Sigil V2") >= 0
        assert page.locator("#packageReadinessTiles").count() == 1
        page.evaluate("""async () => {
            api = async () => ({ready:true,included:1,protected_originals:0,blockers:[],
              read_aloud_categories:[],sigil_catalog_read_aloud:0,
              sigil_catalog_read_aloud_candidates:0,sigil_catalog_read_aloud_missing:0});
            await refreshPackageReadiness();
        }""")
        assert page.locator("#packageRuntimeCategories .package-runtime-category").count() == 8
        page.evaluate("document.querySelector('#packageScopeTiles [data-package-scope=\\\"sigil\\\"]').click()")
        assert page.locator("#packageScope").input_value() == "sigil"
        assert page.locator('#packageScopeTiles [data-package-scope="sigil"]').get_attribute("aria-pressed") == "true"
        page.evaluate("byId('modBuildView').hidden = false")
        for width in (1341, 390):
            page.set_viewport_size({"width": width, "height": 900})
            dimensions = page.evaluate("""() => [...document.querySelectorAll('.package-scope-tiles,.package-readiness-tiles,.package-runtime-progress-summary,.package-runtime-categories')]
              .map((grid) => [grid.className,grid.scrollWidth,grid.clientWidth])""")
            assert all(scroll <= client for _, scroll, client in dimensions), dimensions
        browser.close()


def test_sigil_catalog_shows_active_category_and_character_scope():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            byId('sigilCatalogView').hidden = false;
            byId('sigilCatalogCategory').value = 'journal';
            updateUiState({sigilCatalogCategory:'journal',sigilCatalogSpeakerId:'dakkon',
              sigilCatalogCharacters:[{speaker_id:'dakkon',speaker_name:'Dakkon'}]});
            renderSigilCatalog({ready:true,items:[],total:0,summary:{}});
        }""")
        activeView = page.locator("#sigilCatalogActiveView")
        assert activeView.locator("strong").inner_text() == "Dziennik"
        assert "Dakkon" in activeView.inner_text()
        page.evaluate("""() => {
            byId('sigilCatalogCategory').value = 'quest';
            updateUiState({sigilCatalogCategory:'quest',sigilCatalogSpeakerId:''});
            renderSigilCatalog({ready:true,items:[],total:0,summary:{}});
        }""")
        assert activeView.locator("strong").inner_text() == "Zadania"
        assert "Dakkon" not in activeView.inner_text()
        for width in (1341, 390):
            page.set_viewport_size({"width": width, "height": 900})
            dimensions = activeView.evaluate("element => [element.scrollWidth, element.clientWidth]")
            assert dimensions[0] <= dimensions[1], dimensions
        browser.close()


def test_sigil_catalog_labels_and_shows_ui_menu_character_help_context():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            byId('dialogueArea').hidden = false;
            byId('sigilCatalogView').hidden = false;
            ui.sigilCatalogItems = [{
            strref:18489,categories:['character_help'],english_game_text:'Strength help',
            project_language_game_text:'Opis siły',sources:{en:[],en2:[]},contexts:{
                character_help:[{kind:'ability',index:1,field:'desc',source:'UI.MENU'}],
                },sigil_can_generate:true,sigil_polish_text:'Opis siły',
            }];
            renderSigilCatalog({ready:true,total:1,summary:{
                total_strrefs:1,character_help_strrefs:1,ui_menu_character_help_strrefs:1,
                runtime_catalog_imported:false,
            },items:ui.sigilCatalogItems});
        }""")
        page.locator("#sigilCatalogList .sigil-source-details summary").click()
        text = page.locator("#sigilCatalogList").inner_text()
        assert "Umiejętności i cechy" in text
        assert "Cecha 1 · opis (UI.MENU)" in text
        assert "audio możesz zarządzać w panelu katalogowym poniżej" in text
        assert "UI.MENU · cechy: 1 · biegłości i umiejętności: brak eksportu runtime · lista niepełna" in page.locator("#sigilStatusCharacterHelp").inner_text()
        assert page.locator('[data-sigil-content-generate="18489"]').is_enabled()
        assert page.locator('[data-sigil-content-text="18489"]').input_value() == "Opis siły"
        browser.close()


def test_background_roster_load_does_not_open_blocking_list_popup():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            let finishRoster;
            window.api = () => new Promise((resolve) => { finishRoster = resolve; });
            window.apiWithProgressStream = () => new Promise((resolve) => { finishRoster = resolve; });
            const loading = refreshCharacters(undefined, {silent:true});
            await new Promise((resolve) => window.setTimeout(resolve, 240));
            const popupVisible = !byId('listLoadingPopup').hidden;
            finishRoster({characters:[],narrator_review:[]});
            await loading;
            return popupVisible;
        }""")
        assert result is False
        browser.close()


def test_sigil_catalog_marks_sources_that_differ_from_game_tlk():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            const item = {
                strref:4129,categories:['item_description'],speakers:[],
                sources:{
                    en:[{text:'The game text.',resref:'ENLINE',audio:{exists:true}}],
                    en2:[{text:'Changed mod text.',resref:'EN2LINE',audio:{exists:true}}],
                    project_polish_line_ids:[],
                },
                source_game_text_match:{en:true,en2:false},en2_audio_ignored:true,
                source_match:'both_different',contexts:{},english_game_text:'The game text.',
                project_language_game_text:'Tekst gry.',managed_lines:[],
            };
            byId('sigilCatalogList').innerHTML = renderSigilCatalogItem(item);
            return byId('sigilCatalogList').textContent;
        }""")
        browser.close()
    assert "tekst zgodny z TLK EN" in result
    assert "audio pominięte · EN ma pierwszeństwo · tekst różni się od TLK EN" in result


def test_sigil_can_mount_the_shared_hybrid_browser_and_restore_it_to_its_tab():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            window.sigilHybridInitializations = 0;
            initializeHybridStudio = () => { sigilHybridInitializations += 1; return Promise.resolve(); };
            ui.activeTab = 'dialogues';
            ui.dialogueSource = 'sigil';
            const details = byId('sigilCatalogHybridBrowser');
            details.open = true;
            details.dispatchEvent(new Event('toggle'));
            const mountedInSigil = byId('hybridBrowserContent').parentElement.id;
            const initialized = sigilHybridInitializations;
            activateStudioView('hybrid-dubbing');
            const restoredToTab = byId('hybridBrowserContent').parentElement.id;
            details.open = false;
            details.dispatchEvent(new Event('toggle'));
            activateStudioView('dialogues');
            setDialogueSource('sigil');
            details.open = true;
            details.dispatchEvent(new Event('toggle'));
            const remountedInSigil = byId('hybridBrowserContent').parentElement.id;
            return {mountedInSigil,restoredToTab,remountedInSigil,initialized};
        }""")
        browser.close()
    assert result == {
        "mountedInSigil":"sigilCatalogHybridBrowserMount",
        "restoredToTab":"hybridBrowserHome",
        "remountedInSigil":"sigilCatalogHybridBrowserMount",
        "initialized":1,
    }


def test_sigil_can_mount_the_shared_en2_panel_and_restore_it_to_its_tab():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            window.sigilEn2Initializations = 0;
            loadRevoicedCoverage = () => { sigilEn2Initializations += 1; return Promise.resolve(); };
            ui.activeTab = 'dialogues';
            ui.dialogueSource = 'sigil';
            const details = byId('sigilCatalogEn2Browser');
            details.open = true;
            details.dispatchEvent(new Event('toggle'));
            const mountedInSigil = byId('revoicedCoverageView').parentElement.id;
            const visibleInSigil = !byId('revoicedCoverageView').hidden;
            activateStudioView('hybrid-dubbing');
            const restoredToTab = byId('revoicedCoverageView').parentElement.id;
            const hiddenOutsideScope = byId('revoicedCoverageView').hidden;
            return {mountedInSigil,visibleInSigil,restoredToTab,hiddenOutsideScope,initialized:sigilEn2Initializations};
        }""")
        browser.close()
    assert result == {
        "mountedInSigil":"sigilCatalogEn2BrowserMount",
        "visibleInSigil":True,
        "restoredToTab":"revoicedCoverageHome",
        "hiddenOutsideScope":True,
        "initialized":1,
    }


def test_sigil_sidebar_scrolls_as_one_panel_and_filters_characters_by_group():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            const sidebar = byId('rosterPanel');
            const list = byId('sigilCharacterList');
            sidebar.classList.add('sigil-mode');
            byId('sigilCatalogSidebar').hidden = false;
            byId('sigilCatalogCategory').value = 'key_npcs';
            ui.sigilCatalogCategory = 'key_npcs';
            ui.sigilCatalogCharacters = Array.from({length:480}, (_, index) => ({
                speaker_id:'speaker-' + index,
                speaker_name:'Speaker ' + index,
                group_id:index < 12 ? 'key_npcs' : 'side_npcs',
                group_name:index < 12 ? 'Ważni NPC' : 'NPC poboczni',
                total:1,
            }));
            renderSigilCharacters();
            const categoryRows = [...list.querySelectorAll('[data-sigil-speaker]')]
                .filter((button) => button.dataset.sigilSpeaker);
            const desktop = {
                overflowY:getComputedStyle(sidebar).overflowY,
                maxHeight:getComputedStyle(sidebar).maxHeight,
                scrollable:sidebar.scrollHeight > sidebar.clientHeight,
                filteredCount:categoryRows.length,
                filteredOnlyKeyNpcs:categoryRows.every((button) => ui.sigilCatalogCharacters
                    .find((character) => character.speaker_id === button.dataset.sigilSpeaker)?.group_id === 'key_npcs'),
            };
            sidebar.scrollTop = sidebar.scrollHeight;
            desktop.lastCharacterVisible = list.lastElementChild.getBoundingClientRect().bottom <= sidebar.getBoundingClientRect().bottom;
            return desktop;
        }""")
        page.set_viewport_size({"width":390,"height":800})
        mobile = page.evaluate("""() => ({
            overflowY:getComputedStyle(byId('rosterPanel')).overflowY,
            maxHeight:getComputedStyle(byId('rosterPanel')).maxHeight,
        })""")
        browser.close()
    assert result["overflowY"] == "auto"
    assert result["scrollable"] is True
    assert result["lastCharacterVisible"] is True
    assert result["filteredCount"] == 12
    assert result["filteredOnlyKeyNpcs"] is True
    assert mobile == {"overflowY":"visible","maxHeight":"none"}


def test_sigil_line_review_updates_shared_project_and_character_counts():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.set_viewport_size({"width":320,"height":800})
        page.evaluate("""() => {
            window.sigilReviewMetricRefreshes = 0;
            window.sigilReviewCatalogRequests = 0;
            scheduleProjectMetricsRefresh = () => { sigilReviewMetricRefreshes += 1; };
            ui.summary = {
                total:3, completed:1, generated:1, approved:0, saved_polish_audio:1,
                characters:1, selected:0, to_review:1, silent:0, queued:0,
                group_stats:[{id:'minor_npcs', approved:0, generated:1, to_review:1}],
            };
            renderSummaryData(ui.summary);
            ui.characters = [{speaker_id:'able',speaker_name:'Able',group_id:'minor_npcs',group_name:'NPC pomniejsi',total:3,generated:1,approved:0,to_review:1}];
            renderCharacters();
            ui.items = [];
            ui.sigilCatalogItems = [];
            ui.sigilCatalogSelectedRefs = [];
            ui.sigilCatalogSelectedLineIds = [];
            ui.sigilCatalogSelectedNamelessRefs = [];
            ui.sigilCatalogPages = 1;
            ui.sigilCatalogPage = 0;
            ui.sigilCatalogTotal = 1;
            byId('dialogueArea').hidden = false;
            byId('sigilCatalogView').hidden = false;
            byId('sigilCatalogList').innerHTML = '<details open>' + renderSigilManagedLine({
                id:'line-1',strref:4100,speaker_id:'able',speaker_name:'Able',status:'generated',
                reviewable_audio:true,sigil_action_eligible:true,generated_audio_url:'/line.wav',
                polish_text:'Test',voice_segments:[],
            },4100) + '</details>';
            api = async (path) => {
                if (path === '/api/review/line-1') return {
                    approved:true,status:'approved',speaker_id:'able',
                    summary_delta:{approved:1,generated:0,completed:0,to_review:-1,group_id:'minor_npcs'},
                    audio_counts:{approved:1,generated:1,to_review:0},
                };
                if (path.startsWith('/api/sigil/catalog?')) { sigilReviewCatalogRequests += 1; throw new Error('Catalog refresh failed'); }
                throw new Error('Unexpected request: ' + path);
            };
        }""")
        page.locator("[data-sigil-review-line]").click()
        page.wait_for_function("ui.summary.approved === 1 && ui.characters[0].approved === 1")
        page.wait_for_function("sigilReviewMetricRefreshes === 1")
        assert page.evaluate("sigilReviewCatalogRequests") == 0
        assert page.locator("#progressText").inner_text() == "1 z 3 kwestii"
        assert page.evaluate("ui.characters[0].approved") == 1
        review_button = page.locator("[data-sigil-review-line]")
        assert review_button.is_enabled()
        assert review_button.get_attribute("data-approved") == "true"
        page.evaluate("""() => {
            window.dialogueRefreshCalls = 0;
            refreshDialogues = async () => { window.dialogueRefreshCalls += 1; };
            ui.dialogueSource = 'revoiced';
            setDialogueSource('dialogues');
        }""")
        page.wait_for_function("window.dialogueRefreshCalls === 1")
        browser.close()


def test_sigil_protected_original_dubbing_hides_approval_and_package_override_actions():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            const html = renderSigilManagedLine({
                id:'protected-line',strref:4120,speaker_id:'annnah',speaker_name:'Annah',status:'generated',
                reviewable_audio:true,sigil_action_eligible:true,dubbing_protected:true,
                generated_audio_url:'/protected.wav',polish_text:'Tekst',voice_segments:[],
            },4120);
            const card = document.createElement('div');
            card.innerHTML = html;
            return {
                hasApproval:Boolean(card.querySelector('[data-sigil-review-line]')),
                hasPackageOverride:Boolean(card.querySelector('[data-sigil-exclude-line]')),
                canGenerate:!card.querySelector('[data-sigil-generate-line]').disabled,
            };
        }""")
        browser.close()
    assert result == {"hasApproval":False,"hasPackageOverride":False,"canGenerate":True}


def test_sigil_project_line_exposes_dialogue_audio_management_controls():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            ui.engineId = 'voxcpm2';
            const html = renderSigilManagedLine({
                id:'parity-line',strref:4121,speaker_id:'annah',speaker_name:'Annah',status:'generated',
                reviewable_audio:true,sigil_action_eligible:true,generated_audio_url:'/line.wav',
                polish_text:'Tekst próbny',inline_voice_markup_supported:true,
                voice_segments:[{segment_index:0,role:'character',speaker_id:'annah',speaker_name:'Annah',
                    text:'Tekst próbny',acting_direction_supported:true,
                    acting_direction:{intent:'neutral',delivery:'neutral',custom_instruction:''}}],
                original_dubbing:'DUB_PARITY',dubbing_protected:false,
                hybrid_dubbing:{state:'needs_review',transcript:'Tekst próbny',duration:2,
                    segments:[{text:'Tekst próbny',source:'game',role:'character',start:0,end:1}]},
            },4121);
            const card = document.createElement('div');
            card.innerHTML = html;
            const selectors = [
                '[data-sigil-save-line]', '[data-sigil-generate-line]', '[data-sigil-review-line]',
                '[data-sigil-voice-line]', '[data-sigil-exclude-line]', '[data-save-acting]',
                '[data-wrap-voice-style]', '[data-tts-preview]', '[data-audio-compare]',
                '[data-model-audio]', '[data-audio-candidate-details]', '[data-audio-quality]',
                '[data-replace-original]', '[data-open-hybrid-studio]', '[data-hybrid-save]',
            ];
            const transcribeCard = document.createElement('div');
            transcribeCard.innerHTML = renderSigilManagedLine({
                id:'unprocessed-line',strref:4122,speaker_name:'Annah',original_dubbing:'DUB_PARITY',
                hybrid_dubbing:{state:'unprocessed'},
            },4122);
            return {
                controls:Object.fromEntries(selectors.map((selector) => [selector, Boolean(card.querySelector(selector))])),
                hybridTranscribe:Boolean(transcribeCard.querySelector('[data-hybrid-transcribe]')),
            };
        }""")
        browser.close()
    assert all(result["controls"].values()), result
    assert result["hybridTranscribe"] is True, result


def test_sigil_voice_sample_assignment_refreshes_catalog_and_shared_counts():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.sigilVoiceAssignmentRequests = [];
            window.sigilVoiceAssignmentRefreshes = {roster:0,rosterSilent:false,summary:0,package:0,catalog:0};
            ui.items = [];
            ui.sigilCatalogItems = [{managed_lines:[{id:'sample-line',speaker_id:'able',speaker_name:'Able'}]}];
            byId('dialogueArea').hidden = false;
            byId('sigilCatalogView').hidden = false;
            ui.activeTab = 'dialogues';
            ui.dialogueSource = 'sigil';
            refreshCharacters = async (_progress, options = {}) => {
                sigilVoiceAssignmentRefreshes.roster += 1;
                sigilVoiceAssignmentRefreshes.rosterSilent = options.silent === true;
            };
            refreshSummary = async () => { sigilVoiceAssignmentRefreshes.summary += 1; };
            refreshPackageReadiness = async () => { sigilVoiceAssignmentRefreshes.package += 1; };
            loadSigilCatalog = async () => { sigilVoiceAssignmentRefreshes.catalog += 1; };
            api = async (path) => { sigilVoiceAssignmentRequests.push(path); return {}; };
            byId('sigilCatalogList').innerHTML = '<button data-sigil-voice-line="sample-line" data-sigil-speaker-id="able">Ustaw próbkę</button>';
        }""")
        page.locator("#sigilCatalogList [data-sigil-voice-line]").click()
        page.wait_for_function("sigilVoiceAssignmentRequests.length === 1")
        assert page.evaluate("sigilVoiceAssignmentRequests") == ["/api/voices/able/reference"]
        assert page.evaluate("sigilVoiceAssignmentRefreshes") == {"roster":1,"rosterSilent":True,"summary":1,"package":1,"catalog":1}
        browser.close()


def test_voice_settings_change_refreshes_shared_counts():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.voiceSettingsRefreshCalls = [];
            ui.voiceStepsChanged = false;
            activeVoiceProfile = () => ({speaker_id:'annah'});
            voiceControlsPayload = () => ({voice_mode:'controlled'});
            api = async (path) => {
                voiceSettingsRefreshCalls.push({kind:'save',path});
                return {voice_reference:{kind:'upload'},reference_audit:{status:'ok'},hifi_prompt_sample_id:null,pronunciation_enabled:true};
            };
            refreshAfterVoiceProfileChange = async () => { voiceSettingsRefreshCalls.push({kind:'refresh'}); };
            await saveVoiceSettings();
            return voiceSettingsRefreshCalls;
        }""")
        browser.close()
    assert result == [
        {"kind":"save","path":"/api/voices/annah/settings"},
        {"kind":"refresh"},
    ]


def test_project_metric_refresh_reloads_the_visible_sigil_catalog():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.metricRefreshCalls = {summary:0, package:0, catalog:0};
            refreshSummary = async () => { metricRefreshCalls.summary += 1; };
            refreshPackageReadiness = async () => { metricRefreshCalls.package += 1; };
            loadSigilCatalog = async () => { metricRefreshCalls.catalog += 1; };
            ui.activeTab = 'dialogues';
            ui.dialogueSource = 'sigil';
            byId('sigilCatalogView').hidden = false;
            scheduleProjectMetricsRefresh();
        }""")
        page.wait_for_function("metricRefreshCalls.summary === 1 && metricRefreshCalls.package === 1 && metricRefreshCalls.catalog === 1")
        page.evaluate("""() => {
            ui.dialogueSource = 'dialogues';
            scheduleProjectMetricsRefresh();
        }""")
        page.wait_for_function("metricRefreshCalls.summary === 2 && metricRefreshCalls.package === 2")
        assert page.evaluate("metricRefreshCalls.catalog") == 1
        browser.close()


def test_sigil_text_edit_refreshes_shared_counts():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.sharedCountRefreshes = {summary:0, roster:0};
            refreshSummary = async () => { window.sharedCountRefreshes.summary += 1; };
            refreshCharacters = async () => { window.sharedCountRefreshes.roster += 1; };
            ui.sigilCatalogItems = [];
            ui.sigilCatalogCharacters = [];
            ui.sigilCatalogSelectedRefs = [];
            ui.sigilCatalogSelectedLineIds = [];
            ui.sigilCatalogSelectedNamelessRefs = [];
            ui.sigilCatalogPages = 1;
            ui.sigilCatalogPage = 0;
            ui.sigilCatalogTotal = 1;
            byId('dialogueArea').hidden = false;
            byId('sigilCatalogView').hidden = false;
            byId('sigilCatalogList').innerHTML = '<details open>' + renderSigilManagedLine({
                id:'line-2',strref:4101,speaker_id:'able',speaker_name:'Able',status:'approved',
                reviewable_audio:true,sigil_action_eligible:true,generated_audio_url:'/line.wav',
                polish_text:'Przed korektą',voice_segments:[],
            },4101) + '</details>';
            const text = byId('sigilCatalogList').querySelector('[data-sigil-translation="line-2"]');
            text.value = 'Po korekcie';
            api = async (path) => {
                if (path === '/api/dialogues/line-2/translation') return {};
                if (path.startsWith('/api/sigil/catalog?')) return {ready:true,items:[],total:0,summary:{}};
                throw new Error('Unexpected request: ' + path);
            };
        }""")
        page.locator("[data-sigil-save-line]").click()
        page.wait_for_function("sharedCountRefreshes.summary === 1 && sharedCountRefreshes.roster === 1")
        browser.close()


def test_embedded_nameless_change_refreshes_catalog_counts_and_keeps_details_open():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            const list = byId('sigilCatalogList');
            list.innerHTML = '<details open data-sigil-nameless-strref="4400"><summary>Bezimienny</summary><div data-sigil-nameless-content></div></details>';
            window.embeddedResponseLoads = 0;
            window.catalogCountLoads = 0;
            loadSigilNamelessResponse = async () => { window.embeddedResponseLoads += 1; };
            loadSigilCatalog = async () => {
                window.catalogCountLoads += 1;
                list.innerHTML = '<details data-sigil-nameless-strref="4400"><summary>Bezimienny</summary><div data-sigil-nameless-content></div></details>';
            };
            await refreshNamelessSurface(list.querySelector('details'));
            const refreshed = list.querySelector('details[data-sigil-nameless-strref="4400"]');
            return {
                embeddedResponseLoads:window.embeddedResponseLoads,
                catalogCountLoads:window.catalogCountLoads,
                reopened:refreshed.open,
            };
        }""")
        browser.close()
    assert result == {"embeddedResponseLoads": 2, "catalogCountLoads": 1, "reopened": True}


def test_sigil_refresh_updates_open_audio_history():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""async () => {
            ui.sigilCatalogItems = [];
            ui.sigilCatalogCharacters = [];
            ui.sigilCatalogSelectedRefs = [];
            ui.sigilCatalogSelectedLineIds = [];
            ui.sigilCatalogSelectedNamelessRefs = [];
            ui.sigilCatalogPages = 1;
            ui.sigilCatalogPage = 0;
            ui.sigilCatalogTotal = 0;
            byId('sigilCatalogAudioHistory').open = true;
            window.sigilRefreshRequests = [];
            window.sigilHistoryLoads = 0;
            api = async (path) => {
                window.sigilRefreshRequests.push(path);
                if (path.startsWith('/api/sigil/catalog?')) return {ready:true,items:[],total:0,summary:{}};
                if (path.startsWith('/api/sigil/catalog/audio-history?')) return {
                    items:[{strref:4122,speaker_id:'narrator',text:'Nagranie ' + (++window.sigilHistoryLoads),active:true,approved_current:true,text_current:true,audio_url:'/sample.wav'}],
                    total:1,page:1,pages:1,
                };
                throw new Error('Unexpected request: ' + path);
            };
        }""")
        page.wait_for_function("document.querySelector('#sigilCatalogHistoryList').textContent.includes('Nagranie 1')")
        page.evaluate("window.sigilRefreshRequests = []")
        page.evaluate("loadSigilCatalog()")
        page.wait_for_function("document.querySelector('#sigilCatalogHistoryList').textContent.includes('Nagranie 2')")
        assert page.evaluate("sigilRefreshRequests.filter((path) => path.startsWith('/api/sigil/catalog/audio-history?')).length") == 1
        browser.close()


def test_sigil_manage_action_opens_options_without_leaving_catalog():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.set_viewport_size({"width":320,"height":800})
        result = page.evaluate("""() => {
            ui.dialogueSource = 'sigil';
            const item = {
                strref:4100, categories:['npc_dialogue'], project_polish_audio_line_ids:['line-1'],
                sources:{en:[],en2:[]}, managed_lines:[], speakers:[], contexts:{},
                english_game_text:'EN', project_language_game_text:'PL',
            };
            const list = byId('sigilCatalogList');
            list.innerHTML = renderSigilCatalogItem(item);
            const button = list.querySelector('[data-sigil-open-strref], [data-sigil-edit-strref]');
            button.click();
            return {
                source:ui.dialogueSource,
                optionsOpen:list.querySelector('.sigil-manage-details').open,
                label:button.textContent.trim(),
            };
        }""")
        browser.close()
    assert result == {
        "source":"sigil",
        "optionsOpen":True,
        "label":"Zarządzaj kwestią w Sigil",
    }


def test_sigil_can_restore_excluded_project_line_to_mod_package():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.sigilPackageActions = {requests:[],catalog:0,legacy:0,metrics:0};
            ui.dialogueSource = 'sigil';
            byId('sigilCatalogView').hidden = false;
            byId('sigilCatalogList').innerHTML = '<details open>' + renderSigilManagedLine({
                id:'line-excluded',strref:4101,speaker_id:'able',speaker_name:'Able',status:'approved',
                excluded:true,reviewable_audio:true,sigil_action_eligible:true,generated_audio_url:'/line.wav',
                polish_text:'Test',voice_segments:[],
            },4101) + '</details>';
            api = async (path, options) => {
                sigilPackageActions.requests.push({path,body:options?.body});
                return {};
            };
            refreshDialogues = async () => { sigilPackageActions.legacy += 1; };
            loadSigilCatalog = async () => { sigilPackageActions.catalog += 1; };
            scheduleProjectMetricsRefresh = () => { sigilPackageActions.metrics += 1; };
        }""")
        page.locator("[data-sigil-exclude-line]").click()
        page.wait_for_function("sigilPackageActions.requests.length === 1")
        result = page.evaluate("sigilPackageActions")
        browser.close()
    assert result["requests"] == [{
        "path":"/api/dialogues/line-excluded/translation",
        "body":"{\"excluded\":false}",
    }]
    assert result["catalog"] == 0
    assert result["legacy"] == 0
    assert result["metrics"] == 1


def test_dialogue_exclusion_refreshes_visible_panel_when_sigil_dom_is_stale():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.exclusionRefreshes = {dialogues:0,sigil:0};
            ui.dialogueSource = 'dialogues';
            byId('dialogueArea').hidden = false;
            byId('sigilCatalogView').hidden = true;
            byId('sigilCatalogList').innerHTML = '<section data-sigil-line="line-1"></section>';
            api = async () => ({});
            refreshDialogues = async () => { exclusionRefreshes.dialogues += 1; };
            loadSigilCatalog = async () => { exclusionRefreshes.sigil += 1; };
            scheduleProjectMetricsRefresh = () => {};
            await excludeTranslation('line-1', true);
            return exclusionRefreshes;
        }""")
        browser.close()
    assert result == {"dialogues":1,"sigil":0}


def test_sigil_bulk_nameless_approval_refreshes_nameless_panel_counts():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.namelessBulkRefreshes = {catalog:0,nameless:0};
            ui.sigilCatalogSelectedNamelessRefs = [4102,4103];
            byId('sigilCatalogApproveNamelessSelected').disabled = false;
            loadSigilCatalog = async () => { namelessBulkRefreshes.catalog += 1; };
            refreshNameless = async () => { namelessBulkRefreshes.nameless += 1; };
            api = async (path, options) => {
                if (path !== '/api/nameless/review' || options.method !== 'PUT') throw new Error('Unexpected request');
                return {updated:2,skipped:0};
            };
        }""")
        page.evaluate("byId('sigilCatalogApproveNamelessSelected').click()")
        page.wait_for_function("namelessBulkRefreshes.catalog === 1 && namelessBulkRefreshes.nameless === 1")
        browser.close()


def test_sigil_nameless_generation_completion_refreshes_nameless_panel():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.namelessCompletionRefreshes = {summary:0,roster:0,dialogues:0,package:0,catalog:0,nameless:0};
            ui.jobId = 'sigil-nameless-job';
            ui.dialogueSource = 'sigil';
            ui.activeTab = 'dialogues';
            api = async (path) => {
                if (path !== '/api/generation/sigil-nameless-job') throw new Error('Unexpected request: ' + path);
                return {state:'completed',total:1,completed:1,failed:0,errors:[],elapsed_seconds:1,eta_seconds:0,
                    total_text_tokens:0,completed_text_tokens:0,remaining_items:0,current:null,preparing_reference:null};
            };
            refreshGenerationLogRate = async () => {};
            refreshSummary = async () => { namelessCompletionRefreshes.summary += 1; };
            refreshCharacters = async () => { namelessCompletionRefreshes.roster += 1; };
            refreshDialogues = async () => { namelessCompletionRefreshes.dialogues += 1; };
            refreshPackageReadiness = async () => { namelessCompletionRefreshes.package += 1; };
            loadSigilCatalog = async () => { namelessCompletionRefreshes.catalog += 1; };
            refreshNameless = async () => { namelessCompletionRefreshes.nameless += 1; };
            saveActiveGenerationId = () => {};
            playGenerationCompletionSound = () => {};
            markAudioLibraryStale = () => {};
            await pollJob();
            return namelessCompletionRefreshes;
        }""")
        browser.close()
    assert result == {"summary":1,"roster":1,"dialogues":1,"package":1,"catalog":1,"nameless":1}


def test_active_audio_change_refreshes_sigil_and_shared_counts():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.activeAudioRefreshes = {summary:0,roster:0,package:0,catalog:0,dialogues:0};
            ui.dialogueSource = 'sigil';
            ui.audioLibraryItems = [{
                id:'line-audio',strref:4104,speaker_name:'Able',group_name:'NPC poboczni',format:'wav',
                active_file:'old.wav',size_bytes:4,approved:true,variants:[
                    {filename:'old.wav',format:'wav',size_bytes:4,active:true},
                    {filename:'new.mp3',format:'mp3',size_bytes:5,active:false},
                ],
            }];
            ui.audioLibrarySelected = new Set();
            ui.audioVersionSelected = new Map();
            ui.audioActiveSwitching = new Set();
            renderAudioLibraryRows(ui.audioLibraryItems);
            api = async () => ({active_file:'new.mp3',format:'mp3'});
            refreshSummary = async () => { activeAudioRefreshes.summary += 1; };
            refreshCharacters = async () => { activeAudioRefreshes.roster += 1; };
            refreshPackageReadiness = async () => { activeAudioRefreshes.package += 1; };
            loadSigilCatalog = async () => { activeAudioRefreshes.catalog += 1; };
            refreshDialogues = async () => { activeAudioRefreshes.dialogues += 1; };
        }""")
        page.evaluate("document.querySelector('[data-audio-set-active]').click()")
        page.wait_for_function("activeAudioRefreshes.summary === 1 && activeAudioRefreshes.roster === 1 && activeAudioRefreshes.package === 1 && activeAudioRefreshes.catalog === 1")
        result = page.evaluate("activeAudioRefreshes")
        browser.close()
    assert result == {"summary":1,"roster":1,"package":1,"catalog":1,"dialogues":0}


def test_active_audio_change_does_not_roll_back_when_count_refresh_fails():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            ui.dialogueSource = 'sigil';
            ui.audioLibraryItems = [{
                id:'line-audio',strref:4104,speaker_name:'Able',group_name:'NPC poboczni',format:'wav',
                active_file:'old.wav',size_bytes:4,approved:true,variants:[
                    {filename:'old.wav',format:'wav',size_bytes:4,active:true},
                    {filename:'new.mp3',format:'mp3',size_bytes:5,active:false},
                ],
            }];
            ui.audioLibrarySelected = new Set();
            ui.audioVersionSelected = new Map();
            ui.audioActiveSwitching = new Set();
            renderAudioLibraryRows(ui.audioLibraryItems);
            api = async () => ({active_file:'new.mp3',format:'mp3'});
            refreshSummary = async () => { throw new Error('Summary refresh failed'); };
            refreshCharacters = async () => {};
            refreshPackageReadiness = async () => {};
            loadSigilCatalog = async () => {};
        }""")
        page.evaluate("document.querySelector('[data-audio-set-active]').click()")
        page.wait_for_function("ui.audioLibraryItems[0].active_file === 'new.mp3' && ui.audioActiveSwitching.size === 0")
        active_file = page.evaluate("ui.audioLibraryItems[0].active_file")
        browser.close()
    assert active_file == "new.mp3"


def test_sigil_catalog_rebuild_refreshes_all_source_count_panels():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.sigilRebuildRefreshes = {catalog:0,summary:0,roster:0,dialogues:0,revoiced:0,revoicedForce:false,nameless:0};
            byId('sigilCatalogView').hidden = false;
            byId('sigilCatalogRebuild').disabled = false;
            api = async (path, options) => {
                if (path !== '/api/sigil/catalog/rebuild' || options.method !== 'POST') throw new Error('Unexpected request: ' + path);
                return {};
            };
            loadSigilCatalog = async () => { sigilRebuildRefreshes.catalog += 1; };
            refreshSummary = async () => { sigilRebuildRefreshes.summary += 1; };
            refreshCharacters = async () => { sigilRebuildRefreshes.roster += 1; };
            refreshDialogues = async () => { sigilRebuildRefreshes.dialogues += 1; };
            loadRevoicedCoverage = async (options = {}) => {
                sigilRebuildRefreshes.revoiced += 1;
                sigilRebuildRefreshes.revoicedForce = options.force === true;
            };
            refreshNameless = async () => { sigilRebuildRefreshes.nameless += 1; };
        }""")
        page.evaluate("byId('sigilCatalogRebuild').click()")
        page.wait_for_function("sigilRebuildRefreshes.catalog === 1 && sigilRebuildRefreshes.summary === 1 && sigilRebuildRefreshes.roster === 1 && sigilRebuildRefreshes.dialogues === 1 && sigilRebuildRefreshes.revoiced === 1 && sigilRebuildRefreshes.nameless === 1")
        result = page.evaluate("sigilRebuildRefreshes")
        browser.close()
    assert result == {"catalog":1,"summary":1,"roster":1,"dialogues":1,"revoiced":1,"revoicedForce":True,"nameless":1}


def test_switching_from_sigil_to_en2_forces_coverage_reload():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            window.en2CoverageRefresh = {calls:0,force:false};
            ui.dialogueSource = 'sigil';
            loadRevoicedCoverage = async (options = {}) => {
                en2CoverageRefresh.calls += 1;
                en2CoverageRefresh.force = options.force === true;
            };
            setDialogueSource('revoiced');
            return en2CoverageRefresh;
        }""")
        browser.close()
    assert result == {"calls":1,"force":True}


def test_revoiced_audio_approval_refreshes_shared_counts_and_visible_catalog():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.approvalRefreshes = {summary:0,roster:0,dialogues:0,package:0,nameless:0,revoiced:0,sigil:0};
            ui.dialogueSource = 'sigil';
            api = async (path, options) => {
                if (!path.includes('/polish-audio/sample-1/approval') || options.method !== 'POST') throw new Error('Unexpected request');
                return {};
            };
            refreshSummary = async () => { approvalRefreshes.summary += 1; };
            refreshCharacters = async () => { approvalRefreshes.roster += 1; };
            refreshDialogues = async () => { approvalRefreshes.dialogues += 1; };
            refreshPackageReadiness = async () => { approvalRefreshes.package += 1; };
            refreshNameless = async () => { approvalRefreshes.nameless += 1; };
            loadRevoicedCoverage = async (options = {}) => {
                if (options.force === true) approvalRefreshes.revoiced += 1;
            };
            loadSigilCatalog = async () => { approvalRefreshes.sigil += 1; };
            await setRevoicedPolishAudioApproval(2873, 'sample-1', true);
            return approvalRefreshes;
        }""")
        browser.close()
    assert result == {"summary":1,"roster":1,"dialogues":1,"package":1,"nameless":1,"revoiced":1,"sigil":1}


def test_revoiced_approval_reports_refresh_failure_after_saved_change():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            let requestSaved = false;
            window.approvalToasts = [];
            ui.dialogueSource = 'dialogues';
            api = async () => { requestSaved = true; return {}; };
            showToast = (message, isError = false) => approvalToasts.push({message,isError});
            refreshSummary = async () => { throw new Error('summary offline'); };
            refreshCharacters = async () => {};
            refreshDialogues = async () => {};
            refreshPackageReadiness = async () => {};
            refreshNameless = async () => {};
            loadRevoicedCoverage = async () => {};
            await setRevoicedPolishAudioApproval(2873, 'sample-1', true);
            return {requestSaved,toast:approvalToasts[0]};
        }""")
        browser.close()
    assert result["requestSaved"] is True
    assert result["toast"]["isError"] is True
    assert "została zapisana" in result["toast"]["message"]
    assert "summary offline" in result["toast"]["message"]


def test_sigil_catalog_sample_actions_refresh_shared_counts_and_open_history():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.sigilSampleRefreshes = {summary:0,roster:0,dialogues:0,nameless:0,package:0,catalog:0,history:0};
            ui.dialogueSource = 'sigil';
            byId('sigilCatalogAudioHistory').open = true;
            await new Promise((resolve) => setTimeout(resolve, 0));
            sigilSampleRefreshes.history = 0;
            byId('sigilCatalogList').innerHTML = '<button data-sigil-content-approval="130" data-sample-id="sample-1" data-approved="false">Zatwierdź</button>';
            api = async (path, options) => {
                if (path !== '/api/sigil/catalog/130/polish-audio/sample-1/approval' || options.method !== 'POST') throw new Error('Unexpected request: ' + path);
                return {};
            };
            refreshSummary = async () => { sigilSampleRefreshes.summary += 1; };
            refreshCharacters = async () => { sigilSampleRefreshes.roster += 1; };
            refreshDialogues = async () => { sigilSampleRefreshes.dialogues += 1; };
            refreshNameless = async () => { sigilSampleRefreshes.nameless += 1; };
            refreshPackageReadiness = async () => { sigilSampleRefreshes.package += 1; };
            loadSigilCatalog = async () => { sigilSampleRefreshes.catalog += 1; };
            loadSigilCatalogAudioHistory = async () => { sigilSampleRefreshes.history += 1; };
            byId('sigilCatalogList').querySelector('button').click();
            await new Promise((resolve) => setTimeout(resolve, 0));
            return sigilSampleRefreshes;
        }""")
        browser.close()
    assert result == {"summary":1,"roster":1,"dialogues":1,"nameless":1,"package":1,"catalog":1,"history":1}


def test_bulk_audio_approval_refreshes_package_readiness():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.bulkApprovalRefreshes = {summary:0,dialogues:0,roster:0,package:0};
            ui.reviewBulkInProgress = false;
            runWithProgress = async (_message, callback) => callback(() => {});
            api = async (path, options = {}) => {
                if (path === '/api/review/bulk' && options.method === 'POST') return {operation_id:'review-op-1'};
                if (path === '/api/review/bulk/review-op-1') return {
                    status:'completed',total:1,approved:1,skipped:0,failed:0,
                    result:{approved:1,skipped:0,failed:0},
                };
                throw new Error('Unexpected request: ' + path);
            };
            refreshSummary = async () => { bulkApprovalRefreshes.summary += 1; };
            refreshDialogues = async () => { bulkApprovalRefreshes.dialogues += 1; };
            refreshCharacters = async () => { bulkApprovalRefreshes.roster += 1; };
            refreshPackageReadiness = async () => { bulkApprovalRefreshes.package += 1; };
            await reviewBulk('ids', ['line-1'], 'test');
            return bulkApprovalRefreshes;
        }""")
        browser.close()
    assert result == {"summary":1,"dialogues":1,"roster":1,"package":1}


def test_sigil_bulk_approval_refreshes_catalog_after_shared_refresh_failure():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.sigilBulkApprovalFailure = {catalog:0,toasts:[]};
            ui.dialogueSource = 'sigil';
            ui.reviewBulkInProgress = false;
            runWithProgress = async (_message, callback) => callback(() => {});
            api = async (path, options = {}) => {
                if (path === '/api/review/bulk' && options.method === 'POST') return {operation_id:'review-op-2'};
                if (path === '/api/review/bulk/review-op-2') return {
                    status:'completed',total:1,approved:1,skipped:0,failed:0,
                    result:{approved:1,skipped:0,failed:0},
                };
                throw new Error('Unexpected request: ' + path);
            };
            showToast = (message, isError = false) => sigilBulkApprovalFailure.toasts.push({message,isError});
            refreshSummary = async () => { throw new Error('summary offline'); };
            refreshDialogues = async () => {};
            refreshCharacters = async () => {};
            refreshPackageReadiness = async () => {};
            loadSigilCatalog = async () => { sigilBulkApprovalFailure.catalog += 1; };
            await reviewBulk('ids', ['line-1'], 'test');
            return sigilBulkApprovalFailure;
        }""")
        browser.close()
    assert result["catalog"] == 1
    assert result["toasts"][-1]["isError"] is True
    assert "Zatwierdzono 1" in result["toasts"][-1]["message"]
    assert "summary offline" in result["toasts"][-1]["message"]


def test_long_list_loading_popup_shows_elapsed_time():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            let finishLoading;
            const pending = withListLoading('Wczytuję obsadę…', () => new Promise((resolve) => { finishLoading = resolve; }));
            await new Promise((resolve) => setTimeout(resolve, 1150));
            const visible = byId('listLoadingPopup').hidden === false;
            const details = byId('listLoadingDetails').textContent;
            finishLoading();
            await pending;
            return {visible,details};
        }""")
        browser.close()
    assert result["visible"] is True
    assert "1 s" in result["details"]


def test_sigil_variant_promotion_refreshes_project_counts_and_package_readiness():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.sigilVariantRefreshes = {summary:0,roster:0,package:0,catalog:0};
            ui.dialogueSource = 'sigil';
            window.confirm = () => true;
            byId('sigilCatalogList').innerHTML = '<section class="line-synthesis-tools" data-line-id="line-variant"><div data-audio-candidate-list></div><details data-audio-candidate-details><summary>Warianty</summary><div data-audio-candidate-list></div></details></section>';
            api = async (path, options = {}) => {
                if (path !== '/api/dialogues/line-variant/audio-candidates/candidate-1/promote' || options.method !== 'POST') throw new Error('Unexpected request: ' + path);
                return {};
            };
            refreshSummary = async () => { sigilVariantRefreshes.summary += 1; };
            refreshCharacters = async () => { sigilVariantRefreshes.roster += 1; };
            refreshPackageReadiness = async () => { sigilVariantRefreshes.package += 1; };
            loadSigilCatalog = async () => { sigilVariantRefreshes.catalog += 1; };
            const panel = byId('sigilCatalogList').querySelector('.line-synthesis-tools');
            renderAudioCandidates(panel, [{id:'candidate-1',audio_url:'/candidate.wav',options:{cfg_value:2}}]);
            panel.querySelector('[data-promote-audio-candidate]').click();
            await new Promise((resolve) => setTimeout(resolve, 0));
            return sigilVariantRefreshes;
        }""")
        browser.close()
    assert result == {"summary":1,"roster":1,"package":1,"catalog":1}


def test_sigil_hybrid_promotion_refreshes_shared_counts_and_package_readiness():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.sigilHybridRefreshes = {summary:0,roster:0,package:0,hybrid:0,catalog:0};
            byId('sigilCatalogList').innerHTML = '<button data-hybrid-promote="line-hybrid">Użyj jako aktywne nagranie</button>';
            api = async (path, options = {}) => {
                if (path !== '/api/game-dubbing/line-hybrid/promote' || options.method !== 'POST') throw new Error('Unexpected request: ' + path);
                return {};
            };
            refreshSummary = async () => { sigilHybridRefreshes.summary += 1; };
            refreshCharacters = async () => { sigilHybridRefreshes.roster += 1; };
            refreshPackageReadiness = async () => { sigilHybridRefreshes.package += 1; };
            refreshHybridLines = async () => { sigilHybridRefreshes.hybrid += 1; };
            loadSigilCatalog = async () => { sigilHybridRefreshes.catalog += 1; };
            const button = byId('sigilCatalogList').querySelector('[data-hybrid-promote]');
            await performHybridAction(button, '/api/game-dubbing/line-hybrid/promote');
            return sigilHybridRefreshes;
        }""")
        browser.close()
    assert result == {"summary":1,"roster":1,"package":1,"hybrid":1,"catalog":1}


def test_sigil_hybrid_dubbing_opens_the_matching_project_line():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            ui.dialogueSource = 'sigil';
            ui.items = [];
            ui.hybridLines = [];
            const line = {
                id:'sigil-hybrid-line',strref:4105,speaker_id:'able',speaker_name:'Able',
                original_dubbing:'ABLE01',original_dubbing_url:'/original.wav',polish_text:'Tekst po polsku',
                voice_segments:[],
            };
            ui.sigilCatalogItems = [{strref:4105,managed_lines:[line]}];
            byId('sigilCatalogView').hidden = false;
            byId('sigilCatalogList').innerHTML = '<article class="sigil-catalog-row"><details open class="sigil-manage-details">' + renderSigilManagedLine(line,4105) + '</details></article>';
            initializeHybridStudio = () => renderHybridDetail();
            byId('sigilCatalogList').querySelector('[data-open-hybrid-studio]').click();
            return {
                activeTab:ui.activeTab,
                search:ui.hybridSearch,
                detailLineId:ui.hybridDetailLineId,
                panelHidden:byId('hybridDetailPanel').hidden,
                heading:byId('hybridDetailHeading')?.textContent || '',
            };
        }""")
        browser.close()
    assert result == {
        "activeTab":"hybrid-dubbing",
        "search":"4105",
        "detailLineId":"sigil-hybrid-line",
        "panelHidden":False,
        "heading":"STRREF 4105 · Able",
    }


def test_sigil_catalog_can_preflight_and_enqueue_hybrid_work_from_selected_project_lines():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.sigilHybridRequests = [];
            ui.sigilCatalogSelectedRefs = [4105,4106];
            ui.sigilCatalogSelectedLineIds = ['sigil-hybrid-ready','sigil-hybrid-blocked'];
            ui.sigilCatalogSelectedNamelessRefs = [];
            ui.sigilCatalogItems = [];
            byId('sigilCatalogView').hidden = false;
            renderSigilCatalog({ready:true,items:[],total:2,summary:{},characters:[]});
            api = async (path, options = {}) => {
                const body = options.body ? JSON.parse(options.body) : null;
                if (path !== '/api/game-dubbing/queue' || options.method) window.sigilHybridRequests.push({path,body});
                if (path === '/api/game-dubbing/preflight') return {items:[
                    {line_id:'sigil-hybrid-ready',strref:4105,eligible:true},
                    {line_id:'sigil-hybrid-blocked',strref:4106,eligible:false,reason:'Brak polskiego dubbingu gry'},
                ]};
                if (path === '/api/game-dubbing/queue' && options.method === 'POST') return {accepted:true};
                if (path === '/api/game-dubbing/queue') return {active:null,jobs:[{
                    id:'hybrid-job-1',operation:'compose',state:'queued',message:'Oczekuje',completed:0,total:1,failed:0,skipped:0,percent:0,
                    items:[{strref:4105,state:'queued',message:'Oczekuje'}],
                }]};
                return {};
            };
        }""")
        page.locator("#sigilCatalogHybridTools > summary").click()
        page.locator("#sigilCatalogHybridComposeSelected").click()
        page.wait_for_function("window.sigilHybridRequests.some((request) => request.path === '/api/game-dubbing/preflight')")
        assert "1 gotowych · 1 pominiętych" in page.locator("#sigilCatalogHybridPreflight").inner_text()
        assert "STRREF 4106: Brak polskiego dubbingu gry" in page.locator("#sigilCatalogHybridPreflight").inner_text()
        page.locator("#sigilCatalogHybridPreflight [data-sigil-hybrid-preflight-confirm]").click()
        page.wait_for_function("window.sigilHybridRequests.some((request) => request.path === '/api/game-dubbing/queue' && request.body)")
        assert page.evaluate("window.sigilHybridRequests") == [
            {"path":"/api/game-dubbing/preflight","body":{"operation":"compose","line_ids":["sigil-hybrid-ready","sigil-hybrid-blocked"]}},
            {"path":"/api/game-dubbing/queue","body":{"operation":"compose","line_ids":["sigil-hybrid-ready"]}},
        ]
        assert "STRREF 4105" in page.locator("#sigilCatalogHybridQueueContent").inner_text()
        browser.close()


def test_sigil_catalog_hybrid_queue_exposes_cancel_and_retry_actions():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.set_viewport_size({"width":320,"height":800})
        page.evaluate("""() => {
            window.sigilHybridQueueRequests = [];
            byId('sigilCatalogView').hidden = false;
            api = async (path, options = {}) => {
                window.sigilHybridQueueRequests.push({path,method:options.method || 'GET',body:options.body ? JSON.parse(options.body) : null});
                if (path === '/api/game-dubbing/queue') return {active:{id:'hybrid-active',state:'running',operation:'compose'},jobs:[{
                    id:'hybrid-failed',operation:'compose',state:'failed',message:'Błąd',completed:0,total:1,failed:1,skipped:0,percent:0,
                    items:[{strref:4105,state:'failed',message:'Błąd syntezy'}],
                }]};
                return {accepted:true};
            };
        }""")
        page.locator("#sigilCatalogHybridTools > summary").click()
        assert page.locator("#sigilCatalogHybridTools").evaluate("element => element.scrollWidth <= element.clientWidth")
        page.locator("#sigilCatalogHybridTools [data-sigil-hybrid-cancel-queue]").click()
        page.locator("#sigilCatalogHybridTools [data-sigil-hybrid-retry]").click()
        requests = page.evaluate("window.sigilHybridQueueRequests")
        assert [request for request in requests if request["method"] == "POST"] == [
            {"path":"/api/game-dubbing/queue/hybrid-active/cancel","method":"POST","body":{"mode":"all"}},
            {"path":"/api/game-dubbing/queue/hybrid-failed/retry","method":"POST","body":{}},
        ]
        assert all(request["path"] == "/api/game-dubbing/queue" or request["method"] == "POST" for request in requests)
        assert sum(request["path"] == "/api/game-dubbing/queue" for request in requests) >= 3
        page.set_viewport_size({"width":1440,"height":900})
        assert page.locator("#sigilCatalogHybridTools").evaluate("element => element.scrollWidth <= element.clientWidth")
        browser.close()


def test_sigil_catalog_disables_hybrid_batches_above_the_queue_limit():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            byId('sigilCatalogView').hidden = false;
            ui.sigilCatalogSelectedLineIds = Array.from({length:251}, (_, index) => `line-${index}`);
            renderSigilCatalog({ready:true,items:[],total:251,summary:{},characters:[]});
            return {
                transcribeDisabled:byId('sigilCatalogHybridTranscribeSelected').disabled,
                composeDisabled:byId('sigilCatalogHybridComposeSelected').disabled,
                count:byId('sigilCatalogHybridSelectedCount').textContent,
                title:byId('sigilCatalogHybridComposeSelected').title,
            };
        }""")
        browser.close()
    assert result == {
        "transcribeDisabled":True,
        "composeDisabled":True,
        "count":"251 kwestii projektu · zmniejsz wybór do 250",
        "title":"Kolejka przyjmuje maksymalnie 250 kwestii w jednej partii.",
    }


def test_sigil_character_opens_voice_settings_in_catalog_workspace():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.set_viewport_size({"width":320,"height":800})
        result = page.evaluate("""() => {
            ui.activeTab = 'questions';
            ui.sigilCatalogCharacters = [{speaker_id:'annah',speaker_name:'Annah',group_id:'companions',group_name:'Towarzysze',total:1,en_source_audio_files:491,en2_source_audio_files:0}];
            ui.sigilCatalogSummary = {};
            renderSigilCharacters();
            ensureVoiceProfile = async () => ({});
            byId('sigilCharacterList').querySelector('[data-sigil-open-profile="annah"]').click();
            return {
                activeTab:ui.activeTab,
                profileSpeakerId:ui.profileSpeakerId,
                voiceSettingsVisible:!byId('voiceSettingsView').hidden,
                voiceSettingsInWorkspace:byId('voiceSettingsView').parentElement.id === 'sigilVoiceWorkspaceSlot',
                workspaceOpen:byId('sigilVoiceWorkspaceDialog').open,
                rowFits:byId('sigilCharacterList').querySelector('.sigil-character-entry').scrollWidth <= byId('sigilCharacterList').querySelector('.sigil-character-entry').clientWidth,
            };
        }""")
        page.set_viewport_size({"width":1440,"height":900})
        result["desktopRowFits"] = page.evaluate("""() => {
            const row = byId('sigilCharacterList').querySelector('.sigil-character-entry');
            return row.scrollWidth <= row.clientWidth;
        }""")
        browser.close()
    assert result == {"activeTab":"questions","profileSpeakerId":"annah","voiceSettingsVisible":True,"voiceSettingsInWorkspace":True,"workspaceOpen":True,"rowFits":True,"desktopRowFits":True}


def test_sigil_character_opens_its_samples_in_catalog_workspace():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.set_viewport_size({"width":320,"height":800})
        result = page.evaluate("""() => {
            ui.activeTab = 'questions';
            ui.sigilCatalogCharacters = [{speaker_id:'annah',speaker_name:'Annah',group_id:'companions',group_name:'Towarzysze',total:1}];
            ui.sigilCatalogSummary = {};
            ui.characters = [{speaker_id:'annah',speaker_name:'Annah',voice_samples:[]}];
            ui.voiceProfilesBySpeaker = {};
            renderSigilCharacters();
            ensureVoiceProfile = async () => ({});
            ensureVoiceLibraryData = async () => {};
            byId('sigilCharacterList').querySelector('[data-sigil-open-samples="annah"]').click();
            const row = byId('sigilCharacterList').querySelector('.sigil-character-entry');
            return {
                activeTab:ui.activeTab,
                profileSpeakerId:ui.profileSpeakerId,
                voiceLibraryVisible:!byId('voiceLibraryView').hidden,
                voiceLibraryInWorkspace:byId('voiceLibraryView').parentElement.id === 'sigilVoiceWorkspaceSlot',
                workspaceOpen:byId('sigilVoiceWorkspaceDialog').open,
                samplePanelVisible:!byId('voiceSampleLibrary').hidden,
                sampleTitle:byId('voiceSampleLibraryTitle').textContent,
                rowFits:row.scrollWidth <= row.clientWidth,
            };
        }""")
        page.set_viewport_size({"width":1440,"height":900})
        result["desktopRowFits"] = page.evaluate("""() => {
            const row = byId('sigilCharacterList').querySelector('.sigil-character-entry');
            return row.scrollWidth <= row.clientWidth;
        }""")
        browser.close()
    assert result == {
        "activeTab":"questions",
        "profileSpeakerId":"annah",
        "voiceLibraryVisible":True,
        "voiceLibraryInWorkspace":True,
        "workspaceOpen":True,
        "samplePanelVisible":True,
        "sampleTitle":"Próbki dla Annah",
        "rowFits":True,
        "desktopRowFits":True,
    }


def test_sigil_character_list_only_shows_characters_from_selected_category():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            ui.sigilCatalogCharacters = [
                {speaker_id:'annah',speaker_name:'Annah',group_id:'companions',group_name:'Towarzysze',total:7,project_line_count:491,generated_project_lines:490,approved_project_lines:489,en_source_audio_files:5,en2_source_audio_files:2},
                {speaker_id:'able',speaker_name:'Able',group_id:'side_npcs',group_name:'NPC poboczni',total:3,project_line_count:109,generated_project_lines:108,approved_project_lines:107},
                {speaker_id:'vhailor',speaker_name:'Vhailor',group_id:'key_npcs',group_name:'Ważni NPC',total:2,project_line_count:24,generated_project_lines:23,approved_project_lines:22},
            ];
            ui.sigilCatalogSummary = {};
            byId('sigilCatalogCategory').value = 'companions';
            renderSigilCharacters();
            return {
                rows:[...byId('sigilCharacterList').querySelectorAll('[data-sigil-speaker]:not(.sigil-character-all)')]
                    .map((row) => row.dataset.sigilSpeaker),
                allCount:byId('sigilCharacterList').querySelector('.sigil-character-all span').textContent,
                visibleNames:byId('sigilCharacterList').textContent,
            };
        }""")
        browser.close()
    assert result["rows"] == ["annah"]
    assert result["allCount"] == "1"
    assert "491" in result["visibleNames"]
    assert "Źródło audio: EN 5 · EN2-only 2" in result["visibleNames"]
    assert "Able" not in result["visibleNames"]
    assert "Vhailor" not in result["visibleNames"]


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
            api = async (path) => {
                if (!['/api/characters/roster', '/api/characters/roster/progress'].includes(path)) throw new Error('Unexpected request: ' + path);
                window.rosterLoadStarted = true;
                return await new Promise((resolve) => {
                    window.releaseRoster = () => resolve({
                        characters: [{speaker_id:'dak',speaker_name:"Dak'kon",group_id:'companions',group_name:'Towarzysze',total:8,generated:0,approved:0,reference_review:{status:'missing',message:'Brak audio.'}}],
                        narrator_review: {status:'narrator_unassigned',message:'Brak próbki.'}
                    });
                });
            };
            apiWithProgressStream = async (path, onProgress) => {
                onProgress?.(0, 'Wczytuję obsadę');
                return api(path.replace('/progress', ''));
            };
            window.initPromise = init();
        }""")
        try:
            page.wait_for_function("document.querySelector('#interfaceLoading').hidden && document.querySelector('#dialoguesReady') && window.rosterLoadStarted", timeout=5000)
        except playwright.TimeoutError:
            state = page.evaluate("""() => ({
                loading: document.querySelector('#interfaceLoading').hidden,
                dialoguesReady: Boolean(document.querySelector('#dialoguesReady')),
                rosterLoadStarted: window.rosterLoadStarted,
                rosterLoading: ui.charactersLoading,
                loadCount: document.querySelector('#interfaceLoadingCount').textContent,
                stage: document.querySelector('#interfaceLoadingStage').textContent,
                log: [...document.querySelectorAll('#interfaceLoadingLog li')].map((item) => ({state:item.dataset.state, name:item.querySelector('.interface-loading-log-name')?.textContent, error:item.querySelector('.interface-loading-log-error')?.textContent})),
            })""")
            raise AssertionError(f"Initial interface did not become usable: {state}")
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


def test_sigil_catalog_audio_history_opens_and_paginates():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.historyRequests = [];
            api = async (path) => {
                window.historyRequests.push(path);
                const params = new URLSearchParams(path.split('?')[1]);
                const pageNumber = Number(params.get('page'));
                return {
                    items: [{strref:4122,speaker_id:'narrator',text:'Opis wpisu',active:true,approved_current:true,text_current:true,audio_url:'/sample.wav'}],
                    total:51,page:pageNumber,page_size:50,pages:2,
                };
            };
        }""")
        page.locator("#sigilCatalogSourceButton").click()
        page.locator("#sigilCatalogAudioHistory summary").click()
        page.wait_for_function("document.querySelector('#sigilCatalogHistoryList').textContent.includes('Opis wpisu')")
        assert page.locator("#sigilCatalogHistoryList audio").count() == 1
        assert "AKTYWNA" in page.locator("#sigilCatalogHistoryList").inner_text()
        page.locator("#sigilCatalogHistoryNext").click()
        page.wait_for_function("document.querySelector('#sigilCatalogHistoryPage').textContent.includes('Strona 2')")
        assert page.evaluate("historyRequests.filter((path) => path.startsWith('/api/sigil/catalog/audio-history')).length") == 2
        browser.close()


def test_sigil_content_card_previews_the_current_tts_text_and_voice():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.set_viewport_size({"width":320,"height":800})
        result = page.evaluate("""() => {
            window.sigilTtsPreviewRequest = null;
            ui.characters = [{speaker_id:'annah',speaker_name:'Annah'}];
            const item = {
                strref:4123,categories:['item_description'],speakers:[],sources:{en:[],en2:[]},contexts:{},
                project_language_game_text:'Opis przedmiotu',sigil_can_generate:true,sigil_voice_route:'annah',
                sigil_polish_text:'Poprawiony tekst do syntezy',sigil_catalog_audio:[],managed_lines:[],
            };
            ui.sigilCatalogItems = [item];
            ui.sigilCatalogSelectedRefs = [];
            byId('sigilCatalogView').hidden = false;
            byId('sigilCatalogList').innerHTML = renderSigilCatalogItem(item);
            api = async (path, options) => {
                window.sigilTtsPreviewRequest = {path,body:JSON.parse(options.body)};
                return {speech_text:'Poprawiony tekst do syntezy z wymową'};
            };
            const card = byId('sigilCatalogList').querySelector('[data-sigil-content="4123"]');
            card.querySelector('[data-sigil-content-text="4123"]').value = 'Zmieniony tekst';
            card.querySelector('[data-sigil-content-voice="4123"]').value = 'annah';
            card.querySelector('[data-sigil-content-tts-preview="4123"]').click();
            const actions = card.querySelector('.sigil-managed-actions');
            return {actionsFit:actions.scrollWidth <= actions.clientWidth};
        }""")
        assert result == {"actionsFit":True}
        page.wait_for_function("window.sigilTtsPreviewRequest !== null && document.querySelector('[data-sigil-content-tts-preview-output=\"4123\"]').textContent.includes('z wymową')")
        assert page.evaluate("window.sigilTtsPreviewRequest") == {
            "path":"/api/pronunciation-preview",
            "body":{"text":"Zmieniony tekst","speaker_id":"annah"},
        }
        assert page.locator('[data-sigil-content-tts-preview-output="4123"]').is_visible()
        page.set_viewport_size({"width":1440,"height":900})
        assert page.evaluate("""() => {
            const actions = document.querySelector('[data-sigil-content="4123"] .sigil-managed-actions');
            return actions.scrollWidth <= actions.clientWidth;
        }""")
        browser.close()


def test_sigil_catalog_card_exposes_source_and_project_audio_quick_actions():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            const item = {
                strref:4124,categories:['npc_dialogue'],speakers:[{speaker_id:'annah',speaker_name:'Annah'}],
                sources:{
                    en:[{speaker_name:'Annah',resref:'ANNV001',audio_url:'/en.wav',audio:{exists:true}}],
                    en2:[{speaker_name:'Annah',resref:'ANNV001',audio_url:'/en2.wav',audio:{exists:true}}],
                },
                contexts:{},english_game_text:'English line',project_language_game_text:'Polska kwestia',
                managed_lines:[{
                    id:'line-4124',strref:4124,speaker_id:'annah',speaker_name:'Annah',status:'generated',
                    sigil_action_eligible:true,polish_text:'Polska kwestia',generated_audio_url:'/pl.wav',voice_segments:[],
                }],
            };
            const card = document.createElement('div');
            card.innerHTML = renderSigilCatalogItem(item);
            const ignoredCard = document.createElement('div');
            ignoredCard.innerHTML = renderSigilCatalogItem({...item,en2_audio_ignored:true});
            return {
                sourceUrls:[...card.querySelectorAll('.sigil-audio-preview audio')].map((audio) => audio.getAttribute('src')),
                ignoredSourceUrls:[...ignoredCard.querySelectorAll('.sigil-audio-preview audio')].map((audio) => audio.getAttribute('src')),
                projectAudio:card.querySelector('.sigil-quick-line audio')?.getAttribute('src'),
                generateLabel:card.querySelector('[data-sigil-generate-line]')?.textContent.trim(),
                editAction:Boolean(card.querySelector('[data-sigil-edit-strref="4124"]')),
            };
        }""")
        browser.close()
    assert result == {
        "sourceUrls":["/en.wav","/en2.wav"],
        "ignoredSourceUrls":["/en.wav"],
        "projectAudio":"/pl.wav",
        "generateLabel":"Generuj ponownie",
        "editAction":True,
    }


def test_sigil_catalog_card_shows_character_biography_context():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            const item = {
                strref:39423,categories:['biography'],speakers:[],sources:{en:[],en2:[]},
                contexts:{biographies:[{kind:'biography',character_name:'Morte'}]},
                english_game_text:'Biography text',project_language_game_text:'Biografia',managed_lines:[],
            };
            const card = document.createElement('div');
            card.innerHTML = renderSigilCatalogItem(item);
            return card.textContent;
        }""")
        browser.close()
    assert "Biografia: Morte" in result


def test_sigil_catalog_card_shows_runtime_quest_and_bestiary_contexts():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            const item = {
                strref:39423,categories:['quest','bestiary'],speakers:[],sources:{en:[],en2:[]},
                contexts:{
                    runtime_quests:[{kind:'quest_entry',quest_index:4,entry_index:2,field:'quests[].entries[2].id'}],
                    runtime_bestiary:[{kind:'bestiary',bestiary_index:8,field:'desc1'}],
                },
                english_game_text:'Runtime text',project_language_game_text:'Tekst gry',managed_lines:[],
            };
            const card = document.createElement('div');
            card.innerHTML = renderSigilCatalogItem(item);
            return card.textContent;
        }""")
        browser.close()
    assert "Zadanie 4 · quests[].entries[2].id · wpis 2" in result
    assert "Bestiariusz 8 · desc1" in result


def test_sigil_catalog_marks_runtime_quest_and_bestiary_counts_incomplete_until_imported():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            ui.characters = [];
            ui.sigilCatalogItems = [];
            const render = (runtime_catalog_imported, runtime_quest_records, runtime_quest_entry_count,
                runtime_bestiary_records, runtime_bestiary_description_count) => {
                renderSigilCatalog({ready:true,items:[],summary:{
                    total_strrefs:6,quest_strrefs:3,bestiary_strrefs:3,
                    runtime_catalog_imported,runtime_quest_records,runtime_quest_entry_count,
                    runtime_bestiary_records,runtime_bestiary_description_count,
                }});
                return {
                    quests:byId('sigilStatusQuests').textContent,
                    bestiary:byId('sigilStatusBestiary').textContent,
                };
            };
            const missing = render(false,0,0,0,0);
            window.StudioI18n.setLocale('en');
            return {
                imported:render(true,3,7,2,5),
                missing,
            };
        }""")
        browser.close()
    assert "Runtime: brak eksportu · lista niepełna" in result["missing"]["quests"]
    assert "Runtime: brak eksportu · lista niepełna" in result["missing"]["bestiary"]
    assert "Game runtime · quests: 3 · entries: 7" in result["imported"]["quests"]
    assert "Game runtime · bestiary: 2 · descriptions: 5" in result["imported"]["bestiary"]


def test_sigil_runtime_import_sends_selected_log_to_catalog_api():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.loadSigilCatalog = async () => {};
            window.refreshSummary = async () => {};
            window.api = async (path, options) => {
                window.sigilRuntimeImportRequest = {path, body: JSON.parse(options.body)};
                return {runtime_import:{quests:1,quest_entries:2,bestiary_entries:3}};
            };
        }""")
        page.locator("#sigilCatalogRuntimeFile").set_input_files({
            "name": "pst_forever.log",
            "mimeType": "text/plain",
            "buffer": b"SIGIL_RUNTIME_V1_BEGIN\nSIGIL_RUNTIME_V1_END",
        })
        page.wait_for_function("window.sigilRuntimeImportRequest !== undefined")
        request = page.evaluate("window.sigilRuntimeImportRequest")
        browser.close()
    assert request["path"] == "/api/sigil/catalog/runtime-import"
    assert "SIGIL_RUNTIME_V1_BEGIN" in request["body"]["log_text"]


def test_sigil_catalog_voice_options_are_loaded_only_for_the_focused_card():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            const profiles = Array.from({length:480}, (_, index) => ({
                speaker_id:`voice-${index}`,speaker_name:`Voice ${index}`,
            }));
            ui.characters = profiles;
            ui.sigilCatalogSelectedRefs = [];
            ui.audioQualityReports = {};
            ui.engineId = 'voxcpm2';
            ui.sigilCatalogItems = Array.from({length:50}, (_, index) => ({
                strref:5000 + index,categories:['item_description'],speakers:[],sources:{en:[],en2:[]},contexts:{},
                project_language_game_text:'Opis',sigil_can_generate:true,sigil_voice_route:'voice-0',
                sigil_polish_text:'Opis',sigil_catalog_audio:[],managed_lines:[],
            }));
            const list = byId('sigilCatalogList');
            list.innerHTML = ui.sigilCatalogItems.map(renderSigilCatalogItem).join('');
            const optionCount = () => [...list.querySelectorAll('[data-sigil-content-voice]')]
                .reduce((count, select) => count + select.options.length, 0);
            const beforeFocus = optionCount();
            const first = list.querySelector('[data-sigil-content-voice]');
            first.dispatchEvent(new FocusEvent('focusin', {bubbles:true}));
            const focusedOptions = first.options.length;
            first.dispatchEvent(new FocusEvent('focusout', {bubbles:true}));
            const afterBlur = optionCount();
            first.dispatchEvent(new FocusEvent('focusin', {bubbles:true}));
            first.value = 'voice-1';
            window.sigilVoiceSaveRequest = null;
            window.api = async (path, options) => {
                window.sigilVoiceSaveRequest = {path,body:JSON.parse(options.body)};
                return {};
            };
            first.dispatchEvent(new Event('change', {bubbles:true}));
            const afterFirstChange = optionCount();
            first.value = 'voice-2';
            first.dispatchEvent(new Event('change', {bubbles:true}));
            const afterSecondChange = optionCount();
            first.dispatchEvent(new FocusEvent('focusout', {bubbles:true}));
            return {beforeFocus,focusedOptions,afterBlur,afterFirstChange,afterSecondChange,afterFinalBlur:optionCount()};
        }""")
        assert result == {
            "beforeFocus":50,"focusedOptions":481,"afterBlur":50,
            "afterFirstChange":530,"afterSecondChange":530,"afterFinalBlur":50,
        }
        page.wait_for_function("window.sigilVoiceSaveRequest !== null")
        assert page.evaluate("window.sigilVoiceSaveRequest") == {
            "path":"/api/sigil/catalog/5000/voice-route",
            "body":{"speaker_id":"voice-2"},
        }
        browser.close()


def test_sigil_character_sample_management_opens_in_place_and_returns_to_catalog():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            ui.activeTab = 'questions';
            ui.characters = [{speaker_id:'annah',speaker_name:'Annah',voice_samples:[]}];
            ui.profileSpeakerId = 'narrator';
            window.ensureVoiceProfile = async () => {};
            window.ensureVoiceLibraryData = async () => {};
            window.renderVoiceLibrary = () => {};
            window.renderVoiceProfile = () => {};
            const list = byId('sigilCharacterList');
            list.innerHTML = renderSigilCharacterRow({speaker_id:'annah',speaker_name:'Annah',group_name:'Towarzysze'});
            const view = byId('voiceLibraryView');
            const originalParent = view.parentElement;
            list.querySelector('[data-sigil-open-samples]').click();
            await Promise.resolve();
            const opened = {
                isOpen:byId('sigilVoiceWorkspaceDialog').open,
                activeTab:ui.activeTab,
                speakerId:ui.profileSpeakerId,
                viewInsideWorkspace:view.parentElement.id,
                viewVisible:!view.hidden,
            };
            byId('sigilVoiceWorkspaceClose').click();
            const samplesClosed = !byId('sigilVoiceWorkspaceDialog').open
                && view.parentElement === originalParent && view.hidden;
            const settings = byId('voiceSettingsView');
            const settingsParent = settings.parentElement;
            list.querySelector('[data-sigil-open-profile]').click();
            const profileOpened = byId('sigilVoiceWorkspaceDialog').open
                && ui.activeTab === 'questions' && settings.parentElement.id === 'sigilVoiceWorkspaceSlot'
                && !settings.hidden;
            byId('sigilVoiceWorkspaceClose').click();
            return {...opened,samplesClosed,profileOpened,profileClosed:!byId('sigilVoiceWorkspaceDialog').open
                && settings.parentElement === settingsParent && settings.hidden};
        }""")
        assert result == {
            "isOpen":True,"activeTab":"questions","speakerId":"annah",
            "viewInsideWorkspace":"sigilVoiceWorkspaceSlot","viewVisible":True,
            "samplesClosed":True,"profileOpened":True,"profileClosed":True,
        }
        page.set_viewport_size({"width":320,"height":720})
        focused = page.evaluate("""() => {
            byId('dialogueArea').hidden = false;
            byId('rosterPanel').hidden = false;
            byId('sigilCatalogView').hidden = false;
            byId('sigilCatalogSidebar').hidden = false;
            window.sigilWorkspaceOpener = byId('sigilCharacterList').querySelector('[data-sigil-open-samples]');
            window.sigilWorkspaceOpener.focus();
            return document.activeElement === window.sigilWorkspaceOpener;
        }""")
        assert focused
        page.evaluate("window.sigilWorkspaceOpener.click()")
        assert page.evaluate("byId('sigilVoiceWorkspaceDialog').getBoundingClientRect().width <= window.innerWidth")
        page.keyboard.press("Escape")
        page.wait_for_function("!byId('sigilVoiceWorkspaceDialog').open && byId('voiceLibraryView').parentElement.id !== 'sigilVoiceWorkspaceSlot' && document.activeElement === window.sigilWorkspaceOpener")
        escapeState = page.evaluate("""() => ({
            closed:!byId('sigilVoiceWorkspaceDialog').open,
            returned:byId('voiceLibraryView').parentElement.id !== 'sigilVoiceWorkspaceSlot',
            focusRestored:document.activeElement === window.sigilWorkspaceOpener,
            activeElementId:document.activeElement?.id,
            activeElementTag:document.activeElement?.tagName,
            openerConnected:window.sigilWorkspaceOpener.isConnected,
        })""")
        assert escapeState["closed"] and escapeState["returned"] and escapeState["openerConnected"]
        assert escapeState["focusRestored"] and escapeState["activeElementTag"] == "BUTTON", escapeState
        browser.close()


def test_sigil_open_sample_library_refreshes_after_roster_reload():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.sigilWorkspaceRefreshCalls = [];
            window.sigilWorkspaceRenderSampleCounts = [];
            ui.activeTab = 'questions';
            ui.profileSpeakerId = 'annah';
            ui.characters = [{speaker_id:'annah',speaker_name:'Annah',voice_samples:[]}];
            ui.voiceProfilesBySpeaker = {};
            ui.voiceLibraryCharacters = null;
            byId('voiceSettingsView').hidden = true;
            byId('voiceLibraryView').hidden = false;
            byId('sigilVoiceWorkspaceDialog').showModal();
            let resolveProfile;
            const profileResponse = new Promise((resolve) => { resolveProfile = resolve; });
            window.api = async (path) => {
                if (path === '/api/characters/roster') return {characters:[{speaker_id:'annah',speaker_name:'Annah',voice_samples:[]}],narrator_review:{}};
                if (path === '/api/characters/localized-names') return {names:{}};
                if (path === '/api/voices/annah') return profileResponse;
                if (path === '/api/characters') return [{speaker_id:'annah',speaker_name:'Annah',voice_samples:[]}];
                if (path === '/api/voices/narrator') return {speaker_id:'narrator',speaker_name:'Narrator',voice_samples:[]};
                throw new Error('Unexpected request: ' + path);
            };
            window.renderCharacters = () => {};
            window.renderVoiceProfile = () => {};
            window.renderVoiceLibrary = () => {
                sigilWorkspaceRenderSampleCounts.push(activeVoiceProfile()?.voice_samples?.length || 0);
            };
            const refresh = refreshCharactersData();
            await new Promise((resolve) => setTimeout(resolve, 0));
            sigilWorkspaceRefreshCalls.push('profile request pending');
            resolveProfile({speaker_id:'annah',speaker_name:'Annah',voice_samples:[{id:'sample-new'}]});
            await refresh;
            return {calls:sigilWorkspaceRefreshCalls,renderCounts:sigilWorkspaceRenderSampleCounts};
        }""")
        browser.close()
    assert result["calls"] == ["profile request pending"]
    assert result["renderCounts"][-1] == 1


def test_sigil_narrator_sample_library_uses_one_profile_request():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""async () => {
            window.sigilNarratorProfileRequests = 0;
            ui.activeTab = 'questions';
            ui.profileSpeakerId = 'narrator';
            ui.voiceProfilesBySpeaker = {};
            ui.voiceLibraryCharacters = null;
            byId('voiceSettingsView').hidden = true;
            byId('voiceLibraryView').hidden = false;
            byId('sigilVoiceWorkspaceDialog').showModal();
            window.api = async (path) => {
                if (path === '/api/characters/roster') return {characters:[],narrator_review:{}};
                if (path === '/api/characters/localized-names') return {names:{}};
                if (path === '/api/characters') return [];
                if (path === '/api/voices/narrator') {
                    sigilNarratorProfileRequests += 1;
                    return {speaker_id:'narrator',speaker_name:'Narrator',voice_samples:[]};
                }
                throw new Error('Unexpected request: ' + path);
            };
            window.renderCharacters = () => {};
            window.renderVoiceProfile = () => {};
            window.renderVoiceLibrary = () => {};
            await refreshCharactersData();
            return sigilNarratorProfileRequests;
        }""")
        browser.close()
    assert result == 1


def test_sigil_project_line_exposes_tts_preview_model_recordings_and_variants():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.sigilProjectLineRequests = [];
            ui.engineId = 'voxcpm2';
            ui.items = [];
            ui.sigilCatalogSelectedRefs = [];
            ui.sigilCatalogSelectedLineIds = [];
            ui.sigilCatalogSelectedNamelessRefs = [];
            const line = {
                id:'sigil-line-1',strref:4129,speaker_id:'able',speaker_name:'Able',status:'generated',
                reviewable_audio:true,sigil_action_eligible:true,generated_audio_url:'/line.wav',
                polish_text:'Tekst do syntezy',voice_segments:[],
            };
            const item = {
                strref:4129,categories:['npc_dialogue'],speakers:[{speaker_id:'able',speaker_name:'Able'}],
                sources:{en:[],en2:[],project_polish_line_ids:[line.id]},contexts:{},managed_lines:[line],
                polish_text:'Tekst źródłowy',
            };
            ui.sigilCatalogItems = [item];
            ui.sigilCatalogCharacters = [];
            ui.sigilCatalogPage = 0;
            ui.sigilCatalogPages = 1;
            ui.sigilCatalogTotal = 1;
            byId('dialogueArea').hidden = false;
            byId('sigilCatalogView').hidden = false;
            api = async (path, options = {}) => {
                window.sigilProjectLineRequests.push({path,method:options.method || 'GET'});
                if (path === '/api/pronunciation-preview') return {speech_text:'Tekst po regułach wymowy'};
                if (path === `/api/dialogues/${line.id}/model-audio`) return {recordings:[{engine:'voxcpm2',label:'VoxCPM2',versions:[{version:'v1',audio_url:'/model.wav',approved:true}]}]};
                if (path === `/api/dialogues/${line.id}/audio-candidates`) return {candidates:[{id:'candidate-1',audio_url:'/candidate.wav',options:{cfg_value:1.5}}]};
                throw new Error('Unexpected request: ' + path);
            };
            renderSigilCatalog({ready:true,items:[item],total:1,summary:{total_strrefs:1},characters:[],project_language:'pl_PL',game_root:'test'});
        }""")
        page.locator('#sigilCatalogList details.sigil-manage-details > summary').click()
        page.locator('#sigilCatalogList [data-tts-preview="sigil-line-1"]').click()
        page.locator('#sigilCatalogList [data-model-audio="sigil-line-1"] summary').click()
        page.locator('#sigilCatalogList [data-audio-candidate-details] summary').click()
        page.wait_for_function("""() => {
            const list = document.querySelector('#sigilCatalogList');
            return list.querySelector('[data-tts-preview-output]')?.textContent.includes('regułach wymowy')
                && list.querySelector('[data-model-audio-list]')?.textContent.includes('VoxCPM2')
                && list.querySelector('[data-audio-candidate-list] audio[src="/candidate.wav"]');
        }""")
        requests = page.evaluate("window.sigilProjectLineRequests.map((item) => item.path)")
        assert requests == [
            '/api/pronunciation-preview',
            '/api/dialogues/sigil-line-1/model-audio',
            '/api/dialogues/sigil-line-1/audio-candidates',
        ]
        browser.close()


def test_sigil_project_line_labels_regeneration_and_explains_replacement():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            const existing = {
                id:'sigil-rerun',strref:4140,speaker_id:'able',speaker_name:'Able',status:'generated',
                reviewable_audio:true,sigil_action_eligible:true,generated_audio_url:'/current.wav',
                polish_text:'Tekst do ponownego nagrania',voice_segments:[],
            };
            const fresh = {
                ...existing,id:'sigil-fresh',generated_audio_url:'',status:'missing',
            };
            const queued = {
                ...existing,id:'sigil-queued',status:'generating',
            };
            const holder = document.createElement('div');
            holder.innerHTML = renderSigilManagedLine(existing,4140) + renderSigilManagedLine(fresh,4141) + renderSigilManagedLine(queued,4142);
            ui.jobId = 'active-job';
            const globallyBusy = document.createElement('div');
            globallyBusy.innerHTML = renderSigilManagedLine(fresh,4143);
            return {
                existingLabel:holder.querySelector('[data-sigil-line="sigil-rerun"] [data-sigil-generate-line]').textContent.trim(),
                existingTitle:holder.querySelector('[data-sigil-line="sigil-rerun"] [data-sigil-generate-line]').title,
                freshLabel:holder.querySelector('[data-sigil-line="sigil-fresh"] [data-sigil-generate-line]').textContent.trim(),
                queuedLabel:holder.querySelector('[data-sigil-line="sigil-queued"] [data-sigil-generate-line]').textContent.trim(),
                queuedDisabled:holder.querySelector('[data-sigil-line="sigil-queued"] [data-sigil-generate-line]').disabled,
                globallyBusyDisabled:globallyBusy.querySelector('[data-sigil-generate-line]').disabled,
            };
        }""")
        browser.close()
    assert result == {
        "existingLabel":"Generuj ponownie",
        "existingTitle":"Nowe audio zastąpi obecne po udanej syntezie.",
        "freshLabel":"Generuj audio",
        "queuedLabel":"Generowanie…",
        "queuedDisabled":True,
        "globallyBusyDisabled":True,
    }


def test_sigil_project_line_can_add_inline_voice_style_to_selected_text():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            ui.engineId = 'voxcpm2';
            ui.items = [];
            ui.sigilCatalogSelectedRefs = [];
            ui.sigilCatalogSelectedLineIds = [];
            ui.sigilCatalogSelectedNamelessRefs = [];
            const line = {
                id:'sigil-line-style',strref:4130,speaker_id:'able',speaker_name:'Able',status:'generated',
                reviewable_audio:true,sigil_action_eligible:true,generated_audio_url:'/line.wav',
                polish_text:'Powiedz to szeptem',voice_segments:[],inline_voice_markup_supported:true,
            };
            const item = {
                strref:4130,categories:['npc_dialogue'],speakers:[{speaker_id:'able',speaker_name:'Able'}],
                sources:{en:[],en2:[],project_polish_line_ids:[line.id]},contexts:{},managed_lines:[line],
                polish_text:'Tekst źródłowy',
            };
            ui.sigilCatalogItems = [item];
            ui.sigilCatalogCharacters = [];
            ui.sigilCatalogPage = 0;
            ui.sigilCatalogPages = 1;
            ui.sigilCatalogTotal = 1;
            byId('dialogueArea').hidden = false;
            byId('sigilCatalogView').hidden = false;
            renderSigilCatalog({ready:true,items:[item],total:1,summary:{total_strrefs:1},characters:[],project_language:'pl_PL',game_root:'test'});
        }""")
        page.locator('#sigilCatalogList details.sigil-manage-details > summary').click()
        page.locator('#sigilCatalogList details.inline-voice-tools > summary').click()
        page.locator('#sigilCatalogList [data-sigil-translation="sigil-line-style"]').evaluate("(field) => field.setSelectionRange(11, 18)")
        page.locator('#sigilCatalogList [data-wrap-voice-style="szept"]').click()
        assert page.locator('#sigilCatalogList [data-sigil-translation="sigil-line-style"]').input_value() == "Powiedz to <szept>szeptem</szept>"
        assert page.locator('#sigilCatalogList [data-sigil-translation="sigil-line-style"]').evaluate("(field) => field.selectionStart === 18 && field.selectionEnd === 25")
        browser.close()


def test_sigil_content_card_generation_uses_background_job_progress():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.sigilSingleGenerationRequest = null;
            ui.jobId = '';
            ui.sigilCatalogLoaded = false;
            const item = {
                strref:4129,categories:['item_description'],speakers:[],sources:{en:[],en2:[]},contexts:{},
                project_language_game_text:'Opis przedmiotu',sigil_can_generate:true,sigil_voice_route:'narrator',
                sigil_polish_text:'Poprawiony tekst',sigil_catalog_audio:[],managed_lines:[],
            };
            byId('sigilCatalogView').hidden = false;
            byId('sigilCatalogList').innerHTML = renderSigilCatalogItem(item);
            api = async (path, options) => {
                if (path === '/api/sigil/catalog/4129/polish-audio') {
                    window.sigilSingleGenerationRequest = {path,body:JSON.parse(options.body)};
                    return {job_id:'sigil-single-job',total:1,kind:'sigil_catalog'};
                }
                if (path === '/api/generation/sigil-single-job') {
                    return {id:'sigil-single-job',kind:'sigil_catalog',state:'running',total:1,completed:0,failed:0,current:4129};
                }
                if (path === '/api/server/logs?limit=100') return {entries:[]};
                return {};
            };
            byId('sigilCatalogList').querySelector('[data-sigil-content-generate="4129"]').click();
        }""")
        page.wait_for_function("window.sigilSingleGenerationRequest !== null && ui.jobId === 'sigil-single-job'")
        assert page.evaluate("window.sigilSingleGenerationRequest") == {
            "path":"/api/sigil/catalog/4129/polish-audio", "body":{"speaker_id":"narrator","text":"Poprawiony tekst"},
        }
        assert page.locator("#jobPanel").is_visible()
        assert "STRREF 4129" in page.locator("#jobLabel").inner_text()
        browser.close()


def test_sigil_en2_card_generation_uses_background_job_progress():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.sigilEn2GenerationRequest = null;
            window.sigilEn2Finish = false;
            window.sigilRevoicedRefresh = null;
            ui.jobId = '';
            ui.sigilCatalogLoaded = false;
            ui.dialogueSource = 'sigil';
            window.loadSigilCatalog = async () => {};
            window.refreshSummary = async () => {};
            window.refreshCharacters = async () => {};
            window.refreshDialogues = async () => {};
            window.refreshPackageReadiness = async () => {};
            window.refreshNameless = async () => {};
            window.loadRevoicedCoverage = async (options) => { window.sigilRevoicedRefresh = options.force; };
            const item = {
                strref:4140,categories:['other'],speakers:[],sources:{en:[],en2:[{text:'English source'}]},contexts:{},
                project_language_game_text:'Tekst gry',revoiced_polish_text:'Tekst EN2',revoiced_voice_route:'narrator',
                revoiced_polish_audio:[],
            };
            byId('sigilCatalogView').hidden = false;
            byId('sigilCatalogList').innerHTML = renderSigilRevoicedManagement(item);
            api = async (path, options) => {
                if (path === '/api/sigil/revoiced/4140/polish-audio') {
                    window.sigilEn2GenerationRequest = {path,body:JSON.parse(options.body)};
                    return {job_id:'sigil-en2-job',total:1,kind:'sigil_revoiced'};
                }
                if (path === '/api/generation/sigil-en2-job') {
                    return window.sigilEn2Finish
                        ? {id:'sigil-en2-job',kind:'sigil_revoiced',state:'completed',total:1,completed:1,failed:0,current:null,generated:[{strref:4140,sample_id:'e'.repeat(32),speaker_id:'narrator'}],skipped:[]}
                        : {id:'sigil-en2-job',kind:'sigil_revoiced',state:'running',total:1,completed:0,failed:0,current:4140};
                }
                if (path === '/api/server/logs?limit=100') return {entries:[]};
                return {};
            };
            byId('sigilCatalogList').querySelector('[data-sigil-revoiced-generate="4140"]').click();
        }""")
        page.wait_for_function("window.sigilEn2GenerationRequest !== null && ui.jobId === 'sigil-en2-job'")
        assert page.evaluate("window.sigilEn2GenerationRequest") == {
            "path":"/api/sigil/revoiced/4140/polish-audio", "body":{"speaker_id":"narrator","text":"Tekst EN2"},
        }
        assert page.locator("#jobPanel").is_visible()
        assert "STRREF 4140" in page.locator("#jobLabel").inner_text()
        page.evaluate("window.sigilEn2Finish = true")
        page.wait_for_function("ui.jobId === '' && window.sigilRevoicedRefresh === true")
        browser.close()


def test_sigil_content_card_saves_text_bound_acting_direction():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.set_viewport_size({"width":320,"height":800})
        page.evaluate("""() => {
            window.sigilDirectionRequest = null;
            window.loadSigilCatalog = async () => {};
            const item = {
                strref:4124,categories:['item_description'],speakers:[],sources:{en:[],en2:[]},contexts:{},
                project_language_game_text:'Opis przedmiotu',sigil_can_generate:true,sigil_voice_route:'annah',
                sigil_polish_text:'Poprawiony tekst',sigil_catalog_audio:[],managed_lines:[],sigil_acting_direction_stale:true,
            };
            ui.characters = [{speaker_id:'annah',speaker_name:'Annah'}];
            ui.sigilCatalogItems = [item];
            byId('sigilCatalogView').hidden = false;
            byId('sigilCatalogList').innerHTML = renderSigilCatalogItem(item);
            api = async (path, options) => {
                window.sigilDirectionRequest = {path,method:options.method,body:JSON.parse(options.body)};
                return {};
            };
            const card = byId('sigilCatalogList').querySelector('[data-sigil-content="4124"]');
            card.querySelector('[data-sigil-content-text="4124"]').value = 'Aktualny tekst';
            card.querySelector('[data-sigil-content-voice="4124"]').value = 'annah';
            card.querySelector('[data-sigil-content-intent="4124"]').value = 'curious';
            card.querySelector('[data-sigil-content-delivery="4124"]').value = 'whisper';
            card.querySelector('[data-sigil-content-instruction="4124"]').value = 'krótka pauza';
            card.querySelector('[data-sigil-content-direction-save="4124"]').click();
        }""")
        page.wait_for_function("window.sigilDirectionRequest !== null")
        assert page.evaluate("window.sigilDirectionRequest") == {
            "path":"/api/sigil/catalog/4124/acting-direction", "method":"PUT",
            "body":{"speaker_id":"annah","text":"Aktualny tekst","intent":"curious","delivery":"whisper","custom_instruction":"krótka pauza"},
        }
        assert page.evaluate("""() => {
            renderSigilDirectionEngineNotes('drama3');
            const note = document.querySelector('[data-sigil-direction-engine-note]').parentElement.textContent;
            return note.includes('Wybrany silnik nie obsługuje') && note.includes('zapisz go ponownie');
        }""")
        page.set_viewport_size({"width":1440,"height":900})
        assert page.evaluate("""() => {
            const fields = document.querySelector('[data-sigil-content="4124"] .sigil-acting-fields');
            return fields.scrollWidth <= fields.clientWidth;
        }""")
        browser.close()


def test_sigil_content_audio_quality_uses_catalog_sample_endpoint():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.set_viewport_size({"width":320,"height":800})
        page.evaluate("""() => {
            window.sigilQualityRequest = null;
            const item = {
                strref:4125,categories:['item_description'],speakers:[],sources:{en:[],en2:[]},contexts:{},
                project_language_game_text:'Opis',sigil_can_generate:true,sigil_voice_route:'narrator',
                sigil_polish_text:'Poprawiony tekst',managed_lines:[],sigil_catalog_audio:[{
                    id:'f'.repeat(32),speaker_id:'narrator',audio_url:'/sample.wav',text_current:true,
                    approved_current:false,approved:false,active:true,
                }],
            };
            ui.sigilCatalogItems = [item];
            byId('sigilCatalogView').hidden = false;
            byId('sigilCatalogList').innerHTML = renderSigilCatalogItem(item);
            api = async (path, options) => {
                window.sigilQualityRequest = {path,method:options.method};
                return {recognized_text:'Poprawiony tekst',comparison:{wer:0,cer:0},waveform:{duration_seconds:1,sample_rate:24000,warnings:[]},informational_only:true};
            };
            byId('sigilCatalogList').querySelector('[data-sigil-content-quality]').click();
        }""")
        page.wait_for_function("window.sigilQualityRequest !== null && document.querySelector('[data-sigil-content-quality-report]').textContent.includes('Poprawiony tekst')")
        assert page.evaluate("window.sigilQualityRequest") == {
            "path":"/api/sigil/catalog/4125/polish-audio/ffffffffffffffffffffffffffffffff/quality-check", "method":"POST",
        }
        assert "Wynik kontroli" in page.locator('[data-sigil-content-quality-report]').inner_text()
        browser.close()


def test_sigil_bulk_generation_shows_each_skipped_entry_reason():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.loadSigilCatalog = async () => {};
            window.refreshSummary = async () => {};
            window.refreshCharacters = async () => {};
            window.refreshDialogues = async () => {};
            window.refreshPackageReadiness = async () => {};
            window.refreshNameless = async () => {};
            ui.sigilCatalogSelectedRefs = [4126,4127];
            ui.dialogueSource = 'sigil';
            api = async (path) => path === '/api/sigil/catalog/polish-audio/bulk'
                ? {job_id:'sigil-job',total:2,kind:'sigil_catalog'}
                : path === '/api/generation/sigil-job'
                    ? {id:'sigil-job',kind:'sigil_catalog',state:'completed_with_errors',total:2,completed:2,failed:1,current:null,generated:[{strref:4126,sample_id:'a'.repeat(32),speaker_id:'narrator'}],skipped:[{strref:4127,reason:'brak przypisanego głosu'}]}
                    : path === '/api/server/logs?limit=100' ? {entries:[]} : {};
            byId('sigilCatalogGenerateContentSelected').disabled = false;
            byId('sigilCatalogGenerateContentSelected').click();
        }""")
        page.wait_for_function("!document.querySelector('#sigilCatalogBulkResults').hidden && document.querySelector('#sigilCatalogBulkResults').textContent.includes('brak przypisanego głosu')")
        assert "wykonano 1" in page.locator("#sigilCatalogBulkResults").inner_text()
        assert "STRREF 4127 · brak przypisanego głosu" in page.locator("#sigilCatalogBulkResults").inner_text()
        assert page.locator("[data-sigil-retry-skipped]").count() == 1
        page.evaluate("renderSigilCatalogBulkResults('Zatwierdzanie audio katalogu', 0, [{strref:4127,reason:'brak audio'}])")
        assert page.locator("[data-sigil-retry-skipped]").count() == 0
        browser.close()


def test_sigil_catalog_has_one_counted_generator_with_explicit_route():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.sigilRouteRequest = null;
            ui.sigilCatalogSelectedRefs = [4140,4141];
            ui.sigilCatalogSelectedLineIds = ['line-a'];
            ui.sigilCatalogSelectedNamelessRefs = [];
            ui.sigilCatalogLoaded = true;
            ui.sigilCatalogItems = [];
            ui.sigilCatalogTotal = 0;
            ui.sigilCatalogPages = 1;
            ui.dialogueSource = 'sigil';
            byId('sigilCatalogView').hidden = false;
            api = async (path, options) => {
                window.sigilRouteRequest = {path,body:JSON.parse(options.body)};
                return {job_id:'sigil-route-job',total:2,kind:'sigil_revoiced_batch'};
            };
            byId('sigilCatalogGenerationRoute').value = 'en2';
            byId('sigilCatalogGenerationRoute').dispatchEvent(new Event('change', {bubbles:true}));
            byId('sigilCatalogGenerateActiveSelected').click();
        }""")
        page.wait_for_function("window.sigilRouteRequest !== null")
        assert page.evaluate("window.sigilRouteRequest") == {
            "path":"/api/sigil/revoiced/polish-audio/bulk",
            "body":{"strrefs":[4140,4141],"overrides":{}},
        }
        assert page.locator("#sigilCatalogGenerateActiveSelected").inner_text() == "Generuj zaznaczone (2)"
        assert page.locator("#sigilCatalogView #sigilCatalogGenerateActiveSelected").is_visible()
        assert page.locator(".sigil-catalog-secondary-actions").evaluate("element => element.open") is False
        assert page.locator(".sigil-catalog-secondary-actions:not([open]) #sigilCatalogGenerateSelected").count() == 1
        assert page.locator(".sigil-catalog-secondary-actions:not([open]) #sigilCatalogGenerateContentSelected").count() == 1
        browser.close()


def test_sigil_en2_bulk_generation_keeps_cross_page_selection_and_editor_override():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.sigilEn2BulkRequest = null;
            window.sigilEn2BulkRefresh = null;
            window.refreshSummary = async () => {};
            window.refreshCharacters = async () => {};
            window.refreshDialogues = async () => {};
            window.refreshPackageReadiness = async () => {};
            window.refreshNameless = async () => {};
            window.loadRevoicedCoverage = async (options) => { window.sigilEn2BulkRefresh = options.force; };
            ui.dialogueSource = 'sigil';
            ui.jobId = '';
            ui.sigilCatalogSelectedRefs = [4140,4141,4999];
            const item = (strref, text) => ({
                strref,categories:['other'],speakers:[],sources:{en:[],en2:[{text:'English source'}]},contexts:{},
                project_language_game_text:'Tekst gry',revoiced_polish_text:text,revoiced_voice_route:'narrator',revoiced_polish_audio:[],
            });
            ui.sigilCatalogItems = [item(4140,'Poprawiony tekst EN2'),item(4141,'Drugi tekst')];
            ui.sigilCatalogLoaded = true;
            ui.sigilCatalogTotal = 3;
            ui.sigilCatalogPages = 1;
            byId('sigilCatalogView').hidden = false;
            byId('sigilCatalogList').innerHTML = ui.sigilCatalogItems.map(renderSigilRevoicedManagement).join('');
            api = async (path, options) => {
                if (path === '/api/sigil/revoiced/polish-audio/bulk') {
                    window.sigilEn2BulkRequest = {path,body:JSON.parse(options.body)};
                    return {job_id:'sigil-en2-bulk-job',total:3,kind:'sigil_revoiced_batch'};
                }
                if (path === '/api/generation/sigil-en2-bulk-job')
                    return {id:'sigil-en2-bulk-job',kind:'sigil_revoiced_batch',state:'completed',total:3,completed:3,failed:1,current:null,generated:[{strref:4140,sample_id:'e'.repeat(32),speaker_id:'narrator'}],skipped:[{strref:4141,reason:'EN ma pierwszeństwo'}]};
                if (path === '/api/server/logs?limit=100') return {entries:[]};
                return {};
            };
            const card = byId('sigilCatalogList').querySelector('[data-sigil-revoiced="4140"]');
            card.querySelector('[data-sigil-revoiced-text="4140"]').value = 'Poprawka z bieżącej strony';
            card.querySelector('[data-sigil-revoiced-voice="4140"]').value = 'narrator';
            byId('sigilCatalogGenerateRevoicedSelected').disabled = false;
            startSigilRevoicedBatchGeneration([...ui.sigilCatalogSelectedRefs]).catch((error) => { window.sigilEn2BulkError = error.message; });
        }""")
        page.wait_for_function("window.sigilEn2BulkRequest !== null || window.sigilEn2BulkError")
        assert page.evaluate("window.sigilEn2BulkError || null") is None
        assert page.evaluate("window.sigilEn2BulkRequest") == {
            "path":"/api/sigil/revoiced/polish-audio/bulk",
                "body":{"strrefs":[4140,4141,4999],"overrides":{"4140":{"text":"Poprawka z bieżącej strony","speaker_id":"narrator"},"4141":{"text":"Drugi tekst","speaker_id":"narrator"}}},
        }
        page.wait_for_function("ui.jobId === '' && window.sigilEn2BulkRefresh === true")
        assert "Generowanie audio EN2" in page.locator("#sigilCatalogBulkResults").inner_text()
        browser.close()


def test_sigil_en2_bulk_retry_uses_the_en2_endpoint():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.sigilRetryRequest = null;
            ui.jobId = '';
            ui.sigilCatalogSelectedRefs = [];
            ui.sigilCatalogLoaded = true;
            ui.sigilCatalogItems = [];
            window.loadSigilCatalog = async () => {};
            api = async (path, options) => {
                if (path === '/api/sigil/revoiced/polish-audio/bulk') {
                    window.sigilRetryRequest = {path,body:JSON.parse(options.body)};
                    return {job_id:'sigil-en2-retry-job',total:1,kind:'sigil_revoiced_batch'};
                }
                if (path === '/api/generation/sigil-en2-retry-job')
                    return {id:'sigil-en2-retry-job',kind:'sigil_revoiced_batch',state:'running',total:1,completed:0,failed:0,current:4141};
                if (path === '/api/server/logs?limit=100') return {entries:[]};
                return {};
            };
            renderSigilCatalogBulkResults('Generowanie audio EN2',0,[{strref:4141,reason:'brak głosu'}],true,'sigil_revoiced_batch');
            byId('sigilCatalogBulkResults').querySelector('[data-sigil-retry-skipped]').click();
        }""")
        page.wait_for_function("window.sigilRetryRequest !== null")
        assert page.evaluate("window.sigilRetryRequest") == {
            "path":"/api/sigil/revoiced/polish-audio/bulk","body":{"strrefs":[4141],"overrides":{}},
        }
        browser.close()


def test_sigil_catalog_bulk_retry_uses_the_catalog_endpoint():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.sigilCatalogRetryRequest = null;
            ui.jobId = '';
            ui.sigilCatalogSelectedRefs = [];
            ui.sigilCatalogLoaded = true;
            ui.sigilCatalogItems = [];
            window.loadSigilCatalog = async () => {};
            api = async (path, options) => {
                if (path === '/api/sigil/catalog/polish-audio/bulk') {
                    window.sigilCatalogRetryRequest = {path,body:JSON.parse(options.body)};
                    return {job_id:'sigil-catalog-retry-job',total:2,kind:'sigil_catalog'};
                }
                if (path === '/api/generation/sigil-catalog-retry-job')
                    return {id:'sigil-catalog-retry-job',kind:'sigil_catalog',state:'running',total:2,completed:0,failed:0,current:7};
                if (path === '/api/server/logs?limit=100') return {entries:[]};
                return {};
            };
            renderSigilCatalogBulkResults('Generowanie audio katalogu',0,[
                {strref:7,reason:'runtime niedostępny'},
                {strref:21,reason:'runtime niedostępny'},
            ],true,'sigil_catalog');
            byId('sigilCatalogBulkResults').querySelector('[data-sigil-retry-skipped]').click();
        }""")
        page.wait_for_function("window.sigilCatalogRetryRequest !== null && ui.jobId === 'sigil-catalog-retry-job'")
        assert page.evaluate("window.sigilCatalogRetryRequest") == {
            "path":"/api/sigil/catalog/polish-audio/bulk", "body":{"strrefs":[7,21]},
        }
        browser.close()


def test_sigil_en2_bulk_approval_uses_selected_strrefs_and_refreshes_counts():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.sigilEn2ApprovalRequest = null;
            window.sigilEn2ApprovalRefresh = null;
            ui.jobId = '';
            ui.sigilCatalogSelectedRefs = [4140,4141];
            ui.dialogueSource = 'sigil';
            window.refreshSummary = async () => {};
            window.refreshCharacters = async () => {};
            window.refreshDialogues = async () => {};
            window.refreshPackageReadiness = async () => {};
            window.refreshNameless = async () => {};
            window.loadRevoicedCoverage = async (options) => { window.sigilEn2ApprovalRefresh = options.force; };
            window.loadSigilCatalog = async () => {};
            api = async (path, options) => {
                if (path === '/api/sigil/revoiced/polish-audio/approval') {
                    window.sigilEn2ApprovalRequest = {path,method:options.method,body:JSON.parse(options.body)};
                    return {updated:1,skipped:[{strref:4141,reason:'EN ma pierwszeństwo; wpis EN2 pominięto.'}]};
                }
                return {};
            };
            byId('sigilCatalogApproveRevoicedSelected').disabled = false;
            byId('sigilCatalogApproveRevoicedSelected').click();
        }""")
        page.wait_for_function("window.sigilEn2ApprovalRequest !== null && window.sigilEn2ApprovalRefresh === true")
        assert page.evaluate("window.sigilEn2ApprovalRequest") == {
            "path":"/api/sigil/revoiced/polish-audio/approval","method":"PUT",
            "body":{"strrefs":[4140,4141],"approved":True},
        }
        assert "EN ma pierwszeństwo" in page.locator("#sigilCatalogBulkResults").inner_text()
        browser.close()


def test_sigil_missing_polish_audio_shortcuts_select_page_and_all_filtered_results():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        page.evaluate("""() => {
            window.sigilMissingPolishQueries = [];
            ui.sigilCatalogLoaded = true;
            ui.sigilCatalogSelectedRefs = [4144];
            ui.sigilCatalogSelectedLineIds = ['project-existing'];
            ui.sigilCatalogSelectedNamelessRefs = [4145];
            ui.sigilCatalogItems = [
                {strref:4140,sources:{en:[],en2:[{}]},revoiced_polish_audio:[]},
                {strref:4141,sources:{en:[],en2:[{}]},revoiced_polish_audio:[{}]},
                {strref:4142,sources:{en:[{}],en2:[{}]},revoiced_polish_audio:[]},
            ];
            window.renderSigilCatalog = () => {};
            api = async (path) => {
                window.sigilMissingPolishQueries.push(path);
                return {strrefs:[4140,4143],line_ids:['project-linked'],nameless_refs:[4146]};
            };
            byId('sigilCatalogSelectMissingPolishPage').click();
        }""")
        page.wait_for_function("window.sigilMissingPolishQueries.length === 1")
        assert page.evaluate("ui.sigilCatalogSelectedRefs") == [4140,4144]
        assert page.evaluate("ui.sigilCatalogSelectedLineIds") == ['project-existing']
        assert page.evaluate("ui.sigilCatalogSelectedNamelessRefs") == [4145]
        page.evaluate("byId('sigilCatalogSelectAllMissingPolish').click()")
        page.wait_for_function("window.sigilMissingPolishQueries.length === 2")
        assert page.evaluate("ui.sigilCatalogSelectedRefs") == [4140,4143,4144]
        assert page.evaluate("ui.sigilCatalogSelectedLineIds") == ['project-existing','project-linked']
        assert page.evaluate("ui.sigilCatalogSelectedNamelessRefs") == [4145,4146]
        queries = page.evaluate("window.sigilMissingPolishQueries.map((path) => { const params = new URL(path, location.href).searchParams; return {polishAudio:params.get('polish_audio'),revoicedAudio:params.get('revoiced_audio')}; })")
        assert all(query == {"polishAudio":"missing_audio","revoicedAudio":None} for query in queries)
        browser.close()


def test_sigil_polish_audio_preview_is_visible_for_shared_en_and_en2_source():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        preview = page.evaluate("""() => renderSigilRevoicedManagement({
            strref:4147,
            sources:{en:[{resref:'EN4147'}],en2:[{resref:'EN24147'}]},
            revoiced_polish_audio:[{id:'sample-1',speaker_id:'narrator',approved:true,audio_url:'/audio.wav'}],
        })""")
        assert "POLSKIE AUDIO" in preview
        assert "POLSKIE EN2" not in preview
        assert "Generuj polskie audio" not in preview
        browser.close()


def test_sigil_duplicate_polish_generation_prefers_polskie_audio_panel():
    with playwright.sync_playwright() as runtime:
        browser, page = open_studio(runtime)
        result = page.evaluate("""() => {
            const item = {
                strref:4148,
                sources:{en:[],en2:[{text:'EN2 source'}],project_polish_line_ids:['project-4148']},
                project_language_game_text:'Tekst projektu',
                revoiced_polish_text:'Tekst z Polskie audio',
                revoiced_voice_route:'narrator',
                revoiced_polish_audio:[],
                managed_lines:[{
                    id:'project-4148',speaker_name:'Narrator',status:'missing',
                    polish_text_missing:false,excluded:false,silent_audio:false,
                }],
            };
            const html = renderSigilQuickActions(item);
            const host = document.createElement('div');
            host.innerHTML = html;
            return {
                revoicedEnabled:!host.querySelector('[data-sigil-revoiced-generate="4148"]').disabled,
                projectDisabled:host.querySelector('[data-sigil-generate-line="project-4148"]').disabled,
                hasPolskieAudio:host.querySelector('[data-sigil-revoiced]').textContent.includes('Polskie audio'),
            };
        }""")
        assert result == {"revoicedEnabled": True, "projectDisabled": True, "hasPolskieAudio": True}
        browser.close()
