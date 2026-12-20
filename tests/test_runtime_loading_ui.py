"""Browser checks for truthful model loading and stalled-process feedback."""
from pathlib import Path
from urllib.parse import urlparse

import pytest

playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


def test_runtime_loading_health_distinguishes_live_wait_from_stall():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})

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
        page.goto("http://studio.local/")
        result = page.evaluate("""() => {
          const health = document.getElementById('runtimeLoadHealth');
          if (!health) return {missing:true};
          renderRuntimeLoadHealth({load_process_state:'waiting_api', load_progress_age_seconds:10,
            load_elapsed_seconds:28, load_stalled:false});
          const healthy = {state:health.dataset.state, text:health.textContent};
          renderRuntimeLoadHealth({load_process_state:'checking', load_progress_age_seconds:46,
            load_elapsed_seconds:74, load_stalled:true});
          const stalled = {state:health.dataset.state, text:health.textContent};
          renderRuntimeLoadHealth({load_process_state:'waiting_api', load_process_state_age_seconds:70,
            load_progress_age_seconds:0, load_waiting_api_too_long:true, load_stage:'Uruchamiam ComfyUI'});
          return {healthy, stalled, apiWait:{state:health.dataset.state, text:health.textContent}};
        }""")
        browser.close()

    assert result.get("missing") is not True
    assert result["healthy"]["state"] == "active"
    assert "ComfyUI" in result["healthy"]["text"]
    assert "API" in result["healthy"]["text"]
    assert result["stalled"]["state"] == "stalled"
    assert "46 s" in result["stalled"]["text"]
    assert "zawieszenie" in result["stalled"]["text"].casefold()
    assert result["apiWait"]["state"] == "waiting"
    assert "API" in result["apiWait"]["text"]
    assert "70 s" in result["apiWait"]["text"]
    assert "dłużej" in result["apiWait"]["text"].casefold()


def test_model_loading_dialog_tracks_runtime_and_closes_on_terminal_status():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})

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
        page.goto("http://studio.local/")
        result = page.evaluate("""() => {
          const dialog = document.getElementById('modelLoadDialog');
          if (!dialog) return {missing:true};
          renderModelLoadingDialog({status:'loading', engine_id:'drama3-w4a8', load_stage:'Uruchamiam ComfyUI', load_progress:12,
            load_progress_age_seconds:2, load_elapsed_seconds:18});
          const started = {open:dialog.open, stage:document.getElementById('modelLoadDialogStage').textContent,
            percent:document.getElementById('modelLoadDialogPercent').textContent};
          renderModelLoadingDialog({status:'loading', engine_id:'drama3-w4a8', load_stage:'Wczytuję ekspertów', load_progress:58,
            load_progress_age_seconds:51, load_elapsed_seconds:70, load_stalled:true});
          const stalled = {open:dialog.open, stage:document.getElementById('modelLoadDialogStage').textContent,
            percent:document.getElementById('modelLoadDialogPercent').textContent,
            health:document.getElementById('modelLoadDialogHealth').textContent};
          renderModelLoadingDialog({status:'loaded', engine_id:'drama3-w4a8'});
          return {started, stalled, closed:!dialog.open};
        }""")
        browser.close()

    assert result.get("missing") is not True
    assert result["started"] == {"open": True, "stage": "Uruchamiam ComfyUI", "percent": "12%"}
    assert result["stalled"]["open"] is True
    assert result["stalled"]["stage"] == "Wczytuję ekspertów"
    assert result["stalled"]["percent"] == "58%"
    assert "zawieszenie" in result["stalled"]["health"].casefold()
    assert result["closed"] is True
