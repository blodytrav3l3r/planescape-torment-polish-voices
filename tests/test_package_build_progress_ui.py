from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


def test_package_build_ui_keeps_expanded_log_open_when_job_updates():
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
        log_open = page.evaluate("""() => {
          const job = {
            id:'package-build', state:'running', stage:'building', version:'0.1.3',
            completed:2, total:8,
            events:[{id:1,time:'10:00:00',level:'info',message:'Start'}], event_count:1,
            release_type:'full', include_weidu_exe:false,
          };
          ui.packageBuildJobs = [job];
          renderPackageBuildJobs();
          byId('packageBuildJobs').querySelector('[data-package-task-log]').open = true;
          job.events = [...job.events, {id:2,time:'10:00:01',level:'info',message:'Audio converted'}];
          job.event_count = 2;
          renderPackageBuildJobs();
          return byId('packageBuildJobs').querySelector('[data-package-task-log]').open;
        }""")
        browser.close()

    assert log_open is True
