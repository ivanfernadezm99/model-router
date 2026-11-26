"""Drivers del Laboratorio: salidas reales, argv sin shell y gate de pago."""

import pytest

import web.laboratorio_drivers as drivers


def test_pillow_driver_creates_png(tmp_path):
    out = drivers.render_pillow("Aviso de prueba para Reels", tmp_path, aspect="9:16")
    assert out.suffix == ".png"
    assert out.stat().st_size > 1000
    from PIL import Image
    with Image.open(out) as im:
        assert im.size == (1080, 1920)


def test_raea_driver_uses_argv_and_env(tmp_path, monkeypatch):
    calls = {}

    class Fake:
        returncode = 0

    def fake_run(argv, **kw):
        calls["argv"] = argv
        calls["env"] = kw.get("env", {})
        out = tmp_path / "video.mp4"
        out.write_bytes(b"video")
        return Fake()

    monkeypatch.setattr(drivers.subprocess, "run", fake_run)
    out = drivers.render_raea("Escena 3d tech", tmp_path)
    assert out.name == "video.mp4"
    assert calls["argv"][0].endswith("raea")
    assert calls["argv"][1] == "render"
    assert "-o" in calls["argv"]
    assert calls["env"]["LD_LIBRARY_PATH"].endswith("raea/lib")


def test_hyperframes_driver_uses_argv(tmp_path, monkeypatch):
    calls = {}

    class Fake:
        returncode = 0

    def fake_run(argv, **kw):
        calls["argv"] = argv
        (tmp_path / "video.mp4").write_bytes(b"video")
        return Fake()

    monkeypatch.setattr(drivers.subprocess, "run", fake_run)
    out = drivers.render_hyperframes("Narrativa editable", tmp_path)
    assert out.name == "video.mp4"
    assert calls["argv"][:2] == ["npx", "hyperframes"]
    assert "render" in calls["argv"]


def test_suno_driver_requires_configured_endpoint(monkeypatch):
    monkeypatch.setattr(drivers, "SONGS_API_URL", "")
    with pytest.raises(RuntimeError):
        drivers.render_suno("cancion para el aviso")


def test_suno_driver_posts_typed_payload(monkeypatch):
    captured = {}
    monkeypatch.setattr(drivers, "SONGS_API_URL", "http://127.0.0.1:8001")

    class Fake:
        status_code = 202

        def json(self):
            return {"job_id": "song-9"}

    def fake_post(url, json=None, headers=None, timeout=None):
        captured.update(url=url, json=json, headers=headers)
        return Fake()

    monkeypatch.setattr(drivers.requests, "post", fake_post)
    result = drivers.render_suno("cancion para el aviso")
    assert result == {"job_id": "song-9"}
    assert captured["url"].endswith("/api/generate")
    assert captured["json"]["occasion"] == "cancion para el aviso"


def test_voice_none_returns_none(tmp_path):
    assert drivers.render_voice("texto", tmp_path, "none") is None


def test_voice_kokoro_uses_local_model_cli(tmp_path, monkeypatch):
    calls = {}

    class Fake:
        returncode = 0

    def fake_run(argv, **kw):
        calls["argv"] = argv
        (tmp_path / "voice.wav").write_bytes(b"wav")
        return Fake()

    monkeypatch.setattr(drivers.subprocess, "run", fake_run)
    out = drivers.render_voice("Hola, esto es una prueba", tmp_path, "kokoro")
    assert out.name == "voice.wav"
    assert calls["argv"][:2] == ["npx", "hyperframes"]
    assert "tts" in calls["argv"]
    assert calls["argv"][calls["argv"].index("--lang") + 1] == "es"


def test_attach_audio_uses_ffmpeg_argv(tmp_path, monkeypatch):
    video = tmp_path / "video.mp4"
    audio = tmp_path / "voice.wav"
    video.write_bytes(b"v")
    audio.write_bytes(b"a")
    calls = {}

    class Fake:
        returncode = 0

    def fake_run(argv, **kw):
        calls["argv"] = argv
        (tmp_path / "video-voice.mp4").write_bytes(b"muxed")
        return Fake()

    monkeypatch.setattr(drivers.subprocess, "run", fake_run)
    out = drivers.attach_audio(video, audio)
    assert out.name == "video-voice.mp4"
    assert calls["argv"][0].endswith("ffmpeg")
    assert "-shortest" in calls["argv"]


def test_ace_step_driver_uses_cli_argv_and_finds_audio(tmp_path, monkeypatch):
    models = tmp_path / "models"
    bindir = tmp_path / "build"
    models.mkdir()
    bindir.mkdir()
    monkeypatch.setattr(drivers, "ACE_STEP_MODELS", str(models))
    monkeypatch.setattr(drivers, "ACE_STEP_BIN", str(bindir))
    calls = []

    class Fake:
        returncode = 0

    def fake_run(argv, **kw):
        calls.append(argv)
        if "ace-synth" in str(argv[0]):
            (tmp_path / "request00.wav").write_bytes(b"audio")
        return Fake()

    monkeypatch.setattr(drivers.subprocess, "run", fake_run)
    out = drivers.render_ace_step("tech instrumental limpio", tmp_path, duration=15)
    assert out.name == "request00.wav"
    assert calls[0][0].endswith("ace-lm")
    assert calls[1][0].endswith("ace-synth")
    assert "--models" in calls[0]


def test_dispatch_rejects_unknown_engine(tmp_path):
    with pytest.raises(ValueError):
        drivers.dispatch("bash", "brief", tmp_path)
