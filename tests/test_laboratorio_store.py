"""Persistencia de jobs del Laboratorio y publicación segura en la galería."""

import pytest

import web.laboratorio_store as store


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "jobs.sqlite"
    monkeypatch.setattr(store, "DB_PATH", path)
    store.init_db()
    return path


@pytest.fixture
def gallery(tmp_path, monkeypatch):
    d = tmp_path / "generacion"
    d.mkdir()
    monkeypatch.setattr(store, "GALLERY_DIR", d)
    return d


def test_create_and_list_jobs(db):
    store.create_job("job-1", "pillow", "aviso de prueba", ["paso 1"])
    jobs = store.list_jobs()
    assert jobs[0]["id"] == "job-1"
    assert jobs[0]["status"] == "queued"


def test_update_job_status(db):
    store.create_job("job-2", "raea", "video 3d", [])
    store.update_job("job-2", "running")
    assert store.list_jobs()[0]["status"] == "running"
    store.update_job("job-2", "published", artifact="lab-video.mp4")
    item = store.list_jobs()[0]
    assert item["status"] == "published"
    assert item["artifact"] == "lab-video.mp4"


def test_publish_copies_atomically(gallery, tmp_path):
    src = tmp_path / "render.mp4"
    src.write_bytes(b"contenido")
    result = store.publish_artifact(src, "lab-prueba.mp4")
    assert result == "lab-prueba.mp4"
    assert (gallery / "lab-prueba.mp4").read_bytes() == b"contenido"
    assert (gallery / "lab-prueba.mp4").stat().st_mode & 0o777 == 0o644
    assert not list(gallery.glob(".*tmp*"))


def test_publish_rejects_traversal(gallery, tmp_path):
    src = tmp_path / "render.png"
    src.write_bytes(b"x")
    with pytest.raises(ValueError):
        store.publish_artifact(src, "../../escape.png")


def test_publish_rejects_unknown_extension(gallery, tmp_path):
    src = tmp_path / "render.sh"
    src.write_bytes(b"x")
    with pytest.raises(ValueError):
        store.publish_artifact(src, "lab-prueba.sh")


def test_publish_rejects_absolute_name(gallery, tmp_path):
    src = tmp_path / "render.png"
    src.write_bytes(b"x")
    with pytest.raises(ValueError):
        store.publish_artifact(src, "/tmp/escape.png")
