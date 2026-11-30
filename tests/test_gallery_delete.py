"""Galería /generacion: borrado físico y borrado múltiple seguro."""

import pytest

from web.app import app


@pytest.fixture
def gallery(tmp_path, monkeypatch):
    d = tmp_path / "generacion"
    d.mkdir()
    monkeypatch.setattr("web.app._generacion_dir", lambda: d)
    return d


def test_delete_selected_removes_files_from_disk(gallery):
    """Borrar seleccionados elimina los archivos físicamente."""
    (gallery / "a.png").write_bytes(b"a")
    (gallery / "b.mp4").write_bytes(b"b")

    with app.test_client() as client:
        response = client.post(
            "/generacion/delete-selected",
            json={"names": ["a.png", "b.mp4"]},
        )

    assert response.status_code == 200
    assert response.get_json()["deleted"] == ["a.png", "b.mp4"]
    assert not (gallery / "a.png").exists()
    assert not (gallery / "b.mp4").exists()


def test_delete_selected_rejects_unsafe_names(gallery, tmp_path):
    """Los nombres con traversal, ocultos o extensión ajena no se tocan."""
    (gallery / "ok.png").write_bytes(b"ok")
    outside = tmp_path / "secret.png"
    outside.write_bytes(b"secret")
    (gallery / "nota.txt").write_bytes(b"txt")

    names = [
        "../secret.png",   # traversal
        "sub/c.png",       # separador
        ".hidden.png",     # oculto
        "nota.txt",        # extensión no permitida
        "ok.png",          # válido
    ]

    with app.test_client() as client:
        response = client.post("/generacion/delete-selected", json={"names": names})

    assert response.status_code == 200
    body = response.get_json()
    assert body["deleted"] == ["ok.png"]
    assert outside.exists()
    assert (gallery / "nota.txt").exists()
    assert not (gallery / "ok.png").exists()


def test_delete_selected_requires_list(gallery):
    with app.test_client() as client:
        response = client.post("/generacion/delete-selected", json={"names": "a.png"})

    assert response.status_code == 400
    assert "error" in response.get_json()


def test_single_delete_still_unlinks(gallery):
    """La ruta individual existente sigue borrando el archivo del disco."""
    (gallery / "solo.png").write_bytes(b"solo")

    with app.test_client() as client:
        response = client.post("/generacion/delete/solo.png")

    assert response.status_code == 302
    assert not (gallery / "solo.png").exists()
