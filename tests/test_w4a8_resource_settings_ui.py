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
            return {vram_cache_gb:18, ram_budget_gb:35, storage_mode:'pinned_ram', disk_cache_gb:16, parallel_lines:8, ram_budget_enforced:false};
          };
          await refreshW4a8ResourceSettings();
          const initial = {
            vram: form.elements.namedItem('vram_cache_gb').value,
            ram: form.elements.namedItem('ram_budget_gb').value,
            mode: form.elements.namedItem('storage_mode').value,
            diskCache: form.elements.namedItem('disk_cache_gb').value,
            parallelLines: form.elements.namedItem('parallel_lines').value,
          };
          const parallel = form.elements.namedItem('parallel_lines');
          form.elements.namedItem('storage_mode').value = 'pageable_ram';
          form.elements.namedItem('storage_mode').dispatchEvent(new Event('change', {bubbles:true}));
          const disabledForPageableRam = parallel.disabled && parallel.value === '1';
          form.elements.namedItem('storage_mode').value = 'pinned_ram';
          form.elements.namedItem('storage_mode').dispatchEvent(new Event('change', {bubbles:true}));
          form.elements.namedItem('vram_cache_gb').value = '18';
          form.elements.namedItem('ram_budget_gb').value = '34';
          form.elements.namedItem('storage_mode').value = 'pinned_ram';
          form.elements.namedItem('disk_cache_gb').value = '3';
          form.elements.namedItem('parallel_lines').value = '4';
          form.dispatchEvent(new Event('submit', {bubbles:true, cancelable:true}));
          await new Promise(resolve => setTimeout(resolve, 0));
          return {
            initial, saved:saved[0], disabledForPageableRam, text:panel.innerText,
            formWidth:form.clientWidth, formScrollWidth:form.scrollWidth,
            panelWidth:panel.clientWidth, panelScrollWidth:panel.scrollWidth,
          };
        }""")

        assert result["initial"] == {"vram": "18", "ram": "35", "mode": "pinned_ram", "diskCache": "16", "parallelLines": "8"}
        assert result["saved"] == {"vram_cache_gb": 18, "ram_budget_gb": 34, "storage_mode": "pinned_ram", "disk_cache_gb": 3, "parallel_lines": 4}
        assert result["disabledForPageableRam"] is True
        assert "stronic" in result["text"].lower()
        assert "wspólnego seeda bazowego" in result["text"].lower()
        assert result["formScrollWidth"] <= result["formWidth"]
        assert result["panelScrollWidth"] <= result["panelWidth"]
        browser.close()


def test_w4a8_resource_ui_offers_disk_cache_without_removing_ram_modes():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.goto("about:blank")
        page.set_content((WEB / "index.html").read_text(encoding="utf-8"))
        options = page.locator("#w4a8StorageMode option").all_text_contents()
        assert any("przypięte w ram" in option.lower() for option in options)
        assert any("nieprzypięte w ram" in option.lower() for option in options)
        assert any("dysk" in option.lower() for option in options)
        assert page.locator('[name="disk_cache_gb"]').count() == 1
        assert page.locator("#w4a8DiskCacheField").is_hidden()
        browser.close()
