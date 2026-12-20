from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


@pytest.mark.parametrize("width", [390, 1366])
def test_w4a8_resource_budget_loads_saves_and_explains_enforcement(width):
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
          const panel = document.getElementById('w4a8ResourcePanel');
          panel.hidden = false;
          const form = document.getElementById('w4a8ResourceForm');
          const saved = [];
          window.api = async (path, options = {}) => {
            if (options.method === 'PUT') {
              saved.push(JSON.parse(options.body));
              return {...saved[0], ram_budget_enforced:false};
            }
            return {vram_cache_gb:18, ram_budget_gb:32, storage_mode:'pageable_ram', ram_budget_enforced:false};
          };
          await refreshW4a8ResourceSettings();
          const initial = {
            vram: form.elements.namedItem('vram_cache_gb').value,
            ram: form.elements.namedItem('ram_budget_gb').value,
            mode: form.elements.namedItem('storage_mode').value,
          };
          form.elements.namedItem('vram_cache_gb').value = '18';
          form.elements.namedItem('ram_budget_gb').value = '34';
          form.elements.namedItem('storage_mode').value = 'pageable_ram';
          form.dispatchEvent(new Event('submit', {bubbles:true, cancelable:true}));
          await new Promise(resolve => setTimeout(resolve, 0));
          return {
            initial, saved:saved[0], text:panel.innerText,
            formWidth:form.clientWidth, formScrollWidth:form.scrollWidth,
            panelWidth:panel.clientWidth, panelScrollWidth:panel.scrollWidth,
          };
        }""")

        assert result["initial"] == {"vram": "18", "ram": "32", "mode": "pageable_ram"}
        assert result["saved"] == {"vram_cache_gb": 18, "ram_budget_gb": 34, "storage_mode": "pageable_ram"}
        assert "stronic" in result["text"].lower()
        assert result["formScrollWidth"] <= result["formWidth"]
        assert result["panelScrollWidth"] <= result["panelWidth"]
        browser.close()
