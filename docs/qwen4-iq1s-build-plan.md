# Qwen4 UD-IQ1_S isolated build and validation plan

## Objective

Evaluate `unsloth/Qwen4-35B-A3B-GGUF:UD-IQ1_S` (21.9 GB, MoE, long-context capable) on the RTX 3090 without disturbing the 16 active `llama-server` systemd units that currently share `/home/servidor/llama.cpp/build/bin/llama-server`.

## Hardware and runtime constraints

- GPU: NVIDIA RTX 3090 24 GB VRAM.
- RAM: 31 GB total; only ~15 GiB was available during the previous Strata run.
- CPU: AMD FX-8350, no AVX2/FMA/F16C.
- Current `llama.cpp`: `/home/servidor/llama.cpp`, build 10748, commit `f28493c78`.
- Current `llama.cpp` supports the `qwen4exp` architecture (`src/models/qwen4exp.cpp`) but lacks `qwen4` in `llama-vocab.cpp` pre-tokenizer dispatch, producing `unknown pre-tokenizer type: 'qwen4'`.

## Critical local patch to preserve

The checked-out `/home/servidor/llama.cpp` has an uncommitted patch in `tools/server/server-context.cpp`:

- removes `std::min(res, llama_model_n_ctx_train(model_tgt))` from `n_ctx_slot()`;
- allows explicit RoPE/YaRN long-context GGUFs to use requested extended KV caches;
- required by existing 150K/190K/250K Qwen coder services.

This patch must be carried into any new build. Do not overwrite the existing binary until the new binary has been validated against existing services.

## Remote push status

- `llama.cpp` upstream `origin` is `https://github.com/ggerganov/llama.cpp.git`, not a personal fork. The local patch cannot be pushed there.
- `model-router` `origin` is `https://github.com/ivanfernadezm99/model-router.git`.
- A personal fork or writable remote must be created before pushing the `llama.cpp` patch upstream/remotely.

## Safe build strategy

1. Keep `/home/servidor/llama.cpp/build/bin/llama-server` untouched while all active services continue using it.
2. Create an isolated build workspace outside the active binary path, under `/home/servidor/llama.cpp-qwen4` or a dedicated sibling directory, following the existing worktree/canonical-checkout rules.
3. Update the isolated checkout to a revision that includes Qwen4 tokenizer support if available; carry the `server-context.cpp` long-context patch into it.
4. Build `llama-server` there independently.
5. Test `UD-IQ1_S` on an isolated port with `-ngl 99 -c 100000` (or highest context that fits), no change to systemd units.
6. Validate `/health`, real inference, VRAM, RAM, and context behavior.
7. Validate representative existing models with the new binary on an isolated port before considering any cutover.
8. Only after passing all checks, decide whether to replace the shared binary; until then it remains untouched.

## Download

Started with `scripts/enlaces_hf_download.py`, 4 connections, destination:

```text
/media/servidor/SSD_Extra/Modelos/Qwen4-35B-A3B-UD-IQ1_S/
```

Files:

- `Qwen4-35B-A3B-UD-IQ1_S-00001-of-00002.gguf` — 10,373,881,952 bytes
- `Qwen4-35B-A3B-UD-IQ1_S-00002-of-00002.gguf` — 11,520,258,240 bytes
- `mmproj-BF16.gguf` — 902,822,144 bytes

## Vision decision

No Qwen4-specific CPU vision asset was found in Engram. Existing validated vision fallback:

- `Qwen2.5-VL-7B-Instruct-q4_k_m.gguf`
- `mmproj/Qwen2.5-VL-7B-Instruct-mmproj-bf16.gguf`
- `llama-vision-7b.service`, port 8083, ~11.7 GB VRAM

The first Qwen4 validation should prioritize text and long context, leaving vision to the already-integrated Qwen2.5-VL service.
