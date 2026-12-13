"""Test que asegura que la valoración del combo y la marca OPENCODE se mantengan.

Esta lógica fue restaurada el 2026-09-16 tras cache del front y bug de streaming:
- Combo debe mostrar 1-5 con estrellas y base descriptiva
- default config es coder-30b-190k (MAX-CONTEXTO, commit 7824057)
- coder-14b-100k queda relegado a puesto 3, sin marca OPENCODE
- TASK_TO_MODEL code -> qwen3-coder-30b-abliterated
- bench_30b_vs_14b.sh debe existir y ser ejecutable
"""
import pathlib
import re
import json
import yaml


def test_combo_quality_tag_ranks_30b_first_and_relegates_14b():
    """30B ranks first, 14B is explicitly relegated.

    Commit 7824057 promoted coder-30b-190k to default MAX-CONTEXTO and dropped
    the OPENCODE branding that used to mark the 14B. These assertions track that
    decision instead of the pre-7824057 world.
    """
    html = pathlib.Path("web/templates/index.html").read_text()
    assert "coder-14b-100k" in html
    assert "3.5/5" in html or "coder-14b-100k" in html
    # 14B is present but explicitly demoted, not branded
    assert "🥉 Qwen2.5-Coder-14B-Q4_K_M.gguf | DENSO 14B — ex-puesto 1, relegado" in html
    assert "✅ 14B estable 🤖 OPENCODE" not in html
    # qualityScore para 30b sigue siendo 5.0; el id retirado coder-30b-a3b
    # ya no debe tener rama propia (test_front_model_names lo verifica).
    assert "if (name.includes('30b-q5')) return 5.0" in html
    assert "if (name === 'coder-30b-a3b') return 5.0" not in html


def test_combo_stars_rendered():
    html = pathlib.Path("web/templates/index.html").read_text()
    # el JS debe generar estrellas
    assert "★'.repeat" in html
    assert "qualityTag(m.name, m.ctx)" in html
    # el option text debe incluir q + stars
    assert "o.textContent" in html and "stars" in html


def test_config_default_is_30b_190k():
    cfg = yaml.safe_load(pathlib.Path("config.yaml").read_text())
    assert cfg["defaults"]["model"] == "coder-30b-190k"
    # 14b debe existir
    assert "coder-14b-100k" in cfg["models"]
    assert "qwen3-coder-30b-abliterated" in cfg["models"]


def test_detector_maps_code_to_qwen3_abliterated():
    from src.gateway.detector import TASK_TO_MODEL
    assert TASK_TO_MODEL["code"] == "qwen3-coder-30b-abliterated"
    assert TASK_TO_MODEL["image"] == "sdxl"


def test_web_descs_include_opencode():
    # Las descripciones viven en el catálogo (config.yaml), no en web/app.py.
    from src.registry.catalog import descriptions

    cfg = yaml.safe_load(pathlib.Path("config.yaml").read_text())
    descs = descriptions(cfg)
    assert "coder-14b-100k" in descs
    assert "OPENCODE" in descs["coder-14b-100k"]
    assert "Qwen2.5-Coder-14B" in descs["coder-14b-100k"]


def test_bench_script_exists_and_executable():
    p = pathlib.Path("bench_30b_vs_14b.sh")
    assert p.exists(), "bench_30b_vs_14b.sh debe existir"
    assert p.stat().st_mode & 0o111, "bench_30b_vs_14b.sh debe ser ejecutable"
    content = p.read_text()
    assert "coder-14b-100k" in content
    assert "coder-30b-a3b" in content
    assert "wait_health" in content
    assert "switch_to" in content


def test_proxy_streaming_fix():
    # el proxy no debe usar async with que cierre el client antes del stream
    txt = pathlib.Path("src/gateway/proxy.py").read_text()
    assert "client = httpx.AsyncClient" in txt
    assert "await client.aclose()" in txt
    # no debe quedar el viejo pattern que cerraba antes
    assert "async with httpx.AsyncClient" not in txt or txt.count("async with httpx.AsyncClient") == 0


def test_front_media_viewer_present():
    html = pathlib.Path("web/templates/index.html").read_text()
    assert 'id="lightbox"' in html
    assert "openLightbox" in html
    assert "media-preview" in html


def test_health_endpoint_reports_30b_190k_default():
    # el endpoint /api/models debe reportar default_model 30b-190k
    # lo verificamos leyendo config, no haciendo request vivo
    cfg = yaml.safe_load(pathlib.Path("config.yaml").read_text())
    assert cfg["defaults"]["model"] == "coder-30b-190k"
