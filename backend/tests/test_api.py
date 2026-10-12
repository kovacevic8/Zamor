from fastapi.testclient import TestClient

from tests.conftest import make_activity, make_session


def test_health(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["kb_version"]


def test_health_under_api_base_path(client: TestClient) -> None:
    """LR3: the production proxy routes only `/api/*` to the backend; the same check is there,
    unauthenticated."""
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json() == client.get("/health").json()


def test_load_preview(client: TestClient) -> None:
    payload = make_session(duration_min=120, session_rpe=8)
    res = client.post("/api/v1/load/preview", json=payload)
    assert res.status_code == 200
    body = res.json()
    assert body["session_rpe_load"] == 960
    assert body["regional"]["unit"] == "AU"
    assert body["regional"]["label"].startswith("Estimated")
    assert body["regional"]["region_totals"]["quadriceps"] > 0


def test_load_preview_without_rpe_has_null_session_load(client: TestClient) -> None:
    res = client.post("/api/v1/load/preview", json=make_session())
    assert res.status_code == 200
    assert res.json()["session_rpe_load"] is None


def test_load_preview_validation_error(client: TestClient) -> None:
    res = client.post("/api/v1/load/preview", json=make_session([make_activity(rpe=42)]))
    assert res.status_code == 422
