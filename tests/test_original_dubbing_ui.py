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
        assert card.locator("[data-select]").is_disabled()
        assert page.locator("#selectPageButton").is_disabled()
        assert not card.locator("[data-exclude]").count()
        assert card.locator(".original-dubbing audio").get_attribute("src") == "/api/game-voices/ANA000/audio"
        assert "ANA000" in card.inner_text()
        assert page.evaluate("""() => ['.toolbar-filter-group','.original-dubbing'].every(selector => {
            const node = document.querySelector(selector);
            return node.scrollWidth <= node.clientWidth && node.getBoundingClientRect().right <= innerWidth;
        })""")
        with page.expect_request("**/api/dialogues/test/translation") as update:
            card.locator("[data-replace-original]").evaluate("node => node.click()")
        assert update.value.post_data_json == {"replace_original": True}
        page.wait_for_function("() => byId('protectedOriginals').textContent.includes('112')")
        page.evaluate("""() => {
            ui.items = [{ ...ui.items[0], dubbing_protected:false, replace_original:true, excluded:false }];
            renderDialogues();
        }""")
        assert card.locator("[data-select]").is_enabled()
        assert card.locator("[data-replace-original]").is_checked()
        assert card.locator("[data-exclude]").is_visible()
        with page.expect_request("**/api/dialogues/test/translation") as update:
            card.locator("[data-replace-original]").evaluate("node => node.click()")
        assert update.value.post_data_json == {"replace_original": False}
        page.click("#clearFiltersButton")
        assert page.input_value("#dubbingFilter") == ""
        browser.close()
