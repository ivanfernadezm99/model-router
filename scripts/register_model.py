#!/usr/bin/env python3
"""
Model Registration Harness — valida y da de alta un modelo en config.yaml

Uso:
    python scripts/register_model.py --interactive
    python scripts/register_model.py --name qwen3-30b-uncensored --file /path/model.gguf --ctx 100000 --vram 18000 --uncensored --score 95 --desc "..."

Campos obligatorios:
    --name          Nombre exacto del modelo (clave en config.yaml, sin espacios)
    --file          Ruta absoluta al .gguf (debe existir)
    --ctx           Contexto máximo en tokens (entero)
    --vram          VRAM estimada en MB (entero)
    --uncensored    true/false — si el modelo NO tiene filtros/inhibiciones
    --score         Puntaje 0-100 (ranking interno, mayor = mejor)
    --desc          Descripción para el combo web (una línea, con emojis si querés)
    --port          Puerto del servicio (si no existe, sugiere el siguiente libre)
    --service       Nombre del unit systemd (ej: llama-qwen3-30b.service)
    --mmproj        Ruta al mmproj (opcional, para modelos multimodales)
    --build         Ruta al build aislado de llama.cpp (opcional, default: sistema)
    --alias         Alias interno para llama-server --alias (opcional)
    --template      Chat template: chatml, jinja, llama3, etc. (opcional)
    --extra-args    Args extra para llama-server (JSON array, opcional)

Validaciones:
    - El archivo .gguf existe y es legible
    - El nombre no colisiona con modelos existentes
    - El puerto no está en uso por otro modelo
    - VRAM <= 24000 (RTX 3090 24GB)
    - Contexto coherente con VRAM (heurística)
    - Score 0-100
    - uncensored es booleano estricto
    - Genera entry YAML válido y lo inserta en config.yaml ordenado alfabéticamente
    - Opcional: crea systemd unit en ~/.config/systemd/user/
    - Agrega el health endpoint del modelo a ALLOWED en src/common/validation.py
      (si falta, el gateway no arranca y el combo queda vacío)
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import yaml

CONFIG_PATH = Path("/home/servidor/Descargas/model-router/config.yaml")
VALIDATION_PATH = Path(__file__).resolve().parent.parent / "src" / "common" / "validation.py"
SYSTEMD_DIR = Path.home() / ".config" / "systemd" / "user"
LLAMA_SERVER_SYSTEM = "/usr/local/bin/llama-server"  # fallback si no hay build aislado


def load_config() -> dict:
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f) or {}


def save_config(cfg: dict) -> None:
    # Ordenar models alfabéticamente para consistencia
    if "models" in cfg:
        cfg["models"] = dict(sorted(cfg["models"].items()))
    if "descriptions" in cfg:
        cfg["descriptions"] = dict(sorted(cfg["descriptions"].items()))
    with open(CONFIG_PATH, "w") as f:
        yaml.dump(cfg, f, sort_keys=False, allow_unicode=True, width=120)


ALLOWED_RE = re.compile(r"(ALLOWED\s*=\s*\{)([^}]*?)(\})", re.DOTALL)


def _health_key(port: int, endpoint: str) -> str:
    if "://" in endpoint or not endpoint.startswith("/"):
        raise ValueError(f"health endpoint rechazado: {endpoint!r}")
    return f"127.0.0.1:{port}{endpoint}"


def health_allowlisted(port: int, endpoint: str = "/health", validation_path: Path | None = None) -> bool:
    """True if the model's health endpoint is already in validation.ALLOWED."""
    path = validation_path or VALIDATION_PATH
    key = _health_key(port, endpoint)
    m = ALLOWED_RE.search(path.read_text())
    if not m:
        raise ValueError(f"ALLOWED set no encontrado en {path}")
    body = m.group(2)
    return f'"{key}"' in body or f"'{key}'" in body


def ensure_health_allowlisted(port: int, endpoint: str = "/health", validation_path: Path | None = None) -> bool:
    """Add 127.0.0.1:{port}{endpoint} to validation.ALLOWED when missing.

    The gateway refuses to boot if any configured model's health endpoint is
    not allowlisted, taking the whole combo and API down. Returns True when the
    file was modified, False when the endpoint was already allowed.
    """
    path = validation_path or VALIDATION_PATH
    key = _health_key(port, endpoint)
    text = path.read_text()
    m = ALLOWED_RE.search(text)
    if not m:
        raise ValueError(f"ALLOWED set no encontrado en {path}")
    body = m.group(2)
    if f'"{key}"' in body or f"'{key}'" in body:
        return False
    new_body = body.rstrip()
    if new_body and not new_body.endswith(","):
        new_body += ","
    new_body = new_body.rstrip() + f' "{key}"'
    new_text = text[: m.start()] + m.group(1) + new_body + m.group(3) + text[m.end():]
    path.write_text(new_text)
    return True


def get_used_ports(cfg: dict) -> set[int]:
    ports = set()
    for spec in cfg.get("models", {}).values():
        p = spec.get("port")
        if p:
            ports.add(int(p))
    return ports


def suggest_port(used: set[int]) -> int:
    for p in range(8080, 9000):
        if p not in used:
            return p
    raise RuntimeError("No free ports in 8080-9000")


def validate_gguf(path: str) -> None:
    p = Path(path)
    if not p.exists():
        raise ValueError(f"Model file not found: {path}")
    if not os.access(p, os.R_OK):
        raise ValueError(f"Model file not readable: {path}")
    if p.suffix.lower() != ".gguf":
        raise ValueError(f"Expected .gguf extension, got: {p.suffix}")


def validate_mmproj(path: str | None) -> None:
    if path:
        p = Path(path)
        if not p.exists():
            raise ValueError(f"mmproj file not found: {path}")
        if not os.access(p, os.R_OK):
            raise ValueError(f"mmproj file not readable: {path}")
        if p.suffix.lower() != ".gguf":
            raise ValueError(f"Expected .gguf extension for mmproj, got: {p.suffix}")


def build_model_entry(args: argparse.Namespace, port: int) -> dict:
    entry: dict[str, Any] = {
        "service": args.service,
        "port": port,
        "health_endpoint": "/health",
        "vram_mb": args.vram_mb,
        "args": [],
    }

    # Args base
    entry["args"].extend(["--model", args.file])
    if args.mmproj:
        entry["args"].extend(["--mmproj", args.mmproj])
    entry["args"].extend(["-c", str(args.ctx), "-np", "1", "-ngl", "99"])

    if args.template:
        entry["args"].extend(["--chat-template", args.template])

    if args.alias:
        entry["args"].extend(["--alias", args.alias])
    else:
        entry["args"].extend(["--alias", args.name])

    entry["args"].extend(["--host", "127.0.0.1", "--port", str(port)])

    # Extra args
    if args.extra_args:
        try:
            extra = json.loads(args.extra_args)
            if isinstance(extra, list):
                entry["args"].extend(extra)
        except json.JSONDecodeError:
            raise ValueError("--extra-args must be valid JSON array")

    return entry


def build_systemd_unit(args: argparse.Namespace, port: int, build_path: str | None) -> str:
    binary = build_path if build_path else LLAMA_SERVER_SYSTEM
    if build_path and not Path(build_path).exists():
        raise ValueError(f"Build binary not found: {build_path}")

    args_list = [
        binary,
        "-m", args.file,
    ]
    if args.mmproj:
        args_list.extend(["--mmproj", args.mmproj])
    args_list.extend([
        "-c", str(args.ctx),
        "-np", "1",
        "-ngl", "99",
    ])
    if args.template:
        args_list.extend(["--chat-template", args.template])
    if args.alias:
        args_list.extend(["--alias", args.alias])
    else:
        args_list.extend(["--alias", args.name])
    args_list.extend(["--host", "127.0.0.1", "--port", str(port)])

    if args.extra_args:
        try:
            extra = json.loads(args.extra_args)
            if isinstance(extra, list):
                args_list.extend(extra)
        except json.JSONDecodeError:
            pass

    exec_start = " ".join(args_list)

    return f"""[Unit]
Description={args.name} ({'uncensored' if args.uncensored else 'censored'}, {args.ctx//1000}K ctx, {args.vram_mb}MB VRAM)
After=network.target

[Service]
Type=simple
ExecStart={exec_start}
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=default.target
"""


def main():
    parser = argparse.ArgumentParser(
        description="Register a new model in config.yaml with validation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  # Interactivo (recomendado para primera vez)
  python scripts/register_model.py --interactive

  # No interactivo
  python scripts/register_model.py \\
    --name qwen3-30b-uncensored \\
    --file /home/servidor/Modelos/Qwen3-30B-Uncensored-Q4_K_M.gguf \\
    --ctx 100000 \\
    --vram 18000 \\
    --uncensored true \\
    --score 95 \\
    --desc "🆕 Qwen3-30B Uncensored Q4_K_M | 100K ctx | ~18GB VRAM | Sin filtros. Para code/chat sin bloqueos." \\
    --service llama-qwen3-30b-uncensored.service \\
    --template chatml
"""
    )

    parser.add_argument("--interactive", action="store_true", help="Modo interactivo guiado")
    parser.add_argument("--name", help="Nombre exacto del modelo (clave en config.yaml)")
    parser.add_argument("--file", help="Ruta absoluta al .gguf")
    parser.add_argument("--ctx", type=int, help="Contexto máximo en tokens")
    parser.add_argument("--vram", type=int, dest="vram_mb", help="VRAM estimada en MB")
    parser.add_argument("--uncensored", help="true/false — sin filtros/inhibiciones")
    parser.add_argument("--score", type=int, help="Puntaje 0-100 (ranking interno)")
    parser.add_argument("--desc", help="Descripción para el combo web (una línea)")
    parser.add_argument("--port", type=int, help="Puerto del servicio (auto si omitido)")
    parser.add_argument("--service", help="Nombre del unit systemd")
    parser.add_argument("--mmproj", help="Ruta al mmproj .gguf (opcional)")
    parser.add_argument("--build", help="Ruta al build aislado llama-server (opcional)")
    parser.add_argument("--alias", help="Alias interno para llama-server --alias (opcional)")
    parser.add_argument("--template", help="Chat template: chatml, jinja, llama3, etc. (opcional)")
    parser.add_argument("--extra-args", help="Args extra para llama-server como JSON array (opcional)")
    parser.add_argument("--dry-run", action="store_true", help="Solo muestra lo que haría, no escribe")
    parser.add_argument("--create-service", action="store_true", help="Crear unit systemd en ~/.config/systemd/user/")

    args = parser.parse_args()

    if args.interactive:
        print("=== REGISTRO DE NUEVO MODELO ===\n")
        args.name = input("Nombre exacto (sin espacios, ej: qwen3-30b-uncensored): ").strip()
        args.file = input("Ruta al .gguf: ").strip()
        args.ctx = int(input("Contexto máximo (tokens, ej: 100000): ").strip())
        args.vram_mb = int(input("VRAM estimada (MB, ej: 18000): ").strip())
        unc = input("¿Uncensored? (true/false): ").strip().lower()
        args.uncensored = "true" if unc in ("true", "t", "yes", "y", "1", "si", "sí") else "false"
        args.score = int(input("Puntaje 0-100: ").strip())
        args.desc = input("Descripción para combo web (una línea): ").strip()
        args.service = input(f"Systemd unit name [{args.name}.service]: ").strip() or f"{args.name}.service"
        args.mmproj = input("Ruta mmproj .gguf (Enter para omitir): ").strip() or None
        args.build = input("Ruta build aislado llama-server (Enter para default): ").strip() or None
        args.template = input("Chat template (chatml/jinja/llama3, Enter para omitir): ").strip() or None
        extra = input("Extra args JSON array (Enter para omitir): ").strip()
        args.extra_args = extra if extra else None
        args.create_service = input("¿Crear unit systemd? (true/false) [true]: ").strip().lower() not in ("false", "f", "no", "n", "0")

    # Validaciones obligatorias
    required = ["name", "file", "ctx", "vram_mb", "uncensored", "score", "desc"]
    for field in required:
        if getattr(args, field) is None:
            parser.error(f"Falta campo obligatorio: --{field.replace('_', '-')}")

    # Validar valores
    if not (0 <= args.score <= 100):
        parser.error("--score debe estar entre 0 y 100")

    if args.uncensored.lower() not in ("true", "false"):
        parser.error("--uncensored debe ser 'true' o 'false'")
    args.uncensored = args.uncensored.lower() == "true"

    if args.ctx <= 0:
        parser.error("--ctx debe ser > 0")

    if args.vram_mb <= 0 or args.vram_mb > 24000:
        parser.error("--vram debe ser 1-24000 (RTX 3090 = 24GB)")

    # Heurística: VRAM mínima estimada por contexto (muy aproximada)
    min_vram_for_ctx = max(2000, args.ctx // 1000 * 150)  # ~150MB por 1K tokens de KV
    if args.vram_mb < min_vram_for_ctx:
        print(f"⚠️  ADVERTENCIA: VRAM {args.vram_mb}MB parece baja para ctx {args.ctx} (mín ~{min_vram_for_ctx}MB)")

    validate_gguf(args.file)
    validate_mmproj(args.mmproj)

    cfg = load_config()
    models = cfg.get("models", {})

    if args.name in models:
        parser.error(f"Modelo '{args.name}' ya existe en config.yaml")

    used_ports = get_used_ports(cfg)
    port = args.port or suggest_port(used_ports)
    if port in used_ports:
        parser.error(f"Puerto {port} ya en uso por otro modelo")

    if not args.service:
        args.service = f"{args.name}.service"

    # Construir entry
    model_entry = build_model_entry(args, port)

    # Mostrar resumen
    print("\n=== RESUMEN ===")
    print(f"Nombre:        {args.name}")
    print(f"Archivo:       {args.file}")
    print(f"Contexto:      {args.ctx:,} tokens")
    print(f"VRAM:          {args.vram_mb} MB")
    print(f"Uncensored:    {'SÍ' if args.uncensored else 'NO'}")
    print(f"Puntaje:       {args.score}/100")
    print(f"Descripción:   {args.desc}")
    print(f"Puerto:        {port}")
    health_endpoint = model_entry["health_endpoint"]
    allowlisted = health_allowlisted(port, health_endpoint)
    print(f"Health check:  127.0.0.1:{port}{health_endpoint} ({'allowlist OK' if allowlisted else 'se agrega a ALLOWED'})")
    print(f"Systemd unit:  {args.service}")
    print(f"mmproj:        {args.mmproj or '—'}")
    print(f"Build:         {args.build or 'sistema'}")
    print(f"Template:      {args.template or 'default'}")
    print(f"Crear service: {'SÍ' if args.create_service else 'NO'}")

    if args.dry_run:
        print("\n[DRY-RUN] No se escribe nada.")
        print("\n--- config.yaml entry ---")
        print(yaml.dump({args.name: model_entry}, sort_keys=False, allow_unicode=True))
        if not allowlisted:
            print(f"--- validation.py ALLOWED: se agregaría \"127.0.0.1:{port}{health_endpoint}\" ---")
        if args.create_service:
            print("--- systemd unit ---")
            print(build_systemd_unit(args, port, args.build))
        return 0

    # Confirmar
    if not args.interactive:
        confirm = input("\n¿Confirmar registro? (s/N): ").strip().lower()
        if confirm not in ("s", "si", "sí", "y", "yes"):
            print("Cancelado.")
            return 1

    # Allowlist del health check: sin esto el gateway no arranca con el modelo nuevo
    allowlist_added = ensure_health_allowlisted(port, health_endpoint)
    if allowlist_added:
        print(f"✅ Allowlist actualizada en {VALIDATION_PATH}: 127.0.0.1:{port}{health_endpoint}")

    # Agregar a config.yaml
    models[args.name] = model_entry
    cfg["models"] = models

    # Agregar descripción
    if "descriptions" not in cfg:
        cfg["descriptions"] = {}
    cfg["descriptions"][args.name] = args.desc

    # Guardar
    save_config(cfg)
    print(f"\n✅ config.yaml actualizado: {args.name} agregado.")

    # Crear systemd unit
    if args.create_service:
        SYSTEMD_DIR.mkdir(parents=True, exist_ok=True)
        unit_path = SYSTEMD_DIR / args.service
        unit_content = build_systemd_unit(args, port, args.build)
        unit_path.write_text(unit_content)
        print(f"✅ Systemd unit creado: {unit_path}")
        print("   Recargá con: systemctl --user daemon-reload")

    # Recordar reiniciar web
    print("\n📋 Próximos pasos:")
    print("   1. systemctl --user daemon-reload")
    print("   2. systemctl --user start " + args.service)
    print("   3. systemctl --user restart model-router-web.service")
    print("   4. Verificar en http://127.0.0.1:5000/api/models")

    return 0


if __name__ == "__main__":
    sys.exit(main())