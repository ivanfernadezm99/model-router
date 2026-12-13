"""Catálogo único de modelos (config.yaml): caracterización dorada.

Red de seguridad del refactor MODEL_DESCS/_target_for_kind -> config.yaml:
- golden_model_descs.json se generó desde el MODEL_DESCS vigente ANTES del
  refactor; ninguna descripción puede cambiar ni perderse (S3).
- /api/models y el ruteo de jobs conservan semántica exacta.
"""

import copy
import json
import pathlib

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
GOLDEN_PATH = ROOT / "tests" / "golden_model_descs.json"


def _golden():
    return json.loads(GOLDEN_PATH.read_text())


def _real_cfg():
    return yaml.safe_load((ROOT / "config.yaml").read_text())


def _minimal_cfg():
    """Config válida mínima derivada de un modelo real (sdxl)."""
    cfg = _real_cfg()
    return {"models": {"sdxl": copy.deepcopy(cfg["models"]["sdxl"])}}


# --- Loader contra el config.yaml real -------------------------------------


def test_descriptions_match_golden_no_drift():
    from src.registry.catalog import descriptions

    got = descriptions(_real_cfg())
    for name, desc in _golden().items():
        assert got.get(name, "") == desc, f"desc drift for {name}"
    # Sin desc hoy: deben seguir vacías, no inventar texto.
    assert got.get("nimble-9b-decision", "") == ""
    assert got.get("sdxl", "") == ""


def test_job_targets_and_aliases_in_real_config():
    from src.registry.catalog import aliases, job_targets

    targets = job_targets(_real_cfg())
    assert targets["video"] == "wan-14b"
    assert targets["i2v"] == "wan-i2v-14b"
    assert targets["avatar"] == "echomimic-v2"
    assert targets["image"] == "qwen-image"
    assert targets["default"] == "sdxl"
    assert aliases(_real_cfg())["flux"] == "flux-schnell"


def test_default_model_from_real_config():
    from src.registry.catalog import default_model

    assert default_model(_real_cfg()) == _real_cfg()["defaults"]["model"]


# --- Loader con configs sintéticas -----------------------------------------


def test_per_model_desc_wins_over_descriptions_map():
    from src.registry.catalog import descriptions

    cfg = {
        "models": {"a": {"desc": "per-model"}, "b": {}},
        "descriptions": {"a": "from-map", "b": "bee"},
    }
    assert descriptions(cfg) == {"a": "per-model", "b": "bee"}


def test_missing_sections_fall_back_to_legacy_defaults():
    from src.registry import catalog

    assert catalog.descriptions({}) == {}
    assert catalog.target_for_kind("video", None, {}) == "wan-14b"
    assert catalog.target_for_kind("i2v", None, {}) == "wan-i2v-14b"
    assert catalog.target_for_kind("avatar", None, {}) == "echomimic-v2"
    assert catalog.target_for_kind("image", None, {}) == "qwen-image"
    assert catalog.target_for_kind("kind-que-no-existe", None, {}) == "sdxl"
    assert catalog.target_for_kind("image", {"model": "flux"}, {}) == "flux-schnell"
    assert catalog.default_model({}) is None


def test_target_for_kind_config_overrides_legacy_defaults():
    from src.registry import catalog

    cfg = {
        "models": {},
        "job_targets": {"video": "wan-2.2-t2v", "default": "sdxl"},
        "aliases": {"flux": "otro-modelo"},
    }
    assert catalog.target_for_kind("video", None, cfg) == "wan-2.2-t2v"
    assert catalog.target_for_kind("image", {"model": "flux"}, cfg) == "otro-modelo"


@pytest.mark.parametrize(
    "args,expected",
    [
        (["-c", "160000"], 160000),
        (["--ctx-size", "2048"], 2048),
        (["--model", "x.gguf"], None),
        (["-c"], None),
        (["-c", "no-es-numero"], None),
        (None, None),
        ([], None),
    ],
)
def test_ctx_from_args(args, expected):
    from src.registry.catalog import ctx_from_args

    assert ctx_from_args(args) == expected


# --- Consumidor 1: worker._target_for_kind (matriz exacta legacy) ----------


def test_worker_target_matrix_preserved():
    from src.jobs import worker as worker_mod

    assert worker_mod._target_for_kind("video") == "wan-14b"
    assert worker_mod._target_for_kind("i2v") == "wan-i2v-14b"
    assert worker_mod._target_for_kind("avatar") == "echomimic-v2"
    assert worker_mod._target_for_kind("image") == "qwen-image"
    assert worker_mod._target_for_kind("desconocido") == "sdxl"
    assert worker_mod._target_for_kind("image", {"model": "flux-schnell"}) == "flux-schnell"
    assert worker_mod._target_for_kind("image", {"model": "flux"}) == "flux-schnell"
    assert worker_mod._target_for_kind("image", {"model": "sdxl"}) == "sdxl"
    # payload vacío o model vacío: cae al mapping por kind, como hoy.
    assert worker_mod._target_for_kind("video", {}) == "wan-14b"
    assert worker_mod._target_for_kind("video", {"model": ""}) == "wan-14b"
    assert worker_mod._target_for_kind("video", None) == "wan-14b"


# --- Consumidor 2: endpoint /api/models ------------------------------------


def test_models_endpoint_desc_ctx_and_default(monkeypatch):
    import web.app as webapp

    class _Resp:
        status_code = 200

        def json(self):
            return {
                "active": "qwen3-27b-flagship",
                "models": [
                    {"name": "qwen3-27b-flagship", "active": True},
                    {"name": "coder-30b-190k", "active": False},
                    {"name": "modelo-que-no-existe", "active": False},
                ],
            }

    monkeypatch.setattr(webapp.requests, "get", lambda *a, **k: _Resp())
    with webapp.app.test_client() as c:
        r = c.get("/api/models")
    assert r.status_code == 200
    data = r.get_json()
    by_name = {m["name"]: m for m in data["models"]}
    golden = _golden()
    assert by_name["qwen3-27b-flagship"]["desc"] == golden["qwen3-27b-flagship"]
    assert by_name["coder-30b-190k"]["desc"] == golden["coder-30b-190k"]
    assert by_name["qwen3-27b-flagship"]["ctx"] == 160000
    assert by_name["modelo-que-no-existe"]["desc"] == ""
    assert by_name["modelo-que-no-existe"]["ctx"] is None
    assert data["default_model"] == _real_cfg()["defaults"]["model"]
    assert data["active"] == "qwen3-27b-flagship"


# --- Validación de config ----------------------------------------------------


def test_validate_config_accepts_real_config():
    from src.registry.config import validate_config

    assert validate_config(_real_cfg()) is True


def test_validate_config_rejects_unknown_job_target():
    from src.registry.config import validate_config

    cfg = _minimal_cfg()
    cfg["job_targets"] = {"video": "modelo-fantasma"}
    with pytest.raises(ValueError, match="job_targets"):
        validate_config(cfg)


def test_validate_config_rejects_unknown_alias_target():
    from src.registry.config import validate_config

    cfg = _minimal_cfg()
    cfg["aliases"] = {"flux": "modelo-fantasma"}
    with pytest.raises(ValueError, match="aliases"):
        validate_config(cfg)


def test_validate_config_without_new_sections_still_ok():
    from src.registry.config import validate_config

    assert validate_config(_minimal_cfg()) is True


# --- Probes durables del verificador independiente (S3/S5, advisory A2) -----


def test_endpoint_every_catalog_name_desc_and_ctx(monkeypatch):
    """S3/S5: /api/models conserva desc/ctx/default para TODOS los nombres."""
    import web.app as webapp
    from src.registry.catalog import args_by_name, ctx_from_args, default_model

    cfg = _real_cfg()
    names = sorted(set(cfg["models"]) | set(_golden()) | {"no-existe"})

    class _Resp:
        status_code = 200

        def json(self):
            return {"active": None, "models": [{"name": n, "active": False} for n in names]}

    monkeypatch.setattr(webapp.requests, "get", lambda *a, **k: _Resp())
    with webapp.app.test_client() as c:
        r = c.get("/api/models")
    assert r.status_code == 200
    data = r.get_json()
    by = {m["name"]: m for m in data["models"]}
    args, golden = args_by_name(cfg), _golden()
    for n in names:
        if n == "no-existe":
            assert by[n]["desc"] == "" and by[n]["ctx"] is None
            continue
        assert by[n]["desc"] == golden.get(n, ""), n
        assert by[n]["ctx"] == ctx_from_args(args.get(n)), n
    assert data["default_model"] == default_model(cfg) == cfg["defaults"]["model"]


def test_config_declares_alias_explicitly():
    """S2: el alias vive en config.yaml, no solo en los defaults de código."""
    assert (_real_cfg().get("aliases") or {}).get("flux") == "flux-schnell"


@pytest.mark.parametrize("kind", ["video", "i2v", "avatar", "image", "otro", ""])
@pytest.mark.parametrize(
    "payload",
    [None, {}, {"model": ""}, {"model": "flux"}, {"model": "flux-schnell"}, {"model": "sdxl"}],
)
def test_worker_routing_matrix_full(kind, payload):
    """S3: semántica legacy por par (kind, payload), sin depender del catálogo."""
    from src.jobs import worker

    by_kind = {"video": "wan-14b", "i2v": "wan-i2v-14b", "avatar": "echomimic-v2", "image": "qwen-image"}
    if payload and payload.get("model"):
        m = payload["model"]
        expected = "flux-schnell" if m == "flux" else m
    else:
        expected = by_kind.get(kind, "sdxl")
    assert worker._target_for_kind(kind, payload) == expected
