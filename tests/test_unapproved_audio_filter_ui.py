"""Exercise the unapproved recording filter through the dialogue toolbar."""

from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


def filter_route(route):
    path = urlparse(route.request.url).path
    if path == "/":
        return route.fulfill(path=WEB / "index.html")
    if path == "/static/app.js":
        script = (WEB / "app.js").read_text(encoding="utf-8").rsplit("\ninit();", 1)[0]
        return route.fulfill(body=script, content_type="text/javascript")
    if path.startswith("/static/") and (WEB / Path(path).name).is_file():
        return route.fulfill(path=WEB / Path(path).name)
    if path == "/api/dialogues":
        query = parse_qs(urlparse(route.request.url).query)
        if query.get("audio_status") != ["review"]:
            return route.fulfill(json={"items": [], "total": 0, "pages": 1})
        return route.fulfill(json={
            "items": [{
                "id": "pending-review", "speaker_id": "annah", "speaker_name": "Annah",
                "group_name": "Towarzysze", "strref": 42, "polish_text": "Próbka do odsłuchu.",
                "status": "review", "reviewable_audio": True, "generated_audio_url": "/audio/pending.wav",
            }],
            "total": 1,
            "pages": 1,
        })
    if path == "/api/package/readiness":
        return route.fulfill(json={"protected_originals": 0, "blockers": [], "ready": True})
    return route.fulfill(json={"ok": True})


def test_toolbar_filter_shows_only_unapproved_audio():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise
        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.set_default_timeout(3000)
        page.route("**/*", filter_route)
        page.goto("http://studio.local/")
        page.evaluate("""() => {
            byId('interfaceLoading').hidden = true;
            refreshCharacters = async () => {};
            refreshSummary = async () => {};
            showToast = () => {};
        }""")

        review_filter = page.locator("#unapprovedAudioFilterButton")
        with page.expect_request("**/api/dialogues?*audio_status=review*") as filtered_request:
            review_filter.click()

        assert "audio_status=review" in filtered_request.value.url
        assert review_filter.get_attribute("aria-pressed") == "true"
        pending_card = page.locator('[data-line="pending-review"]')
        pending_card.wait_for(state="visible")
        assert pending_card.count() == 1
        browser.close()
