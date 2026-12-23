from prometheus_client import REGISTRY

from xapp import metrics as m
from xapp.main import main


def sample(name, a, b):
    return REGISTRY.get_sample_value(name, {"cell_a": a, "cell_b": b})


def test_canvas_has_all_six_links_and_signed_direction():
    m.init_canvas_links()
    a, b = "cell-1", "cell-4"
    assert len(m.CANVAS_LINK_USERS.collect()[0].samples) == 6
    assert sample("handover_canvas_flow_users", a, b) == 0
    m.record_canvas_handover(a, b, 8, 1234)
    assert sample("handover_canvas_flow_users", a, b) == 8
    assert sample("handover_canvas_flow_timestamp_seconds", a, b) == 1234
    m.record_canvas_handover(b, a, 5, 1235)
    assert sample("handover_canvas_flow_users", a, b) == -5
    assert sample("handover_canvas_flow_timestamp_seconds", a, b) == 1235


def test_canvas_metrics_are_recorded_only_after_successful_handover():
    m.init_canvas_links()
    main()
    assert sample("handover_canvas_flow_users", "cell-2", "cell-4") == -10
    assert sample("handover_canvas_flow_timestamp_seconds", "cell-2", "cell-4") > 0
    assert sample("handover_canvas_flow_users", "cell-1", "cell-3") == 0
