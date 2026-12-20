"""Ensure loaded model cards expose a direct memory release action."""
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


def test_loaded_model_card_exposes_unload_action_and_refreshes_by_model_id():
    with playwright.sync_playwright() as runtime:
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
        result = page.evaluate("""() => {
            byId('localModelsView').hidden = false;
            ui.localModels = [
                { id:'drama3-q4', kind:'TTS', name:'Drama 3 · Q4_K_S', loaded:true, state:'loaded', purpose:'Synteza', path:'models/q4' },
                { id:'drama3-q3', kind:'TTS', name:'Drama 3 · Q3_K_S', loaded:true, state:'unloading', purpose:'Synteza', path:'models/q3' },
                { id:'whisper', kind:'ASR', name:'Whisper', loaded:false, state:'downloaded', purpose:'Transkrypcja', path:'models/whisper' }
            ];
            window.unloadActions = [];
            window.runLocalModelAction = (model) => window.unloadActions.push(model.id);
            renderLocalModelCards();
            const cards = [...document.querySelectorAll('#localModelCards .local-model-card')];
            const unload = cards[0].querySelector('.local-model-unload');
            unload.click();
            const busyUnload = cards[1].querySelector('.local-model-unload');
            return {
                cardCount: cards.length,
                loadedActionCount: document.querySelectorAll('.local-model-unload').length,
                label: unload.textContent,
                busyLabel: busyUnload.textContent,
                busyDisabled: busyUnload.disabled,
                actions: window.unloadActions,
                selectedCardIsButton: cards[0].querySelector('.local-model-card-select') instanceof HTMLButtonElement
            };
        }""")
        assert result == {
            "cardCount": 3,
            "loadedActionCount": 2,
            "label": "Wyłącz i zwolnij pamięć",
            "busyLabel": "Zwalnianie pamięci",
            "busyDisabled": True,
            "actions": ["drama3-q4"],
            "selectedCardIsButton": True,
        }
        page.set_viewport_size({"width": 390, "height": 844})
        card_bounds = page.locator("#localModelCards .local-model-card").first.bounding_box()
        assert card_bounds is not None
        assert card_bounds["x"] >= 0
        assert card_bounds["x"] + card_bounds["width"] <= 390
        browser.close()
