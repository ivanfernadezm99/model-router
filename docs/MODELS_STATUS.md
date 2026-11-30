# Model Router — Estado de Modelos (2026-11-17)

## Symlinks arreglados
- `~/Wan2.1` → `/media/servidor/c20e6e14.../Wan2.1` (estaba roto apuntando a `/mnt/ssd_nuevo/Wan2.1` vacío)
- `~/ComfyUI/models` → `/media/servidor/c20e6e14.../ComfyUI_models` (estaba roto)
- `web/static/generacion` → recreado como dir real (symlink roto a proyectos/...); restaurados 39 archivos desde `generacion_backup/`

## Modelos descargados
- Wan 2.2-T2V-A14B → `/media/servidor/c20e6e14.../Modelos/Wan2.2-T2V-A14B/` (completo)
- Qwen3-Coder-30B-A3B abliterated Q4_K_M (uncensored) → `/home/servidor/Modelos/Huihui-Qwen3-Coder-30B-A3B-Instruct-abliterated.i1-Q4_K_M.gguf` (18 GB)

## Modelos disponibles en config.yaml (15, todos con archivos existentes)
- nimble-9b-decision, qwen3-27b-flagship, qwen3-27b-abliterated-256k (🔮🚀 texto + visión en UN proceso, 256K nativo, mmproj + KV en GPU, 23863 MiB, 38 tok/s, 3,8 s/imagen), coder-14b-100k/150k/190k/250k-ram
- wan-14b, wan-i2v-14b, echomimic-v2, sdxl, qwen-image
- qwen3-coder-30b-abliterated (100K, VRAM)
- qwen3-coder-30b-abliterated-190k-ram (190K, RAM offload)
- wan-2.2-t2v (via ComfyUI)

## Modelos eliminados (archivos faltantes)
qwen3-27b-xl, coder-30b-a3b/128k/150k/190k, qwen3-14b-190k, coder-q5-65k (y vision-7b, reemplazado el 2026-11-30 por `qwen3-27b-abliterated-256k`, que hace texto y visión juntos)

## XTTS bajo demanda (2026-11-30)
- Antes: `xtts.service` era un servicio de **sistema** permanente (`/opt/xtts/start.sh`, Gradio :7860) con XTTS-v2 cargado en CUDA desde el arranque → ~2094 MiB de VRAM ocupados 24/7.
- Ahora: unidad de **usuario** `xtts.service` + entrada `xtts` en `config.yaml` (puerto 7860, health `/` — Gradio no expone `/health`). Se carga solo cuando se elige en el combo "Modelo activo" y el router lo para al switchear a otro modelo.
- XTTS es clonación de voz zero-shot: requiere 6+ s de audio de referencia. La generación se hace en la UI Gradio `http://localhost:7860`; el router solo gestiona el ciclo de vida, no expone un job de TTS.
- Nota: `127.0.0.1:7860/` agregado al allowlist de `src/common/validation.py`. `args: []` → el switch no aplica el chequeo de n_ctx por `/props`.

## Servicios deshabilitados
llama-code-30b-*, llama-vision-7b, llama-code-qwen3-14b-190k, llama-code-qwen3-27b-xl, wan-video, wan-i2v, echomimic

## Notas
- `/mnt/ssd_nuevo` está vacío (root-owned); modelos reales en disco LVM `/media/servidor/c20e6e14...`
- abliterated Q4_K_M = 18GB (vs 12GB original) — max 100K ctx en VRAM 24GB; 128K falla por VRAM
- Wan 2.2 corre via ComfyUI (nodos nativos 0.34)
- OUTPUT_DIR movido a /home/servidor/model-router-output (disco LVM era root-owned)

## Fix: race condition doble-switch (2026-11-17)
- Causa: al completar un switch, el botón "Cargar" se re-habilitaba antes de que
  el dropdown (activeSel) se actualizara via loadModels(). Un segundo click
  disparaba un switch al modelo viejo todavía mostrado.
- Fix: en pollSwitchStatus, al terminar OK: sincronizar activeSel.value = d.model,
  await loadModels(), recién entonces re-habilitar el botón.
- Test de regresión: tests/test_switch_race_condition.py (1 passed)
- Guardado en Engram: topic_key model-router/switch-race-condition

## Fix: auto-switch compite con switch manual (2026-11-17)
- Causa: el endpoint manual POST /jobs/switch (jobs/router.py) llamaba a
  orchestrator.switch_to() SIN marcar GatewayQueue.set_swapping(). Mientras el
  switch manual corría (~80s), un request "code" (ej. frontend polling /api/health)
  disparaba auto-switch en gateway/app.py que veía is_swapping() == False y
  lanzaba un segundo switch a coder-14b-100k.
- Fix: gateway_queue singleton compartido en src/gateway/queue.py. Jobs/router.py
  ahora importa gateway_queue y llama set_swapping/clear_swapping alrededor de
  switch_to(). Gateway/app.py usa la misma instancia.
- Tests de regresión: tests/test_gateway_queue_swap.py (2 passed)
- Guardado en Engram: topic_key model-router/gateway-queue-auto-switch
