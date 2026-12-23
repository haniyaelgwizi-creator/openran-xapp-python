from prometheus_client import REGISTRY

from xapp.config import ANIMATION_WINDOW_SECONDS, INTERVAL_SECONDS, MIN_USERS
from xapp.decision_engine import DecisionEngine, Handover
from xapp.main import main
from xapp.network_simulator import NetworkSimulator, safe_capacity
from xapp.ric_interface import RICInterface
from xapp.state import StateStore

INITIAL = (26, 10, 38, 48)
SETTLED = (26, 20, 38, 38)
FIRST_EVENT = Handover("cell-4", "cell-2", 10)


def test_traffic_is_applied_to_current_state(monkeypatch):
    simulator = NetworkSimulator(seed=42)
    cells = simulator.get_kpis()
    assert simulator.handover(cells[3], cells[1], 10)
    assert tuple(c.users for c in cells) == SETTLED
    seen = []

    def unchanged(users, capacity, rng, pic=False):
        seen.append(users)
        return users

    monkeypatch.setattr("xapp.network_simulator.generer_trafic", unchanged)
    simulator.advance()
    assert tuple(seen) == SETTLED
    assert tuple(c.users for c in cells) == SETTLED
    assert simulator.time_s == INTERVAL_SECONDS
    assert simulator.traffic_delta == dict.fromkeys((c.cell_id for c in cells), 0)


def test_seeded_streams_reproduce_but_do_not_repeat_a_csv():
    first, second = NetworkSimulator(seed=42), NetworkSimulator(seed=42)
    stream = []
    for step in range(1, 31):
        first.advance()
        second.advance()
        values = tuple(c.users for c in first.cells)
        assert values == tuple(c.users for c in second.cells)
        assert first.time_s == step * INTERVAL_SECONDS
        stream.append(values)
    assert len(set(stream)) >= 20
    assert stream[:5] != stream[5:10]


def test_every_step_conserves_users_and_reports_external_delta():
    ric = RICInterface(seed=42)
    sim = ric.simulator
    transfers = 0
    for tick in range(120):
        inputs = {c.cell_id: c.users for c in sim.cells}
        result = main(ric)
        assert sum(c["before_users"] for c in result) == sum(c["after_users"] for c in result)
        assert sum(c["incoming"] for c in result) == sum(c["outgoing"] for c in result)
        transfers += sum(c["outgoing"] for c in result)
        for cell in result:
            cid = cell["cell_id"]
            assert MIN_USERS <= cell["after_users"] <= 50
            assert cell["after_users"] == cell["before_users"] + cell["incoming"] - cell["outgoing"]
            if sum(inputs.values()) <= 4 * safe_capacity(50):
                assert cell["after_users"] <= safe_capacity(50)
            labels = {"cell_id": cid}
            assert REGISTRY.get_sample_value("cell_users", labels) == cell["after_users"]
            assert REGISTRY.get_sample_value("cell_users_before", labels) == inputs[cid]
            assert REGISTRY.get_sample_value("cell_traffic_delta_users", labels) == sim.traffic_delta[cid]
        previous = {c.cell_id: c.users for c in sim.cells}
        ric.advance()
        assert sim.time_s == (tick + 1) * INTERVAL_SECONDS
        assert {
            c.cell_id: c.users - previous[c.cell_id] for c in sim.cells
        } == sim.traffic_delta
    assert transfers > 0


def test_hotspot_occurs_at_least_every_three_ticks():
    ric = RICInterface(seed=42)
    sim = ric.simulator
    for step in range(1, 25):
        main(ric)
        ric.advance()
        if step % 3 == 0:
            assert any(c.get_load() > 90 for c in sim.cells)


def test_engine_chooses_least_loaded_target():
    cells = NetworkSimulator().get_kpis()
    assert DecisionEngine().plan(cells) == [FIRST_EVENT]
    assert tuple(cell.users for cell in cells) == INITIAL


def test_full_cell_reduced_to_at_most_90_percent():
    cells = NetworkSimulator().get_kpis()
    cells[3].users = 50
    plan = DecisionEngine().plan(cells)
    assert sum(event.users for event in plan if event.source == "cell-4") >= 5
    assert all(event.source == "cell-4" for event in plan)


def test_no_transfer_if_all_cells_full():
    cells = NetworkSimulator().get_kpis()
    for cell in cells:
        cell.users = 50
    assert DecisionEngine().plan(cells) == []


def test_real_transfer_state_is_published_then_cleared():
    ric = RICInterface()
    state = StateStore()
    observed = []
    main(ric, state=state, animate=True, sleep=lambda seconds: observed.append((seconds, state.read())))
    delay, active = observed[0]
    assert delay == ANIMATION_WINDOW_SECONDS
    assert active["threshold"] == 90
    assert active["transfer"] == {"source": "cell-4", "target": "cell-2", "users": 10}
    assert tuple(c["users"] for c in active["cells"]) == INITIAL
    settled = state.read()
    assert settled["transfer"] is None
    assert tuple(c["users"] for c in settled["cells"]) == SETTLED
    assert settled["total_users"] == active["total_users"]
    assert settled["revision"] > active["revision"]


def test_noncongested_tick_has_no_arrow():
    ric = RICInterface()
    state = StateStore()
    main(ric)
    assert tuple(c.users for c in ric.receive_kpis()) == SETTLED
    result = main(ric, state=state)
    assert sum(c["outgoing"] for c in result) == 0
    assert state.read()["transfer"] is None


def test_last_handover_metrics_are_correct():
    main(RICInterface())
    labels = {"source_cell": "cell-4", "target_cell": "cell-2"}
    assert REGISTRY.get_sample_value("last_handover_users", labels) == 10
    assert REGISTRY.get_sample_value("last_handover_source_before_percent") == 96
    assert REGISTRY.get_sample_value("last_handover_source_after_percent") == 76
    assert REGISTRY.get_sample_value("last_handover_target_before_percent") == 20
    assert REGISTRY.get_sample_value("last_handover_target_after_percent") == 40
