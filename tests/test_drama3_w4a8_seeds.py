import secrets

import numpy

from app.drama3_w4a8_runtime import Drama3W4A8Adapter


def test_generate_batch_uses_a_fresh_seed_when_a_request_does_not_supply_one(monkeypatch, tmp_path):
    adapter = Drama3W4A8Adapter(tmp_path)
    seeds = iter((1742, 9821))
    observed = []

    monkeypatch.setattr(secrets, "randbits", lambda _width: next(seeds))
    monkeypatch.setattr(adapter, "schedule_idle_unload", lambda: None)

    def execute(batch, _cancel_event):
        observed.append(batch[0].get("seed", 0))
        return {batch[0]["line_id"]: numpy.ones(4410, dtype=numpy.float32)}, None, True

    monkeypatch.setattr(adapter, "_execute_prompt_batch", execute)
    request = {"line_id": "catalog-31096", "segments": []}

    adapter.generate_batch([request])
    adapter.generate_batch([request])

    assert observed == [1742, 9821]
    assert request == {"line_id": "catalog-31096", "segments": []}


def test_generate_batch_preserves_an_explicit_seed(monkeypatch, tmp_path):
    adapter = Drama3W4A8Adapter(tmp_path)
    observed = []

    monkeypatch.setattr(adapter, "schedule_idle_unload", lambda: None)
    monkeypatch.setattr(
        adapter,
        "_execute_prompt_batch",
        lambda batch, _cancel_event: (
            observed.append(batch[0].get("seed", 0)) or {batch[0]["line_id"]: numpy.ones(4410, dtype=numpy.float32)},
            None,
            True,
        ),
    )

    adapter.generate_batch([{"line_id": "replay", "seed": 37, "segments": []}])

    assert observed == [37]
