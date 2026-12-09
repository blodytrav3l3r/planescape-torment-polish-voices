# VoxCPM inference settings for speed and quality

Checked 8 December 2026 against OpenBMB's current VoxCPM2 documentation and repository.

## Recommended starting point

Use VoxCPM2's documented baseline: `cfg_value=2.0`, `inference_timesteps=10`, and `retry_badcase=True`. These are the Python API defaults, and the quick-start example uses the same CFG and timestep values. OpenBMB describes CFG 2.0 as balanced and ten steps as its normal example; this is a sensible baseline, not a guarantee of best results for every voice, text, or device. [Quick Start](https://voxcpm.readthedocs.io/en/latest/quickstart.html) · [Usage Guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html) · [API Reference](https://voxcpm.readthedocs.io/en/latest/reference/api.html)

## Tuning the trade-off

- **`inference_timesteps`**: default 10; documented range 4–30. More diffusion steps improve detail and naturalness but take longer. Lower toward 4 for speed; increase within the recommended range when detail matters more than latency. [Usage Guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)
- **`cfg_value`**: default 2.0; typical range 1.0–3.0. OpenBMB describes 1–2 as more relaxed/natural but with some risk of text drift, 2 as balanced, and 2–3 as stronger text adherence with more risk of noise/artifacts on difficult input. For long-form buzzing/noise, their guide suggests trying 1.5–1.6. [Usage Guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)
- **Retries**: `retry_badcase=True` retries outputs whose duration is abnormally short or long relative to the text; the API default maximum is 3 retries and ratio threshold is 6.0. This is a length-anomaly safeguard, not a general quality or pronunciation retry. Keep it enabled for robustness unless retry latency is a priority. [API Reference](https://voxcpm.readthedocs.io/en/latest/reference/api.html)
- **Long passages**: split long input into shorter segments. OpenBMB warns that long text can become unstable, speed up or buzz, consume KV-cache memory, or fail to stop. [Usage Guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)

## Loading and acceleration

- **`optimize=True`** is the default and enables `torch.compile`; the API docs say acceleration is primarily useful on CUDA. It also triggers a short warm-up generation during initialization. Keep it enabled on supported CUDA setups; set `optimize=False` to avoid platform-specific compile issues or while debugging. [API Reference](https://voxcpm.readthedocs.io/en/latest/reference/api.html) · [OpenBMB `core.py`](https://github.com/OpenBMB/VoxCPM/blob/main/src/voxcpm/core.py)
- **`load_denoiser=False`** is OpenBMB's quick-start configuration and avoids initializing ZipEnhancer. Load it only if you intend to denoise a noisy prompt/reference clip; denoising affects the prompt audio, not the synthesized output, can slightly change voice characteristics, and may hurt cloning when the input is already clean. [Quick Start](https://voxcpm.readthedocs.io/en/latest/quickstart.html) · [Usage Guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html)

## Streaming and batching

The Python API exposes `generate_streaming()` for chunked output. For interactive use, OpenBMB recommends splitting arriving text into sentences and generating each sentence, rather than continuously extending one growing text input. Bidirectional token-by-token text/audio streaming is not currently supported. [Usage Guide](https://voxcpm.readthedocs.io/en/latest/usage_guide.html) · [OpenBMB `core.py`](https://github.com/OpenBMB/VoxCPM/blob/main/src/voxcpm/core.py)

For concurrent serving, VoxCPM's documentation points to vLLM-Omni and identifies it as supporting continuous batching; this is a serving integration, not a batching parameter on the standard `VoxCPM.generate()` call. [VoxCPM docs overview](https://voxcpm.readthedocs.io/en/latest/) · [vLLM-Omni](https://github.com/vllm-project/vllm-omni)

## Sources

Only first-party OpenBMB documentation/repository and the referenced vLLM-Omni project README were used. Parameter ranges, trade-offs, and retry semantics above are documented recommendations; no local speed/quality benchmark was run.
