import logging
import os
from urllib.parse import quote

import requests
from flask import Flask, Response, jsonify, render_template, request

app = Flask(__name__)
DASHBOARD_UID = "openran-5g"
DASHBOARD_URL = f"/grafana/d/{DASHBOARD_UID}/open-ran-5g?kiosk&theme=dark&refresh=1s&from=now-25s&to=now"
XAPP_URL = os.getenv("XAPP_INTERNAL_URL", "http://127.0.0.1:8000").rstrip("/")
GRAFANA_URL = os.getenv("GRAFANA_INTERNAL_URL", "http://localhost:3000/grafana").rstrip("/")

HOP_HEADERS = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailer", "transfer-encoding", "upgrade", "content-length",
    "content-encoding",
}
POST_PATHS = {"api/ds/query", "api/frontend-metrics", "api/frontend-logs"}


@app.get("/")
def accueil():
    return render_template("index.html", dashboard_url=DASHBOARD_URL)


@app.get("/health")
def health():
    return jsonify(status="ok")


@app.get("/api/state")
def network_state():
    try:
        response = requests.get(f"{XAPP_URL}/api/state", timeout=1)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload.get("cells"), list) or len(payload["cells"]) != 4:
            raise ValueError("Etat invalide")
        result = jsonify(payload)
    except (requests.RequestException, ValueError, AttributeError):
        result = jsonify(status="unavailable")
        result.status_code = 503
    result.headers["Cache-Control"] = "no-store"
    return result


@app.get("/api/grafana")
def grafana_status():
    try:
        response = requests.get(f"{GRAFANA_URL}/api/dashboards/uid/{DASHBOARD_UID}", timeout=2)
        response.raise_for_status()
        dashboard = response.json().get("dashboard", {})
        if dashboard.get("uid") != DASHBOARD_UID:
            raise ValueError("UID du dashboard inattendu")
        result = jsonify(ready=True)
    except (requests.RequestException, ValueError, AttributeError):
        result = jsonify(ready=False)
    result.headers["Cache-Control"] = "no-store"
    return result


@app.route("/grafana/", defaults={"path": ""}, methods=["GET", "HEAD", "POST"])
@app.route("/grafana/<path:path>", methods=["GET", "HEAD", "POST"])
def grafana_proxy(path):
    """Same-origin read-only proxy for Grafana dashboard, API and static assets."""
    if any(part in (".", "..") for part in path.split("/")) or "\\" in path:
        return jsonify(error="invalid path"), 400
    if request.method == "POST" and path not in POST_PATHS:
        return jsonify(error="read-only dashboard"), 403
    headers = {
        name: value for name, value in request.headers
        if name.lower() not in HOP_HEADERS | {
            "host", "accept-encoding", "authorization", "cookie",
            "x-forwarded-host", "x-forwarded-proto", "x-forwarded-for",
        }
    }
    headers.update({
        "Accept-Encoding": "identity",
        "Host": request.host,
        "X-Forwarded-Host": request.host,
        "X-Forwarded-Proto": request.scheme,
    })
    url = f"{GRAFANA_URL}/{quote(path, safe='/')}"
    try:
        upstream = requests.request(
            request.method, url, params=request.args.to_dict(flat=False),
            data=request.get_data() if request.method == "POST" else None,
            headers=headers, allow_redirects=False, timeout=(3, 15),
        )
    except requests.RequestException:
        return jsonify(error="Grafana indisponible"), 502
    response_headers = [
        (name, value) for name, value in upstream.headers.items()
        if name.lower() not in HOP_HEADERS | {"set-cookie"}
    ]
    return Response(upstream.content, status=upstream.status_code, headers=response_headers)


if __name__ == "__main__":
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8080")), debug=False, threaded=True)
