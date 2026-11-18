"""Guard against regression of the double-switch race condition.

When a model switch completes, the frontend must synchronize the dropdown
(activeSel) with the newly loaded model BEFORE re-enabling the "Cargar" button.
Otherwise a second click fires a switch to the stale model still shown.

See: web/templates/index.html :: pollSwitchStatus()
"""
import re
from pathlib import Path


def test_poll_switch_status_syncs_dropdown_before_reenabling_button():
    p = Path(__file__).resolve().parent.parent / "web" / "templates" / "index.html"
    src = p.read_text()

    # Locate the pollSwitchStatus function body
    start = src.index("async function pollSwitchStatus()")
    end = src.index("function startSwitchPolling", start)
    body = src[start:end]

    # The sync of activeSel must happen
    assert "activeSel.value = d.model" in body, \
        "activeSel.value must be synced to d.model after a successful switch"

    # loadModels() must be awaited (so the dropdown refreshes before re-enabling)
    assert "await loadModels()" in body, \
        "loadModels() must be awaited so the dropdown refreshes before the button is re-enabled"

    # The sync + await must come before re-enabling the button
    sync_idx = body.index("activeSel.value = d.model")
    await_idx = body.index("await loadModels()")
    btn_idx = body.index("loadBtn.disabled = false")
    assert sync_idx < btn_idx, "activeSel sync must happen before re-enabling the button"
    assert await_idx < btn_idx, "await loadModels() must happen before re-enabling the button"

    # The sync must be guarded to active/already_active only (not failed)
    guard_idx = body.rfind("if (st === 'active' || st === 'already_active')", 0, sync_idx)
    assert guard_idx != -1, "activeSel sync must be guarded to active/already_active"
    assert guard_idx < sync_idx, "guard must precede the sync"
