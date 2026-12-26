"""Exercise the dubbing controls with synthetic dialogue responses in Chrome."""
from pathlib import Path
from urllib.parse import urlparse

import pytest

playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


def studio_route(route):
    path = urlparse(route.request.url).path
    if path == "/":
        return route.fulfill(path=WEB / "index.html")
    if path == "/static/app.js":
        script = (WEB / "app.js").read_text(encoding="utf-8").rsplit("\ninit();", 1)[0]
        return route.fulfill(body=script, content_type="text/javascript")
    if path.startswith("/static/") and (WEB / Path(path).name).is_file():
        return route.fulfill(path=WEB / Path(path).name)
    if path == "/api/dialogues":
        item = {"id": "test", "speaker_name": "Anna", "group_name": "NPC", "strref": 42,
                "original_dubbing": "ANA000", "dubbing_protected": True, "excluded": True,
                "manually_excluded": False, "replace_original": False}
        return route.fulfill(json={"items": [item], "total": 1, "pages": 1})
    if path == "/api/package/readiness":
        return route.fulfill(json={"protected_originals": 112, "blockers": [], "ready": False})
    if path == "/api/dialogues/dubbing-protection":
        return route.fulfill(json={"updated": 1, "matched": 1, "replace_original": True, "selected": 0})
    if path == "/api/selection/filtered":
        return route.fulfill(json={"selected": 7, "matched": 9, "selected_in_scope": 7, "skipped": 2})
    if path == "/api/review/bulk":
        if route.request.method == "POST":
            return route.fulfill(status=202, json={"operation_id": "review-default", "status": "queued"})
        return route.fulfill(json={
            "status": "completed", "phase": "completed", "processed": 7, "total": 7,
            "approved": 5, "progress": 100,
            "result": {"approved": 5, "skipped": 2, "requested": 7},
        })
    if path.startswith("/api/review/bulk/"):
        return route.fulfill(json={
            "status": "completed", "phase": "completed", "processed": 7, "total": 7,
            "approved": 5, "progress": 100,
            "result": {"approved": 5, "skipped": 2, "requested": 7},
        })
    if path == "/api/package/open-folder":
        return route.fulfill(json={"path": "I:/Planescape/generated/packages"})
    return route.fulfill(json={"ok": True})


@pytest.mark.parametrize("width", [390, 1366])
def test_original_filter_preview_and_override(width):
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.set_default_timeout(3000)
        page.route("**/*", studio_route)
        page.goto("http://studio.local/")
        page.evaluate("""() => {
            byId('interfaceLoading').hidden = true;
            refreshCharacters = async () => {};
            refreshSummary = async () => {};
            showToast = () => {};
            ui.page = 3;
        }""")
        with page.expect_request("**/api/dialogues?*dubbing=original*") as sent:
            page.select_option("#dubbingFilter", "original")
        assert "page=1&" in sent.value.url
        card = page.locator("[data-line=test]")
        voiceSampleCard = card.locator("[data-voice-line]")
        assert "voice-use-compact" in voiceSampleCard.get_attribute("class")
        assert "Ustaw jako próbkę" in voiceSampleCard.inner_text()
        assert "Anna" in voiceSampleCard.get_attribute("aria-label")
        assert card.locator("[data-select]").is_disabled()
        assert page.locator("#selectPageButton").is_disabled()
        assert not card.locator("[data-exclude]").count()
        assert card.locator(".original-dubbing audio").get_attribute("src") == "/api/game-voices/ANA000/audio"
        assert "ANA000" in card.inner_text()
        with page.expect_request("**/api/dialogues?*voice_structure=mixed*") as filtered:
            page.select_option("#voiceStructureFilter", "mixed")
        assert "voice_structure=mixed" in filtered.value.url
        page.evaluate("""() => {
            window.dialogueRefreshCalls = 0;
            const originalRenderDialogues = renderDialogues;
            renderDialogues = (...args) => { window.dialogueRefreshCalls += 1; return originalRenderDialogues(...args); };
        }""")
        with page.expect_request("**/api/selection/without-audio") as selection:
            page.click("#selectMixedWithoutAudioButton")
        assert selection.value.post_data_json["voice_structure"] == "mixed"
        page.wait_for_function("() => byId('operationProgress').hidden")
        page.evaluate("dialogueRefreshCalls = 0")
        assert page.evaluate("""() => ['.toolbar-filter-group','#originalDubbingBulkActions','.original-dubbing'].every(selector => {
            const node = document.querySelector(selector);
            return node.scrollWidth <= node.clientWidth && node.getBoundingClientRect().right <= innerWidth;
        })""")
        page.evaluate("""() => {
            window.originalDubbingPlayer = document.querySelector('[data-line=test] .original-dubbing audio');
            Object.defineProperty(originalDubbingPlayer, 'paused', { configurable:true, get() { return !this.__playing; } });
            Object.defineProperty(originalDubbingPlayer, 'currentTime', { configurable:true, get() { return this.__testTime || 0; }, set(value) { this.__testTime = value; } });
            originalDubbingPlayer.play = () => { originalDubbingPlayer.__playing = true; return Promise.resolve(); };
            originalDubbingPlayer.pause = () => { originalDubbingPlayer.__playing = false; originalDubbingPlayer.dispatchEvent(new Event('pause')); };
            originalDubbingPlayer.currentTime = 3.5;
            window.releaseSummaryRefresh = null;
            refreshSummary = () => new Promise(resolve => { window.releaseSummaryRefresh = resolve; });
        }""")
        with page.expect_request("**/api/dialogues/test/translation") as update:
            card.locator("[data-replace-original]").click()
        assert update.value.post_data_json == {"replace_original": True}
        page.wait_for_function("() => typeof releaseSummaryRefresh === 'function'")
        page.evaluate("originalDubbingPlayer.play(); releaseSummaryRefresh()")
        page.wait_for_function("() => !document.querySelector('[data-line=test] [data-replace-original]').disabled")
        playback = page.evaluate("""() => {
            const player = document.querySelector('[data-line=test] .original-dubbing audio');
            return { sameNode:player === originalDubbingPlayer, connected:player.isConnected, paused:player.paused, time:player.currentTime, refreshes:dialogueRefreshCalls };
        }""")
        assert playback == {"sameNode": True, "connected": True, "paused": False, "time": 3.5, "refreshes": 1}
        page.evaluate("originalDubbingPlayer.pause()")
        page.wait_for_function("() => dialogueRefreshCalls > 0")
        page.wait_for_function("() => byId('protectedOriginals').textContent.includes('112')")
        page.evaluate("""() => {
            ui.items = [{ ...ui.items[0], dubbing_protected:false, replace_original:true, excluded:false, reviewable_audio:true, status:'stale' }];
            renderDialogues();
        }""")
        assert card.locator("[data-select]").is_enabled()
        assert card.locator("[data-replace-original]").is_checked()
        assert card.locator("[data-exclude]").is_visible()
        exclusionCard = card.locator("[data-exclude]")
        assert "package-exclusion-button" in exclusionCard.get_attribute("class")
        assert "Wyklucz z paczki" in exclusionCard.inner_text()
        assert exclusionCard.locator("small").count() == 0
        approvalCard = card.locator("[data-review]")
        assert "audio-approval-button" in approvalCard.get_attribute("class")
        assert "Zatwierdź zapisane audio" in approvalCard.inner_text()
        assert approvalCard.locator("small").count() == 0
        assert not card.locator(".audio-row [data-review]").count()
        page.evaluate("() => { refreshSummary = async () => { throw new Error('summary unavailable'); }; }")
        with page.expect_request("**/api/dialogues/test/translation") as update:
            with page.expect_request("**/api/dialogues?*"):
                card.locator("[data-replace-original]").evaluate("node => node.click()")
        assert update.value.post_data_json == {"replace_original": False}
        page.click("#clearFiltersButton")
        assert page.input_value("#dubbingFilter") == ""
        assert page.input_value("#voiceStructureFilter") == ""
        browser.close()


@pytest.mark.parametrize("width", [390, 1366])
def test_select_all_filtered_results_and_approve_selected_audio(width):
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": width, "height": 900})
        page.set_default_timeout(3000)
        page.route("**/*", studio_route)
        page.goto("http://studio.local/")
        page.evaluate("""() => {
          byId('interfaceLoading').hidden = true;
          refreshDialogues = async () => {};
          refreshCharacters = async () => {};
          refreshSummary = async () => {};
          ui.groupId = 'companions';
          ui.speakerId = '';
          byId('dialogueSearch').value = 'Dakkon';
          ui.missingOnly = true;
          ui.hidePolishAudio = true;
          ui.longResrefOnly = true;
          ui.audioStatus = 'review';
          byId('voiceStructureFilter').value = 'mixed';
          byId('dubbingFilter').value = 'override';
          ui.total = 9;
          renderDialoguePageControls();
        }""")

        with page.expect_request("**/api/selection/filtered") as selection:
            page.click("#selectAllResultsButton")
        assert selection.value.post_data_json == {
            "speaker_id": "", "group_id": "companions", "q": "Dakkon",
            "missing_only": True, "hide_polish_audio": True, "long_resref_only": True,
            "audio_status": "review", "voice_structure": "mixed", "dubbing": "override",
            "selected": True,
        }
        page.wait_for_function("() => byId('selectedLabel').textContent === '7'")
        assert page.locator("#selectedLabel").inner_text() == "7"

        with page.expect_request("**/api/selection/filtered") as pending_audio:
            page.click("#selectPendingAudioButton")
        assert pending_audio.value.post_data_json["audio_status"] == "review"
        assert pending_audio.value.post_data_json["hide_polish_audio"] is False

        with page.expect_request("**/api/review/bulk") as approval:
            page.click("#approveSelectedButton")
        assert approval.value.post_data_json == {"scope": "selected", "track_progress": True}
        page.wait_for_function("() => byId('toast').textContent.includes('Zatwierdzono 5 nagrań')")
        assert "Zatwierdzono 5 nagrań" in page.locator("#toast").inner_text()

        with page.expect_request("**/api/review/bulk") as approve_all:
            page.click("#approveAllPendingAudioButton")
        assert approve_all.value.post_data_json == {"scope": "all", "track_progress": True}
        browser.close()


def test_bulk_audio_review_displays_live_approved_count():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.set_default_timeout(3000)
        status_reads = 0
        progress_route_requests = []

        def progress_route(route):
            path = urlparse(route.request.url).path
            progress_route_requests.append((path, route.request.method))
            if path == "/" or path.startswith("/static/"):
                return studio_route(route)
            if path == "/api/review/bulk" and route.request.method == "POST":
                return route.fulfill(status=202, json={"operation_id": "review-progress", "status": "queued"})
            if path == "/api/review/bulk/review-progress":
                nonlocal status_reads
                status_reads += 1
                if status_reads == 1:
                    return route.fulfill(json={
                        "status": "running", "phase": "approving", "processed": 12,
                        "total": 100, "eligible_total": 80, "approved": 12, "progress": 38,
                    })
                return route.fulfill(json={
                    "status": "completed", "phase": "completed", "processed": 100,
                    "total": 100, "eligible_total": 80, "approved": 80, "progress": 100,
                    "result": {"approved": 80, "skipped": 20, "requested": 100},
                })
            return studio_route(route)

        page.route("**/*", progress_route)
        page.goto("http://studio.local/")
        page.evaluate("""() => {
          byId('interfaceLoading').hidden = true;
          refreshSummary = async () => {};
          refreshDialogues = async () => {};
          refreshCharacters = async () => {};
          ui.selected = 100;
          renderBulkReviewControls();
          window.progressTextHistory = [];
          new MutationObserver(() => window.progressTextHistory.push(byId('operationProgressDetail').textContent))
            .observe(byId('operationProgressDetail'), {childList:true, characterData:true, subtree:true});
        }""")
        page.click("#approveAllPendingAudioButton")
        page.wait_for_timeout(700)

        assert "Zatwierdzono 80 nagrań" in page.locator("#toast").inner_text(), {
            "toast": page.locator("#toast").inner_text(),
            "requests": progress_route_requests,
            "history": page.evaluate("() => progressTextHistory"),
        }
        assert ("/api/review/bulk", "POST") in progress_route_requests
        assert ("/api/review/bulk/review-progress", "GET") in progress_route_requests
        assert any("Zatwierdzono 12 / 80" in text for text in page.evaluate("() => progressTextHistory"))
        browser.close()


def test_package_release_card_opens_the_mod_folder():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.set_default_timeout(3000)
        page.route("**/*", studio_route)
        page.goto("http://studio.local/")
        page.evaluate("byId('interfaceLoading').hidden = true")
        page.evaluate("""() => {
          byId('modBuildView').hidden = false;
          byId('interfaceLoading').hidden = true;
          ui.packageReleases = [{id:'release-1', version:'0.1.1', release_type:'full', archive:'voice.zip', bytes:10, line_count:2, archive_check:{status:'incomplete',message:'Brak 1 pliku w ZIP-ie.'}}];
          renderPackageReleaseHistory();
        }""")

        with page.expect_request("**/api/package/open-folder") as open_folder:
            page.locator("[data-package-open-folder]").click()

        assert open_folder.value.method == "POST"
        assert open_folder.value.post_data_json == {}
        browser.close()


def test_package_release_card_deletes_archive_after_confirmation(monkeypatch):
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.set_default_timeout(3000)
        page.route("**/*", studio_route)
        page.goto("http://studio.local/")
        page.evaluate("byId('interfaceLoading').hidden = true")
        page.evaluate("""() => {
          byId('modBuildView').hidden = false;
          ui.packageReleases = [{id:'release-1', version:'0.1.1', release_type:'full', archive:'voice.zip', bytes:10, line_count:2, archive_check:{status:'incomplete',message:'Brak 1 pliku w ZIP-ie.'}}];
          window.deletedReleaseRequest = null;
          window.confirm = () => true;
          api = async (path, options = {}) => {
            if (path === '/api/package/releases/release-1') {
              window.deletedReleaseRequest = {path, method: options.method};
              return {deleted:true, release_id:'release-1'};
            }
            return {releases: []};
          };
          renderPackageReleaseHistory();
        }""")

        assert page.locator(".mod-release-integrity[data-status='incomplete']").count() == 1
        assert page.locator(".mod-release-card a[href*='voice.zip']").count() == 0
        assert page.locator(".mod-release-card button:has-text('Pobierz ZIP')").is_disabled()
        page.locator("[data-package-delete-release='release-1']").click()

        assert page.evaluate("window.deletedReleaseRequest") == {"path": "/api/package/releases/release-1", "method": "DELETE"}
        assert page.locator("#packageReleaseHistory").inner_text().find("Brak zapisanych wydań") >= 0
        browser.close()


def test_standalone_nameless_release_is_an_explicit_build_scope():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.set_default_timeout(3000)
        page.route("**/*", studio_route)
        page.goto("http://studio.local/")
        page.evaluate("""() => {
          byId('interfaceLoading').hidden = true;
          byId('modBuildView').hidden = false;
          ui.packageReady = true;
          ui.packageJobId = null;
          refreshPackageBuildJobs = async () => {};
          pollPackageBuild = async () => {};
          window.sentBuildPayload = null;
          api = async (path, options = {}) => {
            if (path === '/api/package/build') {
              window.sentBuildPayload = JSON.parse(options.body);
              return {job_id: 'test-job'};
            }
            return {releases: []};
          };
        }""")

        page.select_option("#packageScope", "nameless")
        assert not page.locator("#packageReleaseType").is_disabled()
        assert page.locator("#packageNamelessPreview").is_checked()
        assert page.locator("#packageGameStrrefToggle").is_checked()
        assert not page.locator("#packageGameStrrefToggle").is_disabled()
        assert "tylko aktualne" in page.locator("#packageReleaseTypeHint").inner_text()
        page.evaluate("updatePackageReleaseControls(true)")
        page.locator("#buildPackageButton").click()
        page.wait_for_function("window.sentBuildPayload !== null")
        assert page.evaluate("window.sentBuildPayload.package_scope") == "nameless"
        assert page.evaluate("window.sentBuildPayload.game_strref_toggle") is True
        page.fill("#packageVersion", "7.8.9")
        page.select_option("#packageScope", "characters")
        assert page.locator("#packageVersion").input_value() == "7.8.9"
        assert page.locator("#packageNamelessPreview").is_disabled()
        assert not page.locator("#packageGameStrrefToggle").is_disabled()
        browser.close()


def test_override_cards_highlight_immediately_and_bulk_action_uses_active_filters():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise
        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.set_default_timeout(3000)
        page.route("**/*", studio_route)
        page.goto("http://studio.local/")
        page.evaluate("""() => {
            byId('interfaceLoading').hidden = true;
            refreshCharacters = async () => {};
            refreshSummary = async () => {};
            refreshPackageReadiness = async () => {};
            refreshDialogues = async () => {};
            showToast = () => {};
            ui.jobId = null;
            ui.total = 1;
            ui.items = [{
                id:'test', speaker_id:'deion', speaker_name:'Deion', group_name:'NPC', strref:42,
                original_dubbing:'DEI042', dubbing_protected:false, excluded:false, manually_excluded:false,
                replace_original:false, voice_segments:[], polish_text:'Tekst', source_polish_text:'Tekst',
                english_text:'Line', polish_text_missing:false, status:'waiting', selected:false
            }];
            renderDialogues();
        }""")
        card = page.locator("[data-line=test]")
        assert "has-original-dubbing-override" not in card.get_attribute("class")
        page.evaluate("""() => {
            const checkbox = document.querySelector('[data-line=test] [data-replace-original]');
            checkbox.checked = true;
            checkbox.dispatchEvent(new Event('change', { bubbles:true }));
        }""")
        assert "has-original-dubbing-override" in card.get_attribute("class")
        with page.expect_request("**/api/dialogues/dubbing-protection") as request:
            page.evaluate("""() => {
                ui.speakerId = 'deion';
                ui.groupId = 'companions';
                ui.search = 'deion';
                byId('dialogueSearch').value = 'deion';
                ui.missingOnly = true;
                ui.hidePolishAudio = true;
                ui.longResrefOnly = true;
                ui.audioStatus = 'review';
                byId('voiceStructureFilter').value = 'mixed';
                byId('dubbingFilter').value = 'protected';
                byId('allowOriginalDubbingOverrideButton').click();
            }""")
        assert request.value.post_data_json == {
            "replace_original": True,
            "speaker_id": "deion",
            "group_id": "companions",
            "q": "deion",
            "missing_only": True,
            "hide_polish_audio": True,
            "long_resref_only": True,
            "audio_status": "review",
            "dubbing": "protected",
            "voice_structure": "mixed",
        }
        browser.close()


def test_missing_bulk_filter_endpoint_fails_without_loading_all_dialogue_pages():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip(str(error))
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.set_default_timeout(3000)

        dialogue_requests = []

        def legacy_route(route):
            path = urlparse(route.request.url).path
            if path == "/api/selection/filtered":
                return route.fulfill(status=404, json={"detail": "Not Found"})
            if path == "/api/dialogues":
                dialogue_requests.append(route.request.url)
            return studio_route(route)

        page.route("**/*", legacy_route)
        page.goto("http://studio.local/")
        page.evaluate("""() => {
          byId('interfaceLoading').hidden = true;
          refreshDialogues = async () => {};
          refreshCharacters = async () => {};
          refreshSummary = async () => {};
          ui.audioStatus = 'review';
          ui.hidePolishAudio = true;
        }""")

        page.click("#selectPendingAudioButton")
        page.wait_for_function("() => byId('toast').textContent.includes('wymaga ponownego uruchomienia')")
        assert dialogue_requests == []
        browser.close()
