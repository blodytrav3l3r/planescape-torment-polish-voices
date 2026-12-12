"""Optional Chromium smoke test for the Voice Design sample flow."""
from pathlib import Path
from urllib.parse import urlparse

import pytest

playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


@pytest.mark.parametrize("width", [390, 1366])
def test_voice_design_form_and_candidate_transcript_fit_in_both_locales(width):
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.route("**/*", serve_studio)
        page.goto("http://studio.local/")
        page.evaluate("""() => {
            document.body.replaceChildren(byId('voiceLibraryView'));
            byId('voiceLibraryView').hidden = false;
            byId('voiceSampleLibrary').hidden = false;
            byId('voiceSampleLibrary').querySelector('.voice-library-add').open = true;
            const sample = {
                id: 'design-sample', text: 'Witaj w Sigil.', spoken_text: 'Witaj w Sigil.',
                description: 'A calm, low-pitched voice', transcript: '', transcript_verified: false,
                origin: 'voice-design', model_id: 'openbmb/VoxCPM2', model_version: '2.0.3',
                engine_id: 'voxcpm2', language: 'pl', controls: {inference_steps: 18, cfg_value: 1.6},
                created_at: '2026-12-12T12:00:00+01:00', audio_url: '/sample.wav', is_active: false
            };
            renderVoiceSamples([sample], 'dakkon');
        }""")

        assert page.locator("#voiceDesignDescription").count() == 1
        assert page.locator("#voiceDesignText").count() == 1
        assert page.locator("#designVoiceSample").is_visible()
        assert "A calm, low-pitched voice" in page.locator("#voiceSamples .voice-sample-card").inner_text()
        assert page.locator("#voiceSamples .voice-design-transcript textarea").input_value() == "Witaj w Sigil."
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        page.evaluate("StudioI18n.setLocale('en')")
        assert "Design a voice from a description" in page.locator("#voiceDesignTitle").inner_text()
        assert "Confirm transcript" in page.locator("#voiceSamples .voice-design-transcript").inner_text()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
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
    return route.fulfill(json={"ok": True})
