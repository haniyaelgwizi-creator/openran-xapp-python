import requests

from web.app import DASHBOARD_UID, app
from xapp.http_api import create_api
from xapp.main import main
from xapp.state import StateStore


def test_api_state_health_and_metrics():
    state = StateStore()
    with create_api(state).test_client() as client:
        assert client.get("/api/state").status_code == 503
        assert client.get("/health").json == {"status": "ok"}
        main(state=state)
        response = client.get("/api/state")
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        assert len(response.json["cells"]) == 4
        assert response.json["cells"][0]["users"] == 26
        metrics = client.get("/metrics")
        assert b'cell_users{cell_id="cell-1"} 26.0' in metrics.data


def test_frontend_is_simple_and_reads_actual_state(monkeypatch):
    state = StateStore()
    main(state=state)

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return state.read()

    monkeypatch.setattr("web.app.requests.get", lambda *args, **kwargs: Response())
    with app.test_client() as client:
        html = client.get("/").get_data(as_text=True)
        assert '<iframe id="grafana-frame"' in html
        assert "/grafana/d/openran-5g/" in html
        assert "kiosk" in html
        assert client.get("/topology").status_code == 404
        assert "refresh=1s" in html
        response = client.get("/api/state")
        assert response.status_code == 200
        assert response.json["cells"] == state.read()["cells"]
        assert response.headers["Cache-Control"] == "no-store"


def test_api_unavailable_does_not_fake_values(monkeypatch):
    def fail(*args, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr("web.app.requests.get", fail)
    with app.test_client() as client:
        response = client.get("/api/state")
        assert response.status_code == 503
        assert response.json == {"status": "unavailable"}


def test_grafana_readiness(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"dashboard": {"uid": DASHBOARD_UID}}

    monkeypatch.setattr("web.app.requests.get", lambda *args, **kwargs: Response())
    with app.test_client() as client:
        assert client.get("/api/grafana").json == {"ready": True}


def test_grafana_proxy_routes_and_preserves_query(monkeypatch):
    class Response:
        content = b'{"results":{}}'
        status_code = 200
        def __init__(self):
            self.headers = {
                "Content-Type": "application/json",
                "Content-Encoding": "gzip"
            }

    calls = []

    def mocked(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return Response()

    monkeypatch.setattr("web.app.requests.request", mocked)
    with app.test_client() as client:
        response = client.get("/grafana/d/openran-5g/open-ran-5g?kiosk&refresh=5s")
        assert response.status_code == 200
        assert response.json == {"results": {}}
        assert calls[0][1].endswith("/grafana/d/openran-5g/open-ran-5g")
        assert calls[0][2]["params"] == {"kiosk": [""], "refresh": ["5s"]}
        assert "Content-Encoding" not in response.headers
        assert client.post("/grafana/api/ds/query", json={"queries": []}).status_code == 200
        assert calls[1][2]["data"]
        assert client.post("/grafana/api/dashboards/db", json={}).status_code == 403
        assert client.get("/grafana/../api/state").status_code == 400


def test_proxy_reports_unavailable(monkeypatch):
    def fail(*args, **kwargs):
        raise requests.ConnectionError("grafana offline")

    monkeypatch.setattr("web.app.requests.request", fail)
    with app.test_client() as client:
        assert client.get("/grafana/api/health").status_code == 502
