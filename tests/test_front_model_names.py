"""The front must never hardcode a model id the registry no longer knows."""

import re
from pathlib import Path

from src.registry.registry import Registry

ROOT = Path(__file__).resolve().parents[1]
RETIRED_NAMES = ("vision-qwen3-27b-abliterated",)


def _registry_names():
    return set(Registry(str(ROOT / "config.yaml")).load().models)


def _front_hardcoded_ids():
    """Ids the JS can send to /api/switch or /jobs as a model name."""
    html = (ROOT / "web/templates/index.html").read_text()
    job_model = re.search(r"var JOB_MODEL\s*=\s*\{([^}]*)\}", html).group(1)
    order = re.search(r"var order = \[([^\]]*)\]", html).group(1)
    comparisons = re.findall(r"(?:m\.name|name)\s*===\s*'([^']+)'", html)
    return (
        set(re.findall(r"'([^']+)'", job_model))
        | set(re.findall(r"'([^']+)'", order))
        | set(comparisons)
    )


def test_front_only_names_models_in_the_registry():
    """A stale id in JOB_MODEL/order/role branches is invisible until clicked."""
    unknown = _front_hardcoded_ids() - _registry_names()
    assert not unknown, f"front hardcodes models absent from config.yaml: {sorted(unknown)}"


def test_retired_model_names_are_gone_from_runtime_surfaces():
    """Switching to a retired id returns `unknown model: ...` (HTTP 400/404)."""
    paths = [
        ROOT / "config.yaml",
        ROOT / "src/gateway/detector.py",
        ROOT / "web/app.py",
        ROOT / "web/templates/index.html",
    ]
    for path in paths:
        text = path.read_text()
        for retired in RETIRED_NAMES:
            assert retired not in text, f"{path.name} still exposes retired model {retired!r}"
