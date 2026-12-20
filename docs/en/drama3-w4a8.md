# Drama 3 W4A8 · PyTorch / ComfyUI

## Runtime used by the app

W4A8 is a separate synthesis engine. It does not use `audio.cpp`, and PyTorch or ComfyUI are not added to the studio's Python environment. The app starts a private ComfyUI process bound to `127.0.0.1` and stops it when the model is unloaded or the app shuts down.

The runtime is pinned to ComfyUI `d54bc8caa78b93b53f1c04a6e807331fa6d2922d` and ComfyUI-Drama3 `cb44d7cbbe80f51611153579df58da69ee9dc01f`. The tested environment is Python 3.13.12 with PyTorch 2.14.1+cu130 on an RTX 4090.

## Files and paths

The current app expects this isolated layout:

```text
.tools/drama3-pytorch-bench/ComfyUI/
  .venv/Scripts/python.exe
  main.py
  custom_nodes/ComfyUI-Drama3/
  models/diffusion_models/drama3_w4a8experts_bf16.safetensors
  models/vae/drama3_codec.safetensors
```

The model file is 24,603,575,736 bytes and the codec is 1,565,647,484 bytes. The local model panel checks both files, pinned source revisions, and whether tracked runtime code has been modified. Install or update the files from the [Drama 3 model repository](https://huggingface.co/fishaudio/drama-3) and follow the [ComfyUI-Drama3 setup instructions](https://github.com/PedroMarinhoDev/ComfyUI-Drama3). The app currently reports missing setup in the model panel; it does not install this isolated runtime automatically.

## Moving weights to another drive

When both W4A8 files are present and the engine is unloaded, select **Move model to another drive** on the W4A8 card in **Local models**. Choose an existing destination folder with at least 26.2 GB free. The app copies the model and codec into `models/diffusion_models` and `models/vae`, verifies their sizes and SHA-256 hashes, saves the new model root, then removes the original files. Existing destination files are never overwritten. The isolated ComfyUI/PyTorch runtime stays under the project `.tools` directory.

The app writes a dedicated ComfyUI extra-model-paths config and passes it when starting the runtime, so ComfyUI continues to discover the files by their original names. Moving is blocked while generation, loading, unloading, or installation is active. If copy verification or path configuration fails, the original weights remain in place.

Moving runs as a background task. The dialog polls its REST status and displays verification, copy, and configuration stages, percentage, current filename, and processed bytes. On failure it keeps the source files and shows the reported error.

## Batch workflow

An app generation job can contain up to 32 dialogue lines; the runtime splits it into ComfyUI workflows of at most four lines. Each workflow uses one shared Drama 3 model loader and one shared codec loader. Reference audio is encoded once per unique audio/transcript pair. Each dialogue line has its own generation, decode, and save nodes; returned files are archived under the `drama3-w4a8` engine ID so approval and mod packaging can select them independently.

The runtime sends up to four lines in one ComfyUI workflow. They remain separate generation nodes and produce one file per STRREF while sharing the loaded model, codec, and encoded voice reference. After a confirmed execution failure, the app retries those lines individually. It does not retry after an ambiguous transport failure, because the original workflow may still be running. On this computer, after warming the model, four different Dak'kon lines (37.84 seconds of audio total) took 52.70 seconds as separate workflows and 18.28 seconds in one workflow (2.9× faster). The resulting WAV samples were bit-identical in both modes. The cold runtime start in this measurement took 52.58 seconds and is a separate first-use cost.

The W4A8 loader reserves 18 GB of VRAM for its expert cache. This can reduce reads from RAM and improve generation speed, but it does not reduce the RAM occupied by the full expert set. On a 24 GB GPU, less memory remains for other buffers, so other GPU workloads may cause an out-of-memory error.

In **Local models → Drama 3 · W4A8 → Memory budget**, choose whether experts are pinned in RAM. Both modes still load the full expert bank into system memory; disabling pinning only allows the OS to page that memory and does not move experts to disk. The RAM budget field is informational: the runtime does not enforce a hard RAM cap or maintain its own bounded expert cache. The VRAM cache value is passed as `expert_cache_gb`. Changing these settings stops the active runtime and takes effect the next time it starts.

ComfyUI keeps the loaded model available between groups and jobs so it does not reload weights for every line. After five idle minutes, the app automatically stops the isolated process and releases GPU and host memory. The next job starts the runtime again. Manual unload and app shutdown also release memory. Reference files over 128 MB are rejected. Generated temporary WAVs are removed from ComfyUI's output directory after transfer to the app.

## Model selection and export

Choose **Drama 3 · W4A8 · PyTorch** in the synthesis selector. Existing and new recordings remain separated by engine ID. The same choice is available in mod audio-source and Nameless-response export selectors.

Before generating, select voice references with saved, exact transcripts. The first generation starts the separate runtime and loads W4A8; jobs started within five minutes reuse the same process. After a longer idle period, W4A8 is unloaded automatically.

## Limitations

- The app does not download the 24.6 GB model, codec, ComfyUI, or the PyTorch environment automatically.
- W4A8 exposes Drama 3's temperature and top-p defaults; Q3/Q4 `audio.cpp` controls do not apply.
- The **Reference timbre tuning** panel in voice settings works with Q3, Q4, and W4A8. Changes are per character; the source reference file is left untouched.
- The panel can optionally specify the source sample's gender and target timbre. For an explicit female-to-male or male-to-female choice, the app experimentally shifts pitch and formants across all Drama 3 variants. This is not model-based gender conversion and does not guarantee a natural result; listen to the preview and fine-tune the sliders.
