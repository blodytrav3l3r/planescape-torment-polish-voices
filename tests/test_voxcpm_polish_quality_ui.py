"""Keep Polish voice quality tools available without eager per-line requests."""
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


def test_saved_audio_candidates_load_only_when_expanded_and_survive_render():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.route("**/*", serve_studio)
        page.route("**/api/dialogues/test-line/audio-candidates", lambda route: route.fulfill(json={
            "line_id": "test-line",
            "candidates": [{
                "id": "a" * 32,
                "options": {"cfg_value": 1.5},
                "audio_url": "/candidate.wav",
                "created_at": "2026-12-14T12:00:00+01:00",
            }],
        }))
        page.goto("http://studio.local/")
        page.evaluate("""() => {
            document.body.replaceChildren();
            const list = document.createElement('div');
            document.body.append(list);
            renderDialogueListHtml(list, '<section class="line-synthesis-tools" data-line-id="test-line"><details data-audio-candidate-details><summary>Zapisane warianty porównawcze</summary><div class="audio-candidate-list" data-audio-candidate-list hidden></div></details></section>');
        }""")

        assert page.locator("audio[aria-label='Odsłuch wariantu 1']").count() == 0
        with page.expect_request("**/api/dialogues/test-line/audio-candidates") as request:
            page.locator("[data-audio-candidate-details] summary").click()
        assert request.value.method == "GET"
        page.locator("audio[aria-label='Odsłuch wariantu 1']").wait_for()
        assert page.locator("audio[aria-label='Odsłuch wariantu 1']").get_attribute("src") == "/candidate.wav"

        page.evaluate("""() => {
            const list = document.querySelector('[data-audio-candidate-details]').parentElement;
            renderDialogueListHtml(list, '<section class="line-synthesis-tools" data-line-id="test-line"><details data-audio-candidate-details><summary>Zapisane warianty porównawcze</summary><div class="audio-candidate-list" data-audio-candidate-list hidden></div></details></section>');
        }""")
        assert page.locator("[data-audio-candidate-details]").count() == 1
        with page.expect_request("**/api/dialogues/test-line/audio-candidates"):
            page.locator("[data-audio-candidate-details] summary").click()
        page.locator("audio[aria-label='Odsłuch wariantu 1']").wait_for()
        browser.close()
