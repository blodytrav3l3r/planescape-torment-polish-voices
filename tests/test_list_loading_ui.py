"""Exercise the shared popup used while project lists are loading."""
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
    return route.fulfill(json={"ok": True})


def test_shared_list_loading_popup_tracks_parallel_loads():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise
        page = browser.new_page(viewport={"width": 1000, "height": 800})
        page.set_default_timeout(3000)
        page.route("**/*", studio_route)
        page.goto("http://studio.local/")
        page.evaluate("""() => {
            byId('interfaceLoading').hidden = true;
            window.finishDialogues = null;
            window.finishCharacters = null;
            window.dialoguesTask = withListLoading('Wczytuję dialogi…', () => new Promise(resolve => { finishDialogues = resolve; }));
            window.charactersTask = withListLoading('Wczytuję postacie…', () => new Promise(resolve => { finishCharacters = resolve; }));
        }""")
        page.wait_for_function("() => !byId('listLoadingPopup').hidden")
        assert "postacie" in page.locator("#listLoadingTitle").inner_text().lower()
        assert "2" in page.locator("#listLoadingDetails").inner_text()
        page.evaluate("finishCharacters()")
        page.wait_for_function("() => !byId('listLoadingPopup').hidden && byId('listLoadingDetails').textContent.includes('1')")
        page.evaluate("finishDialogues()")
        page.wait_for_function("() => byId('listLoadingPopup').hidden")
        browser.close()
