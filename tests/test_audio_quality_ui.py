"""Optional browser smoke checks for the local audio quality report."""
from pathlib import Path
from urllib.parse import urlparse

import pytest

playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


@pytest.mark.parametrize("width", [390, 1366])
def test_audio_quality_check_shows_safe_local_report_without_reloading_view(width):
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise
        page = browser.new_page(viewport={"width": width, "height": 900})

        def serve(route):
            path = urlparse(route.request.url).path
            if path == "/":
                return route.fulfill(path=WEB / "index.html")
            if path == "/static/app.js":
                script = (WEB / "app.js").read_text(encoding="utf-8").rsplit("\ninit();", 1)[0]
                return route.fulfill(body=script, content_type="text/javascript")
            if path.startswith("/static/") and (WEB / Path(path).name).is_file():
                return route.fulfill(path=WEB / Path(path).name)
            return route.fulfill(json={"ok": True})

        page.route("**/*", serve)
        page.route("**/api/audio/test-line/quality-check", lambda route: route.fulfill(json={
            "line_id": "test-line",
            "recognized_text": "Wypowiedź <script>alert(1)</script>",
            "comparison": {"wer": 0.25, "cer": 0.1, "missing_words": ["słowo"], "extra_words": [], "repeated_words": ["bardzo"]},
            "waveform": {"duration_seconds": 4.2, "sample_rate": 24000, "warnings": ["możliwe przesterowanie"]},
            "informational_only": True,
        }))
        page.goto("http://studio.local/")
        page.evaluate("""() => {
          document.body.replaceChildren();
          const section = document.createElement('section');
          section.className = 'audio-quality-check';
          section.innerHTML = '<button class="button button-quiet" data-audio-quality="test-line">Sprawdź wymowę i jakość</button><div class="audio-quality-report" data-audio-quality-report="test-line" aria-live="polite"></div>';
          document.body.append(section);
          section.querySelector('button').addEventListener('click', () => checkAudioQuality(section.querySelector('button')));
        }""")

        page.locator("[data-audio-quality]").click()

        report = page.locator("[data-audio-quality-report]")
        report.get_by_text("WER 25%", exact=False).wait_for()
        assert "WER 25%" in report.inner_text()
        assert "słowo" in report.inner_text()
        assert "bardzo" in report.inner_text()
        assert report.locator("script").count() == 0
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()
