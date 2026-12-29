# SSD LLM model validation

Validated on an NVIDIA RTX 3090 (24,576 MiB) using `/home/servidor/llama.cpp/build/bin/llama-server`.

## Muse-Glimmer 1.5 30B

Source:
`/media/servidor/SSD_Extra/Modelos/Muse-Glimmer-1.5-30B-Uncensored-HauhauCS-Aggressive/`

The Q4_K_P text model loaded successfully with `-ngl 99 -c 100000` and generated a completion. Observed VRAM was **17,848 MiB used / 6,275 MiB free** while serving. The model is configured as `muse-glimmer-30b` on port 8082 with `--chat-template chatml` because the embedded Jinja template fails llama.cpp parsing (`Expected %} (Got false)`).

The accompanying `mmproj` is approximately 3.6 GiB. Loading it together with the model at 100K context failed with CUDA OOM while allocating 3,669 MiB. Therefore this configuration is intentionally text-only; do not advertise vision support for this entry.

## Qwen4 35B files (prior batch — removed)

The prior batch of Qwen4 artifacts was removed after validation proved impractical on this machine:

- `Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS.gguf`: `invalid split file name`; complete split set missing.
- `Qwen4-35B-A3B-ngram-IQ4_NL.gguf`: `illegal split file idx: 1`.
- `Qwen4-35B-A3B-Uncensored-Q4_K_M.gguf`: ~35 GB, above VRAM before context/mmproj.

Strata prepared the IQ3_XXS files at 100K context but runtime failed: FX-8350 lacks AVX2/FMA/F16C; Strata estimated ~41 GiB combined vs ~15 GiB available. Deleted directories: `Qwen4-35B-A3B-GSQ-RCO-Uncensored` (~103 GB) and `Qwen4-Grandes` (~113 GB).

## Qwen4-35B-A3B-UD-IQ1_S (NEW — validated 2026-12-29)

Source: `unsloth/Qwen4-35B-A3B-GGUF:UD-IQ1_S` (21.9 GB total, MoE 35B/3B active, 256 experts, 8 routed)

Downloaded via `scripts/enlaces_hf_download.py` (4 connections) to `/media/servidor/SSD_Extra/Modelos/Qwen4-35B-A3B-UD-IQ1_S/`:
- `Qwen4-35B-A3B-UD-IQ1_S-00001-of-00002.gguf` — 10,373,881,952 B
- `Qwen4-35B-A3B-UD-IQ1_S-00002-of-00002.gguf` — 11,520,258,240 B
- `mmproj-BF16.gguf` — 902,822,144 B

Runtime: isolated `llama.cpp-qwen4` worktree at `/home/servidor/llama.cpp-qwen4` (HEAD `333ab2e26` + `long-context-override` patch, CUDA 12.6 forced, qwen4 tokenizer present in `llama-vocab.cpp:2916`). Built with `cmake -DGGML_CUDA=ON -DCMAKE_CUDA_COMPILER=/usr/local/cuda-12.6/bin/nvcc`.

Validation run (port 8085, `-ngl 70 -c 100000`):
- **Health check**: OK
- **Context**: `n_ctx = 100096` tokens confirmed (4 slots)
- **VRAM**: 14,016 MiB used / 10,107 MiB free (13.4 GB model weights on GPU)
- **Inference**: ~91 tok/s generation, ~17 tok/s prompt processing
- **Unused tensors**: `blk.40.*` layers ignored (expected for Qwen4exp MoE structure)
- **Vision**: mmproj loaded but not tested; architectural decision to use Qwen2.5-VL-7B (port 8083) for vision to preserve VRAM/RAM for text context
- **CPU**: FX-8350 build took ~55 min, no AVX2/FMA issues
- **Active services**: all 16 original `llama-server` services preserved; only `llama-code-qwen3coder-abliterated` (PID 1797, ~20.8 GB VRAM) stopped temporarily for headroom

Reproduction:
```bash
cd /home/servidor/llama.cpp-qwen4
./build/bin/llama-server \
  -m /media/servidor/SSD_Extra/Modelos/Qwen4-35B-A3B-UD-IQ1_S/Qwen4-35B-A3B-UD-IQ1_S-00001-of-00002.gguf \
  -c 100000 -ngl 70 --host 127.0.0.1 --port 8085 \
  --mmproj /media/servidor/SSD_Extra/Modelos/Qwen4-35B-A3B-UD-IQ1_S/mmproj-BF16.gguf
curl http://127.0.0.1:8085/health
curl http://127.0.0.1:8085/completion -H 'Content-Type: application/json' \
  -d '{"prompt":"Reply with exactly OK","n_predict":8,"temperature":0}'
```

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
