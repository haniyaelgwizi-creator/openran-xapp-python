from xapp.ric_interface import RICInterface


def test_receive_kpis():
    assert len(RICInterface().receive_kpis()) == 4


def test_send_decision_success():
    ric = RICInterface()
    _, target, _, source = ric.receive_kpis()
    assert ric.send_decision(source, target, 10)
    assert source.users == 38 and target.users == 20


def test_send_decision_failure():
    ric = RICInterface()
    _, target, _, source = ric.receive_kpis()
    assert not ric.send_decision(source, target, 45)
    assert source.users == 48 and target.users == 10
