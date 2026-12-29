# SSD LLM models
Objective: Study the new SSD models, configure viable variants for full-VRAM loading with at least 100K context, test them, and document the results.
Branch: master; delivery: local configuration and documentation; runner: shell + llama-server smoke tests.

## Specs
1. "estudialas y configuralas como lo hacemos con los otros modelos"
2. "el objetivo siempre es tratar que entren completo en la vram"
3. "que quede un contexto por lo menos de 100k para que podamos trabajar correctamente"
4. "hace las pruebas necesarias, documentá todo"

## Tasks
- T1 (S1-S4): inventory SSD models and compare against current catalog — inline — done
- T2 (S1-S4): validate viable model variants at >=100K context and full GPU offload — inline — partial: Muse text-only passed; Muse vision failed
- T2b (S5): validate Qwen4 UD-IQ1_S via isolated build — inline — **done**: 100K context, 13.4 GB VRAM, inference OK
- T3 (S1,S4): configure validated variants, services, catalog and docs — inline — done for Muse text-only
- T4 (S2-S4): run smoke checks and record evidence — inline — done for Muse text-only and Qwen4 UD-IQ1_S
- T5 (S5): Qwen4 UD-IQ1_S isolated build and validation — inline — **done** (see odd/tasks/qwen4-iq1s-validation.md)

Evidence: Muse text-only loaded with `-ngl 99 -c 100000`, `/health` returned `{"status":"ok"}`, inference returned JSON, and VRAM was `17848 MiB used / 6275 MiB free`. The Muse mmproj test failed CUDA OOM allocating 3669 MiB. Qwen4 prior batch (IQ3/IQ4/Q4) failed `invalid split file name`, `illegal split file idx`, and tokenizer rejection `unknown pre-tokenizer type: 'qwen4'`. Strata profile requires separate runtime and estimated ~41 GiB vs ~15 GiB available on FX-8350. **Qwen4 UD-IQ1_S validated 2026-12-29**: isolated llama.cpp-qwen4 build (HEAD 333ab2e26 + long-context-override), loaded at -ngl 70 -c 100000, health OK, n_ctx=100096, VRAM 14016/10107 MiB, inference ~91 tok/s generation. Model at `/media/servidor/SSD_Extra/Modelos/Qwen4-35B-A3B-UD-IQ1_S/` (22 GB, 2 shards + mmproj). Vision deferred to Qwen2.5-VL-7B port 8083. All 16 original services preserved; Qwen3-Coder abliterated stopped temporarily for VRAM headroom.

## Log
L1: bueno estudialas y configuralas como lo hacemos con los otros modelos, el objetivo siempre es tratar que entren completo en la vram y que quede un contexto por lo menos de 100k para que podamos trabajar correctamente, hace las pruebas necesarias, documentá todo.
