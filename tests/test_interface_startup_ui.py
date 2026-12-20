from pathlib import Path
from urllib.parse import urlparse

import pytest

playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


def test_restored_generation_poll_does_not_hold_completed_interface_overlay():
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
                return route.fulfill(body=script + "\nwindow.runInitForTest = init;", content_type="text/javascript")
            if path.startswith("/static/") and (WEB / Path(path).name).is_file():
                return route.fulfill(path=WEB / Path(path).name)
            return route.fulfill(json={"ok": True})

        page.route("**/*", serve)
        page.goto("http://studio.local/")
        result = page.evaluate("""async () => {
          window.startupTaskDefinitions = () => [['dialogues', 'dialogi', async () => {}]];
          window.restoreActiveGeneration = async () => true;
          window.restoreActiveAudioVersionDeletion = async () => false;
          window.restoreActiveAudioVersionSelection = async () => false;
          window.restoreActiveHybridDubbing = async () => false;
          let pollCalled = false;
          window.pollJob = () => {
            pollCalled = true;
            return new Promise(() => {});
          };
          const startup = runInitForTest();
          const startedAt = performance.now();
          while ((!byId('interfaceLoading').hidden || !pollCalled) && performance.now() - startedAt < 4000) {
            await new Promise(resolve => setTimeout(resolve, 25));
          }
          return {
            hidden:byId('interfaceLoading').hidden,
            progress:byId('interfaceLoadingPercent').textContent,
            completed:byId('interfaceLoadingCount').textContent,
            pollCalled,
            startupPending:startup instanceof Promise,
          };
        }""")
        browser.close()

    assert result["completed"] == "3 / 3", result
    assert result["progress"] == "100%"
    assert result["hidden"] is True
    assert result["pollCalled"] is True


def test_slow_summary_runs_after_the_initial_interface_is_available():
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
                return route.fulfill(body=script + "\nwindow.runInitForTest = init;", content_type="text/javascript")
            if path.startswith("/static/") and (WEB / Path(path).name).is_file():
                return route.fulfill(path=WEB / Path(path).name)
            return route.fulfill(json={"ok": True})

        page.route("**/*", serve)
        page.goto("http://studio.local/")
        result = page.evaluate("""async () => {
          window.matchMedia = () => ({matches:true});
          window.startupTaskDefinitions = () => [
            ['runtime', 'status silnika', async () => {}],
            ['summary', 'podsumowanie', progress => new Promise(resolve => {
              window.finishSummary = resolve;
              progress(25, 'Indeksuję pliki audio: 3 600 / 14 404');
            })],
          ];
          window.restoreActiveGeneration = async () => false;
          window.restoreActiveAudioVersionDeletion = async () => false;
          window.restoreActiveAudioVersionSelection = async () => false;
          window.restoreActiveHybridDubbing = async () => false;
          const startup = runInitForTest();
          const startedAt = performance.now();
          while ((!byId('interfaceLoading').hidden || !window.finishSummary) && performance.now() - startedAt < 4000) {
            await new Promise(resolve => setTimeout(resolve, 10));
          }
          const beforeFinish = {
            overlayHidden:byId('interfaceLoading').hidden,
            progressVisible:!byId('operationProgress').hidden,
            label:byId('operationProgressLabel').textContent,
            detail:byId('operationProgressDetail').textContent,
          };
          window.finishSummary({total:14404});
          await startup;
          while (!byId('operationProgress').hidden) await new Promise(resolve => setTimeout(resolve, 10));
          return beforeFinish;
        }""")
        browser.close()

    assert result["overlayHidden"] is True, result
    assert result["progressVisible"] is True, result
    assert result["label"] == "Wczytuję podsumowanie aplikacji…", result
    assert "Indeksuję pliki audio: 3 600 / 14 404" in result["detail"], result


def test_interface_progress_tracks_reported_startup_work():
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
                return route.fulfill(body=script + "\nwindow.runInitForTest = init;", content_type="text/javascript")
            if path.startswith("/static/") and (WEB / Path(path).name).is_file():
                return route.fulfill(path=WEB / Path(path).name)
            return route.fulfill(json={"ok": True})

        page.route("**/*", serve)
        page.goto("http://studio.local/")
        result = page.evaluate("""async () => {
          window.matchMedia = () => ({matches:true});
          let reportProgress;
          let finishTask;
          window.startupTaskDefinitions = () => [['dialogues', 'dialogi', progress => new Promise(resolve => {
            reportProgress = progress;
            finishTask = resolve;
          })]];
          window.restoreActiveGeneration = async () => false;
          window.restoreActiveAudioVersionDeletion = async () => false;
          window.restoreActiveAudioVersionSelection = async () => false;
          window.restoreActiveHybridDubbing = async () => false;
          const startup = runInitForTest();
          while (!reportProgress) await new Promise(resolve => setTimeout(resolve, 10));
          const before = Number(byId('interfaceLoadingPercent').textContent.replace('%', ''));
          reportProgress(60, 'Skanuję pliki audio: 60 z 100');
          const after = Number(byId('interfaceLoadingPercent').textContent.replace('%', ''));
          const row = [...byId('interfaceLoadingLog').children].find(item => item.textContent.includes('dialogi'));
          const detail = row?.querySelector('.interface-loading-log-activity')?.textContent;
          finishTask();
          await startup;
          return {before, after, detail, final:byId('interfaceLoadingPercent').textContent};
        }""")
        browser.close()

    assert result["after"] > result["before"], result
    assert result["detail"] == "Skanuję pliki audio: 60 z 100", result
    assert result["final"] == "100%"


def test_interface_loading_timeout_releases_overlay_when_startup_task_hangs():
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
                return route.fulfill(body=script + "\nwindow.runInitForTest = init;", content_type="text/javascript")
            if path.startswith("/static/") and (WEB / Path(path).name).is_file():
                return route.fulfill(path=WEB / Path(path).name)
            return route.fulfill(json={"ok": True})

        page.route("**/*", serve)
        page.goto("http://studio.local/")
        result = page.evaluate("""async () => {
          window.matchMedia = () => ({matches:true});
          const nativeSetTimeout = window.setTimeout.bind(window);
          window.setTimeout = (callback, delay, ...args) => nativeSetTimeout(callback, delay >= 60000 ? 20 : delay, ...args);
          window.startupTaskDefinitions = () => [['dialogues', 'dialogi', async () => new Promise(() => {})]];
          window.restoreActiveGeneration = async () => false;
          window.restoreActiveAudioVersionDeletion = async () => false;
          window.restoreActiveAudioVersionSelection = async () => false;
          window.restoreActiveHybridDubbing = async () => false;
          window.showToast = () => {};
          await runInitForTest();
          const row = [...byId('interfaceLoadingLog').children].find(item => item.textContent.includes('dialogi'));
          return {hidden:byId('interfaceLoading').hidden, stageState:row?.dataset.state, error:row?.querySelector('.interface-loading-log-error')?.textContent};
        }""")
        browser.close()

    assert result["hidden"] is True, result
    assert result["stageState"] == "error", result
    assert "125 s" in result["error"], result


def test_progress_api_aborts_a_request_that_stops_responding():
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
        result = page.evaluate("""async () => {
          const nativeSetTimeout = window.setTimeout.bind(window);
          window.setTimeout = (callback, delay, ...args) => nativeSetTimeout(callback, delay === 120000 ? 20 : delay, ...args);
          let aborted = false;
          window.fetch = (_path, options) => new Promise((_resolve, reject) => {
            options.signal.addEventListener('abort', () => {
              aborted = true;
              reject(options.signal.reason);
            }, {once:true});
          });
          let error = '';
          try { await api('/api/stalled', {}); }
          catch (caught) { error = caught.message; }
          return {aborted, error};
        }""")
        browser.close()

    assert result["aborted"] is True, result
    assert "120 s" in result["error"], result


def test_progress_api_passes_server_activity_detail_to_the_loading_ui():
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
        result = page.evaluate("""async () => {
          const events = [
            {type:'progress', completed:42, total:100, detail:'Indeksuję pliki audio: 42 / 100'},
            {type:'complete', result:{}}
          ].map(event => `data: ${JSON.stringify(event)}\\n\\n`).join('');
          window.fetch = async () => new Response(events, {headers:{'content-type':'text/event-stream'}});
          let update;
          await apiWithProgressStream('/api/summary/progress', (percent, detail) => { update = {percent, detail}; });
          return update;
        }""")
        browser.close()

    assert result == {"percent": 42, "detail": "Indeksuję pliki audio: 42 / 100"}, result
