# Spot promocional — Módulo Nutricionista (voz argentina + música local)

Artefacto publicado: `web/static/generacion/nutricionista-ace-ad-33s-16x9.mp4`
URL: `http://localhost:5000/static/generacion/nutricionista-ace-ad-33s-16x9.mp4`
Proyecto fuente: `/home/servidor/hyperframes/nutricionista-ace-ad/`

## Datos reales usados

- Usuario real del POS (Engram #5474): `garciamarianela@ec.com`, UserId 52, BusinessId 41 «Nutricion Demo», 7 plantillas reales en producción (KETO, Mediterráneo, Hipocalórico, Deportivo, FODMAP, Ayuno Intermitente, Anamnesis Alimentaria).
- Capturas reales (Engram #5447): `mari-data-01-plantillas.png`, `mari-data-02-pacientes.png`, `mari-data-03-citas.png`, más pantallas de registro alimentario.
- **El nombre real NO se muestra**: la identidad pública es el módulo / «Dra. Nutricionista». **No usar Medilab** en este video (es otro proyecto).
- CTA real: WhatsApp `+54 362 478-2201`, marca Enlaces Chaco.

## Estructura

9 escenas, 1920×1080, 33,37 s declarados (33,40 s en el MP4):

| Escena | Inicio | Duración |
|---|---|---|
| hook | 0 | 4,16 |
| tension | 4,16 | 3,88 |
| reveal | 8,04 | 3,99 |
| proof_pacientes | 12,03 | 3,61 |
| proof_planes | 15,64 | 3,67 |
| proof_plantillas | 19,31 | 3,73 |
| proof_antropometria | 23,04 | 3,99 |
| proof_registro | 27,03 | 3,84 |
| cta_final | 30,87 | 2,50 |

Cada `<audio>` del `index.html` tiene `id` (`voice`, `music`): sin id, HyperFrames lo deja fuera del mix.

## Audio

- **Voz**: `edge_tts.Communicate(texto, "es-AR-TomasNeural", rate=...)`. Texto en rioplatense («Gestioná», «Conocé», «Escribinos»).
- Ajuste de duración: generar a `rate=0`, medir con `ffprobe`, calcular `base = duracion * (1 + rate/100)` y `rate_nuevo = (base / objetivo - 1) * 100`, repetir hasta ±0,08 s. Repetir hasta 5 veces; tope +100 % / −20 %.
- **Gotcha**: edge-tts deja silencio al final de cada frase (0,5–0,9 s). Quitar con `areverse,silenceremove=start_periods=1:start_silence=0.1:start_threshold=-40dB,areverse`, medir la voz restante `S`, aplicar `atempo=S/objetivo` y recién después `apad,atrim=duration=objetivo,loudnorm=I=-16:TP=-1.5:LRA=11`.
- **CTA**: con `rate=+100 %`, «362 478 2201» dura 2,47 s; cualquier frase más larga se corta. Por eso el end card dura 2,5 s.
- **Música**: ACE-Step 1.5 local (`web/laboratorio_drivers.py:render_ace_step`, modelos en `/home/servidor/Modelos/ACE-Step-1.5/`), prompt `uplifting corporate tech instrumental, clean bright synth, warm pad, 110 bpm, premium brand spot`, 30 s → 29,6 s reales. Se subió con `volume=1.8` y se extendió a 33,37 s con `apad=pad_dur=0.3` + `-t`.
- Niveles finales: voz −17,0 dB, música −19,4 dB, mix del video −14,8 dB.

## Render y verificación

```bash
cd /home/servidor/hyperframes/nutricionista-ace-ad
npx hyperframes check --json          # ok: true
npx hyperframes render --quality delivery -o out.mp4
```

Verificación del MP4 publicado:

- 33,40 s, H.264 1920×1080, AAC 48 kHz estéreo, 4,1 MB.
- `silencedetect=noise=-40dB:d=1` → **0 silencios**.
- Correlación del audio renderizado con el bed musical: **0,524** (antes 0,342: música inaudible).
- Frames revisados por OCR en 2, 12, 21, 29 y 33 s: títulos del módulo, plantillas, registro alimentario y CTA.

Para publicar, usar `web.laboratorio_store.publish_artifact`: escribe un temporal oculto y hace `os.replace` con permisos `0644`. Tras tocar `web/app.py` o templates, reiniciar `systemctl --user restart model-router-web.service` (Flask cachea la template).

## Re-dub de todos los videos de nutrición

Todos los videos `nutri-*` y `nutricionista-*` de la galería se re-doblaron con **una sola voz argentina: `es-AR-ElenaNeural`**, a velocidad natural. Para cada escena se genera el texto con longitud ajustada a su `data-duration`, se quita el silencio final del TTS (`areverse` + `silenceremove`), se aplica `atempo` suave para llenar el tiempo y se normaliza a −16 LUFS. La cama musical es la misma de ACE-Step local (loop del bed de 33 s, atenuado debajo de la voz).

El audio se reemplaza con `ffmpeg -map 0:v:0 -c:v copy -map 1:a:0 -c:a aac`, así que **el video queda byte-identico**; solo cambia la pista de audio. Luego se publica con `web.laboratorio_store.publish_artifact` (rename atómico y permisos 0644).

Verificado en los 10 MP4: duraciones originales conservadas, nivel medio ≈ −18 dB y **cero silencios > 1 s**. El caso delicado fue `nutricionista-module-full.mp4`: una frase con comas generaba dos pausas internas; se reescribió sin comas y se re-armó ese video.

## Estado

Hecho y verificado. Pendiente del producto, no de estos videos: render en vivo de RAEA/HyperFrames desde el botón «Enviar job» del Laboratorio, cancelar/reintentar jobs, link directo al artifact y metadata en la galería.
