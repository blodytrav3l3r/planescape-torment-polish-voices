"""Keep voice reference assignment responsive without reloading the full roster."""
from pathlib import Path
from urllib.parse import urlparse

import pytest

playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


def test_assigning_voice_reference_updates_only_the_selected_profile():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.route("**/*", serve_studio)
        page.goto("http://studio.local/")
        page.evaluate("""() => {
            window.fullRosterRefreshCalls = 0;
            ui.characters = [{
                speaker_id:'dak', speaker_name:"Dak'kon", voice_reference:null,
                voice_reference_url:null, voice_reference_audit:{status:'missing'}, voice_samples:[],
                generated:0, current_generated:0, stale_audio:0
            }];
            ui.profileSpeakerId = 'dak';
            ui.referenceOptionsSpeakerId = 'dak';
            refreshCharacters = async () => { fullRosterRefreshCalls += 1; };
            renderCharacters = () => {};
            renderVoiceProfile = () => {};
            renderVoiceLibrary = () => {};
            showToast = () => {};
        }""")

        with page.expect_request("**/api/voices/dak/reference") as request:
            page.evaluate("setVoiceReferenceCandidate('dak', 'line-1')")

        assert request.value.method == "PUT"
        result = page.evaluate("""() => ({
            fullRosterRefreshCalls,
            referenceKind:ui.characters[0].voice_reference?.kind,
            referenceLineId:ui.characters[0].voice_reference?.line_id,
            referenceUrl:ui.characters[0].voice_reference_url,
            auditStatus:ui.characters[0].voice_reference_audit?.status,
            audioCounts:[ui.characters[0].generated,ui.characters[0].current_generated,ui.characters[0].stale_audio],
            optionsSpeakerId:ui.referenceOptionsSpeakerId
        })""")
        assert result == {
            "fullRosterRefreshCalls": 0,
            "referenceKind": "mod",
            "referenceLineId": "line-1",
            "referenceUrl": "/api/media/voice/dak",
            "auditStatus": "clean_dialogue",
            "audioCounts": [8, 3, 5],
            "optionsSpeakerId": "",
        }
        browser.close()


def test_roster_refresh_uses_compact_endpoint_without_loading_all_voice_profiles():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.route("**/*", serve_studio)
        page.goto("http://studio.local/")
        result = page.evaluate("""async () => {
            const requests = [];
            window.api = async (path) => {
                requests.push(path);
                if (path === '/api/characters/roster') return {
                    characters:[{speaker_id:'dak',speaker_name:"Dak'kon",group_id:'companions',group_name:'Towarzysze',total:8,generated:0,reference_review:{status:'missing',message:'Brak audio.'}}],
                    narrator_review:{status:'narrator_unassigned',message:'Narrator wymaga próbki.'}
                };
                if (path === '/api/characters/localized-names') return {};
                if (path === '/api/characters') return [];
                return {speaker_id:'narrator',voice_reference:null,reference_audit:{status:'narrator_unassigned'},voice_samples:[]};
            };
            window.apiWithProgressStream = async (path) => { requests.push(path); return window.api('/api/characters/roster'); };
            renderCharacters = () => {};
            renderVoiceProfile = () => {};
            renderVoiceLibrary = () => {};
            await refreshCharactersData();
            return {requests,characterKeys:Object.keys(ui.characters[0] || {}),narratorLoaded:Boolean(ui.narratorProfile)};
        }""")

        assert result["requests"] == ["/api/characters/roster", "/api/characters/localized-names"]
        assert "voice_samples" not in result["characterKeys"]
        assert result["narratorLoaded"] is False
        browser.close()


def test_voice_settings_fetch_only_the_selected_character_detail():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.route("**/*", serve_studio)
        page.goto("http://studio.local/")
        result = page.evaluate("""async () => {
            const requests = [];
            ui.characters = [
                {speaker_id:'dak',speaker_name:"Dak'kon",reference_review:{status:'missing'}},
                {speaker_id:'ann',speaker_name:'Annah',reference_review:{status:'missing'}}
            ];
            ui.profileSpeakerId = 'dak';
            window.api = async (path) => {
                requests.push(path);
                return {speaker_id:'dak',speaker_name:"Dak'kon",voice_reference:{kind:'mod'},reference_audit:{status:'clean_dialogue'},voice_samples:[]};
            };
            renderCharacters = () => {};
            renderVoiceProfile = () => {};
            renderVoiceLibrary = () => {};
            await ensureVoiceProfile('dak');
            return {requests:Object.freeze([...requests]),loaded:Object.keys(ui.voiceProfilesBySpeaker)};
        }""")

        assert result == {"requests": ["/api/voices/dak"], "loaded": ["dak"]}
        browser.close()


def test_roster_refresh_discards_profile_response_started_before_refresh():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.route("**/*", serve_studio)
        page.goto("http://studio.local/")
        result = page.evaluate("""async () => {
            let resolveProfile;
            ui.characters = [];
            ui.voiceProfilesBySpeaker = {};
            ui.profileSpeakerId = 'dak';
            ui.activeTab = 'dialogues';
            window.api = async (path) => path === '/api/voices/dak'
                ? new Promise((resolve) => { resolveProfile = resolve; })
                : {characters:[],narrator_review:{status:'narrator_unassigned',message:'Brak próbki.'}};
            renderCharacters = () => {};
            renderVoiceProfile = () => {};
            renderVoiceLibrary = () => {};
            const staleRequest = ensureVoiceProfile('dak');
            await refreshCharactersData();
            resolveProfile({speaker_id:'dak',voice_reference:{kind:'mod'}});
            await staleRequest;
            return Object.keys(ui.voiceProfilesBySpeaker);
        }""")

        assert result == []
        browser.close()


def test_roster_refresh_discards_stale_voice_library_response():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.route("**/*", serve_studio)
        page.goto("http://studio.local/")
        result = page.evaluate("""async () => {
            let resolveCharacters;
            ui.voiceLibraryCharacters = null;
            ui.voiceLibraryNarrator = null;
            ui.voiceLibraryLoadPromise = null;
            ui.voiceLibraryGeneration = 0;
            window.api = async (path) => path === '/api/characters'
                ? new Promise((resolve) => { resolveCharacters = resolve; })
                : {speaker_id:'narrator',voice_samples:[]};
            renderVoiceLibrary = () => {};
            const staleRequest = ensureVoiceLibraryData();
            ui.voiceLibraryGeneration += 1;
            resolveCharacters([{speaker_id:'stale-character'}]);
            await staleRequest;
            return ui.voiceLibraryCharacters;
        }""")

        assert result is None
        browser.close()


def test_reviewing_one_line_applies_targeted_updates_without_full_refresh():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.route("**/*", serve_studio)
        page.goto("http://studio.local/")
        page.evaluate("""() => {
            window.fullRefreshCalls = 0;
            ui.items = [{id:'line-1', strref:2846, speaker_id:'dak', status:'approved', approved:true}];
            ui.characters = [{speaker_id:'dak', approved:4, generated:8, current_generated:6, stale_audio:2}];
            ui.summary = {approved:10, generated:20, completed:25, to_review:10, group_stats:[{id:'companions',approved:3,generated:8,to_review:4}]};
            refreshSummary = async () => { fullRefreshCalls += 1; };
            refreshDialogues = async () => { fullRefreshCalls += 1; };
            refreshCharacters = async () => { fullRefreshCalls += 1; };
            renderSummaryData = () => {};
            renderCharacters = () => {};
            showToast = () => {};
        }""")

        with page.expect_request("**/api/review/line-1") as request:
            page.evaluate("reviewLine('line-1', false)")

        assert request.value.method == "PUT"
        result = page.evaluate("""() => ({
            fullRefreshCalls,
            status:ui.items[0].status,
            approved:ui.items[0].approved,
            summary:[ui.summary.approved,ui.summary.generated,ui.summary.completed,ui.summary.to_review],
            characterApproved:ui.characters[0].approved
        })""")
        assert result == {
            "fullRefreshCalls": 0,
            "status": "stale",
            "approved": False,
            "summary": [9, 19, 24, 11],
            "characterApproved": 3,
        }
        browser.close()


def serve_studio(route):
    path = urlparse(route.request.url).path
    if path == "/":
        return route.fulfill(path=WEB / "index.html")
    if path == "/static/app.js":
        script = (WEB / "app.js").read_text(encoding="utf-8").rsplit("\ninit();", 1)[0]
        return route.fulfill(body=script, content_type="text/javascript")
    if path.startswith("/static/") and (WEB / Path(path).name).is_file():
        return route.fulfill(path=WEB / Path(path).name)
    if path == "/api/voices/dak/reference":
        return route.fulfill(json={
            "speaker_id": "dak",
            "voice_reference": {"kind": "mod", "line_id": "line-1", "transcript": "Hello there."},
            "reference_audit": {"status": "clean_dialogue", "message": "Czysty dialog."},
            "profile_is_custom": True,
            "suggested_sample_text": "Witaj.",
            "audio_url": "/api/media/voice/dak",
            "voice_samples": [],
            "audio_counts": {"generated": 8, "current_generated": 3, "stale_audio": 5},
        })
    if path == "/api/review/line-1":
        return route.fulfill(json={
            "approved": False,
            "speaker_id": "dak",
            "status": "stale",
            "audio_counts": {"approved": 3, "generated": 7, "current_generated": 6, "stale_audio": 3},
            "summary_delta": {"approved": -1, "generated": -1, "completed": -1, "to_review": 1, "group_id": "companions"},
        })
    return route.fulfill(json={"ok": True})
