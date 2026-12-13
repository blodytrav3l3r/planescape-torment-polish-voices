from pathlib import Path

import pytest


playwright = pytest.importorskip("playwright.sync_api")
WEB = Path(__file__).resolve().parents[1] / "web"


@pytest.mark.parametrize("width", [390, 1366])
def test_automatic_cue_and_inline_hiss_are_visible_and_editable(width):
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(channel="chrome")
        except playwright.Error as error:
            if "not found" in str(error):
                pytest.skip("Chrome is unavailable")
            raise
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.set_default_timeout(3000)

        def serve_studio(route):
            request_path = route.request.url.split("?", 1)[0].split("/", 3)[-1]
            if request_path == "":
                return route.fulfill(path=WEB / "index.html")
            if request_path.startswith("static/"):
                file_path = WEB / request_path.removeprefix("static/")
                if file_path.name == "app.js":
                    script = file_path.read_text(encoding="utf-8").rsplit("\ninit();", 1)[0]
                    return route.fulfill(body=script, content_type="text/javascript")
                if file_path.is_file():
                    return route.fulfill(path=file_path)
            return route.fulfill(status=404, body="not found")

        page.route("**/*", serve_studio)
        page.goto("http://studio.local/")
        page.evaluate("""() => {
            const cue = { label:'Automatyczna wskazówka z narracji EN', intent:'angry', delivery:'hiss', custom_instruction:'' };
            byId('interfaceLoading').hidden = true;
            ui.page = 1;
            ui.pages = 1;
            ui.total = 1;
            ui.items = [{
                id:'line-1', strref:42, speaker_id:'ignus', speaker_name:'Ignus', group_name:'Towarzysze', group_id:'companions',
                english_text:'Ignus hisses, "Stay here."', polish_text:'Powiedział <syk>zostań tutaj</syk>.',
                source_polish_text:'Powiedział zostań tutaj.', polish_text_missing:false, translation_overridden:true,
                excluded:false, silent_audio:false, selected:false, status:'waiting', reviewable_audio:false,
                voice_segments:[{role:'character', speaker_id:'ignus', speaker_name:'Ignus', segment_index:0, text:'zostań tutaj',
                    source_acting_cue:cue, acting_direction:cue, acting_direction_supported:true}],
                inline_voice_markup_supported:true, original_audio_url:null, generated_audio_url:null
            }];
            renderDialogues();
        }""")

        card = page.locator("[data-line=line-1]")
        assert card.locator("[data-acting-panel-line] > summary").inner_text().find("Gniewnie · Sycząco") >= 0
        assert card.locator("[data-acting-delivery]").input_value() == "hiss"
        assert card.locator("[data-translation-text]").input_value() == "Powiedział <syk>zostań tutaj</syk>."
        assert card.locator(".inline-voice-tools").get_attribute("data-has-inline-marker") == "true"
        card.locator(".inline-voice-tools > summary").click()
        assert card.locator('[data-wrap-voice-style="syk"]').is_visible()
        assert card.locator('[data-wrap-voice-style="syk"]').is_enabled()
        assert card.evaluate("element => element.getBoundingClientRect().right <= innerWidth")
        assert card.locator(".inline-voice-tools").evaluate(
            "element => element.scrollWidth <= element.clientWidth + 1"
        )
        browser.close()
