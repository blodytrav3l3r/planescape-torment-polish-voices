from fastapi.testclient import TestClient

from app import server
from app.nameless_preview import menu_patch, preview_lua


def test_package_rejects_non_boolean_preview_option():
    client = TestClient(server.app, base_url="http://127.0.0.1:8765")
    response = client.post("/api/package/build", json={"version": "0.9.9", "nameless_preview": "yes"},
                           headers={"Origin": "http://127.0.0.1:8765"})
    assert response.status_code == 400


def test_release_preview_is_opt_in():
    release = server.validate_package_release({"version": "0.9.9"})
    assert release["nameless_preview"] is False


def test_preview_only_plays_matching_response_without_selecting_it():
    lua = preview_lua([42, 43])
    assert "[42] = 'PN00002A'" in lua
    assert "Infinity_PlaySound(sound)" in lua
    assert "OnDialogReplyClick" not in lua
    patch = "\n".join(menu_patch())
    assert 'name "worldPlayerDialogChoicesList"' in patch
    assert "PATCH_FAIL" in patch
