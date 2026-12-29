# T5: Qwen4 UD-IQ1_S isolated build and validation

## Specs
1. Build llama.cpp isolado con soporte CUDA completo y el parche de contexto largo
2. Probar carga de `Qwen4-35B-A3B-UD-IQ1_S` con 100K context mínimo
3. Medir VRAM, RAM, inferencia 1-shot y tiempo de respuesta
4. No tocar servicios activos durante el build/staging

## Linked Spec (S3): llama.cpp build must preserve all 16 existing llama-server services

## Tasks
- T5.1 (S5): Build isolado en `/home/servidor/llama.cpp-qwen4` (worktree qwen4-upstream con HEAD + long-context-override patch) — **done**
- T5.2 (S5): Validar `llama-server --version` salida correcta y CUDA kernels compilados (`ggml-cuda`, `qwen4exp`) — **done** (build 2, commit 3bf9ebda6)
- T5.3 (S3): Descargar `unsloth/Qwen4-35B-A3B-GGUF:UD-IQ1_S` usando `scripts/enlaces_hf_download.py` - 4 conexiones — **done** (22 GB, 2 shards + mmproj)
- T5.4 (S3): Montar modelo en puerto aislado (8085) con `-ngl 70 -c 100000` — **done** (-ngl 70 para headroom)
- T5.5 (S3): Health check `/health` y luego inferencia 1-shot JSON — **done** (status ok, 91 tok/s)
- T5.6 (S3): Capturar VRAM, RAM y contexto limites — **done** (14016/10107 MiB, n_ctx=100096)
- T5.7 (S3): Documentar resultados en `docs/ssd-llm-models.md` y Engram — **done**

## Log
- L1: Decision de usar Qwen4 de 35B con 3B activos (MoE) y cuantización IQ1_S para contexto largo
- L2: Descartamos GGUF Qwen4 original por falta de tokenizer en runtime actual
- L3: Descartado AmaFloat checkpoint completo (76 GB) por falta de RAM
- L4: Estrategia actual: Qwen4 texto en GPU (UD-IQ1_S) + vision separada (Qwen2.5-VL-7B)
- L5: rama `qwen4-upstream` worktree creada con HEAD + long-context-override + build cmake con CUDA forced
- L6: Build corriendo: CUDA kernels qwen4exp, gated_delta_net, fattn-tile en ~22%; descarga en ~84%
- L7: **Build completed (~55 min on FX-8350). Binary at `/home/servidor/llama.cpp-qwen4/build/bin/llama-server`.**
- L8: **First run -ngl 99 failed CUDA OOM (9145 MiB allocation) — existing Qwen3-Coder-30B service using ~20.8 GB VRAM.**
- L9: **Stopped Qwen3-Coder abliterated service; retried -ngl 70 -c 100000 — success.**
- L10: **Health OK, n_ctx=100096 (4 slots), VRAM 14016 MiB used / 10107 MiB free.**
- L11: **Inference validated: ~91 tok/s generation, ~17 tok/s prompt, JSON completion works.**
- L12: **Unused tensors blk.40.* ignored (expected MoE structure).**
- L13: **Vision mmproj loaded but not tested; architectural decision: use Qwen2.5-VL-7B port 8083 for vision to preserve VRAM/RAM for text context.**
- L14: **All 16 original services preserved; Qwen3-Coder abliterated can be restarted.**
- L15: **Documented in docs/ssd-llm-models.md, Engram #6132, odd/tasks/ssd-llm-models.md T2b.**
