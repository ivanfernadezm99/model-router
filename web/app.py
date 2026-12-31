"""Flask web interface - Model Router combo + monitor (mismo origen)."""
import base64
import logging
import os
from datetime import datetime

import requests
import yaml
from flask import Flask, jsonify, render_template, request

log = logging.getLogger("model-router-web")

app = Flask(__name__)

# Laboratorio: blueprint aislado del gateway y de la galería existente.
if os.environ.get("LABORATORIO_ENABLED", "1") != "0":
    try:
        from web.laboratorio import bp as laboratorio_bp  # noqa: E402
    except ModuleNotFoundError:
        from laboratorio import bp as laboratorio_bp  # noqa: E402
    app.register_blueprint(laboratorio_bp)

ROUTER_BASE = os.environ.get("ROUTER_BASE", "http://127.0.0.1:8000")
# endpoint del router por modelo del combo
MODEL_ENDPOINTS = {
     "vision": "vision",
     "video": "video",
     "i2v": "i2v",
     "avatar": "avatar",
     "image": "image",
     "flux": "image",
   }

# ECFileManager application that owns gallery -> composer uploads. The POS front
# uses this same name when it registers its application.
FILEMANAGER_APP_NAME = "Sistema POS - Gestión de Archivos"


def resolve_filemanager_app_id(fm_base, configured_id, auth=None, timeout=5):
    """Return an application id that currently exists in ECFileManager.

    A hardcoded id can disappear when the FileManager database is rebuilt. The
    upload then fails on the server with a generic EF Core DbUpdateException
    ("An error occurred while saving the entity changes") because the File row
    has a foreign key to Applications. Validate the configured id and fall back
    to the newest active POS application when it is gone.

    Every FileManager endpoint requires the JWT (401 without it), so the
    Authorization header of the request must be forwarded to the lookups;
    otherwise the configured id looks "missing" and the fallback list is empty.
    Only a 404 means the id is gone: 401/403 mean the token is invalid and the
    upload itself will report it.
    """
    headers = {"Authorization": auth} if auth else {}
    if configured_id:
        try:
            status = requests.get(
                f"{fm_base}/application/{configured_id}", headers=headers, timeout=timeout
            ).status_code
            if status != 404:
                return configured_id
        except requests.RequestException as exc:
            log.warning("[upload-to-composer] could not validate application_id: %s", exc)
            return configured_id

    try:
        resp = requests.get(f"{fm_base}/application", headers=headers, timeout=timeout)
        applications = resp.json() if resp.status_code == 200 else []
    except (requests.RequestException, ValueError) as exc:
        log.warning("[upload-to-composer] could not list applications: %s", exc)
        return configured_id

    candidates = [
        a for a in applications
        if a.get("isActive", True)
        and (a.get("name") or "").strip().casefold() == FILEMANAGER_APP_NAME.casefold()
    ]
    candidates.sort(key=lambda a: a.get("createdDate") or "", reverse=True)
    if candidates:
        resolved = candidates[0].get("id")
        if resolved and resolved != configured_id:
            log.warning(
                "[upload-to-composer] application_id %s no longer exists; using %s",
                configured_id, resolved,
            )
            return resolved
    return configured_id


@app.route("/favicon.ico")
def favicon():
    import pathlib
    p = pathlib.Path(__file__).parent / "static" / "favicon.ico"
    if p.exists():
        from flask import send_file
        return send_file(str(p), mimetype="image/x-icon", max_age=86400)
    return ("", 204)

@app.route("/favicon.svg")
def favicon_svg():
    import pathlib
    p = pathlib.Path(__file__).parent / "static" / "favicon.svg"
    if p.exists():
        from flask import send_file
        return send_file(str(p), mimetype="image/svg+xml", max_age=86400)
    return ("", 204)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/monitor")
def monitor():
    return render_template("simple.html")


@app.route("/downloads")
def downloads():
    return render_template("downloads.html")


GENERACION_SUBDIR = ("static", "generacion")
# De dónde salen las piezas de avisos (para el cartel de "faltan archivos").
AVISOS_SRC = ("/media/servidor/d0a196c3-2d36-4431-b15d-8ea078ad8222"
              "/proyectos/contenido-visual-ia/output/enlaces-chaco/pro")
AVISO_TITLES = {
    "aviso-00-hoja-de-contacto.png": "Hoja de contacto · vista de conjunto",
    "aviso-01-arca.png": "01 · Facturación ARCA",
    "aviso-02-offline.png": "02 · Modo offline",
    "aviso-03-sucursales.png": "03 · Multi-sucursal",
    "aviso-04-stock.png": "04 · Control de stock",
    "aviso-05-ventas.png": "05 · Reportes",
    "aviso-06-fiado.png": "06 · Cuenta corriente",
    "aviso-07-cobro.png": "07 · Cobro rápido",
    "aviso-08-soporte.png": "08 · Soporte local",
    "aviso-09-planes.png": "09 · Planes",
    "aviso-10-arranque.png": "10 · Arranque rápido",
    "variante_A.png": "Variante A · demo-imagen",
    "variante_B.png": "Variante B · demo-imagen",
    "enlaces-chaco.png": "Aviso Enlaces Chaco (MVP)",
    "ad-enlaces-chaco-20s-16x9.mp4": "Ad 20s · 16:9 (web / YouTube)",
    "ad-enlaces-chaco-20s-1x1.mp4": "Ad 20s · 1:1 (feed)",
    "ad-enlaces-chaco-20s-9x16.mp4": "Ad 20s · 9:16 (Reels / Stories)",
}


def _generacion_dir():
    import pathlib

    return pathlib.Path(__file__).parent.joinpath(*GENERACION_SUBDIR)


def _fmt_mtime(ts):
    """Fecha/hora local de la última modificación, para mostrar en la galería."""
    return datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M")


def _asset_label(name):
    if name in AVISO_TITLES:
        return AVISO_TITLES[name]
    stem = name.rsplit(".", 1)[0]
    return stem.replace("_", " ").replace("-", " ").strip().capitalize()


_MP4_META_CACHE = {}


def _mp4_note(p):
    """Describe an MP4 from its real metadata (cached by mtime + size)."""
    import json
    import subprocess

    try:
        st = p.stat()
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        return None
    cached = _MP4_META_CACHE.get(str(p))
    if cached and cached[0] == stamp:
        return cached[1]
    note = None
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json",
             "-show_format", "-show_streams", str(p)],
            capture_output=True, text=True, timeout=5,
        )
        if proc.returncode == 0:
            info = json.loads(proc.stdout)
            streams = info.get("streams", [])
            v = next((s for s in streams if s.get("codec_type") == "video"), None)
            has_audio = any(s.get("codec_type") == "audio" for s in streams)
            dur = float(info.get("format", {}).get("duration") or 0)
            if v and v.get("width"):
                note = (f"MP4 {v['width']}×{v['height']} · {dur:.1f} s"
                        f" · {'con audio' if has_audio else 'sin audio'}")
    except Exception:
        note = None
    _MP4_META_CACHE[str(p)] = (stamp, note)
    return note


def _asset_note(name, path=None):
    if name.startswith("aviso-00"):
        return "Montaje 5×2 de las 10 piezas · clic para ampliarla"
    if name.startswith("aviso-"):
        return "Aviso 1024×1024 · fondo IA + composición PIL"
    if name.lower().endswith(".mp4"):
        p = path if path is not None else (_generacion_dir() / name)
        return _mp4_note(p) or "Video MP4"
    return "Aviso publicitario (PNG)"


@app.route("/generacion")
def generacion():
    """Galería de artefactos de contenido visual IA.

    La carpeta `web/static/generacion/` es la fuente de verdad: cualquier PNG o
    MP4 que esté ahí aparece solo, sin tocar código. Si la carpeta no existe se
    crea y la página se ve vacía, nunca un 500."""
    base = _generacion_dir()
    # Tolerar symlink roto (apunta a disco inexistente): recrear como dir real
    if base.is_symlink() and not base.exists():
        try:
            base.unlink()
        except OSError:
            pass
    if not base.is_dir():
        try:
            base.mkdir(parents=True, exist_ok=True)
        except FileExistsError:
            # path existe pero no es dir (symlink roto residual): forzar recreación
            base.unlink(missing_ok=True)
            base.mkdir(parents=True, exist_ok=True)

    # La hoja de contacto (aviso-00*) es un collage de piezas viejas: ya no se
    # muestra en la galería (el archivo sigue en disco, solo queda fuera del
    # listado, el conteo y el paginado).
    names = [p.name for p in base.iterdir()
             if p.is_file() and p.suffix.lower() in (".png", ".mp4")
             and not p.name.startswith(".")
             and not p.name.startswith("aviso-00")]
    # Lista completa ANTES de filtrar/paginar: el frente la usa para podar la
    # selección guardada en `sessionStorage` y para borrar lo tildado en otras
    # páginas, no solo lo visible.
    all_names = sorted(names)
    # Por fecha de modificación descendente: lo recién generado aparece
    # en la primera página.
    names.sort(key=lambda n: (-(base / n).stat().st_mtime_ns, n))
    # Última actualización de la galería completa (la pieza más nueva), para
    # mostrarla junto a las fotos/videos sin depender de la página o la búsqueda.
    last_updated_at = None
    if names:
        try:
            newest = max((base / n).stat().st_mtime for n in names)
            last_updated_at = _fmt_mtime(newest)
        except OSError:
            last_updated_at = None

    # Búsqueda en servidor: filtra ANTES de paginar para no mandar todo el HTML.
    q = (request.args.get("q") or "").strip()
    if q:
        ql = q.lower()
        names = [n for n in names
                 if ql in n.lower() or ql in _asset_label(n).lower()]

    total = len(names)
    per_page = 20
    try:
        page = int(request.args.get("page", 1))
    except (TypeError, ValueError):
        page = 1
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = min(max(page, 1), total_pages)
    page_names = names[(page - 1) * per_page: page * per_page]

    assets = []
    for name in page_names:
        p = base / name
        st = p.stat()
        entry = {
            "name": name,
            "url": f"/static/generacion/{name}",
            "exists": True,
            "size_mb": round(st.st_size / 1048576, 2),
            "label": _asset_label(name),
            "note": _asset_note(name, p),
            "is_video": p.suffix.lower() == ".mp4",
            "updated_at": _fmt_mtime(st.st_mtime),
        }
        assets.append(entry)

    # La carpeta es la fuente de verdad: NO hay una lista de "archivos que deben
    # estar". Si borrás una pieza desaparece y la página no la reclama. Solo
    # mostramos un aviso neutro cuando la galería quedó vacía.
    return render_template("generacion.html", assets=assets,
                           empty=total == 0, count=total,
                           last_updated_at=last_updated_at,
                           page=page, total_pages=total_pages, per_page=per_page,
                           q=q, avisos_src=AVISOS_SRC, base_dir=str(base),
                           all_names=all_names)


def _safe_asset_path(name):
    """Devuelve el Path validado de un artefacto de la galería, o None.

    Un nombre es seguro cuando: no está vacío, no empieza con punto, no tiene
    separadores de ruta, resuelve dentro de la carpeta de la galería, es un
    archivo existente y su extensión es PNG o MP4.
    """
    import pathlib

    base = _generacion_dir().resolve()
    simple = bool(name) and not name.startswith(".") and pathlib.PurePath(name).name == name
    if not simple:
        return None
    p = (base / name).resolve()
    if p.parent != base or not p.is_file() or p.suffix.lower() not in (".png", ".mp4"):
        return None
    return p


@app.route("/generacion/delete/<name>", methods=["POST"])
def generacion_delete(name):
    """Borra un artefacto de la galería (borrado físico del disco)."""
    from flask import redirect, url_for

    p = _safe_asset_path(name)
    if p is not None:
        p.unlink()
    return redirect(url_for("generacion"))


@app.route("/generacion/delete-selected", methods=["POST"])
def generacion_delete_selected():
    """Borra varios artefactos a la vez, aplicando el mismo saneamiento.

    Cada nombre se valida por separado: los nombres inseguros se omiten y se
    devuelven en `skipped` para que el frente pueda informarlos.
    """
    from flask import jsonify, request

    data = request.get_json(silent=True) or {}
    names = data.get("names")
    if not isinstance(names, list):
        return jsonify({"error": "se espera una lista de nombres"}), 400

    deleted, skipped = [], []
    for name in names:
        p = _safe_asset_path(name) if isinstance(name, str) else None
        if p is None:
            skipped.append(name)
            continue
        try:
            p.unlink()
            deleted.append(name)
        except OSError:
            skipped.append(name)

    return jsonify({"deleted": deleted, "skipped": skipped})


@app.route("/api/ECFileManager/<path:subpath>", methods=["GET", "POST", "PUT", "DELETE"])
def ec_file_manager_proxy(subpath):
    """Proxy transparente para ECFileManager."""
    import pathlib
    import yaml as _yaml
    cfg_path = pathlib.Path("/home/servidor/Descargas/model-router/config.yaml")
    if not cfg_path.exists():
        cfg_path = pathlib.Path("config.yaml")
    filemanager_cfg = {}
    try:
        cfg = _yaml.safe_load(cfg_path.read_text()) or {}
        filemanager_cfg = cfg.get("filemanager", {})
    except Exception as e:
        log.warning("[ec_file_manager_proxy] config error: %s", e)

    fm_base = filemanager_cfg.get("base_url", "https://filemanager.enlaceschaco.ar/api")
    target_url = f"{fm_base}/{subpath}"
    
    # Reenviar headers, omitiendo Host
    headers = {k: v for k, v in request.headers if k.lower() != 'host'}
    
    # Reenviar parámetros de query
    params = request.args
    
    # Reenviar cuerpo (si existe)
    data = request.get_data()
    
    try:
        resp = requests.request(
            method=request.method,
            url=target_url,
            headers=headers,
            params=params,
            data=data,
            timeout=30
        )
        return resp.content, resp.status_code, resp.headers.items()
    except Exception as e:
        log.error("[ec_file_manager_proxy] proxy error: %s", e)
        return jsonify({"error": f"backend inaccesible: {e}"}), 502



@app.route("/api/health")
def health():
    try:
        resp = requests.get(f"{ROUTER_BASE}/health", timeout=5)
        resp.raise_for_status()
        return jsonify(resp.json())
    except Exception as e:
        return jsonify({"error": str(e), "model": None, "vram_used_mb": 0, "status": "router_no_responde"}), 502


@app.route("/api/queue")
def queue():
    try:
        resp = requests.get(f"{ROUTER_BASE}/jobs", timeout=5)
        if resp.status_code == 200:
            return jsonify(resp.json())
        return jsonify({"jobs": [], "message": "Para crear jobs usá el combo o ./video.sh, ./i2v.sh, ./avatar.sh, ./mejorar.sh"}), 200
    except Exception as e:
        return jsonify({"jobs": [], "message": f"router no responde: {e}"}), 502


def _model_catalog():
    """Catálogo único (src/registry/catalog.py + config.yaml).

    web/app.py puede correr como script (sys.path = web/): en ese caso el
    root del repo (parents[1]) se agrega solo para importar src.*.
    """
    try:
        from src.registry import catalog
        return catalog
    except ImportError:
        import pathlib as _pl
        import sys as _sys
        root = str(_pl.Path(__file__).resolve().parents[1])
        if root not in _sys.path:
            _sys.path.insert(0, root)
        from src.registry import catalog
        return catalog




@app.route("/api/models")
def models():
    try:
        resp = requests.get(f"{ROUTER_BASE}/jobs/models/list", timeout=10)
        if resp.status_code != 200:
            return jsonify({"active": None, "models": [], "error": resp.text[:200]}), resp.status_code
        data = resp.json()
        # Catálogo único desde config.yaml (desc/ctx/default): una sola carga.
        # Si el config no carga, se degrada a desc=""/ctx=None como antes,
        # sin romper la respuesta (el router ya respondió la lista).
        descs, cfg_args, default_model = {}, {}, None
        try:
            cat = _model_catalog()
            cfg = cat.load_config() or {}
            descs = cat.descriptions(cfg)
            cfg_args = cat.args_by_name(cfg)
            default_model = cat.default_model(cfg)
        except Exception:
            cat = None
        for m in data.get("models", []):
            m["desc"] = descs.get(m["name"], "")
            m["ctx"] = cat.ctx_from_args(cfg_args.get(m["name"])) if cat else None
        data["default_model"] = default_model
        return jsonify(data)
    except Exception as e:
        return jsonify({"active": None, "models": [], "error": str(e)}), 502


@app.route("/api/switch", methods=["POST"])
def switch():
    model = ((request.get_json(silent=True) or {}).get("model") or request.form.get("model") or "").strip()
    if not model:
        return jsonify({"error": "falta model"}), 400
    try:
        resp = requests.post(f"{ROUTER_BASE}/jobs/switch", json={"model": model}, timeout=30)
        if resp.status_code in (200, 202):
            return jsonify(resp.json()), 202
        return jsonify({"error": resp.text[:300]}), resp.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 502


@app.route("/api/switch-status")
def switch_status():
    try:
        resp = requests.get(f"{ROUTER_BASE}/jobs/switch/status", timeout=10)
        if resp.status_code == 200:
            return jsonify(resp.json())
        return jsonify({"model": None, "status": "unknown", "detail": resp.text[:200]}), resp.status_code
    except Exception as e:
        return jsonify({"model": None, "status": "unknown", "detail": str(e)}), 502


@app.route("/job/<job_id>")
def view_job(job_id):
    """Vista frontend para un job específico — renderiza detalle + preview si hay file."""
    return render_template("job.html", job_id=job_id)

@app.route("/api/logs")
def logs():
    import glob
    import subprocess

    out = {"router_log": [], "services": {}, "switch": {}, "jobs_failed": []}
    try:
        cands = sorted(glob.glob("/tmp/router_*.log"), key=os.path.getmtime)
        if cands:
            with open(cands[-1], errors="replace") as f:
                out["router_log"] = f.readlines()[-40:]
                out["router_log_file"] = cands[-1]
    except Exception as e:
        out["router_log"] = [f"no se pudo leer log: {e}"]
    for unit in ("llama-code-200k-ram.service", "llama-code-150k.service", "llama-code-q4.service"):
        try:
            p = subprocess.run(
                ["journalctl", "--user", "-u", unit, "-n", 15, "--no-pager"],
                capture_output=True, text=True, timeout=10,
            )
            out["services"][unit] = (p.stdout or p.stderr or "(sin entradas)").strip().splitlines()[-15:]
        except Exception as e:
            out["services"][unit] = [f"journal no disponible: {e}"]
    try:
        r = requests.get(f"{ROUTER_BASE}/jobs/switch/status", timeout=10)
        if r.status_code == 200:
            out["switch"] = r.json()
    except Exception as e:
        out["switch"] = {"status": "unknown", "detail": str(e)}
    try:
        r = requests.get(f"{ROUTER_BASE}/jobs", timeout=10)
        if r.status_code == 200:
            for j in (r.json().get("jobs") or []):
                if j.get("status") == "failed":
                    out["jobs_failed"].append({"id": (j.get("id") or "?")[:8], "error": j.get("error")})
    except Exception:
        pass
    return jsonify(out)


@app.route("/api/job/<job_id>")
def job_status(job_id):
    try:
        resp = requests.get(f"{ROUTER_BASE}/jobs/{job_id}", timeout=5)
        if resp.status_code == 200:
            return jsonify(resp.json())
        return jsonify({"id": job_id, "status": "unknown", "error": resp.text[:200]}), resp.status_code
    except Exception as e:
        return jsonify({"id": job_id, "status": "unknown", "error": str(e)}), 502


@app.route("/api/job/<job_id>", methods=["DELETE"])
def job_cancel(job_id):
    log.warning(
        "AUDIT front-cancel job=%s remote=%s ua=%s",
        job_id, request.remote_addr, (request.headers.get("User-Agent", "-"))[:120],
    )
    try:
        resp = requests.delete(f"{ROUTER_BASE}/jobs/{job_id}", timeout=10)
        try:
            return jsonify(resp.json()), resp.status_code
        except Exception:
            return jsonify({"id": job_id, "error": resp.text[:200]}), resp.status_code
    except Exception as e:
        return jsonify({"id": job_id, "error": str(e)}), 502


@app.route("/api/jobs/<job_id>/result")
def job_result(job_id):
    try:
        # stream to support video seeking without loading whole file in memory
        # forward Range header so <video> seeking works (206 Partial Content)
        fwd_headers = {}
        rng = request.headers.get("Range")
        if rng:
            fwd_headers["Range"] = rng
        resp = requests.get(f"{ROUTER_BASE}/jobs/{job_id}/result", timeout=30, stream=True, headers=fwd_headers)
        if resp.status_code in (200, 206):
            from flask import Response

            headers = {}
            ct = resp.headers.get("content-type", "application/octet-stream")
            headers["Content-Type"] = ct
            # let browser display inline (lightbox <img>/<video>), not force download
            # download is triggered via <a download> on the frontend
            if resp.headers.get("content-disposition"):
                headers["Content-Disposition"] = resp.headers.get("content-disposition").replace("attachment", "inline")
            else:
                # fallback: inline without filename, frontend supplies download attr
                headers["Content-Disposition"] = "inline"
            for hk in ("content-length", "content-range", "accept-ranges", "etag", "last-modified"):
                if resp.headers.get(hk):
                    headers[hk] = resp.headers.get(hk)
            headers["Cache-Control"] = "public, max-age=3600"
            if "accept-ranges" not in (k.lower() for k in headers):
                headers["Accept-Ranges"] = "bytes"

            def generate():
                for chunk in resp.iter_content(chunk_size=8192):
                    if chunk:
                        yield chunk

            return Response(generate(), status=resp.status_code, headers=headers)
        return jsonify({"error": resp.text[:200]}), resp.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 502


def _as_data_url(upload, default_mime="image/png"):
    if upload is None or not getattr(upload, "filename", ""):
        return None
    raw = upload.read()
    if not raw:
        return None
    mime = getattr(upload, "mimetype", "") or default_mime
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


MAX_PATH_FILE_MB = 200


def _data_url_from_path(path_str, default_mime="image/png"):
    """Lee un archivo del disco del servidor (el front corre local).
    Alternativa cuando el file picker del SO no entrega el archivo."""
    import mimetypes
    p = (path_str or "").strip()
    if not p:
        return None
    if not os.path.isabs(p):
        return None, "la ruta tiene que ser absoluta (ej: /home/servidor/Imágenes/foto.png)"
    if not os.path.isfile(p):
        return None, f"no existe o no es archivo: {p[:120]}"
    size = os.path.getsize(p)
    if size > MAX_PATH_FILE_MB * 1024 * 1024:
        return None, f"archivo muy grande ({size // 1048576}MB, tope {MAX_PATH_FILE_MB}MB)"
    try:
        with open(p, "rb") as f:
            raw = f.read()
    except Exception as e:
        return None, f"no se pudo leer: {e}"
    if not raw:
        return None, "archivo vacío"
    mime = mimetypes.guess_type(p)[0] or default_mime
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii"), None


def _data_url_or_path(upload, path_str, default_mime="image/png"):
    """Upload gana; si no hay, ruta de disco. Retorna (data_url, error)."""
    if upload is not None and getattr(upload, "filename", ""):
        return _as_data_url(upload, default_mime), None
    if (path_str or "").strip():
        return _data_url_from_path(path_str, default_mime)
    return None, None


@app.route("/api/submit", methods=["POST"])
def submit():
    model = (request.form.get("model") or "video").strip().lower()
    prompt = (request.form.get("prompt") or "").strip()
    quality = (request.form.get("quality") or "balanced").strip().lower()
    if model not in MODEL_ENDPOINTS:
        return jsonify({"error": f"modelo desconocido: {model}"}), 400
    if not prompt:
        return jsonify({"error": "falta prompt"}), 400

    endpoint = MODEL_ENDPOINTS[model]
    payload = {"prompt": prompt}
    if model == "image":
        # foto base opcional: el worker la usa como fondo + overlays (sin IA).
        # A diferencia de i2v (que la anima a video), acá queda FIJA + textos.
        bg, bg_err = _data_url_or_path(request.files.get("image"), request.form.get("image_path"))
        if bg_err:
            return jsonify({"error": f"foto: {bg_err}"}), 400
        if bg:
            payload["photo"] = bg
    # Para flux y image, pasar el modelo específico al worker
    if model == "flux":
        payload["model"] = "flux-schnell"
    elif model == "image":
        # image usa qwen-image por defecto, pero se puede sobrescribir si se pasa model explícito
        pass
    if model == "image":
        ov_raw = request.form.get("overlays") or ""
        if ov_raw.strip():
            try:
                import json as _json
                ovs = _json.loads(ov_raw)
                if isinstance(ovs, list) and ovs:
                    payload["overlays"] = [
                        {"slot": str(o.get("slot", "")), "text": str(o.get("text", ""))[:200]}
                        for o in ovs if isinstance(o, dict) and o.get("text")
                    ]
            except Exception:
                pass
        if (request.form.get("restyle") or "").strip().lower() in ("true", "1", "on"):
            payload["restyle"] = True
        msg_raw = request.form.get("messages") or ""
        if msg_raw.strip():
            try:
                import json as _json2
                ms = _json2.loads(msg_raw)
                if isinstance(ms, list) and ms:
                    payload["messages"] = [
                        {"who": str(x.get("who", "bot")), "text": str(x.get("text", ""))[:160]}
                        for x in ms if isinstance(x, dict) and x.get("text")
                    ][:12]
            except Exception:
                pass
    try:
        if model == "image":
            if quality not in ("draft", "balanced", "max"):
                quality = "balanced"
            payload["quality"] = quality
        if model in ("i2v", "avatar"):
            img, img_err = _data_url_or_path(request.files.get("image"), request.form.get("image_path"))
            if img_err:
                return jsonify({"error": f"imagen: {img_err}"}), 400
            if img:
                payload["image"] = img
            else:
                return jsonify({"error": f"el modelo {model} requiere una imagen (adjuntá foto/video base o pegá la ruta)"}), 400
        if model == "avatar":
            aud, aud_err = _data_url_or_path(request.files.get("audio"), request.form.get("audio_path"), default_mime="audio/wav")
            if aud_err:
                return jsonify({"error": f"audio: {aud_err}"}), 400
            if aud:
                payload["audio"] = aud
            else:
                return jsonify({"error": "el modelo avatar requiere un audio (adjuntá tu voz o pegá la ruta)"}), 400

        # Visión: va por /v1/chat/completions con formato multimodal OpenAI
        if model == "vision":
            img_data, img_err = _data_url_or_path(request.files.get("image"), request.form.get("image_path"))
            if img_err:
                return jsonify({"error": f"imagen: {img_err}"}), 400
            if not img_data:
                return jsonify({"error": "el modelo visión requiere una imagen adjunta o su ruta"}), 400
            messages = [
                {"role": "user", "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": img_data}}
                ]}
            ]
            resp = requests.post(
                f"{ROUTER_BASE}/v1/chat/completions",
                json={"messages": messages, "stream": False, "temperature": 0.3},
                headers={"X-Model-Hint": "vision", "Content-Type": "application/json"},
                timeout=120,
            )
            if resp.status_code == 200:
                data = resp.json()
                content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                return jsonify({"job_id": "vision-" + data.get("id", "local"), "target": model, "status": "completed", "result": {"content": content}}), 200
            return jsonify({"error": f"vision error: {resp.status_code} {resp.text[:200]}"}), resp.status_code

        resp = requests.post(f"{ROUTER_BASE}/jobs/{endpoint}", json=payload, timeout=30)
        if resp.status_code in (200, 202):
            data = resp.json()
            # el gateway devuelve "id"; el frontend espera "job_id" (index.html).
            # Se devuelven ambas claves para no romper ningun consumidor.
            return jsonify({"id": data.get("id"), "job_id": data.get("id"), "target": model, "status": "queued"}), 202
        return jsonify({"error": resp.text[:500]}), resp.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 502


@app.route("/api/proxy-fetch", methods=["GET"])
def proxy_fetch():
    """Proxy para descargar archivos pesados evitando problemas de CORS."""
    target_url = request.args.get("url")
    if not target_url:
        return jsonify({"error": "falta url"}), 400
    
    auth = request.headers.get("Authorization", "")
    
    try:
        resp = requests.get(target_url, headers={"Authorization": auth}, stream=True, timeout=300)
        return resp.content, resp.status_code, {"Content-Type": resp.headers.get("Content-Type", "application/octet-stream")}
    except Exception as e:
        log.error("[proxy-fetch] error: %s", e)
        return jsonify({"error": str(e)}), 502


@app.route("/generacion/upload-to-composer", methods=["POST"])
def generacion_upload_to_composer():
    """Proxy simple para subir al ECFileManager."""
    import pathlib
    import yaml as _yaml
    cfg_path = pathlib.Path("/home/servidor/Descargas/model-router/config.yaml")
    if not cfg_path.exists():
        cfg_path = pathlib.Path("config.yaml")
    filemanager_cfg = {}
    try:
        cfg = _yaml.safe_load(cfg_path.read_text()) or {}
        filemanager_cfg = cfg.get("filemanager", {})
    except Exception as e:
        log.warning("[upload-to-composer] config error: %s", e)

    fm_base = filemanager_cfg.get("base_url", "https://filemanager.enlaceschaco.ar/api")
    fm_app_id = filemanager_cfg.get("application_id", "")

    uploaded_file = request.files.get("file")
    if not uploaded_file:
        return jsonify({"error": "falta file"}), 400

    # Authorization: usar el del request o el fallback de config/env si no viene
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        service_token = filemanager_cfg.get("service_token", "") or os.environ.get("COMPOSER_SERVICE_TOKEN", "")
        if service_token:
            auth = f"Bearer {service_token}"
        else:
            return jsonify({"error": "credencial de autorización faltante o inválida"}), 401

    # The configured id may have been removed when FileManager was rebuilt.
    # Resolve a live one before uploading, otherwise SaveChanges fails with an
    # opaque "An error occurred while saving the entity changes" on the server.
    fm_app_id = resolve_filemanager_app_id(fm_base, fm_app_id, auth=auth)
    upload_url = f"{fm_base}/file/application/{fm_app_id}"

    files = {"file": (uploaded_file.filename, uploaded_file.stream, uploaded_file.mimetype)}
    data = {"isTemporary": "false", "description": ""}

    try:
        resp = requests.post(upload_url, headers={"Authorization": auth}, files=files, data=data, timeout=(10, 900))
        if resp.status_code in (200, 201):
            body = resp.json()
            file_id = body.get("id") or (body.get("data") or {}).get("id") or body
            return jsonify({"publicUrl": f"{fm_base}/file/{file_id}/download"})
        return jsonify({"error": resp.text}), resp.status_code
    except Exception as e:
        log.error("[upload-to-composer] error: %s", e)
        return jsonify({"error": str(e)}), 502


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
