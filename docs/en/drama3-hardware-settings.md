# Drama 3: initial settings for RTX 4090

## Hardware and source

The target GPU is an NVIDIA GeForce RTX 4090 with 24,564 MiB VRAM. The pinned audio.cpp revision [`4faef969850e2dd485e717fe2159875b91cfa3dc`](https://github.com/JarodMica/audio.cpp/blob/4faef969850e2dd485e717fe2159875b91cfa3dc/docs/models/fish_drama3.md) recommends `cpu_expert_layers=4` for Q4 experts on a 24 GB card and `0` for Q3. The upstream values are starting points; they are not a benchmark of this machine.

## Initial settings

| Parameter | Q3_K_S | Q4_K_S | Rationale |
| --- | ---: | ---: | --- |
| CPU expert layers | 0 | 4 | Pinned upstream recommendation for 24 GB; Q4 needs more CPU offload |
| Context length | 2048 | 2048 | Allows longer references while preserving room for input text |
| Max tokens | 1024 | 1024 | Existing generation limit; long lines are split by the application |
| Temperature | 1.0 | 1.0 | Keep upstream sampling defaults while tuning one variable at a time |
| Top-p | 0.9 | 0.9 | Matches model documentation |
| Top-k | 4097 | 4097 | Drama 3 default |
| Text chunk size | 128 | 128 | Default tag-aware chunker value |
| CPU threads | 8 | 8 | Current adapter setting; no change without a measured comparison |

## Runtime and measured Q4 profiles

The adapter sets top-k 4097, tag-aware chunking, chunk size 128, seed 123, eight CPU threads, context 2048, and a 1024 token limit. The app-owned `audiocpp_server` reuses one loaded model across synthesis requests. CPU expert layers are variant-specific: Q3=0 and Q4=4 by default.

## Optional RAM-saving mode

Drama 3 model settings can enable disk-backed expert banks for Q3/Q4. The runtime reads selected banks from the GGUF into a bounded cache instead of keeping all banks resident in the process. The OS may still retain reads in its reclaimable file cache. Cache size ranges from 8 to 256 slots per layer; the initial value of 8 limits cache use but increases disk reads and may slow generation. A fast NVMe drive is recommended. The mode is off by default and does not apply to W4A8. Its quality and speed have not yet been compared on real dialogue from this machine.

On 17 December 2026, two requests were measured for the same short line, “Ty, cóż cię tutaj sprowadza?”, with the STRREF 706 Hi-Fi reference. These are one smoke run per profile, not averaged benchmarks.

| Q4 CPU expert layers | Load time | First request | Second request | Peak VRAM | Peak working set |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 17.64 s | 3.89 s | 2.07 s | 23,293 MiB | 25,289 MiB |
| 6 | 15.11 s | 4.10 s | 2.56 s | 22,161 MiB | 26,154 MiB |
| 8 | 17.63 s | 3.86 s | 3.36 s | 21,623 MiB | 27,017 MiB |

Four CPU layers were fastest after warm-up, but left about 1.2 GiB VRAM at the measured 1.3 GiB baseline use. Six layers reduced peak GPU use by about 1.1 GiB at a cost of 0.49 seconds on the second request. Eight layers saved another 0.5 GiB, but were 1.29 seconds slower than six and increased the working set. Keep four as the speed preset; six is a fallback when VRAM pressure causes errors. Eight did not look worthwhile for this short sample. More offload increases host memory use.

The measurement does not assess speech quality and does not cover Q3 or long context. Compare those only with matched text, reference, and seed. Do not raise context globally: larger contexts use more memory and do not replace text splitting.
