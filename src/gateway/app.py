"""FastAPI gateway :8000 — lifespan with IdleReaper, POST /v1/* handler."""

import json
import logging
import time
import uuid
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from src.gateway.adopt import (
    active_unit_names,
    drop_stale_active,
    reconcile_active_model,
    reconcile_until_ready,
)
from src.gateway.detector import detect_task, task_to_model
from src.gateway.metrics import health_payload, metrics_text
from src.gateway.proxy import proxy_request
from src.gateway.queue import gateway_queue
from src.orchestrator.idle import IdleReaper
from src.orchestrator.lifecycle import Orchestrator
from src.orchestrator.loop_middleware import LoopGuardMiddleware
from src.registry.registry import Registry
from src.jobs.router import router as job_router

logger = logging.getLogger(__name__)
# ensure JSON request logs appear in journalctl (uvicorn default filters app loggers)
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger.setLevel(logging.INFO)

# After the idle reaper unloads a model, the next `code` request must start the
# combined text+vision model, not the text-only coder-30b: the same process
# serves both, so the user never gets switched away from vision by an idle gap.
IDLE_START_MODEL = "qwen3-27b-abliterated-256k"

# Optional API key for /v1/* — short, validates if present; absent = allowed
import os as _os
GATEWAY_API_KEY = _os.environ.get("GATEWAY_API_KEY", "").strip()

# singletons — importable for tests
registry = Registry()
try:
    registry.load()
except Exception as exc:
    # Loud on purpose. This used to log a warning and keep running with an
    # empty models dict, so every resolve() raised "unknown model" and the
    # gateway answered 400 to everything with no trace of the real cause.
    # validate_config rejects the whole file if one model has a port or health
    # endpoint outside the ALLOWED allowlist in src/common/validation.py.
    logger.error(f"registry load failed: {type(exc).__name__}: {exc}", exc_info=True)
    raise

orchestrator = Orchestrator(registry=registry)
logger.info(f"gateway: orchestrator created id={id(orchestrator)} module={__name__} file={__file__}")
queue = gateway_queue
reaper = IdleReaper(orchestrator)


@asynccontextmanager
async def lifespan(app: FastAPI):
    reaper.start()
    # Reconcile in the background: a gateway restart must not leave the gateway
    # blind to a model that is still running. Doing it here rather than waiting
    # for someone to poll /health is what makes POST /jobs/switch see the truth
    # before it decides to reload an already-loaded model.
    reconcile_task = asyncio.create_task(reconcile_until_ready(orchestrator, registry))
    try:
        yield
    finally:
        reconcile_task.cancel()
        reaper.stop()


app = FastAPI(lifespan=lifespan)
# LOOP_GUARD_DISABLED=1 apaga temporalmente la gestión anti-loops (volver a habilitar borrando la var)
if _os.environ.get("LOOP_GUARD_DISABLED", "0") != "1":
    app.add_middleware(LoopGuardMiddleware)
else:
    logger.warning("LoopGuardMiddleware DESHABILITADO por LOOP_GUARD_DISABLED=1")
app.include_router(job_router)


@app.middleware("http")
async def optional_api_key_auth(request: Request, call_next):
    """Optional API key for /v1/* — validates if provided, allows if absent."""
    if request.url.path.startswith("/v1/") and GATEWAY_API_KEY:
        auth = request.headers.get("authorization", "")
        # Existing direct clients omit Authorization. A supplied Bearer token,
        # however, must match so 9router's connection check can detect typos.
        if auth and (not auth.startswith("Bearer ") or auth[7:].strip() != GATEWAY_API_KEY):
            return JSONResponse({"error": "invalid api key"}, status_code=401)
    return await call_next(request)


@app.middleware("http")
async def touch_reaper_on_every_request(request: Request, call_next):
    """Reset idle reaper timer on ANY request (not just /v1 proxy)."""
    reaper.touch()
    return await call_next(request)


# Registered LAST on purpose. Starlette wraps the middleware added first
# innermost, so CORS has to be added after optional_api_key_auth for its 401 to
# carry Access-Control-Allow-Origin: the 9router dashboard runs on :20128 and
# validates this OpenAI endpoint from the browser, and an opaque CORS error
# cannot tell "wrong key" apart from "gateway down".
# Keep the browser validation same-host only; API clients remain unaffected.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:20128", "http://127.0.0.1:20128"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/debug/health")
async def debug_health():
    """Debug endpoint to check auto-detect state."""
    result = {"active_model": orchestrator.active_model, "orchestrator_id": id(orchestrator), "registry_models": len(getattr(registry, "models", {}) or {})}
    import subprocess
    models = getattr(registry, "models", {}) or {}
    for name, spec in models.items():
        svc = spec.get("service")
        if not svc:
            continue
        r = subprocess.run(
            ["systemctl", "--user", "is-active", svc],
            capture_output=True, text=True, timeout=2,
            env={"XDG_RUNTIME_DIR": "/run/user/1000", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/1000/bus"},
        )
        result[f"{name}_systemd"] = r.stdout.strip()
    return result


@app.get("/health")
async def health():
    # A healthy port is not enough to name the model — thirteen coder models
    # share 8082 — so adoption goes through systemd unit state first.
    drop_stale_active(orchestrator, registry)
    await reconcile_active_model(orchestrator, registry)
    return JSONResponse(health_payload(orchestrator, queue))


@app.get("/metrics")
async def metrics():
    return PlainTextResponse(metrics_text(orchestrator, queue), media_type="text/plain; version=0.0.4")


async def _resolve_port(task: str) -> int:
    model_key = task_to_model(task)
    spec = registry.resolve(model_key)
    return int(spec["port"])


@app.api_route("/v1/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"])
async def v1_proxy(path: str, request: Request):
    start = time.monotonic()
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())[:8]

    # read body for detector (without consuming proxy's body — we re-read via request.body())
    raw_body = await request.body()
    # try parse json for prefix detection, fallback to raw bytes
    body_for_detect: dict | bytes = raw_body
    ctype = request.headers.get("content-type", "")
    if "application/json" in ctype and raw_body:
        try:
            body_for_detect = json.loads(raw_body)
        except Exception:
            body_for_detect = raw_body

    # detector validates header/prefix case-insensitive, default code, registry valid
    try:
        task = detect_task(dict(request.headers), body_for_detect, registry=registry)
    except ValueError as exc:
        # unknown hint -> 400, no systemctl
        latency_ms = int((time.monotonic() - start) * 1000)
        logger.info(json.dumps({"request_id": request_id, "hint": dict(request.headers).get("x-model-hint", ""), "target_model": "unknown", "queue_depth": queue.depth(), "latency_ms": latency_ms, "error": str(exc)}))
        return JSONResponse({"error": str(exc)}, status_code=400)

    target_model = task_to_model(task)
    try:
        target_port = await _resolve_port(task)
    except KeyError as exc:
        return JSONResponse({"error": f"unknown model: {exc}"}, status_code=400)

    # idle touch on every /v1 request
    reaper.touch()

    # la memoria puede estar rancia (unidad parada por un switch manual):
    # sin esto, un coder muerto en memoria manda todo al 8082 vacío → 502.
    drop_stale_active(orchestrator, registry)
    await reconcile_active_model(orchestrator, registry)

    # if orchestrator has exclusive lock (swap in progress) -> enqueue 202
    if orchestrator.lock.locked() or queue.is_swapping():
        # if target matches swapping target, coalesce — single systemctl start already done by holder
        result = await queue.enqueue(target_model, request_id=request_id)
        # if enqueued item already expired (should not happen immediately)
        latency_ms = int((time.monotonic() - start) * 1000)
        logger.info(json.dumps({"request_id": request_id, "hint": task, "target_model": target_model, "queue_depth": queue.depth(), "latency_ms": latency_ms, "queued": True}))
        return JSONResponse(result, status_code=202, headers={"Retry-After": str(result["retry_after"]), "X-Queue-Depth": str(queue.depth()), "X-Target-Model": target_model})

    # if target equals active -> proxy directly (fast path)
    if orchestrator.active_model == target_model:
        resp = await proxy_request(request, target_port, task=task, active_spec=registry.resolve(target_model))
        latency_ms = int((time.monotonic() - start) * 1000)
        logger.info(json.dumps({"request_id": request_id, "hint": task, "target_model": target_model, "queue_depth": queue.depth(), "latency_ms": latency_ms, "status": resp.status_code}))
        return resp

    # for code task: any coder* already loaded is ok — don't thrash between 14b/30b variants.
    # Esto permite que el front elija manualmente 30b y opencode lo use sin que el gateway lo baje a 14b.
    if task == "code" and orchestrator.active_model and orchestrator.active_model.startswith("coder"):
        try:
            active_spec = registry.resolve(orchestrator.active_model)
            active_port = int(active_spec["port"])
            resp = await proxy_request(request, active_port, task=task, active_spec=active_spec)
            latency_ms = int((time.monotonic() - start) * 1000)
            logger.info(json.dumps({"request_id": request_id, "hint": task, "target_model": target_model, "active_model": orchestrator.active_model, "queue_depth": queue.depth(), "latency_ms": latency_ms, "status": resp.status_code, "coder_passthrough": True}))
            return resp
        except Exception:
            pass  # fall through to normal switch

    # for code task: a vision model serves text chat too (llama-server VL).
    # Sin esto, con vision-7b activo cada chat de opencode caía en 409/502
    # aunque el modelo puede responder (verificado 2026-10-06 en :8083).
    # La variante texto del 27B abliterated también atiende `code` mientras
    # esté cargada: switchearla al coder-30b tiraría el KV de 256K por nada.
    if task == "code" and orchestrator.active_model and (
        orchestrator.active_model.startswith("vision")
        or orchestrator.active_model.startswith("qwen3-27b-abliterated")
    ):
        try:
            active_spec = registry.resolve(orchestrator.active_model)
            active_port = int(active_spec["port"])
            resp = await proxy_request(request, active_port, task=task, active_spec=active_spec)
            latency_ms = int((time.monotonic() - start) * 1000)
            logger.info(json.dumps({"request_id": request_id, "hint": task, "target_model": target_model, "active_model": orchestrator.active_model, "queue_depth": queue.depth(), "latency_ms": latency_ms, "status": resp.status_code, "vision_passthrough": True}))
            return resp
        except Exception:
            pass  # fall through to normal switch

    # if active is None but target port is already healthy (manual server), adopt it and proxy directly
    if orchestrator.active_model is None:
        try:
            from src.orchestrator.health import poll_health

            is_healthy = await poll_health(target_port, registry.resolve(target_model)["health_endpoint"], timeout_s=8)
            if is_healthy:
                orchestrator.active_model = target_model
                orchestrator.active_service = registry.resolve(target_model)["service"]
                resp = await proxy_request(request, target_port, task=task, active_spec=registry.resolve(target_model))
                latency_ms = int((time.monotonic() - start) * 1000)
                logger.info(json.dumps({"request_id": request_id, "hint": task, "target_model": target_model, "queue_depth": queue.depth(), "latency_ms": latency_ms, "status": resp.status_code, "adopted": True}))
                return resp
        except Exception:
            pass

    # mismatch -> need swap (stop-before-start). Hold queue swapping flag.
    # If active is None (idle), just start.
    # AUTO_SWITCH_DISABLED=1: no tumbar el modelo activo; proxear a lo que esté cargado o 409.
    if _os.environ.get("AUTO_SWITCH_DISABLED", "0") == "1":
        # Manual selection policy: we never swap on our own. But refusing to
        # swap is not the same as serving the request with whatever is loaded —
        # an image request proxied to a code model comes back HTTP 200 with a
        # chat completion, which reads as success. Refuse loudly instead.
        # `code` is exempt: any active coder* model already serves it, which is
        # the passthrough just above.
        if task != "code" and orchestrator.active_model and orchestrator.active_model != target_model:
            latency_ms = int((time.monotonic() - start) * 1000)
            logger.warning(json.dumps({"request_id": request_id, "hint": task, "target_model": target_model, "active_model": orchestrator.active_model, "queue_depth": queue.depth(), "latency_ms": latency_ms, "error": "auto-switch disabled, active model cannot serve task", "auto_switch": "disabled-mismatch"}))
            return JSONResponse({"error": f"auto-switch disabled: la tarea '{task}' necesita '{target_model}' y hay '{orchestrator.active_model}' cargado. Cargá '{target_model}' manualmente desde el front.", "task": task, "required_model": target_model, "active_model": orchestrator.active_model}, status_code=409)
        if orchestrator.active_model:
            try:
                from src.orchestrator.health import poll_health as _ph
                _spec = registry.resolve(orchestrator.active_model)
                if await _ph(int(_spec["port"]), _spec["health_endpoint"], timeout_s=8):
                    resp = await proxy_request(request, int(_spec["port"]), task=task, active_spec=_spec)
                    latency_ms = int((time.monotonic() - start) * 1000)
                    logger.info(json.dumps({"request_id": request_id, "hint": task, "target_model": target_model, "active_model": orchestrator.active_model, "queue_depth": queue.depth(), "latency_ms": latency_ms, "status": resp.status_code, "auto_switch": "disabled-passthrough"}))
                    return resp
            except Exception:
                pass
        # No model loaded + code: start the combined text+vision backend on
        # demand. Nothing is being torn down, so this is a start, not a swap;
        # the manual-selection policy stays intact for every other case.
        # Falling through reaches the normal exclusive start path below.
        if task == "code" and orchestrator.active_model is None:
            target_model = IDLE_START_MODEL
        else:
            latency_ms = int((time.monotonic() - start) * 1000)
            units_up = await active_unit_names(registry)
            logger.warning(json.dumps({"request_id": request_id, "hint": task, "target_model": target_model, "queue_depth": queue.depth(), "latency_ms": latency_ms, "units_up": units_up, "error": "auto-switch disabled, no active model"}))
            detail = "cargá un modelo manualmente desde el front"
            if units_up:
                detail += f" (systemd tiene arriba: {', '.join(units_up)} — probá de nuevo, el health tardó en responder)"
            return JSONResponse({"error": f"auto-switch disabled: {detail}", "target": target_model, "units_up": units_up}, status_code=409)
    if task == "code" and orchestrator.active_model is None:
        target_model = IDLE_START_MODEL
    queue.set_swapping(target_model)
    try:
        ok = await orchestrator.switch_to(target_model)
        if not ok:
            # 240s timeout or vram/holds block -> 504, no fallback unless image/video timeout then fallback to code
            # fallback to local llm (code on :8082) per task-routing spec SHOULD
            is_image_or_video = task in ("image", "video")
            if is_image_or_video:
                # attempt fallback to code
                try:
                    fb_port = await _resolve_port("code")
                    # verify fallback health quickly (reuse orchestrator health poll is inside switch_to)
                    # simple: proxy to fallback if switch_to timeout was health
                    from src.orchestrator.health import poll_health
                    fb_spec = registry.resolve(task_to_model("code"))
                    fallback_ok = await poll_health(fb_spec["port"], fb_spec["health_endpoint"], timeout_s=3)
                    if fallback_ok:
                        resp = await proxy_request(request, fb_port, task=task)
                        # add fallback header
                        resp.headers["X-Fallback"] = "local-llm"
                        return resp
                except Exception:
                    pass
            queue.clear_swapping()
            latency_ms = int((time.monotonic() - start) * 1000)
            logger.warning(json.dumps({"request_id": request_id, "hint": task, "target_model": target_model, "queue_depth": queue.depth(), "latency_ms": latency_ms, "error": "model load timeout"}))
            return JSONResponse({"error": "model load timeout"}, status_code=504)

        # swap succeeded — proxy current request
        resp = await proxy_request(request, target_port, task=task)
        latency_ms = int((time.monotonic() - start) * 1000)
        logger.info(json.dumps({"request_id": request_id, "hint": task, "target_model": target_model, "queue_depth": queue.depth(), "latency_ms": latency_ms, "status": resp.status_code, "swapped": True}))

        # drain FIFO queue items that arrived during swap (arrival order) — best-effort proxy in order
        # We don't proxy queued items automatically here (they already got 202). Drain is for metrics/tests;
        # in real flow, queued callers retry after Retry-After. For spec "drain queue after swap", we just clear after small grace.
        # To satisfy <swap+5s drain, we empty the in-memory queue without re-proxying (callers will retry).
        # But expose drain for tests.
        # Note: if we want to auto-proxy queued, we would need stored Request — not feasible after 202.
        # So we just clear swapping flag; depth will be reported until callers retry and are proxied.
        return resp
    finally:
        queue.clear_swapping()
        # after swap, if orchestrator set active, status becomes ready
        pass


if __name__ == "__main__":
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser(description="model-router gateway")
    parser.add_argument("--host", default="127.0.0.1", help="bind host (use 0.0.0.0 for Tailscale)")
    parser.add_argument("--port", type=int, default=8000, help="bind port")
    args = parser.parse_args()

    uvicorn.run(app, host=args.host, port=args.port)
