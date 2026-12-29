# SSD LLM model validation

Validated on an NVIDIA RTX 3090 (24,576 MiB) using `/home/servidor/llama.cpp/build/bin/llama-server`.

## Muse-Glimmer 1.5 30B

Source:
`/media/servidor/SSD_Extra/Modelos/Muse-Glimmer-1.5-30B-Uncensored-HauhauCS-Aggressive/`

The Q4_K_P text model loaded successfully with `-ngl 99 -c 100000` and generated a completion. Observed VRAM was **17,848 MiB used / 6,275 MiB free** while serving. The model is configured as `muse-glimmer-30b` on port 8082 with `--chat-template chatml` because the embedded Jinja template fails llama.cpp parsing (`Expected %} (Got false)`).

The accompanying `mmproj` is approximately 3.6 GiB. Loading it together with the model at 100K context failed with CUDA OOM while allocating 3,669 MiB. Therefore this configuration is intentionally text-only; do not advertise vision support for this entry.

## Qwen4 35B files

The SSD contains promising Qwen4 files, but they were not configured because the current llama.cpp rejected them before VRAM testing:

- `Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.gguf`: `invalid split file name`; a matching complete split set was not present.
- `Qwen4-35B-A3B-ngram-IQ4_NL.gguf`: `illegal split file idx: 1 ... model must be loaded with the first split`.
- `Qwen4-35B-A3B-Uncensored-Q4_K_M.gguf`: approximately 35 GB, already above the 24 GB VRAM capacity before context and mmproj.

These need corrected/downloaded split files and a later validation run. No configuration was added for them. The included Strata profile confirms these artifacts are intended for the separate `strata` runtime, not the router's current `llama-server`: it references `Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-trunk40.gguf`, `--max-context 262144`, PLE RAM, and a Strata vision executable. The installed Strata scanner initially reported the exact missing artifacts: shard2 `Qwen4-35B-A3B-UD-Q6_K_XL-00002-of-00002.gguf` (21.8 GB) and `mmproj-BF16.gguf` (0.9 GB), requiring 22.66 GB more. Those files are now present and the scanner reports `ready to start`. The old 0.9 GB mismatched shard was deleted and replaced through the EnlacesDownloader harness using 4 connections. The existing `mmproj-F16.gguf` remains 384 bytes different from the published file but is not used by the Strata profile.

Strata was subsequently installed and prepared the IQ3_XXS files at 100K context, including the tokenizer and trunk view. Runtime validation still failed: the FX-8350 host lacks AVX2/FMA/F16C, and Strata estimated about 41 GiB combined memory while only about 15 GiB was available. The Qwen4 runtime never reached inference or gateway validation.

Decision: all Qwen4 variants evaluated in this batch were removed because they are not practical for this machine. Deleted directories: `/media/servidor/SSD_Extra/Modelos/Qwen4-35B-A3B-GSQ-RCO-Uncensored` (~103 GB including prepared files) and `/media/servidor/SSD_Extra/Modelos/Qwen4-Grandes` (~113 GB). No Qwen4 model is configured. The next model must be selected against the RTX 3090, RAM, CPU instruction set, and 100K-context budget before downloading.

## Reproduction commands

```bash
llama-server -m <muse-q4> -ngl 99 -c 100000 -np 1 -fa on \
  -ctk q4_0 -ctv q4_0 --chat-template chatml --port 18082
curl http://127.0.0.1:18082/health
curl http://127.0.0.1:18082/completion -H 'Content-Type: application/json' \
  -d '{"prompt":"Reply with exactly OK","n_predict":8,"temperature":0}'
```

Systemd unit: `systemd/user/llama-muse-glimmer-30b.service`.

## Integration smoke result

The first config attempt used unquoted YAML `on` for `-fa`; PyYAML parsed it as boolean `True`, causing the registry to fail with `AttributeError: 'bool' object has no attribute 'startswith'`. Quoting it as `'on'` fixed registry loading. After restarting the gateway and web service, both health endpoints returned HTTP 200-equivalent JSON with `status: idle` and `vram_used_mb: 216`.
