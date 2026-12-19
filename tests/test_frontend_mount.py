"""Serving the built React app from the backend."""
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.main import mount_frontend


def make_dist(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html><title>Phonara</title></html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('hi')", encoding="utf-8")
    return dist


def test_missing_build_is_skipped(tmp_path):
    app = FastAPI()
    assert mount_frontend(app, tmp_path / "nope") is False
    assert TestClient(app).get("/").status_code == 404


def test_built_app_is_served_at_root(tmp_path):
    app = FastAPI()
    assert mount_frontend(app, make_dist(tmp_path)) is True
    client = TestClient(app)
    assert "Phonara" in client.get("/").text
    assert client.get("/assets/app.js").text == "console.log('hi')"


def test_api_routes_win_over_static_files(tmp_path):
    app = FastAPI()

    @app.get("/health")
    def health():
        return {"status": "ok"}

    mount_frontend(app, make_dist(tmp_path))
    assert TestClient(app).get("/health").json() == {"status": "ok"}
