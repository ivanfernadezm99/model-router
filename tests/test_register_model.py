import importlib.util
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_harness():
    spec = importlib.util.spec_from_file_location(
        "register_model", ROOT / "scripts" / "register_model.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_every_configured_model_health_is_allowlisted():
    """A model in config.yaml whose health endpoint is not allowlisted crashes the gateway."""
    from src.common.validation import validate_health

    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    for name, spec in (cfg.get("models") or {}).items():
        endpoint = spec.get("health_endpoint")
        if endpoint:
            validate_health(endpoint, int(spec["port"]))


def test_harness_adds_missing_health_to_allowlist(tmp_path):
    harness = load_harness()
    validation = tmp_path / "validation.py"
    validation.write_text('ALLOWED = {"127.0.0.1:8082/health"}\n')

    changed = harness.ensure_health_allowlisted(8099, "/health", validation)

    assert changed is True
    text = validation.read_text()
    assert '"127.0.0.1:8099/health"' in text
    # the existing entries stay untouched
    assert '"127.0.0.1:8082/health"' in text
    # idempotent: a second call is a no-op
    assert harness.ensure_health_allowlisted(8099, "/health", validation) is False
    assert validation.read_text() == text


def test_harness_health_allowlist_supports_custom_endpoint(tmp_path):
    harness = load_harness()
    validation = tmp_path / "validation.py"
    validation.write_text('ALLOWED = {"127.0.0.1:8082/health"}\n')

    assert harness.ensure_health_allowlisted(8088, "/system_stats", validation) is True
    assert '"127.0.0.1:8088/system_stats"' in validation.read_text()
