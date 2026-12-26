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
          const audioFilterLabels = [...document.querySelectorAll('[data-nameless-status="missing"], [data-nameless-status="has_audio"], [data-nameless-status="outdated"]')].map(button => button.textContent.trim());
          const filterPanel = document.querySelector('.nameless-filter-panel');
          const bulkPanel = document.querySelector('.nameless-bulk-panel');
          return {
            filters,
            audioFilterLabels,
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

        assert result["filters"] == ["all", "missing", "has_audio", "outdated", "review", "approved", "uncertain"]
        assert result["audioFilterLabels"] == ["Bez audio", "Z audio", "Nieaktualne"]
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


def test_audio_tab_manages_nameless_versions_and_shows_each_format():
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
        result = page.evaluate("""() => {
          ui.namelessAudioActiveEngine = 'voxcpm2';
          const sample = {strref:65605,resref:'PN010045',status:'approved',polish:'Czyli dokąd?',english:'Like where?',versions:[{
            id:'a'.repeat(32),engine:'voxcpm2',current:true,approved:true,files:[
              {format:'wav',size_bytes:100,audio_url:'/wav'},
              {format:'ogg',size_bytes:20,audio_url:'/ogg'},
            ],
          }]};
          ui.namelessAudioItems = [sample];
          renderNamelessAudioRows([sample]);
          renderAudioConversionProgress({state:'running',stage:'converting',completed:4,total:12,skipped:0,failed:0,bytes_before:100,bytes_after:20,current_line_id:'nameless:65605'});
          const ids = ['namelessAudioSelectPage','namelessAudioSelectFiltered','namelessAudioSelectMissingOgg',
            'namelessAudioConvertSelected','namelessAudioApproveSelected','namelessAudioDeleteSelected',
            'namelessAudioSelectionCount'];
          return {
            controls:ids.map(id => Boolean(byId(id))),
            hasVersionRenderer:typeof renderNamelessAudioRows === 'function',
            markup:byId('namelessAudioList')?.innerHTML || '',
            formats:[...byId('namelessAudioList').querySelectorAll('.audio-nameless-file strong')].map(node => node.textContent),
            players:byId('namelessAudioList').querySelectorAll('audio[controls]').length,
            progress:byId('audioConversionStatus').textContent,
          };
        }""")
        browser.close()

    assert all(result["controls"]), result
    assert result["hasVersionRenderer"] is True
    assert result["formats"] == ["WAV", "OGG"], result
    assert result["players"] == 2, result
    assert "STRREF 65605" in result["progress"], result


def test_audio_tab_converts_selected_nameless_version_through_shared_conversion_job():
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
          const requests = [];
          const sample = {strref:65605,resref:'PN010045',status:'review',polish:'Czyli dokąd?',english:'Like where?',versions:[{
            id:'a'.repeat(32),engine:'voxcpm2',current:true,approved:false,files:[{format:'wav',size_bytes:100,audio_url:'/wav'}],
          }]};
          ui.namelessAudioItems = [sample];
          ui.namelessAudioActiveEngine = 'voxcpm2';
          window.confirm = () => true;
          window.showToast = () => {};
          window.api = async (path, options = {}) => {
            requests.push({path,body:options.body ? JSON.parse(options.body) : null});
            if (path === '/api/audio/conversions') return {job_id:'conversion-test'};
            if (path.startsWith('/api/nameless/responses?')) return {items:[],total:0,active_engine:'voxcpm2'};
            throw new Error('Unexpected API request: ' + path);
          };
          window.pollAudioConversion = async () => { ui.audioConversionJobId = ''; };
          renderNamelessAudioRows([sample]);
          const checkbox = byId('namelessAudioList').querySelector('[data-nameless-audio-select]');
          checkbox.checked = true;
          checkbox.dispatchEvent(new Event('change', {bubbles:true}));
          const approveEnabled = !byId('namelessAudioApproveSelected').disabled;
          await convertSelectedNamelessAudioToOgg();
          return {requests,approveEnabled,selected:ui.namelessAudioSelection.size};
        }""")
        browser.close()

    assert result["approveEnabled"] is True, result
    assert result["requests"][0]["path"] == "/api/audio/conversions", result
    assert result["requests"][0]["body"]["scope"] == "nameless_selected", result
    assert result["requests"][0]["body"]["nameless_items"] == [{"strref": 65605, "version": "a" * 32}], result


def test_nameless_generation_keeps_selected_responses_checked():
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
          ui.jobId = null;
          namelessSelection.add(242);
          byId('namelessList').innerHTML = namelessRowHtml({
            strref:242, polish:'Cześć.', english:'Hello.', contexts:[], versions:[],
            status:'missing', text_structure:'quoted', voice_assignment:'auto', voice_options:[],
            nameless_selectable:true,
          });
          updateNamelessSelection();
          let requestBody = null;
          window.api = async (path, options = {}) => {
            if (path === '/api/nameless/generate' && options.method === 'POST') {
              requestBody = JSON.parse(options.body);
              return {job_id:'test-job'};
            }
            throw new Error('Unexpected API request: ' + path);
          };
          window.restoreGenerationId = (jobId) => { ui.jobId = jobId; };
          window.pollJob = () => {};
          await startNamelessGeneration([...namelessSelection]);
          return {
            selected:[...namelessSelection],
            requestBody,
            label:byId('namelessGenerateSelected').textContent,
            checked:byId('namelessList').querySelector('[data-nameless-check="242"]').checked,
          };
        }""")

        assert result["requestBody"] == {"strrefs": [242]}
        assert result["selected"] == [242]
        assert result["label"] == "Generuj zaznaczone (1)"
        assert result["checked"]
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
        result = page.evaluate(r"""async () => {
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


def test_nameless_selects_all_audio_files_from_current_filters_without_page_limit():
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
          byId('namelessView').hidden = false;
          byId('namelessStatus').value = 'has_audio';
          byId('namelessStructure').value = 'quoted';
          const requested = [];
          window.api = async path => {
            requested.push(path);
            return {total:300,items:Array.from({length:300},(_,index)=>({strref:index+1,version:String(index).padStart(32,'a')}))};
          };
          window.showToast = () => {};
          byId('namelessSelectFilesAll').click();
          await new Promise(resolve => setTimeout(resolve, 0));
          return {count:namelessFileSelection.size,label:byId('namelessFileSelectionCount').textContent,request:requested[0]};
        }""")
        browser.close()

    assert result["count"] == 300, result
    assert "300 zaznaczonych plików audio" in result["label"], result
    assert "status=has_audio" in result["request"], result
    assert "structure=quoted" in result["request"], result


def test_nameless_bulk_includes_all_reviewable_filtered_responses():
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
          byId('namelessView').hidden = false;
          byId('namelessStatus').value = 'uncertain';
          const calls = [];
          window.api = async (path, options = {}) => {
            calls.push({path,body:options.body ? JSON.parse(options.body) : null});
            if (path.startsWith('/api/nameless/reviewable-refs?')) return {total:2,refs:[42,43]};
            if (path === '/api/nameless/attribution') return {updated:2,skipped:0,included:true};
            throw new Error('Unexpected API request: ' + path);
          };
          window.confirm = () => true;
          window.showToast = () => {};
          window.refreshNameless = async () => {};
          byId('namelessSelectReviewable').click();
          await new Promise(resolve => setTimeout(resolve, 0));
          const selected = [...namelessSelection];
          byId('namelessIncludeSelected').click();
          await new Promise(resolve => setTimeout(resolve, 0));
          return {selected,includeDisabled:byId('namelessIncludeSelected').disabled,calls};
        }""")
        browser.close()

    assert result["selected"] == [42, 43], result
    assert result["includeDisabled"] is False, result
    assert "status=uncertain" in result["calls"][0]["path"], result
    assert result["calls"][1]["body"] == {"strrefs": [42, 43], "include": True}, result


def test_mapped_uncertain_response_exposes_manual_bezimienny_attribution():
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
        result = page.evaluate(r"""async () => {
          const row = {
            strref:42, resref:'PN00002A', polish:'Ile?', english:'How much?', status:'missing', contexts:[
              {dialogue:'ATHUG', state:1, transition:2, speakers:[], mapped_speakers:['Athug']}
            ], versions:[], shared_with_npc:false, has_tokens:false, uncertain_context:true,
            dialogue_context_speakers:['Athug'], nameless_included:false, nameless_selectable:false,
          };
          byId('namelessList').innerHTML = namelessRowHtml(row);
          const root = byId('namelessList');
          const include = root.querySelector('[data-nameless-attribution="42"]');
          const selection = root.querySelector('[data-nameless-check="42"]');
          const mappingVisible = root.textContent.includes('Powiązany rozmówca: Athug');
          const explicitWarning = root.textContent.includes('nie potwierdza automatycznie autora kwestii');
          let request = null;
          window.api = async (path, options) => { request = {path, options}; return {ok:true}; };
          window.refreshNameless = async () => {};
          window.showToast = () => {};
          include.checked = true;
          include.dispatchEvent(new Event('change', {bubbles:true}));
          await new Promise(resolve => setTimeout(resolve, 0));
          const legacyIncluded = {...row, nameless_included:true};
          delete legacyIncluded.nameless_selectable;
          root.innerHTML = namelessRowHtml(legacyIncluded);
          const legacyIncludedCanGenerate = !root.querySelector('[data-nameless-generate="42"]').disabled;
          const sharedRow = {...row, strref:43, shared_with_npc:true, uncertain_context:false};
          root.innerHTML = namelessRowHtml(sharedRow);
          const sharedIncludeVisible = Boolean(root.querySelector('[data-nameless-attribution="43"]'));
          const sharedGenerationBlocked = root.querySelector('[data-nameless-generate="43"]').disabled;
          root.innerHTML = namelessRowHtml({...sharedRow, nameless_included:true, nameless_selectable:true});
          return {
            mappingVisible,
            explicitWarning,
            resrefVisible:root.textContent.includes('ResRef PN00002A'),
            includeEnabled:!include.disabled,
            generationBlocked:selection.disabled,
            legacyIncludedCanGenerate,
            sharedIncludeVisible,
            sharedGenerationBlocked,
            sharedIncludedCanGenerate:!root.querySelector('[data-nameless-generate="43"]').disabled,
            requestPath:request?.path,
            requestBody:JSON.parse(request?.options?.body || '{}'),
          };
        }""")
        browser.close()

    assert result == {
        "mappingVisible": True,
        "explicitWarning": True,
        "resrefVisible": True,
        "includeEnabled": False,
        "generationBlocked": True,
        "legacyIncludedCanGenerate": True,
        "sharedIncludeVisible": True,
        "sharedGenerationBlocked": True,
        "sharedIncludedCanGenerate": True,
        "requestPath": "/api/nameless/attribution/42",
        "requestBody": {"include": True},
    }
