"""Contrato del Laboratorio: spec tipada, plan preview y ejecución sin shell."""

import pytest
from flask import Flask

from web.laboratorio import NeedsApproval, bp, build_plan, parse_spec


@pytest.fixture
def client(tmp_path, monkeypatch):
    import web.laboratorio_store as store
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "jobs.sqlite")
    app = Flask(__name__)
    app.register_blueprint(bp)
    app.config.update(TESTING=True)
    with app.test_client() as c:
        yield c


def _csrf(c):
    r = c.get("/api/laboratorio/csrf")
    assert r.status_code == 200
    return r.get_json()["csrf"]


def test_spec_rejects_unknown_engine():
    with pytest.raises(ValueError):
        parse_spec({"brief": "video de prueba", "engine": "rm -rf /"})


def test_spec_rejects_extra_fields():
    with pytest.raises(ValueError):
        parse_spec({"brief": "video de prueba", "shell": "rm -rf /"})


def test_plan_is_read_only_and_has_no_shell_string():
    plan = build_plan(parse_spec({"brief": "20s para Reels, estética tech"}))
    assert plan["dry_run"] is True
    assert plan["paid"] is False
    assert all(isinstance(step, str) for step in plan["steps"])
    assert all(";" not in step and "&&" not in step for step in plan["steps"])
    assert plan["argv"] is None


def test_suno_music_requires_explicit_approval():
    spec = parse_spec({"brief": "canción industrial", "music": "suno"})
    with pytest.raises(NeedsApproval):
        build_plan(spec)
    plan = build_plan(parse_spec({"brief": "canción industrial", "music": "suno", "approve_paid": True}))
    assert plan["paid"] is True
    assert plan["requires_approval"] is True


def test_plan_endpoint_returns_json(client):
    r = client.post("/api/laboratorio/plan", json={"brief": "aviso 9:16 para hamburguesas"})
    assert r.status_code == 200
    assert r.get_json()["engine"] == "local_video"
    assert r.get_json()["aspect"] == "9:16"


def test_plan_endpoint_rejects_bad_input(client):
    r = client.post("/api/laboratorio/plan", json={"brief": "x", "engine": "bash"})
    assert r.status_code == 400


def test_submit_requires_csrf(client):
    r = client.post("/api/laboratorio/jobs", json={"brief": "aviso de prueba"})
    assert r.status_code == 403


def test_submit_accepts_valid_job_with_csrf(client, monkeypatch):
    import web.laboratorio as lab

    captured = {}

    class FakeResp:
        status_code = 202

        def json(self):
            return {"id": "job-123"}

    def fake_post(url, json=None, timeout=None):
        captured["url"] = url
        captured["json"] = json
        return FakeResp()

    monkeypatch.setattr(lab.requests, "post", fake_post)
    token = _csrf(client)
    r = client.post(
        "/api/laboratorio/jobs",
        json={"brief": "aviso de prueba", "duration": 15},
        headers={"X-CSRF-Token": token},
    )
    assert r.status_code == 202
    assert r.get_json()["job_id"] == "job-123"
    assert captured["url"].endswith("/jobs/video")
    assert captured["json"] == {"prompt": "aviso de prueba"}


def test_submit_pillow_creates_persistent_job(client, tmp_path, monkeypatch):
    import web.laboratorio_store as store
    monkeypatch.setattr(store, "GALLERY_DIR", tmp_path / "galeria")
    token = _csrf(client)
    r = client.post(
        "/api/laboratorio/jobs",
        json={"brief": "aviso rapido de prueba", "engine": "pillow"},
        headers={"X-CSRF-Token": token},
    )
    assert r.status_code == 202
    jobs = store.list_jobs()
    assert jobs[0]["engine"] == "pillow"
    assert jobs[0]["status"] in {"queued", "running", "published", "failed"}


def test_submit_blocks_paid_call_without_approval(client):
    token = _csrf(client)
    r = client.post(
        "/api/laboratorio/jobs",
        json={"brief": "cancion", "music": "suno"},
        headers={"X-CSRF-Token": token},
    )
    assert r.status_code == 428
