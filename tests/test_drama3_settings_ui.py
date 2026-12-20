"""Browser checks for the Drama 3 disk-backed expert settings."""
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


@pytest.mark.parametrize("width", [390, 1366])
def test_disk_expert_toggle_and_cache_are_loaded_and_saved_with_correct_types(width):
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": width, "height": 900})

        def serve(route):
            path = route.request.url.split("?", 1)[0].split("studio.local", 1)[-1]
            if path in {"", "/"}:
                return route.fulfill(path=WEB / "index.html")
            if path == "/static/app.js":
                script = (WEB / "app.js").read_text(encoding="utf-8").rsplit("\ninit();", 1)[0]
                return route.fulfill(body=script, content_type="text/javascript")
            if path.startswith("/static/") and (WEB / Path(path).name).is_file():
                return route.fulfill(path=WEB / Path(path).name)
            return route.fulfill(json={"ok": True})

        page.route("**/*", serve)
        page.goto("http://studio.local/")
        result = page.evaluate("""async () => {
          const panel = document.getElementById('drama3SettingsPanel');
          panel.hidden = false;
          const form = document.getElementById('drama3SettingsForm');
          const toggle = form.elements.namedItem('disk_experts');
          const cache = form.elements.namedItem('expert_cache_size');
          const saved = [];
          window.api = async (path, options = {}) => {
            if (options.method === 'PUT') saved.push(JSON.parse(options.body));
            return path === '/api/drama3/settings'
              ? {disk_experts:false, expert_cache_size:8, cpu_expert_layers_q3:0,
                 cpu_expert_layers_q4:4, context_length:2048, max_tokens:1024,
                 temperature:1, top_p:0.9, text_chunk_size:128}
              : {ok:true};
          };
          await refreshDrama3Settings();
          const initiallyChecked = toggle.checked;
          toggle.checked = true;
          cache.value = '12';
          form.dispatchEvent(new Event('submit', {bubbles:true, cancelable:true}));
          await new Promise(resolve => setTimeout(resolve, 0));
          return {initiallyChecked, saved:saved[0], formWidth:form.clientWidth,
                  formScrollWidth:form.scrollWidth, panelWidth:panel.clientWidth,
                  panelScrollWidth:panel.scrollWidth};
        }""")

        assert result["initiallyChecked"] is False
        assert result["saved"]["disk_experts"] is True
        assert result["saved"]["expert_cache_size"] == 12
        assert isinstance(result["saved"]["expert_cache_size"], int)
        assert result["formScrollWidth"] <= result["formWidth"]
        assert result["panelScrollWidth"] <= result["panelWidth"]
        browser.close()
