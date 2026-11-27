# Incidente 2026-11-26 — `auto-switch disabled, no active model` (HTTP 409)

## Síntoma

Los requests de OpenCode (`task=code`) al gateway `:8000` devolvían:

```json
{"error": "auto-switch disabled, no active model"}
```

El journal mostraba `units_up: ["qwen3-coder-30b-abliterated"]`: systemd tenía
una unidad arriba, pero el health del backend no respondía.

## Causa raíz

1. Los GGUF están en el filesystem ext4 del LV `vgkubuntu/root` (UUID
   `c20e6e14-b30d-4c97-a9f2-0ad5ee8056ed`, PV `/dev/sde3`, 444,7 GiB,
   montado en `/media/servidor/c20e6e14-b30d-4c97-a9f2-0ad5ee8056ed/`).
2. Ese LV estaba **desmontado**. Los symlinks `~/Modelos`, `~/ComfyUI/models` y
   `~/Wan2.1` apuntan dentro de ese path, así que las rutas
   `/home/servidor/Modelos/*.gguf` usadas por `config.yaml` y por los units
   quedaban rotas (symlinks colgantes).
3. `llama-server` terminaba con `status=1/FAILURE` (GGUF inexistente) → no había
   backend sano → `orchestrator.active_model` quedaba vacío → el branch
   `AUTO_SWITCH_DISABLED` de `src/gateway/app.py` devolvía 409.

Descartados durante el diagnóstico: `/mnt/ssd_nuevo` (vacío), `/dev/sdb1`
(NTFS de datos personales) y `/dev/sda2` (root). El disco con los modelos es el
LV LVM; el mount correcto es el que figura en el punto 1.

## Cambios aplicados

### Persistencia del disco (host, fuera del repo)

- Mount: `/dev/vgkubuntu/root` → `/media/servidor/c20e6e14-b30d-4c97-a9f2-0ad5ee8056ed/`
- Entrada agregada a `/etc/fstab`:

  ```text
  UUID=c20e6e14-b30d-4c97-a9f2-0ad5ee8056ed /media/servidor/c20e6e14-b30d-4c97-a9f2-0ad5ee8056ed ext4 defaults,nofail 0 2
  ```

- `nofail` garantiza que, si el disco falta o falla, **no se rompa el arranque**.
- Unidad generada por systemd: `media-servidor-c20e6e14\x2db30d\x2d4c97\x2da9f2\x2d0ad5ee8056ed.mount`
  (los guiones se escapan como `\x2d`).
- Backups: `/etc/fstab.bak-model-router` y `/etc/fstab.bak-model-router-preclean`.
- Se eliminaron dos entradas inalcanzables: `UUID=d0a196c3-...` y
  `UUID=23362bab-...` (`blkid -U` no devuelve dispositivo para ninguna).
- Se desmontó `/dev/sdb1` (`Nuevo vol1`), montado por error durante el diagnóstico.

### Ruteo y backend (repo / usuario)

- `src/gateway/detector.py`: `TASK_TO_MODEL["code"]` pasó de `coder-14b-100k` a
  `qwen3-coder-30b-abliterated` (el coder abliterated, no censurado, preferido
  para OpenCode sobre el viejo Qwen2.5-Coder-14B).
- `~/.config/systemd/user/llama-code-qwen3coder-abliterated.service`: `ExecStart`
  apunta a
  `/home/servidor/Modelos/Huihui-Qwen3-Coder-30B-A3B-Instruct-abliterated.i1-Q4_K_M.gguf`.
- `llama-code-q4.service` (Qwen2.5) se detuvo: todos los backends comparten el
  puerto 8082 y solo uno puede enlazarlo.
- Política del usuario: `task=code` (incluidos agentes) se acepta mediante el
  modelo activo; solo visión no puede servirse; videos/fotos no.

### Tests

- `tests/test_gateway.py` y `tests/test_opencode_valuation.py`: mapping actualizado.
- `test_auto_switch_disabled_still_passes_code_through` usaba `coder-30b-190k`,
  modelo que ya no existe en `config.yaml`; `registry.resolve()` lanzaba
  `KeyError` y la request caía al 409. Ahora usa `coder-14b-190k` (registrado) y
  aísla `drop_stale_active`/`reconcile_active_model` del systemd real.

## Verificación

| Chequeo | Resultado |
|---|---|
| `curl :8082/health` | `{"status":"ok"}` |
| `curl :8000/health` | `{"model":"qwen3-coder-30b-abliterated","vram_used_mb":~23950,"status":"ready"}` |
| `POST :8000/v1/chat/completions` con `X-Model-Hint: code` | HTTP 200 con respuesta del modelo |
| `pytest tests/test_gateway.py tests/test_opencode_valuation.py -q` | 28 passed |
| `findmnt --verify` | sin errores `[E]` |
| `systemctl list-units --type=mount` | unidad del LV `active mounted` |

Nota: al cargar el GGUF, `/health` responde 503 `Loading model` durante ~50-70 s;
eso no es un error. El modelo abliterated pesa 18,5 GB y con 100K de contexto
usa ~24 GB de VRAM en la RTX 3090: no subir a 128K.

## Operación / si vuelve el 409

1. `findmnt -U c20e6e14-b30d-4c97-a9f2-0ad5ee8056ed` — el LV debe estar montado.
2. `systemctl --user status llama-code-qwen3coder-abliterated.service` — debe estar `active`.
3. `ss -tlnp | grep 8082` — ningún otro `llama-server` debe ocupar el puerto.
4. Reiniciar con `systemctl --user restart llama-code-qwen3coder-abliterated.service`
   y esperar a que `/health` pase de 503 a 200.

## Post-deploy 2026-11-27 — el cambio no estaba activo en producción

El commit `dd26fd4` estaba en el repo, pero el proceso del gateway seguía siendo
el que arrancó el 25/11 14:39 (`PID 1442`), es decir con `TASK_TO_MODEL["code"]`
viejo en memoria. El journal lo demostraba: `target_model: coder-14b-100k` y
`409 auto-switch disabled, no active model`.

Causa del reinicio del modelo: el idle reaper disparó a las 26/11 23:55
(`elapsed=639s`, `model=qwen3-coder-30b-abliterated`) y lo bajó limpio. Como
`AUTO_SWITCH_DISABLED=1` impide arrancar modelos por su cuenta, el siguiente
request de opencode terminó en 409 y hubo que cargar el modelo a mano.

Acción: `systemctl --user start llama-code-qwen3coder-abliterated.service` y
`systemctl --user restart model-router-gateway.service`. Verificado:
`target_model: qwen3-coder-30b-abliterated`, HTTP 200, gateway `status: ready`.

**Regla operativa:** después de tocar `src/gateway/detector.py` (o cualquier
código del gateway) hay que reiniciar `model-router-gateway.service`; el gateway
corre desde fuente (`python3 -m src.gateway.app`) y no recarga cambios solo.

## Auto-arranque on-demand (2026-11-27, decisión del usuario)

Con `AUTO_SWITCH_DISABLED=1` y `active_model=None`, un request `code` devolvía
409 y obligaba a cargar el modelo a mano. Ahora ese único caso cae al path normal
de arranque exclusivo: se inicia el backend de código y se proxea. **No se baja
ni se reemplaza ningún modelo**, porque no hay ninguno activo. Los demás casos
(image/video/vision y modelo activo pero no sano) siguen en modo manual.

- `src/gateway/app.py`: excepción en el branch `AUTO_SWITCH_DISABLED` para
  `task == "code" and active_model is None`.
- Tests: `test_auto_switch_disabled_starts_code_when_no_active` (arranca con
  `qwen3-coder-30b-abliterated`) y `test_auto_switch_disabled_still_passes_code_through`
  ahora verifica `switch_to` **no** se llama si ya hay modelo activo.
- Verificado en vivo: con el backend parado, el primer request tardó 77 s en
  cargar y devolvió HTTP 200 (`swapped: true`, `SWITCH-BEGIN ... active_model=None`);
  los requests concurrentes se encolaron con 202 y luego se sirvieron. Con modelo
  activo, el siguiente request tardó 0,32 s y no generó otro `SWITCH-BEGIN`.
- Suite: 29 passed. Commit `6b121f9`.

## Referencias

- Commit del fix de código: `dd26fd4 fix(gateway): route code tasks to Qwen3-Coder abliterated`
- Engram: #5582 (config del disco y mount), #5583 (decisión de ruteo),
  #5584 (resumen de sesión).
- `docs/MODELS_STATUS.md` — estado general de modelos y symlinks.
