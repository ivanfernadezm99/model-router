import io

import pytest
from types import SimpleNamespace

from web.app import app, resolve_filemanager_app_id


def test_upload_to_composer_uses_user_jwt_and_preserves_multipart_file(monkeypatch):
    """User's JWT from Authorization header is used for ECFileManager upload."""
    captured = {}

    def fake_post(url, *, headers, files, data, timeout):
        captured["url"] = url
        captured["headers"] = headers
        captured["files"] = {}
        for k, v in files.items():
            if isinstance(v, tuple) and len(v) >= 3:
                name, content, mime = v[0], v[1], v[2]
                if hasattr(content, "read"):
                    content.seek(0)
                    content_bytes = content.read()
                else:
                    content_bytes = content
                captured["files"][k] = (name, content_bytes, mime)
            else:
                captured["files"][k] = v
        captured["data"] = data
        captured["timeout"] = timeout
        return SimpleNamespace(
            status_code=200,
            json=lambda: {"id": "file-123"},
        )

    monkeypatch.setattr("web.app.requests.post", fake_post)
    monkeypatch.setattr(
        "web.app.requests.get",
        lambda url, **kwargs: SimpleNamespace(status_code=200),
    )

    with app.test_client() as client:
        response = client.post(
            "/generacion/upload-to-composer",
            headers={"Authorization": "Bearer user-session-token"},
            data={"file": (io.BytesIO(b"generated-image-bytes"), "generated.png", "image/png")},
            content_type="multipart/form-data",
        )

    assert response.status_code == 200
    assert response.get_json() == {"publicUrl": "https://filemanager.enlaceschaco.ar/api/file/file-123/download"}
    assert captured["url"] == "https://filemanager.enlaceschaco.ar/api/file/application/061c9c31-3550-41d8-821c-631a6df26a1b"
    assert captured["headers"] == {"Authorization": "Bearer user-session-token"}
    assert captured["files"]["file"][0] == "generated.png"
    assert captured["files"]["file"][1] == b"generated-image-bytes"
    assert captured["files"]["file"][2] == "image/png"
    assert captured["data"] == {"isTemporary": "false", "description": ""}


def test_upload_uses_live_application_when_configured_id_was_removed(monkeypatch):
    """A stale configured application id must not reach the upload endpoint.

    ECFileManager was rebuilt and the old application id now returns 404; the
    File insert then fails with an EF Core DbUpdateException. The router must
    resolve a currently active POS application before posting the file.
    """
    captured = {}

    get_headers = []

    def fake_get(url, **kwargs):
        get_headers.append(kwargs.get("headers"))
        if url.endswith("/application/061c9c31-3550-41d8-821c-631a6df26a1b"):
            return SimpleNamespace(status_code=404)
        if url.endswith("/application"):
            return SimpleNamespace(
                status_code=200,
                json=lambda: [
                    {
                        "id": "old-pos-app",
                        "name": "Sistema POS - Gestión de Archivos",
                        "createdDate": "2026-11-22T18:00:00",
                        "isActive": True,
                    },
                    {
                        "id": "live-pos-app",
                        "name": "Sistema POS - Gestión de Archivos",
                        "createdDate": "2026-12-03T10:00:00",
                        "isActive": True,
                    },
                    {
                        "id": "backups-app",
                        "name": "POS-DatabaseBackups",
                        "createdDate": "2026-12-03T12:00:00",
                        "isActive": True,
                    },
                ],
            )
        pytest.fail(f"unexpected GET {url}")

    def fake_post(url, *, headers, files, data, timeout):
        captured["url"] = url
        return SimpleNamespace(status_code=201, json=lambda: {"id": "file-live"})

    monkeypatch.setattr("web.app.requests.get", fake_get)
    monkeypatch.setattr("web.app.requests.post", fake_post)

    with app.test_client() as client:
        response = client.post(
            "/generacion/upload-to-composer",
            headers={"Authorization": "Bearer user-session-token"},
            data={"file": (io.BytesIO(b"video-bytes"), "pos-demo.mp4", "video/mp4")},
            content_type="multipart/form-data",
        )

    assert response.status_code == 200
    assert captured["url"] == "https://filemanager.enlaceschaco.ar/api/file/application/live-pos-app"
    assert get_headers == [
        {"Authorization": "Bearer user-session-token"},
        {"Authorization": "Bearer user-session-token"},
    ]
    assert response.get_json() == {
        "publicUrl": "https://filemanager.enlaceschaco.ar/api/file/file-live/download"
    }


def test_resolve_filemanager_app_id_keeps_configured_id_when_it_is_live(monkeypatch):
    monkeypatch.setattr(
        "web.app.requests.get",
        lambda url, **kwargs: SimpleNamespace(status_code=200),
    )
    assert resolve_filemanager_app_id("https://example.test/api", "configured-id") == "configured-id"


def test_upload_to_composer_rejects_missing_or_invalid_auth_header(monkeypatch):
    """Missing or invalid Authorization header returns 401."""
    fake_post = lambda *args, **kwargs: pytest.fail("backend must not be called without auth")
    monkeypatch.setattr("web.app.requests.post", fake_post)

    with app.test_client() as client:
        # No Authorization header
        missing = client.post(
            "/generacion/upload-to-composer",
            data={"file": (io.BytesIO(b"generated-image-bytes"), "generated.png", "image/png")},
            content_type="multipart/form-data",
        )
        # Invalid Authorization header
        invalid = client.post(
            "/generacion/upload-to-composer",
            headers={"Authorization": "InvalidToken"},
            data={"file": (io.BytesIO(b"generated-image-bytes"), "generated.png", "image/png")},
            content_type="multipart/form-data",
        )

    assert missing.status_code == 401
    assert missing.get_json() == {"error": "credencial de autorización faltante o inválida"}
    assert invalid.status_code == 401
    assert invalid.get_json() == {"error": "credencial de autorización faltante o inválida"}


def test_upload_to_composer_rejects_missing_or_non_file_multipart_field(monkeypatch):
    fake_post = lambda *args, **kwargs: pytest.fail("backend must not be called without an uploaded file")
    monkeypatch.setattr("web.app.requests.post", fake_post)

    with app.test_client() as client:
        missing = client.post(
            "/generacion/upload-to-composer",
            headers={"Authorization": "Bearer valid-token"},
        )
        text_field = client.post(
            "/generacion/upload-to-composer",
            headers={"Authorization": "Bearer valid-token"},
            data={"file": "not-a-file"},
            content_type="multipart/form-data",
        )

    assert missing.status_code == 400
    assert missing.get_json() == {"error": "falta file"}
    assert text_field.status_code == 400
    assert text_field.get_json() == {"error": "falta file"}
