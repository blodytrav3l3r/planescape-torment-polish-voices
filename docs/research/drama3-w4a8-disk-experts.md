# Drama 3 W4A8: disk-backed expert cache

## Runtime facts

The upstream ComfyUI-Drama3 loader supports expert placement in system RAM or VRAM. It does not expose a disk expert cache. The application previously mapped the legacy `disk_mmap` setting to pageable RAM, so it was not disk offload. See the [pinned upstream node reference](https://github.com/PedroMarinhoDev/ComfyUI-Drama3/blob/main/docs/REFERENCE.md#nodes).

The W4A8 file is a safetensors checkpoint. ComfyUI's pinned safetensors loader uses its dynamic assignment path to retain file-backed tensors. This implementation fails closed if the dynamic patcher is unavailable or the checkpoint metadata is not W4A8.

## Implemented path

The app now offers `pinned_ram`, `pageable_ram`, and `disk_cache`. The first two retain upstream behavior. The opt-in disk mode applies a versioned patch to the pinned Drama3 checkout and starts one shared expert store with:

1. mapped safetensors tensors as the cold source;
2. one global, pageable CPU cache with a configurable 1–16 GiB limit and frequency-aware admission/eviction;
3. the existing VRAM `SlotPool` as the fastest expert cache.

The cache copies requested expert row slices only; other weights still follow the model's normal ComfyUI placement. Cache reporting includes hit/miss counts, logical tensor bytes copied from the mapped checkpoint, resident bytes, configured limit, and the most frequently requested expert banks. These bytes are not a physical disk-I/O counter because Windows may satisfy mapped reads from its file cache.

Patch installation verifies the pinned node revision and requires a clean checkout. Runtime inspection accepts only the exact tracked diff shipped in `scripts/drama3-w4a8-patches/comfyui-drama3.patch` and exact helper bytes from `expert_cache.py`; unknown node edits are refused. Existing RAM modes remain the default.

## Limits and validation

This has unit coverage using a synthetic safetensors checkpoint for row slicing, accounting, the memory ceiling, LRU tie-breaking, and protection for frequently accessed experts. REST and UI setting flows are covered by the application tests. The pinned ComfyUI Python files are syntax checked.

The app's planned whole-process RAM budget remains informational. The cache's byte limit is enforced only for its own expert slices; dense weights, transient tensor copies, Python/PyTorch allocations, and the operating system's reclaimable file cache are outside that limit. Disk mode is expected to be slower on cold/random accesses, especially on HDD. It still needs a real W4A8 generation benchmark on the target machine before recommending it for routine generation.

The model has about 24.6 GB of weights and upstream recommends enough RAM to hold its bank in the normal RAM mode. The disk mode is an application patch beyond upstream behavior and should be rechecked whenever the pinned node or ComfyUI revision changes.
