"""Generate the provisioned Grafana Canvas and mirror it into the K8s ConfigMap."""
import json
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = ROOT / "monitoring/grafana/dashboards/openran-5g.json"
CONFIGMAP = ROOT / "k8s/grafana-configmaps.yaml"
DS = {"type": "prometheus", "uid": "openran-prometheus"}
CELLS = "ABCD"
GREEN, BLUE, ORANGE, RED = "#4ADE80", "#60A5FA", "#FBBF24", "#F2495C"
FLOW = "#2DD4BF"
HIDDEN = "rgba(0,0,0,0)"


def thresholds(steps):
    return {"mode": "absolute", "steps": [
        {"value": value, "color": color} for value, color in steps
    ]}


def fixed_text(value):
    return {"mode": "fixed", "fixed": value}


def field_text(name):
    return {"mode": "field", "field": name, "fixed": ""}


def element(name, kind, left, width, top, height, text, size=16, color=None, **kwargs):
    # Horizontal scaling preserves the four-column layout at different widths.
    return {
        "name": name, "type": kind,
        "constraint": {"horizontal": "scale", "vertical": "top"},
        "placement": {"left": left, "right": 100 - left - width,
                      "top": top, "height": height},
        "config": {"text": text, "align": "center", "valign": "middle",
                   "size": size, "color": color or {"fixed": "#E2E8F0"}},
        **kwargs,
    }


def flow_expr(a, b):
    labels = f'{{cell_a="cell-{a + 1}",cell_b="cell-{b + 1}"}}'
    return (f"handover_canvas_flow_users{labels} * "
            f"((time() - handover_canvas_flow_timestamp_seconds{labels}) < bool 5)")


def canvas_panel():
    targets, overrides, elements, boxes = [], [], [], []

    def query(name, expr, properties):
        targets.append({
            "refId": chr(ord("A") + len(targets)),
            "datasource": DS, "editorMode": "code", "expr": expr,
            "legendFormat": name, "instant": True, "range": False,
            "format": "time_series",
        })
        overrides.append({
            "matcher": {"id": "byName", "options": name},
            "properties": [{"id": key, "value": value} for key, value in properties.items()],
        })

    for i, letter in enumerate(CELLS):
        left, top, width = 2 + 24.2 * i, 8 + 4 * i, 23
        load, users = f"{letter} charge", f"{letter} UE"
        selector = f'{{cell_id="cell-{i + 1}"}}'
        query(load, "cell_load_percent" + selector, {
            "unit": "percent", "thresholds": thresholds([
                (None, GREEN), (30, BLUE), (60, ORANGE), (90.000001, RED)
            ]),
        })
        query(users, "cell_users" + selector, {"unit": "suffix: / 50 UE"})
        box = element(
            f"Cellule {letter}", "rectangle", left, width, top, 116,
            fixed_text(""), background={"color": {"fixed": "#20242C"}},
            border={"color": {"field": load, "fixed": "#64748B"}, "width": 2, "radius": 8},
            connections=[],
        )
        boxes.append(box)
        elements.extend([
            box,
            element(f"Titre {letter}", "text", left, width, top + 5, 29,
                    fixed_text(f"Cellule {letter}"), 19),
            element(f"Charge {letter}", "metric-value", left, width, top + 34, 53,
                    field_text(load), 36, {"field": load, "fixed": "#E2E8F0"}),
            element(f"Utilisateurs {letter}", "metric-value", left, width, top + 88, 25,
                    field_text(users), 15),
        ])

    # Route all six possible links beneath the horizontal row. Unequal card
    # heights in screen coordinates avoid a zero Y delta in vertex interpolation.
    for index, (a, b) in enumerate(combinations(range(4), 2)):
        name = f"Flux {CELLS[a]}-{CELLS[b]}"
        query(name, flow_expr(a, b), {
            "unit": "none", "thresholds": thresholds([
                (None, FLOW), (0, HIDDEN), (0.5, FLOW)
            ]),
            "mappings": [{
                "type": "value", "options": {
                    str(n): {"text": (
                        f"{CELLS[a]} → {CELLS[b]} · {n} UE" if n > 0
                        else f"{CELLS[b]} → {CELLS[a]} · {-n} UE" if n < 0
                        else " "
                    ), "color": FLOW if n else HIDDEN, "index": n + 10}
                    for n in range(-10, 11)
                },
            }],
        })
        lane = 148 + 15 * index
        source_y = boxes[a]["placement"]["top"] + 116
        target_y = boxes[b]["placement"]["top"] + 116
        ratio = target_y - source_y
        boxes[a]["connections"].append({
            "targetName": f"Cellule {CELLS[b]}", "path": "straight",
            "source": {"x": 0, "y": -1}, "target": {"x": 0, "y": -1},
            "vertices": [
                {"x": 0, "y": (lane - source_y) / ratio},
                {"x": 1, "y": (lane - source_y) / ratio},
            ],
            "color": {"field": name, "fixed": HIDDEN},
            "size": {"fixed": 3, "min": 1, "max": 10},
            "radius": {"fixed": 6, "min": 0, "max": 200},
            "direction": {"mode": "field", "field": name, "fixed": "none"},
            "lineStyle": "dashed", "animate": True,
        })
        # The signed amount is rendered by native Grafana value mappings.
        elements.append(element(
            f"UE {name}", "metric-value", (index % 3) * 32 + 2, 32,
            246 + (index // 3) * 22, 22, field_text(name), 15,
            {"field": name, "fixed": HIDDEN},
        ))

    elements.append(element(
        "Légende", "text", 2, 96, 298, 22,
        fixed_text("Vert : faible  ·  Bleu : normale  ·  Jaune : élevée  ·  Rouge : > 90 %"),
        14,
    ))
    elements.append(element(
        "Cadence", "text", 2, 96, 320, 22,
        fixed_text("Trafic : 5 s  •  Affichage : 1 s  •  Flèches : derniers handovers (5 s)"),
        13, {"fixed": "#94A3B8"},
    ))
    return {
        "id": 1, "type": "canvas", "pluginVersion": "12.3.1",
        "title": "Charge des cellules et handovers",
        "datasource": DS,
        "gridPos": {"x": 0, "y": 0, "w": 24, "h": 13},
        "targets": targets,
        "fieldConfig": {"defaults": {"decimals": 0, "color": {"mode": "thresholds"},
                                     "thresholds": thresholds([(None, BLUE)])},
                        "overrides": overrides},
        "options": {"inlineEditing": False, "showAdvancedTypes": False,
                    "panZoom": False, "infinitePan": False,
                    "root": {"name": "Element", "type": "frame", "elements": elements}},
    }


def main():
    dashboard = json.loads(DASHBOARD.read_text(encoding="utf-8"))
    dashboard.update(version=8, refresh="1s",
                     description="Open RAN : Canvas et historique natifs Grafana, données Prometheus.")
    dashboard["timepicker"]["refresh_intervals"] = ["1s", "5s", "10s", "30s", "1m"]
    dashboard["panels"][0] = canvas_panel()
    dashboard["panels"][1]["gridPos"]["y"] = dashboard["panels"][0]["gridPos"]["h"]
    content = json.dumps(dashboard, ensure_ascii=False, indent=2) + "\n"
    DASHBOARD.write_text(content, encoding="utf-8")
    old = CONFIGMAP.read_text(encoding="utf-8")
    header = old.split("  openran-5g.json: |\n", 1)[0] + "  openran-5g.json: |\n"
    CONFIGMAP.write_text(header + "".join("    " + line + "\n" for line in content.splitlines()),
                         encoding="utf-8")


if __name__ == "__main__":
    main()
