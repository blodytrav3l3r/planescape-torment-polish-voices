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
