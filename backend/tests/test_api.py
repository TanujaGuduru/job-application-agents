from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_create_track_and_export_application(jd):
    r = client.post("/api/applications", json={"job_description": jd("genai_engineer")})
    assert r.status_code == 200, r.text
    item = r.json()
    assert item["status"] == "drafted" and item["draft"]["bullets"]
    assert client.patch(f"/api/applications/{item['id']}", json={"status": "applied"}).status_code == 200
    assert client.get("/api/applications").json()[0]["status"] == "applied"
    md = client.get(f"/api/applications/{item['id']}/export.md").text
    assert md.startswith("# ") and "## Cover note" in md


def test_invalid_status_rejected(jd):
    item = client.post("/api/applications", json={"job_description": jd("ml_platform_engineer")}).json()
    assert client.patch(f"/api/applications/{item['id']}", json={"status": "hired!"}).status_code == 400


def test_profile_and_samples():
    assert client.get("/api/profile").json()["count"] > 10
    assert len(client.get("/api/samples").json()) == 3


def test_short_jd_rejected():
    assert client.post("/api/applications", json={"job_description": "too short"}).status_code == 422
