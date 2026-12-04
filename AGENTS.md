# AGENTS.md — Generación Audiovisual (Enlaces Chaco)

Este archivo es la fuente de verdad para **cualquier tarea de generación de videos,
avisos, imágenes o contenido visual**. Leelo antes de generar cualquier pieza.
Está acá para evitar confusiones: ya se confundió el landing público con el
dashboard interno, y se usaron usuarios de prueba en vez del usuario real.

---

## 1. Los proyectos (NO son lo mismo)

| Proyecto | Ruta | URL | Qué es |
|---|---|---|---|
| **Landing público** | `/home/servidor/Descargas/LandingPage` | https://app.enlaceschaco.ar | La página principal que ve el público. Tiene las redes sociales, el botón WhatsApp flotante y las capturas del POS en el celular. |
| **Dashboard interno** | `/home/servidor/Descargas/model-router` | `localhost:5000/generacion` | Galería interna de contenido generado (PNG/MP4). NO es pública. |
| **POS real** | `/home/servidor/Descargas/POSCuentasCorrientes` | https://poscuentascorrientes-prod.up.railway.app | El sistema del que salen las capturas reales de UI. |
| **Medilab** | `/home/servidor/Descargas/medilab-maqueta` | https://medilab.enlaceschaco.ar | **OTRO proyecto**. No tiene módulo de nutrición. No usar para videos de nutrición. |

Regla: si el pedido es "la página principal / las redes / el celular", es el
**Landing**. Si es "la galería / lo que generé / los videos", es el **dashboard
interno**. Preguntar antes de asumir.

---

## 2. Datos oficiales de marca (NO inventar)

Fuente: Engram #4615 y #4616. Confirmados por el usuario.

- **Landing:** https://app.enlaceschaco.ar
- **Facebook:** https://www.facebook.com/enlaces.chaco  (CON punto)
- **Instagram:** @Enlaces_Chaco
- **WhatsApp:** +54 362 478-2201
- **Medilab:** https://medilab.enlaceschaco.ar

---

## 3. Usuario real para capturas del módulo de nutrición

**NO usar usuarios de prueba** (`usuarionutricionista@ejemplo.com` está vacío).

- **Usuario:** `garciamarianela@ec.com` (Marianela Garcia, UserId 52)
- **Password:** `123456`
- **BusinessId:** 41 — "Nutricion Demo"
- **Datos reales que tiene cargados:** 7 plantillas (KETO, Mediterráneo,
  Hipocalórico, Deportivo, FODMAP, Ayuno Intermitente, Anamnesis Alimentaria)
  → `GET /api/PlanTemplate/Business/41`
- **Nombre en videos:** ocultar como "Dra. Nutricionista" o "Módulo
  Nutricionista"; nunca mostrar el nombre real.

### Login y captura

- Login: `https://posfrontreform-stage-prod.up.railway.app/#/login`
- Backend de producción: `https://posbackend-production-e8e4.up.railway.app`
  (`POST /api/Auth/Login?authType=Interno`)
- El front `poscuentascorrientes-prod` apunta a **staging** por defecto. Para ver
  los datos de Marianela hay que:
  1. Obtener token de **producción** con el login de arriba.
  2. En Playwright, rutear `/api/*` a producción con `page.route` +
     `route.fulfill` (CORS `*`), y setear `localStorage['token']`,
     `localStorage['businessId']='41'`, `localStorage['roleName']='Nutricionista'`.
- Playwright: usar `executable_path=/home/servidor/.opencode2/cache/ms-playwright/chromium-1254/chrome-linux64/chrome`
  (el default apunta a chromium-1208, que no existe).

---

## 4. Pipeline de video (HyperFrames + React → nativo)

- Skill: `remotion-to-hyperframes` (nivel **Native**: sub-composiciones,
  `data-start`/`data-duration`, `data-var-text` editables en Studio).
- Traducir cada escena de React/Remotion a una sub-composición en `compositions/`.
- Voiceover: `npx hyperframes tts --text-file <archivo> --voice ef_dora --output <wav>`.
- Render: `npx hyperframes render --quality delivery --docker -o ../renders/<nombre>.mp4`.
- Copiar el resultado a `web/static/generacion/` para que aparezca en la galería.

### Trampas de HyperFrames ya resueltas (no repetir)

1. **Cada host de escena** en `index.html` necesita
   `style="width:1920px;height:1080px"`. Si no, mide el contenido y el video
   sale con todo en la franja superior y el resto vacío.
2. Los `<audio>` necesitan `id`, o renderizan **silenciosos** (`media_missing_id`).
3. `.wrap` con `height:100%` dentro de `#root` en flex se colapsa; usar `flex:1`.
4. `hyperframes lint`/`check` se corren con el directorio del proyecto como cwd
   (no aceptan `--cwd`).
5. **Siempre verificar un frame** del mp4 con `ffmpeg -ss <t> -frames:v 1` +
   `tesseract` antes de dar el video por terminado. `check: ok` no garantiza
   que el frame se vea bien.
6. Generador reutilizable de los 5 videos: `/home/servidor/hyperframes/gen_5_videos.py`.
   Capturas reales: `/home/servidor/hyperframes/nutricionista-promo/assets/images/nutri-*.png`
   y `mari-data-*.png`.

---

## 5. Servicios y reinicios

- La galería la sirve `model-router-web.service` (systemd usuario, puerto 5000).
  **Reiniciar después de tocar `web/app.py` o `web/templates/generacion.html`:**
  `systemctl --user restart model-router-web.service`
  (Flask cachea la template en memoria; si no, el navegador ve la versión vieja).
- Paginado: 20 por página, búsqueda en servidor, selección persistida en
  `sessionStorage` (`gallerySelected`) para borrar entre páginas.
- "Borrar seleccionados" envía **toda** la selección persistida (no solo las
  casillas de la página visible) y recarga para podar contra `ALL_NAMES`, la
  lista completa de la galería que el servidor manda en cada render. Si la
  selección tuviera nombres ya inexistentes, se descartan solos al cargar.
- Orden: hoja de contacto al frente y el resto por **fecha de modificación
  descendente** (lo nuevo aparece en la página 1).

---

## 6. Regla final

Si algo no cuadra (usuario, URL, qué página), **preguntar antes de generar**.
Generar con el usuario equivocado o en el proyecto equivocado desperdicia
trabajo y confunde al usuario.
