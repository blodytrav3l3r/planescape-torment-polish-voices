from fastapi.testclient import TestClient

from app import server
from app.nameless_preview import (
    click_playback_patch_lines,
    menu_patch,
    playback_lua,
    preview_component_lines,
    strref_toggle_component_lines,
)


def test_package_rejects_non_boolean_preview_option():
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.post("/api/package/build", json={"version": "0.9.9", "nameless_preview": "yes"},
                           headers={"Origin": "http://127.0.0.1:8765"})
    assert response.status_code == 400


def test_package_rejects_non_boolean_game_strref_option():
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.post("/api/package/build", json={"version": "0.9.9", "game_strref_toggle": "yes"},
                           headers={"Origin": "http://127.0.0.1:8765"})
    assert response.status_code == 400


def test_release_preview_is_enabled_by_default(monkeypatch, tmp_path):
    (tmp_path / "weidu.exe").write_bytes(b"stub")
    (tmp_path / "launcher.exe").write_bytes(b"stub")
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "weidu.exe")
    monkeypatch.setattr(server, "MOD_LAUNCHER_EXE", tmp_path / "launcher.exe")
    release = server.validate_package_release({"version": "0.9.9"})
    assert release["nameless_preview"] is True
    assert release["game_strref_toggle"] is True


def test_playback_lua_maps_reply_audio_by_strref_not_duplicate_text():
    lua = playback_lua([(43, "Żegnaj."), (42, '  Witaj "ty"  '), (44, 'Witaj "ty"')])
    assert '[42] = "PN00002A"' in lua
    assert '[43] = "PN00002B"' in lua
    assert '[44] = "PN00002C"' in lua
    assert 'pstNamelessSoundForStrref(dialogTable[index].marker)' in lua
    assert 'pstNamelessSoundForText' not in lua
    assert "Infinity_PlaySound(sound)" in lua
    assert 'C:Eval(\'PlaySoundThroughVoice("' not in lua
    assert "function pstNamelessReplyClick(marker)" in lua
    assert "worldScreen:OnDialogReplyClick(marker)" in lua
    click_handler = lua.split("function pstNamelessReplyClick(marker)", 1)[1].split("\nend", 1)[0]
    assert click_handler.index("worldScreen:OnDialogReplyClick(marker)") < click_handler.rindex("pstNamelessPlayStrref(marker)")
    assert "return pstNamelessSounds[strref]" in lua
    assert "function pstNamelessPreviewPlay(row)" in lua
    assert "Infinity_GetINIValue('PST Forever', 'Nameless Replies', 1)" in lua
    assert "Infinity_SetINIValue('PST Forever', 'Nameless Replies', enabled and 1 or 0)" in lua
    assert "if not manualPreview and not pstNamelessRepliesEnabled() then return nil end" in lua
    assert "pstNamelessPlayStrref(dialogTable[index].marker, true)" in lua


def test_large_playback_map_is_split_into_small_lua_functions():
    entries = [(ref, f"Kwestia {ref}") for ref in range(1200)]

    lua = playback_lua(entries)

    assert "local function pstLoadNamelessBlock1()" in lua
    assert "local function pstLoadNamelessBlock2()" in lua
    blocks = lua.split("local function pstLoadNamelessBlock")[1:]
    assignment_counts = [
        sum(line.startswith("  pstNamelessSounds[") for line in block.splitlines())
        for block in blocks
    ]
    assert sum(assignment_counts) == len(entries)
    assert max(assignment_counts) <= 512
    assert "local pstNamelessSounds = {\n" not in lua
    assert "\n}\nfunction pstNamelessSoundForStrref" not in lua


def test_preview_row_lookup_accepts_string_indices_from_the_ui_engine():
    lua = playback_lua([(42, "Witaj.")])
    assert lua.count("local index = tonumber(row)") == 2
    assert "dialogTable[index].marker" in lua


def test_click_patch_wraps_all_reply_calls_and_loads_playback_lua():
    patch = "\n".join(menu_patch(click_playback=True))
    assert "REPLACE_TEXTUALLY EXACT_MATCH ~worldScreen:OnDialogReplyClick(~ ~pstNamelessReplyClick(~" in patch
    assert "pst_click_count != 20" in patch
    assert "Infinity_DoFile('M_PNCLK')" in patch
    assert "function buildResponsesList()%WNL%%TAB%%TAB%if not pstNamelessSoundForStrref" in patch
    assert "if not pstNamelessSoundForStrref then" in patch
    assert "pstNamelessSoundForText" not in patch
    assert "PATCH_FAIL" in patch
    assert 'pstNamelessRepliesToggleText()' in patch
    assert 'area 306 242 145 21' in patch
    lines = "\n".join(click_playback_patch_lines("PST_Nameless"))
    assert "COPY ~PST_Nameless/M_PNCLK.lua~ ~override/M_PNCLK.lua~" in lines


def test_preview_component_adds_speaker_button_without_own_lua_file():
    lines = preview_component_lines("setup-PST_PL_Voices.tp2", 4)
    patch = "\n".join(lines)
    assert "BEGIN ~Głośniczki odpowiedzi Bezimiennego (eksperymentalne)~" in patch
    assert "REQUIRE_COMPONENT ~setup-PST_PL_Voices.tp2~ 4" in patch
    assert 'name "worldPlayerDialogChoicesList"' in patch
    assert 'action "pstNamelessPreviewPlay(rowNumber)"' in patch
    assert "M_PNPRV" not in patch
    assert "worldScreen:OnDialogReplyClick(" not in patch


def test_speaker_preview_button_remains_visible_and_installed_by_default(monkeypatch, tmp_path):
    (tmp_path / "weidu.exe").write_bytes(b"stub")
    (tmp_path / "launcher.exe").write_bytes(b"stub")
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "weidu.exe")
    monkeypatch.setattr(server, "MOD_LAUNCHER_EXE", tmp_path / "launcher.exe")
    release = server.validate_package_release({"version": "0.9.9"})

    assert release["nameless_preview"] is True
    patch = "\n".join(menu_patch(preview=True))
    assert 'enabled "not (pstNamelessPreviewSound(rowNumber) == nil)"' in patch
    assert 'bam "widebutt"' in patch
    assert 'text ">"' in patch
    assert "area 0 0 24 24" in patch
    assert "area 30 0 -1 -1" in patch


def test_full_release_without_nameless_audio_does_not_add_preview_component():
    release = {"package_scope": "full", "nameless_preview": True, "game_strref_toggle": True}
    assert server.package_component_keys(release, []) == [
        "companions", "key_npcs", "side_npcs", "minor_npcs", "game_strref_toggle",
    ]
    tp2 = []
    server.write_nameless_component((None, None, None, tp2), {"package_nameless_preview": True})
    assert tp2 == []


def test_dialog_menu_has_one_global_strref_switch_for_npc_and_player_lines():
    patch = "\n".join(menu_patch(strref_toggle=True))
    assert "SetPrivateProfileString('Program Options','Strref On',1)" in patch
    assert "SetPrivateProfileString('Program Options','Strref On',0)" in patch
    assert "C:StrrefOn()" in patch
    assert "COUNT_REGEXP_INSTANCES EXACT_MATCH ~area 226 242 70 21~ pst_strref_on_count" in patch
    assert (
        'area 226 242 70 21%WNL%%TAB%%TAB%bam%TAB%%TAB%widebutt%WNL%%TAB%%TAB%text "STRREF +"' in patch
        and '%WNL%%TAB%}%WNL%%TAB%button%WNL%%TAB%{%WNL%%TAB%%TAB%area 226 265 70 21' in patch
        and '%WNL%%TAB%label%WNL%%TAB%{%WNL%%TAB%%TAB%area 708 244 42 44' in patch
    )
    assert patch.count("text point 11") == 4
    toggle_component = "\n".join(strref_toggle_component_lines())
    assert "Przełącznik STRREF w dialogach" in toggle_component
    assert "area 226 242 70 21" in toggle_component
    assert "area 226 265 70 21" in toggle_component
    assert "WORLD_DIALOG_LEFT" not in toggle_component
    assert "M_PNCLK.lua" not in toggle_component
    assert toggle_component.count('action "C:StrrefOn(); SetPrivateProfileString') == 2
    assert toggle_component.count('action "C:StrrefOff(); SetPrivateProfileString') == 2
    assert "pstStrrefDisplay" not in toggle_component


def test_new_release_form_defaults_both_game_dialog_controls_on():
    html = (server.Path(__file__).resolve().parents[1] / "web" / "index.html").read_text(encoding="utf-8")
    assert '<input id="packageNamelessPreview" type="checkbox" checked>' in html
    assert '<input id="packageGameStrrefToggle" type="checkbox" checked>' in html


def test_installer_success_message_requires_game_restart_for_ui_menu_changes():
    launcher = (server.Path(__file__).resolve().parents[1] / "launcher" / "resources" / "app.js").read_text(encoding="utf-8")
    assert 'installSuccess: "Mod został zainstalowany. Uruchom ponownie grę' in launcher
    assert 'installSuccess: "The mod has been installed. Restart the game' in launcher


def test_launcher_exposes_nameless_reply_playback_switch():
    root = server.Path(__file__).resolve().parents[1]
    html = (root / "launcher" / "resources" / "index.html").read_text(encoding="utf-8")
    settings = (root / "launcher" / "resources" / "voice-settings.js").read_text(encoding="utf-8")
    assert 'data-voice-setting="namelessResponses"' in html
    assert 'namelessResponses: true' in settings


def test_character_only_release_excludes_strref_toggle_without_nameless_component(monkeypatch, tmp_path):
    (tmp_path / "weidu.exe").write_bytes(b"stub")
    (tmp_path / "launcher.exe").write_bytes(b"stub")
    monkeypatch.setattr(server, "WEIDU_EXE", tmp_path / "weidu.exe")
    monkeypatch.setattr(server, "MOD_LAUNCHER_EXE", tmp_path / "launcher.exe")
    release = server.validate_package_release({
        "version": "1.0.0", "package_scope": "characters", "nameless_preview": False,
        "game_strref_toggle": True,
    })
    assert release["game_strref_toggle"] is False
    assert release["nameless_preview"] is False


def test_nameless_asset_writer_reports_audio_progress(monkeypatch, tmp_path):
    job_id = "e" * 32
    package_root = tmp_path / "packages"
    game_root = tmp_path / "game"
    game_root.mkdir()
    (game_root / "chitin.key").write_bytes(server.struct.pack("<8sIIII", b"KEY V1  ", 0, 0, 24, 24))
    source = tmp_path / "response.wav"
    source.write_bytes(b"audio")
    monkeypatch.setattr(server, "PACKAGE_DIR", package_root)
    monkeypatch.setattr(server, "GAME_ROOT_AT_START", game_root)
    monkeypatch.setattr(server, "PACKAGE_JOBS", {
        job_id: {"id": job_id, "state": "running", "stage": "nameless", "queued_at": server.time(),
                "worker_pid": server.os.getpid(), "events": [], "event_count": 0},
    })
    monkeypatch.setattr(server, "convert_game_audio", lambda _source, destination: destination.write_bytes(b"converted"))

    server.write_nameless_assets(
        tmp_path / "nameless",
        {42: {"polish": "Witaj."}, 43: {"polish": "Żegnaj."}},
        [(42, source), (43, source)],
        job_id=job_id,
    )

    status = server.package_build_status(job_id)
    assert status["stage"] == "nameless"
    assert (status["nameless_completed"], status["nameless_total"]) == (2, 2)
    assert status["current"]["strref"] == 43
    assert (tmp_path / "nameless" / "audio" / "PN00002A.wav").is_file()
    assert (tmp_path / "nameless" / "audio" / "PN00002B.wav").is_file()
    tra = (tmp_path / "nameless" / "tra" / "choices.tra").read_text(encoding="utf-8")
    assert "@42 = ~Witaj.~" in tra
    assert "[PN00002A]" not in tra
    lua = (tmp_path / "nameless" / "M_PNCLK.lua").read_text(encoding="utf-8")
    assert '[42] = "PN00002A"' in lua and "pstNamelessPlayStrref" in lua


def test_full_nameless_component_installs_click_playback_and_preview_index(monkeypatch, tmp_path):
    work = tmp_path / "work"
    tra = work / "PST_PL_Voices" / "tra" / "pl_PL"
    tra.mkdir(parents=True)
    (work / "PST_PL_Voices" / "audio").mkdir(parents=True)
    source = tmp_path / "answer.ogg"
    source.write_bytes(b"audio")
    monkeypatch.setattr(server, "nameless_rows", lambda: {42: {"polish": "Witaj."}})
    monkeypatch.setattr(server, "selected_nameless_audio", lambda rows, state, source, version: [(42, source)])
    monkeypatch.setattr(server, "convert_game_audio", lambda _source, destination: destination.write_bytes(b"converted"))
    tp2 = []
    state = {
        "nameless_responses": {"42": [{"approved": True}]},
        "package_audio_source": "active",
        "package_nameless_preview": True,
        "tts_engine": "voxcpm2",
    }
    server.write_nameless_component((None, tra, work, tp2), state)
    text = "\n".join(tp2)
    assert text.index("COPY ~PST_PL_Voices/nameless/M_PNCLK.lua~") < text.index("BEGIN ~Głośniczki")
    assert "REQUIRE_COMPONENT ~setup-PST_PL_Voices.tp2~ 4" in text
    assert "REQUIRE_COMPONENT ~setup-PST_PL_Voices.tp2~ 5" not in text
    assert "@42 = ~Witaj.~" in (work / "PST_PL_Voices" / "nameless" / "tra" / "choices.tra").read_text(encoding="utf-8")
    assert (work / "PST_PL_Voices" / "nameless" / "M_PNCLK.lua").is_file()


def test_nameless_audio_can_replace_existing_game_override_for_same_strref(monkeypatch, tmp_path):
    game_root = tmp_path / "game"
    override = game_root / "override"
    override.mkdir(parents=True)
    (game_root / "chitin.key").write_bytes(server.struct.pack("<8sIIII", b"KEY V1  ", 0, 0, 24, 24))
    (override / "PN00002A.wav").write_bytes(b"previous-release-audio")
    source = tmp_path / "approved.wav"
    source.write_bytes(b"current-approved-audio")
    monkeypatch.setattr(server, "GAME_ROOT_AT_START", game_root)
    monkeypatch.setattr(server, "convert_game_audio", lambda _source, destination: destination.write_bytes(b"current-approved-audio"))

    server.write_nameless_assets(tmp_path / "nameless", {42: {"polish": "Witaj."}}, [(42, source)])

    assert (tmp_path / "nameless" / "audio" / "PN00002A.wav").read_bytes() == b"current-approved-audio"
