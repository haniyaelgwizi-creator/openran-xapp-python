"""End-to-end test of the running stack; only Python's standard library required."""
import json
import os
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

PORTS = {
    "WEB_PORT": "8080", "PROMETHEUS_PORT": "9090", "METRICS_PORT": "8000",
}
env_file = Path(__file__).resolve().parents[1] / ".env"
if env_file.exists():
    for line in env_file.read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() in PORTS:
            PORTS[key.strip()] = value.strip().strip('"').strip("'")
PORTS.update({key: os.environ.get(key, value) for key, value in PORTS.items()})


def request(port, path):
    with urlopen(f"http://localhost:{PORTS[port]}{path}", timeout=3) as response:
        return response.read().decode()


def prom(query):
    body = json.loads(request("PROMETHEUS_PORT", "/api/v1/query?" + urlencode({"query": query})))
    return body["data"]["result"]


def check_ready():
    assert json.loads(request("WEB_PORT", "/health"))["status"] == "ok"
    assert json.loads(request("WEB_PORT", "/api/grafana"))["ready"]
    dashboard = json.loads(request("WEB_PORT", "/grafana/api/dashboards/uid/openran-5g"))["dashboard"]
    assert dashboard["refresh"] == "1s"
    assert [panel["type"] for panel in dashboard["panels"]] == ["canvas", "timeseries"]
    assert len(prom("handover_canvas_flow_users")) == 6
    dashboard_html = request("WEB_PORT", "/grafana/d/openran-5g/open-ran-5g?kiosk")
    assert "grafana" in dashboard_html.lower()
    assert "grafana-frame" in request("WEB_PORT", "/")
    assert any(float(s["value"][1]) == 1 for s in prom('up{job="xapp"}'))
    assert len(json.loads(request("WEB_PORT", "/api/state"))["cells"]) == 4


def wait_for_ready():
    deadline = time.monotonic() + 180
    while True:
        try:
            check_ready()
            return
        except (OSError, ValueError, KeyError, AssertionError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(2)


def main():
    wait_for_ready()
    print("Flask, Prometheus et Grafana prêts.")
    deadline = time.monotonic() + 60
    active = None
    verified = False
    steps = set()
    while time.monotonic() < deadline:
        state = json.loads(request("WEB_PORT", "/api/state"))
        steps.add(state["step"])
        assert state["elapsed_s"] == 5 * state["step"]
        cells = {cell["cell_id"]: cell for cell in state["cells"]}
        assert all(5 <= cell["users"] <= cell["capacity"] for cell in cells.values())
        assert state["total_users"] == sum(cell["users"] for cell in cells.values())
        if event := state["transfer"]:
            assert cells[event["source"]]["load"] > 90
            assert cells[event["target"]]["load"] <= 90
            assert cells[event["source"]]["users"] - event["users"] >= 5
            eligible = [cell for cid, cell in cells.items()
                        if cid != event["source"] and (cell["users"] + 1) * 100 / cell["capacity"] <= 90]
            assert cells[event["target"]]["load"] == min(cell["load"] for cell in eligible)
            assert (cells[event["target"]]["users"] + event["users"]) * 100 / cells[event["target"]]["capacity"] <= 90
            active = state
        elif active and state["step"] == active["step"]:
            assert state["total_users"] == active["total_users"]
            if state["total_users"] <= sum(cell["capacity"] * 90 // 100 for cell in cells.values()):
                assert all(cell["load"] <= 90 for cell in cells.values())
            print("Handover vérifié :", active["transfer"])
            sample = prom("handover_canvas_flow_users")
            source, target = active["transfer"]["source"], active["transfer"]["target"]
            a, b = sorted((source, target))
            expected = active["transfer"]["users"] * (1 if source == a else -1)
            # A Prometheus scrape can trail the xApp API by up to a second.
            if any(item["metric"].get("cell_a") == a
                   and item["metric"].get("cell_b") == b
                   and float(item["value"][1]) == expected for item in sample):
                verified = True
        if verified and len(steps) >= 2:
            break
        time.sleep(.25)
    assert verified, "Aucun handover complet observé."
    assert len(steps) >= 2, "La simulation n'avance pas."
    print("OK : pipeline et variation toutes les 5 secondes vérifiés.")


if __name__ == "__main__":
    main()
