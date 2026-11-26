"""Local render drivers for the Laboratorio.

Every external tool is invoked with an argv list (never a shell string). The
Suno driver is the only paid path and is gated by the caller's explicit approval.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import requests

RAEA_BIN = Path(
    os.environ.get("RAEA_BIN", "/home/servidor/raea/target/release/raea")
)
RAEA_LIB = Path(os.environ.get("RAEA_LIB", "/home/servidor/raea/lib"))
SONGS_API_URL = os.environ.get("SONGS_API_URL", "http://127.0.0.1:8001")
SONGS_API_TOKEN = os.environ.get("SONGS_API_TOKEN", "")
ACE_STEP_MODELS = os.environ.get(
    "ACE_STEP_MODELS", "/home/servidor/Modelos/ACE-Step-1.5"
)
ACE_STEP_BIN = os.environ.get(
    "ACE_STEP_BIN", "/home/servidor/Modelos/ACE-Step-1.5/acestep.cpp/build"
)
# CPU by default: the gateway's llama-server owns most of the 3090 VRAM.
ACE_STEP_DEVICE = os.environ.get("ACE_STEP_DEVICE", "CPU")

_SIZES = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080)}


def _slug(text: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "-", text or "pieza").strip("-").lower()
    return value[:40] or "pieza"


def render_pillow(brief: str, workdir: Path, aspect: str = "9:16") -> Path:
    """Fast local brand card. Real pixels, no external service."""
    from PIL import Image, ImageDraw, ImageFont

    width, height = _SIZES.get(aspect, _SIZES["9:16"])
    image = Image.new("RGB", (width, height), (10, 10, 15))
    draw = ImageDraw.Draw(image)
    font_path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    font = ImageFont.truetype(str(font_path), max(28, width // 26)) if font_path.exists() else ImageFont.load_default()
    small = ImageFont.truetype(str(font_path), max(18, width // 50)) if font_path.exists() else font

    words = brief.split()
    lines, current = [], ""
    max_chars = 22 if aspect == "9:16" else 34
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) > max_chars and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    lines = lines[:10]

    y = height // 3
    for line in lines:
        draw.text((width // 12, y), line, fill=(224, 224, 224), font=font)
        y += int(font.size * 1.35)
    draw.text((width // 12, height - height // 8), "MODEL ROUTER · LABORATORIO", fill=(0, 212, 170), font=small)

    out = workdir / f"lab-{_slug(brief)}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out)
    return out


def render_raea(brief: str, workdir: Path) -> Path:
    """GPU composition. HTML is accepted by raea render as a composition."""
    workdir.mkdir(parents=True, exist_ok=True)
    comp = workdir / "composition.html"
    comp.write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<style>body{margin:0;background:#0a0a0f;color:#e0e0e0;font-family:system-ui}"
        "#s{position:absolute;inset:0;display:grid;place-items:center;font-size:5vw}"
        "</style></head><body><div id='s'>"
        + brief.replace("<", "&lt;").replace(">", "&gt;")[:200]
        + "</div></body></html>",
        encoding="utf-8",
    )
    out = workdir / "video.mp4"
    env = dict(os.environ)
    env["LD_LIBRARY_PATH"] = str(RAEA_LIB)
    result = subprocess.run(
        [str(RAEA_BIN), "render", str(comp), "-o", str(out), "--w", "1080", "--h", "1920"],
        env=env,
        capture_output=True,
        text=True,
        timeout=900,
    )
    if result.returncode != 0:
        raise RuntimeError(f"raea render falló: {result.stderr[:500]}")
    return out


def render_hyperframes(brief: str, workdir: Path) -> Path:
    """Editable HTML/GSAP composition rendered by the local HyperFrames CLI."""
    workdir.mkdir(parents=True, exist_ok=True)
    index = workdir / "index.html"
    index.write_text(
        "<!doctype html><html data-duration='15'><head><meta charset='utf-8'>"
        "<style>body{margin:0;background:#0a0a0f;color:#e0e0e0;font-family:system-ui}"
        "#root{width:1080px;height:1920px;display:grid;place-items:center;font-size:60px}"
        "</style></head><body><div id='root'>"
        + brief.replace("<", "&lt;").replace(">", "&gt;")[:200]
        + "</div></body></html>",
        encoding="utf-8",
    )
    out = workdir / "video.mp4"
    result = subprocess.run(
        ["npx", "hyperframes", "render", "--quality", "draft", "-o", str(out)],
        cwd=str(workdir),
        capture_output=True,
        text=True,
        timeout=900,
    )
    if result.returncode != 0:
        raise RuntimeError(f"hyperframes render falló: {result.stderr[:500]}")
    return out


def render_suno(brief: str) -> dict:
    """Paid last resort. Caller must have collected explicit approval."""
    if not SONGS_API_URL:
        raise RuntimeError("Suno no está configurado (SONGS_API_URL vacío)")
    headers = {"Content-Type": "application/json"}
    if SONGS_API_TOKEN:
        headers["Authorization"] = f"Bearer {SONGS_API_TOKEN}"
    resp = requests.post(
        f"{SONGS_API_URL.rstrip('/')}/api/generate",
        json={
            "recipient": "Laboratorio",
            "relationship": "producto",
            "occasion": brief[:300],
            "genre": "instrumental",
            "mood": "tech",
        },
        headers=headers,
        timeout=60,
    )
    if resp.status_code not in (200, 202):
        raise RuntimeError(f"Suno respondió {resp.status_code}: {resp.text[:300]}")
    return resp.json()


def render_ace_step(brief: str, workdir: Path, duration: int = 15) -> Path:
    """Local music bed with ACE-Step 1.5 GGUF (MIT, commercial-ready)."""
    workdir.mkdir(parents=True, exist_ok=True)
    request = workdir / "request.json"
    request.write_text(
        __import__("json").dumps({
            "caption": brief[:300],
            "lyrics": "[Instrumental]",
            "duration": int(duration),
            "output_format": "wav16",
            "inference_steps": 8,
            "lm_model": "acestep-5Hz-lm-4B-Q5_K_M.gguf",
            "synth_model": "acestep-v15-xl-turbo-Q5_K_M.gguf",
        }),
        encoding="utf-8",
    )
    env = dict(os.environ)
    for step, binary in (("ace-lm", "ace-lm"), ("ace-synth", "ace-synth")):
        result = subprocess.run(
            [str(Path(ACE_STEP_BIN) / binary), "--models", str(ACE_STEP_MODELS),
             "--device", ACE_STEP_DEVICE,
             "--request", str(request if step == "ace-lm" else workdir / "request0.json")],
            cwd=str(workdir),
            env=env,
            capture_output=True,
            text=True,
            timeout=1800,
        )
        if result.returncode != 0:
            raise RuntimeError(f"ACE-Step {step} falló: {result.stderr[:400]}")
    for candidate in sorted(workdir.glob("request00.*")):
        if candidate.suffix.lower() in {".wav", ".mp3"}:
            return candidate
    raise RuntimeError("ACE-Step no produjo un archivo de audio")


def render_voice(text: str, workdir: Path, voice: str) -> Path | None:
    """Generate narration locally. Kokoro ONNX is already on this machine."""
    if voice == "none":
        return None
    workdir.mkdir(parents=True, exist_ok=True)
    text_file = workdir / "voice.txt"
    text_file.write_text(text[:600], encoding="utf-8")

    if voice == "kokoro":
        out = workdir / "voice.wav"
        argv = [
            "npx", "hyperframes", "tts", "--text-file", str(text_file),
            "--voice", "ef_dora", "--lang", "es", "-o", str(out),
        ]
    elif voice == "es-AR":
        out = workdir / "voice.mp3"
        script = (
            "import asyncio, edge_tts; "
            f"asyncio.run(edge_tts.Communicate({text[:300]!r}, "
            "'es-AR-TomasNeural').save(r'" + str(out) + "'))"
        )
        argv = [sys.executable, "-c", script]
    else:
        raise ValueError(f"voz desconocida: {voice}")

    result = subprocess.run(argv, cwd=str(workdir), capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise RuntimeError(f"TTS falló: {result.stderr[:400]}")
    return out


def attach_audio(video: Path, audio: Path) -> Path:
    """Mux a locally generated narration into a rendered clip."""
    out = video.parent / f"{video.stem}-voice.mp4"
    result = subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(video), "-i", str(audio),
            "-c:v", "copy", "-c:a", "aac", "-shortest", str(out),
        ],
        capture_output=True,
        text=True,
        timeout=600,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg mux falló: {result.stderr[:400]}")
    return out


def dispatch(engine: str, brief: str, workdir: Path, **kwargs):
    if engine == "pillow":
        return render_pillow(brief, workdir, kwargs.get("aspect", "9:16"))
    if engine == "raea":
        return render_raea(brief, workdir)
    if engine == "hyperframes":
        return render_hyperframes(brief, workdir)
    if engine == "suno":
        return render_suno(brief)
    raise ValueError(f"driver desconocido: {engine}")
