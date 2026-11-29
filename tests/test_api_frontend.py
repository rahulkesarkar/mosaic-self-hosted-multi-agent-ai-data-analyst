from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from multi_agent_ai_data_analyst import api


def test_frontend_root_serves_production_index(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text(
        '<!doctype html><html><body><div id="root"></div></body></html>',
        encoding="utf-8",
    )
    monkeypatch.setattr(api, "FRONTEND_DIST", dist)

    with TestClient(api.app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert 'id="root"' in response.text
    assert "text/html" in response.headers["content-type"]


def test_frontend_serves_compiled_assets(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (assets / "app.js").write_text(
        "console.info('production frontend');",
        encoding="utf-8",
    )
    monkeypatch.setattr(api, "FRONTEND_DIST", dist)

    with TestClient(api.app) as client:
        response = client.get("/assets/app.js")

    assert response.status_code == 200
    assert "production frontend" in response.text
    assert "javascript" in response.headers["content-type"]


def test_frontend_returns_503_when_production_build_is_missing(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    missing_dist = tmp_path / "missing-dist"
    monkeypatch.setattr(api, "FRONTEND_DIST", missing_dist)

    with TestClient(api.app) as client:
        response = client.get("/")

    assert response.status_code == 503
    assert response.json()["detail"] == ("The production frontend has not been built.")


def test_frontend_does_not_serve_missing_assets(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    monkeypatch.setattr(api, "FRONTEND_DIST", dist)

    with TestClient(api.app) as client:
        response = client.get("/assets/not-present.js")

    assert response.status_code == 404


def test_analysis_rejects_when_inference_slot_is_busy(monkeypatch: Any) -> None:
    class BusySemaphore:
        def locked(self) -> bool:
            return True

    with TestClient(api.app) as client:
        monkeypatch.setitem(
            api.app.dependency_overrides, api.require_auth, lambda: None
        )
        api.app.state.analysis_semaphore = BusySemaphore()
        response = client.post(
            "/api/v1/analyze",
            json={"question": "How many orders are in the database?"},
        )

    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"
    assert response.json()["detail"] == (
        "An analysis is already running. Please retry after it finishes."
    )


def test_api_responses_include_baseline_security_headers() -> None:
    with TestClient(api.app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert response.headers["permissions-policy"] == (
        "camera=(), microphone=(), geolocation=()"
    )
