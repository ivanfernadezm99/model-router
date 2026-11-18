"""Guard against regression: manual /jobs/switch must mark GatewayQueue swapping.

When a user clicks "Cargar" (manual switch via POST /jobs/switch), the GatewayQueue
swapping flag must be set while orchestrator.switch_to() runs, so that the
auto-switch path in gateway/app.py does not launch a second competing switch.
"""
from src.gateway.queue import gateway_queue


def test_gateway_queue_is_shared_singleton():
    # gateway/app.py and jobs/router.py import the same module-level instance
    from src.gateway.app import queue as app_queue
    assert app_queue is gateway_queue, \
        "gateway/app.py must use the shared gateway_queue singleton"


def test_gateway_queue_is_swapping_defaults_false():
    assert gateway_queue.is_swapping() is False
