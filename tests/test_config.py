import json
from pathlib import Path

import yaml

BASE = Path(__file__).resolve().parents[1]


def test_docker_and_kubernetes_configuration():
    compose = yaml.safe_load((BASE / "docker-compose.yml").read_text())
    assert set(compose["services"]) == {"xapp", "prometheus", "grafana", "web"}
    assert compose["services"]["web"]["environment"]["XAPP_INTERNAL_URL"] == "http://xapp:8000"
    grafana = compose["services"]["grafana"]
    assert "ports" not in grafana
    assert grafana["environment"]["GF_SECURITY_ALLOW_EMBEDDING"] == "true"
    assert grafana["environment"]["GF_SERVER_SERVE_FROM_SUB_PATH"] == "true"
    assert compose["services"]["web"]["environment"]["GRAFANA_INTERNAL_URL"].endswith("/grafana")
    assert grafana["environment"]["GF_DASHBOARDS_MIN_REFRESH_INTERVAL"] == "1s"
    docs = [doc for path in (BASE / "k8s").glob("*.yaml")
            for doc in yaml.safe_load_all(path.read_text()) if doc]
    assert {doc["metadata"]["name"] for doc in docs if doc["kind"] == "Deployment"} == {
        "xapp", "prometheus", "grafana", "web"}
    assert {doc["metadata"]["name"] for doc in docs if doc["kind"] == "Service"} == {
        "xapp", "prometheus", "grafana", "web"}
    for doc in docs:
        assert doc["apiVersion"] and doc["kind"]


def test_grafana_dashboard_and_prometheus():
    path = BASE / "monitoring/grafana/dashboards/openran-5g.json"
    dashboard = json.loads(path.read_text())
    assert dashboard["uid"] == "openran-5g" and dashboard["refresh"] == "1s"
    assert len(dashboard["panels"]) == 2
    topology, history = dashboard["panels"]
    assert topology["type"] == "canvas"
    assert "content" not in topology["options"]
    assert not (BASE / "web/templates/topology.html").exists()
    assert "GF_PANELS_DISABLE_SANITIZE_HTML" not in yaml.safe_load(
        (BASE / "docker-compose.yml").read_text()
    )["services"]["grafana"]["environment"]
    elements = topology["options"]["root"]["elements"]
    boxes = [element for element in elements if element["type"] == "rectangle"]
    assert [box["name"] for box in boxes] == [f"Cellule {letter}" for letter in "ABCD"]
    links = [link for box in boxes for link in box["connections"]]
    assert len(links) == 6
    queries = {query["legendFormat"]: query for query in topology["targets"]}
    for link in links:
        field = link["direction"]["field"]
        assert field in queries and queries[field]["instant"]
        assert "handover_canvas_flow_users" in queries[field]["expr"]
        assert "handover_canvas_flow_timestamp_seconds" in queries[field]["expr"]
        assert link["lineStyle"] == "dashed" and link["animate"] is True
        assert link["color"]["field"] == field
    assert len(queries) == 14
    assert history["type"] == "timeseries"
    assert history["fieldConfig"]["defaults"]["thresholds"]["steps"][1]["value"] == 90
    configs = list(yaml.safe_load_all((BASE / "k8s/grafana-configmaps.yaml").read_text()))
    embedded = next(doc for doc in configs if doc["metadata"]["name"] == "grafana-dashboards")
    assert json.loads(embedded["data"]["openran-5g.json"]) == dashboard
    prom = yaml.safe_load((BASE / "monitoring/prometheus.yml").read_text())
    assert prom["global"]["scrape_interval"] == "1s"
    assert prom["scrape_configs"][0]["static_configs"][0]["targets"] == ["xapp:8000"]


def test_dashboard_compact_layout_and_line_graph():
    path = BASE / "monitoring/grafana/dashboards/openran-5g.json"
    dashboard = json.loads(path.read_text())
    topology, history = dashboard["panels"]
    assert topology["gridPos"]["h"] == 13
    assert history["gridPos"]["y"] == topology["gridPos"]["h"]
    style = history["fieldConfig"]["defaults"]["custom"]
    assert style["lineInterpolation"] == "linear"
    assert style["showPoints"] == "always" and style["pointSize"] == 5
    assert dashboard["time"]["from"] == "now-25s"
    assert history["targets"][0]["interval"] == "2s"
    assert "from=now-25s" in (BASE / "web/app.py").read_text()


def test_no_csv_dependency_in_delivery():
    assert not (BASE / "data").exists()
    assert not (BASE / "xapp/dataset.py").exists()
    compose = yaml.safe_load((BASE / "docker-compose.yml").read_text())
    assert "DATASET_PATH" not in compose["services"]["xapp"]["environment"]
    assert "COPY data/" not in (BASE / "Dockerfile").read_text()
    assert all(service["image"] == "openran-xapp:v8"
               for name, service in compose["services"].items() if name in {"web", "xapp"})


def test_cd_uses_trusted_successful_ci_run():
    ci = yaml.safe_load((BASE / ".github/workflows/ci.yml").read_text())
    cd = yaml.safe_load((BASE / ".github/workflows/cd.yml").read_text())
    # PyYAML uses YAML 1.1's boolean interpretation of the unquoted key "on".
    trigger = cd.get("on", cd.get(True))["workflow_run"]
    assert trigger["workflows"] == [ci["name"]]
    assert trigger["types"] == ["completed"] and trigger["branches"] == ["main"]
    gate = cd["jobs"]["publish-image"]["if"]
    assert "conclusion == 'success'" in gate and "event == 'push'" in gate
    assert "head_repository.full_name == github.repository" in gate
    assert cd["permissions"] == {"contents": "read", "packages": "write"}
    content = (BASE / ".github/workflows/cd.yml").read_text()
    assert "github.event.workflow_run.head_sha" in content
    assert "docker push" in content and "ghcr.io" in content
