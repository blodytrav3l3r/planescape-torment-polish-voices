import importlib.util
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
save_file = pytest.importorskip("safetensors.torch").save_file

ROOT = Path(__file__).resolve().parents[1]
PATCH_MODULE = ROOT / "scripts" / "drama3-w4a8-patches" / "expert_cache.py"
spec = importlib.util.spec_from_file_location("w4a8_disk_expert_cache", PATCH_MODULE)
expert_cache_module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(expert_cache_module)


def test_disk_expert_cache_reads_slices_and_evicts_least_recently_used(tmp_path):
    model_path = tmp_path / "experts.safetensors"
    expected = torch.arange(6, dtype=torch.int16).reshape(3, 2)
    save_file({"experts.weight": expected}, str(model_path))
    from safetensors import safe_open

    with safe_open(str(model_path), framework="pt", device="cpu") as model_file:
        source = model_file.get_tensor("experts.weight")
        cache = expert_cache_module.DiskExpertCache(max_bytes=4)

        first = cache.take("layer-0-weight", {"weight": source}, num_experts=3, first=0, last=1)
        second = cache.take("layer-0-weight", {"weight": source}, num_experts=3, first=1, last=2)
        cache.take("layer-0-weight", {"weight": source}, num_experts=3, first=2, last=3)
        evicted = cache.take("layer-0-weight", {"weight": source}, num_experts=3, first=0, last=1)

    assert torch.equal(first["weight"], expected[0:1])
    assert torch.equal(second["weight"], expected[1:2])
    assert torch.equal(evicted["weight"], expected[0:1])
    assert cache.stats() == {"hits": 0, "misses": 4, "bytes_read": 16, "resident_bytes": 4, "limit_bytes": 4}


def test_disk_expert_cache_keeps_frequently_used_expert_over_a_cold_miss(tmp_path):
    model_path = tmp_path / "experts.safetensors"
    expected = torch.arange(6, dtype=torch.int16).reshape(3, 2)
    save_file({"experts.weight": expected}, str(model_path))
    from safetensors import safe_open

    with safe_open(str(model_path), framework="pt", device="cpu") as model_file:
        source = model_file.get_tensor("experts.weight")
        cache = expert_cache_module.DiskExpertCache(max_bytes=4)
        cache.take("layer", {"weight": source}, 3, 0, 1)
        cache.take("layer", {"weight": source}, 3, 0, 1)
        cache.take("layer", {"weight": source}, 3, 1, 2)
        cache.take("layer", {"weight": source}, 3, 0, 1)

    assert cache.stats() == {"hits": 2, "misses": 2, "bytes_read": 8, "resident_bytes": 4, "limit_bytes": 4}
    assert cache.top_experts(1) == [("layer", 0, 3)]
