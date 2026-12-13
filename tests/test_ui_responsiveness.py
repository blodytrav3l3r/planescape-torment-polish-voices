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
