"""Laboratorio: typed job contract for the local creative studio.

The model output is data, never a command. Plans are read-only descriptions;
execution goes through an allowlisted gateway endpoint with an argv-free payload.
"""

import logging
import os
import secrets
import tempfile
import threading
import uuid
from enum import Enum
from pathlib import Path
from typing import Any

import requests
from flask import Blueprint, current_app, jsonify, make_response, render_template, request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

try:
    from web import laboratorio_drivers as drivers
    from web import laboratorio_store as store
except ModuleNotFoundError:  # python3 web/app.py
    import laboratorio_drivers as drivers
    import laboratorio_store as store

bp = Blueprint("laboratorio", __name__)

ROUTER_BASE = os.environ.get("ROUTER_BASE", "http://127.0.0.1:8000")

# Only these engines can ever be selected. No user-supplied executable names.
ALLOWED_ENGINES = {"local_video", "pillow", "hyperframes", "raea", "suno"}


class NeedsApproval(Exception):
    """A paid call was requested without explicit per-call approval."""


class Engine(str, Enum):
    local_video = "local_video"
    pillow = "pillow"
    hyperframes = "hyperframes"
    raea = "raea"
    suno = "suno"


class Aspect(str, Enum):
    r_9_16 = "9:16"
    r_1_1 = "1:1"
    r_16_9 = "16:9"


class Voice(str, Enum):
    none = "none"
    es_ar = "es-AR"
    kokoro = "kokoro"


class Music(str, Enum):
    none = "none"
    procedural = "procedural"
    local = "local"
    suno = "suno"


class JobSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    brief: str = Field(min_length=3, max_length=600)
    engine: Engine = Engine.local_video
    aspect: Aspect = Aspect.r_9_16
    duration: int = Field(default=15, ge=5, le=60)
    voice: Voice = Voice.es_ar
    music: Music = Music.procedural
    approve_paid: bool = False


def parse_spec(data: dict[str, Any]) -> JobSpec:
    """Validate untrusted input into a closed, typed spec."""
    try:
        return JobSpec.model_validate(data)
    except ValidationError as exc:
        raise ValueError(str(exc)) from exc


def build_plan(spec: JobSpec) -> dict[str, Any]:
    """Describe what would run. Never executes, never builds a shell string."""
    paid = spec.engine is Engine.suno or spec.music is Music.suno
    if paid and not spec.approve_paid:
        raise NeedsApproval("Suno es de pago: requiere aprobación explícita para esta llamada")

    steps = [
        f"Validar especificación: engine={spec.engine.value}, formato={spec.aspect.value}",
        f"Preparar guion y assets locales ({spec.duration}s, voz={spec.voice.value})",
        f"Renderizar con driver allowlist: {spec.engine.value}",
    ]
    if spec.music is not Music.none:
        steps.append(f"Agregar música ({spec.music.value}) con normalización local")
    if paid:
        steps.append("Suno: llamada de pago aprobada explícitamente por el operador")
    steps.append("Publicar en /generacion con rename atómico")

    return {
        "engine": spec.engine.value,
        "aspect": spec.aspect.value,
        "duration": spec.duration,
        "voice": spec.voice.value,
        "music": spec.music.value,
        "steps": steps,
        "argv": None,
        "dry_run": True,
        "paid": paid,
        "requires_approval": paid,
    }


def _csrf_ok() -> bool:
    cookie = request.cookies.get("lab_csrf", "")
    header = request.headers.get("X-CSRF-Token", "")
    return bool(cookie) and bool(header) and secrets.compare_digest(cookie, header)


def _workdir() -> Path:
    base = os.environ.get("LABORATORIO_WORK", "/tmp/opencode")
    if not Path(base).is_dir():
        base = None
    return Path(tempfile.mkdtemp(prefix="lab-", dir=base))


def _run_driver(job_id: str, spec: JobSpec) -> None:
    """Execute an approved plan off the request thread, then publish atomically."""
    try:
        store.update_job(job_id, "running")
        workdir = _workdir()
        result = drivers.dispatch(
            spec.engine.value, spec.brief, workdir, aspect=spec.aspect.value
        )
        if isinstance(result, dict):
            store.update_job(job_id, "completed", artifact=str(result.get("job_id", "suno")))
            return
        rendered = Path(result)
        if rendered.suffix.lower() == ".mp4":
            if spec.voice is not Voice.none:
                narration = drivers.render_voice(spec.brief, workdir, spec.voice.value)
                if narration is not None:
                    rendered = drivers.attach_audio(rendered, narration)
            if spec.music is Music.local:
                bed = drivers.render_ace_step(spec.brief, workdir, spec.duration)
                rendered = drivers.attach_audio(rendered, bed)
        artifact = store.publish_artifact(rendered, f"lab-{job_id[:8]}-{rendered.name}")
        store.update_job(job_id, "published", artifact=artifact)
    except Exception as exc:
        logging.getLogger("model-router-web").warning("laboratorio job=%s falló: %s", job_id, exc)
        store.update_job(job_id, "failed")


@bp.get("/laboratorio")
def laboratorio():
    token = secrets.token_urlsafe(24)
    resp = make_response(render_template("laboratorio.html", engines=sorted(ALLOWED_ENGINES), csrf=token))
    resp.set_cookie("lab_csrf", token, httponly=True, samesite="Strict")
    return resp


@bp.get("/api/laboratorio/csrf")
def csrf():
    token = secrets.token_urlsafe(24)
    resp = jsonify({"csrf": token})
    resp.set_cookie("lab_csrf", token, httponly=True, samesite="Strict")
    return resp


@bp.post("/api/laboratorio/plan")
def plan():
    try:
        spec = parse_spec(request.get_json(silent=True) or {})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    try:
        return jsonify(build_plan(spec))
    except NeedsApproval as exc:
        return jsonify({"error": str(exc), "requires_approval": True}), 428


@bp.post("/api/laboratorio/jobs")
def submit():
    if not _csrf_ok():
        return jsonify({"error": "falta token CSRF"}), 403
    try:
        spec = parse_spec(request.get_json(silent=True) or {})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    try:
        plan_data = build_plan(spec)
    except NeedsApproval as exc:
        return jsonify({"error": str(exc), "requires_approval": True}), 428

    job_id = str(uuid.uuid4())

    # Local video is the existing gateway path; every other engine is a
    # allowlisted driver that runs off the request thread.
    if spec.engine is Engine.local_video:
        try:
            resp = requests.post(
                f"{ROUTER_BASE}/jobs/video",
                json={"prompt": spec.brief},
                timeout=30,
            )
        except requests.RequestException as exc:
            return jsonify({"error": f"gateway inaccesible: {exc}"}), 502
        if resp.status_code not in (200, 202):
            return jsonify({"error": resp.text[:400]}), resp.status_code
        job_id = str(resp.json().get("id") or job_id)
        store.create_job(job_id, spec.engine.value, spec.brief, plan_data["steps"])
        store.update_job(job_id, "queued")
    else:
        store.create_job(job_id, spec.engine.value, spec.brief, plan_data["steps"])
        threading.Thread(
            target=_run_driver, args=(job_id, spec), daemon=True, name=f"lab-{job_id[:8]}"
        ).start()

    current_app.logger.info(
        "laboratorio job=%s engine=%s paid=%s", job_id, spec.engine.value, plan_data["paid"]
    )
    return jsonify({"job_id": job_id, "status": "queued"}), 202


@bp.get("/api/laboratorio/jobs")
def jobs():
    return jsonify(store.list_jobs())
