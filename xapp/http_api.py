"""Expose the exact simulation state and Prometheus metrics on port 8000."""
from flask import Flask, Response, jsonify
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest


def create_api(state):
    app = Flask(__name__)

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(), content_type=CONTENT_TYPE_LATEST)

    @app.get("/api/state")
    def read_state():
        snapshot = state.read()
        response = jsonify(snapshot if snapshot is not None else {"status": "starting"})
        response.status_code = 200 if snapshot is not None else 503
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    return app
