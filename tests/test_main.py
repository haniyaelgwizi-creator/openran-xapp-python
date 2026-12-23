from xapp.main import main


def test_main_execution(capsys):
    result = main()
    captured = capsys.readouterr()
    assert "HANDOVER" in captured.out
    assert "Handover réussi" in captured.out
    assert "cell-4 : 76.0 %" in captured.out
    assert "cell-2 : 40.0 %" in captured.out
    states = {c["cell_id"]: c for c in result}
    assert states["cell-4"]["outgoing"] == 10
    assert states["cell-2"]["incoming"] == 10
