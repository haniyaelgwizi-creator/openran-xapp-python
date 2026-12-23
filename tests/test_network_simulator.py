import random

from xapp.network_simulator import NetworkSimulator, generer_trafic, safe_capacity


def test_get_kpis():
    cells = NetworkSimulator().get_kpis()
    assert len(cells) == 4
    assert [c.users for c in cells] == [26, 10, 38, 48]


def test_successful_handover():
    simulator = NetworkSimulator()
    _, target, _, source = simulator.get_kpis()
    assert simulator.handover(source, target, 10)
    assert source.users == 38
    assert target.users == 20


def test_failed_handover_targets_cannot_be_congested():
    simulator = NetworkSimulator()
    _, _, target, source = simulator.get_kpis()
    assert not simulator.handover(source, target, 10)
    assert source.users == 48 and target.users == 38


def test_noncongested_source_cannot_transfer():
    simulator = NetworkSimulator()
    source, target, _, _ = simulator.get_kpis()
    assert not simulator.handover(source, target, 10)
    source.users = 45
    assert not simulator.handover(source, target, 10)


def test_destination_can_reach_but_not_exceed_90_percent():
    simulator = NetworkSimulator()
    _, target, _, source = simulator.get_kpis()
    target.users = 40
    assert safe_capacity(50) == 45
    assert not simulator.handover(source, target, 6)
    assert simulator.handover(source, target, 5)
    assert target.users == 45


def test_handover_must_not_empty_a_cell():
    simulator = NetworkSimulator()
    _, target, _, source = simulator.get_kpis()
    source.users = 48
    target.users = 5
    assert not simulator.handover(source, target, 44)
    assert source.users == 48 and target.users == 5


def test_generated_traffic_respects_bounds():
    rng = random.Random(42)
    for users in range(5, 51):
        for _ in range(20):
            assert 5 <= generer_trafic(users, 50, rng) <= 50
            assert 46 <= generer_trafic(users, 50, rng, pic=True) <= 50
