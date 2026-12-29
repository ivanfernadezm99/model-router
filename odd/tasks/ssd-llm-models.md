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
- T2 (S1-S4): validate viable model variants at >=100K context and full GPU offload — inline — partial: Muse text-only passed; Muse vision and Qwen4 files failed
- T3 (S1,S4): configure validated variants, services, catalog and docs — inline — done for Muse text-only
- T4 (S2-S4): run smoke checks and record evidence — inline — done for Muse text-only; Qwen4 pending corrected files

Evidence: Muse text-only loaded with `-ngl 99 -c 100000`, `/health` returned `{"status":"ok"}`, inference returned JSON, and VRAM was `17848 MiB used / 6275 MiB free`. The Muse mmproj test failed CUDA OOM allocating 3669 MiB. Qwen4 IQ3 failed `invalid split file name`; Qwen4 IQ4 failed `illegal split file idx: 1 ... must be loaded with the first split`. The SSD Strata profile references a missing `trunk40` model and separate `strata` runtime. Qwen4 Grandes IQ2 failed current llama.cpp with `unknown pre-tokenizer type: 'qwen4'`. Systemd service smoke also passed with `/health` 200-equivalent JSON and the router services were restored active. Gateway selection smoke remains pending because Qwen4 artifacts are not compatible with the current llama-server runtime.

## Log
L1: bueno estudialas y configuralas como lo hacemos con los otros modelos, el objetivo siempre es tratar que entren completo en la vram y que quede un contexto por lo menos de 100k para que podamos trabajar correctamente, hace las pruebas necesarias, documentá todo.
