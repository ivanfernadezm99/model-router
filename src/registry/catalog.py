"""Catálogo único de modelos: descripciones, targets de job y aliases.

Fuente de verdad: ``config.yaml`` (secciones ``descriptions:``,
``job_targets:``, ``aliases:`` y el campo opcional ``desc:`` por modelo).
Este módulo es puro sobre el dict ya cargado: los consumidores web/worker
nunca redefinen estos datos (antes: MODEL_DESCS en web/app.py y el mapping
de _target_for_kind en src/jobs/worker.py, dos definiciones en paralelo).

Los defaults legacy (DEFAULT_JOB_TARGETS/DEFAULT_ALIASES) solo aplican
cuando una sección está ausente en el config; config.yaml las declara
explícitas y es la fuente autoritativa.
"""

from src.registry.config import load_config

DEFAULT_JOB_TARGETS = {
    "video": "wan-14b",
    "i2v": "wan-i2v-14b",
    "avatar": "echomimic-v2",
    "image": "qwen-image",
    "default": "sdxl",
}

DEFAULT_ALIASES = {"flux": "flux-schnell"}


def descriptions(cfg: dict) -> dict:
    """name -> descripción. Un `desc:` por modelo gana sobre el mapa global."""
    out = dict((cfg or {}).get("descriptions") or {})
    for name, spec in ((cfg or {}).get("models") or {}).items():
        desc = (spec or {}).get("desc")
        if desc:
            out[name] = desc
    return out


def job_targets(cfg: dict) -> dict:
    return {**DEFAULT_JOB_TARGETS, **((cfg or {}).get("job_targets") or {})}


def aliases(cfg: dict) -> dict:
    return {**DEFAULT_ALIASES, **((cfg or {}).get("aliases") or {})}


def default_model(cfg: dict):
    return ((cfg or {}).get("defaults") or {}).get("model")


def args_by_name(cfg: dict) -> dict:
    return {
        name: (spec or {}).get("args") or []
        for name, spec in ((cfg or {}).get("models") or {}).items()
    }


def ctx_from_args(args):
    try:
        args = list(args or [])
        for i, a in enumerate(args):
            if a in ("-c", "--ctx-size") and i + 1 < len(args):
                return int(args[i + 1])
    except Exception:
        pass
    return None


def target_for_kind(kind: str, payload: dict | None = None, cfg: dict | None = None) -> str:
    """Resuelve el modelo destino de un job, con la semántica legacy exacta:

    - payload con "model": manda ese modelo (resolviendo aliases).
    - sin payload: job_targets[kind], o job_targets["default"] ("sdxl").
    """
    if cfg is None:
        try:
            cfg = load_config()
        except Exception:
            cfg = {}
    if payload and payload.get("model"):
        model = payload["model"]
        return aliases(cfg).get(model, model)
    targets = job_targets(cfg)
    return targets.get(kind, targets.get("default", "sdxl"))
