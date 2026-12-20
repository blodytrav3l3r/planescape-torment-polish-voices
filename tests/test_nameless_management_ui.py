from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


def test_nameless_filters_selection_and_bulk_review_are_available_and_responsive():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})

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
          const view = byId('namelessView');
          view.hidden = false;
          ui.jobId = null;
          const selectedRequests = [];
          const reviews = [];
          window.api = async (path, options = {}) => {
            if (path.startsWith('/api/nameless/selectable-refs?')) {
              selectedRequests.push(new URLSearchParams(path.split('?')[1]).get('status'));
              return {refs:[242, 243], total:3, selectable_total:2};
            }
            if (path === '/api/nameless/review' && options.method === 'PUT') {
              reviews.push(JSON.parse(options.body));
              return {updated:1, skipped:1, engine:'voxcpM2'};
            }
            throw new Error('Unexpected API request: ' + path);
          };
          window.showToast = () => {};
          window.refreshNameless = async () => {};
          byId('namelessSelectHasAudio').click();
          await new Promise(resolve => setTimeout(resolve, 0));
          const afterSelect = [...namelessSelection];
          byId('namelessApproveSelected').click();
          await new Promise(resolve => setTimeout(resolve, 0));
          const filters = [...document.querySelectorAll('[data-nameless-status]')].map(button => button.dataset.namelessStatus);
          const filterPanel = document.querySelector('.nameless-filter-panel');
          const bulkPanel = document.querySelector('.nameless-bulk-panel');
          return {
            filters,
            afterSelect,
            selectedRequests,
            reviews,
            selectionCleared: namelessSelection.size === 0,
            hasMissingSelector: Boolean(byId('namelessSelectMissing')),
            hasAudioSelector: Boolean(byId('namelessSelectHasAudio')),
            hasBulkApprove: Boolean(byId('namelessApproveSelected')),
            filterWidth: filterPanel.clientWidth,
            filterScrollWidth: filterPanel.scrollWidth,
            bulkWidth: bulkPanel.clientWidth,
            bulkScrollWidth: bulkPanel.scrollWidth,
          };
        }""")

        assert result["filters"] == ["all", "missing", "has_audio", "review", "approved", "uncertain"]
        assert result["selectedRequests"] == ["has_audio"]
        assert result["afterSelect"] == [242, 243]
        assert result["reviews"] == [{"strrefs": [242, 243], "approved": True}]
        assert result["selectionCleared"]
        assert result["hasMissingSelector"] and result["hasAudioSelector"] and result["hasBulkApprove"]
        assert result["filterScrollWidth"] <= result["filterWidth"]
        assert result["bulkScrollWidth"] <= result["bulkWidth"]

        page.set_viewport_size({"width": 390, "height": 844})
        mobile = page.evaluate("""() => ({
          filterWidth:document.querySelector('.nameless-filter-panel').clientWidth,
          filterScrollWidth:document.querySelector('.nameless-filter-panel').scrollWidth,
          bulkWidth:document.querySelector('.nameless-bulk-panel').clientWidth,
          bulkScrollWidth:document.querySelector('.nameless-bulk-panel').scrollWidth,
        })""")
        assert mobile["filterScrollWidth"] <= mobile["filterWidth"]
        assert mobile["bulkScrollWidth"] <= mobile["bulkWidth"]
        browser.close()


def test_nameless_responses_use_single_column_with_persistent_full_width_player():
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise

        page = browser.new_page(viewport={"width": 1366, "height": 900})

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
        result = page.evaluate(r"""() => {
          byId('namelessView').hidden = false;
          const list = byId('namelessList');
          list.innerHTML = namelessRowHtml({
            strref:282,
            polish:'Więc jak... widziałeś tu coś interesującego?',
            english:'Did you see anything interesting here?',
            status:'review',
            contexts:[],
            versions:[{id:'version-1',engine:'Drama 3 · W4A8',approved:false,audio_url:'/api/nameless/audio/282/version-1'}],
          });
          const row = list.querySelector('.nameless-row');
          const audio = row.querySelector('audio');
          let otherAudioPaused = false;
          const otherAudio = document.createElement('audio');
          otherAudio.pause = () => { otherAudioPaused = true; };
          document.body.append(otherAudio);
          audio.dispatchEvent(new Event('play'));
          return {
            columnCount:getComputedStyle(list).gridTemplateColumns.trim().split(/\s+/).length,
            audioVisible:Boolean(audio && audio.controls && !audio.hidden),
            audioWidth:audio?.getBoundingClientRect().width || 0,
            rowWidth:row?.getBoundingClientRect().width || 0,
            otherAudioPaused,
          };
        }""")
        page.set_viewport_size({"width": 390, "height": 844})
        mobile = page.evaluate(r"""() => {
          const list = byId('namelessList');
          const audio = list.querySelector('.nameless-version audio');
          return {
            columnCount:getComputedStyle(list).gridTemplateColumns.trim().split(/\s+/).length,
            audioVisible:Boolean(audio && audio.controls && !audio.hidden),
            audioWidth:audio?.getBoundingClientRect().width || 0,
            rowWidth:list.querySelector('.nameless-row')?.getBoundingClientRect().width || 0,
          };
        }""")
        browser.close()

    assert result["columnCount"] == 1, result
    assert result["audioVisible"] is True, result
    assert result["audioWidth"] >= result["rowWidth"] * 0.9, result
    assert result["otherAudioPaused"] is True, result
    assert mobile["columnCount"] == 1, mobile
    assert mobile["audioVisible"] is True, mobile
    assert mobile["audioWidth"] >= mobile["rowWidth"] * 0.9, mobile
