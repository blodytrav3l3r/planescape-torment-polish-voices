"""Optional Chromium smoke test for the local Polish voice picker."""
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


@pytest.mark.parametrize("width", [390, 1366])
def test_game_voice_picker_targets_selected_character(width):
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.set_default_timeout(2500)
        page.route("**/*", serve_studio)
        page.goto("http://studio.local/")
        page.evaluate("""() => {
            document.body.replaceChildren(byId('voiceLibraryView'));
            byId('voiceLibraryView').hidden = false;
            refreshCharacters = async () => {};
            showToast = () => {};
            ui.characters = [{speaker_id:'dak',speaker_name:"Dak'kon"}];
            ui.profileSpeakerId = 'dak';
            renderVoiceLibrary();
        }""")
        with page.expect_request("**/api/game-voices?*speaker_id=dak*scope=confirmed*"):
            page.locator('[data-voice-library-panel="gameVoiceLibrary"]').click()
        with page.expect_request("**/api/game-voices?*query=DAK*"):
            page.locator("#gameVoiceSearch").fill("DAK")
        card = page.locator("#gameVoiceLibrary article").first
        assert card.locator("audio").get_attribute("src") == "/api/game-voices/DAK205/audio"
        assert "Dak'kon" in card.locator("button[data-game-voice]").inner_text()
        assert "Dak'kon" in card.locator("button[data-game-hifi]").inner_text()
        assert "Polecany wzorzec" in card.inner_text()
        assert "DLG" in card.inner_text()
        assert "Dak'kon" in card.locator(".game-voice-owner").inner_text()
        assert "4,5 s" in card.inner_text()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        with page.expect_request("**/api/voices/dak/game-reference") as sent:
            card.locator("button[data-game-voice]").click()
        assert sent.value.post_data_json == {"id": "DAK205"}
        with page.expect_request("**/api/game-voices?*scope=probable*"):
            page.locator('[data-game-scope="probable"]').click()
        page.locator("#gameVoiceCards").get_by_text("Kod nagrania", exact=False).wait_for()
        with page.expect_request("**/api/game-voices?*scope=all*"):
            page.locator('[data-game-scope="all"]').click()
        with page.expect_request("**/api/game-voices?*owner=Morte*"):
            page.select_option("#gameVoiceOwner", "Morte")
        with page.expect_request("**/api/game-voices?*evidence=cre*"):
            page.select_option("#gameVoiceEvidence", "cre")
        with page.expect_request("**/api/game-voices?*quality=good*"):
            page.select_option("#gameVoiceQuality", "good")
        assert "Morte" in card.locator(".game-voice-owner").inner_text()
        assert "Dak'kon" in card.locator("button[data-game-voice]").inner_text()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.click("#gameVoiceClear")
        assert page.input_value("#gameVoiceOwner") == ""
        assert page.input_value("#gameVoiceQuality") == ""
        with page.expect_request("**/api/game-voices?*speaker_id=morte*scope=confirmed*"):
            page.evaluate("""() => {
                ui.characters = [{speaker_id:'morte',speaker_name:'Morte'}];
                ui.profileSpeakerId = 'morte';
                renderVoiceLibrary();
            }""")
        assert page.locator("#gameVoiceSearch").input_value() == ""
        assert "Morte" in card.locator("button[data-game-voice]").inner_text()
        assert "MRT001" in card.inner_text()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        with page.expect_request("**/api/game-voices?*speaker_id=narrator*scope=all*"):
            page.evaluate("""() => {
                ui.narratorProfile = {speaker_id:'narrator',speaker_name:'Narrator'};
                ui.profileSpeakerId = 'narrator';
                renderVoiceLibrary();
            }""")
        assert page.locator('[data-game-scope="confirmed"]').is_disabled()
        assert "Narrator" in card.locator("button[data-game-voice]").inner_text()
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
    if path == "/api/game-voices":
        params = parse_qs(urlparse(route.request.url).query)
        morte = params.get("speaker_id") == ["morte"] or params.get("owner") == ["Morte"]
        probable = params.get("scope") == ["probable"]
        item = {
            "id": "MRT001" if morte else "DAK205", "text": "Test", "duration_seconds": 4.5,
            "speaker_name": "Morte" if morte else "Dak'kon", "evidence": "prefix" if probable else "dlg",
            "quality": "good", "recommended": not probable,
        }
        return route.fulfill(json={"owners": ["Dak'kon", "Morte"], "items": [item], "total": 1, "counts": {"confirmed": 1, "probable": 1, "all": 2}})
    return route.fulfill(json={"ok": True})
