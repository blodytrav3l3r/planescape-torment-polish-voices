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

One generation job is split into groups of up to 32 dialogue lines to bound workflow and audio memory. Each group uses one shared Drama 3 model loader and one shared codec loader. Reference audio is encoded once per unique audio/transcript pair. Each dialogue line has its own generation, decode, and save nodes; returned files are archived under the `drama3-w4a8` engine ID so approval and mod packaging can select them independently.

ComfyUI keeps the loaded model available between groups and lines. Unloading the engine terminates the isolated process and releases its GPU and pinned host memory. Reference files over 128 MB are rejected. Generated temporary WAVs are removed from ComfyUI's output directory after transfer to the app.

## Model selection and export

Choose **Drama 3 · W4A8 · PyTorch** in the synthesis selector. Existing and new recordings remain separated by engine ID. The same choice is available in mod audio-source and Nameless-response export selectors.

Before generating, select voice references with saved, exact transcripts. The first generation starts the separate runtime and loads W4A8; subsequent jobs reuse that runtime until it is unloaded.

## Limitations

- The app does not download the 24.6 GB model, codec, ComfyUI, or the PyTorch environment automatically.
- W4A8 exposes Drama 3's temperature and top-p defaults; Q3/Q4 `audio.cpp` controls do not apply.
- The reference tuning sliders are currently shown for Q3/Q4 only.
