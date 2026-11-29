from __future__ import annotations

import base64
import hashlib
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from multi_agent_ai_data_analyst import api


def make_state(approved: bool = True) -> dict[str, Any]:
    rows = [{"order_id": i} for i in range(51)]
    return {
        "last_agent": "finalizer",
        "analysis": {
            "summary": "The query returned 51 orders.",
            "findings": ["The observed order count is 51."],
            "limitations": ["The query is limited to the submitted SQL scope."],
            "follow_up_query": "",
        },
        "sql_decision": {"sql": "SELECT COUNT(*) FROM business.orders"},
        "evidence": {
            "result": {
                "submitted_sql": "SELECT COUNT(*) FROM business.orders",
                "executed_sql": ("SELECT COUNT(*) FROM business.orders LIMIT 500"),
                "sql_has_explicit_limit": False,
                "applied_row_limit": 500,
                "columns": ["order_id"],
                "rows": rows,
                "row_count": 51,
            }
        },
        "verification": {
            "approved": approved,
            "deterministic_evidence_check": True,
            "unsupported_claims": [],
            "missing_evidence": [],
            "verification_notes": "Evidence checked.",
        },
        "agent_trace": [],
    }


def install_fake_runtime(
    monkeypatch: Any,
    state: dict[str, Any],
    tool_names: set[str] | None = None,
) -> tuple[Any, list[str]]:
    names = tool_names or {
        "search_business_knowledge",
        "execute_readonly_sql",
    }
    calls: list[str] = []

    class FakeMCPClient:
        closed = False

        async def __aenter__(self) -> FakeMCPClient:
            return self

        async def __aexit__(self, *args: Any) -> bool:
            self.closed = True
            return False

        async def list_tools(self) -> Any:
            return SimpleNamespace(tools=[SimpleNamespace(name=name) for name in names])

    fake_client = FakeMCPClient()

    monkeypatch.setattr(api, "Client", lambda parameters: fake_client)
    monkeypatch.setattr(api, "OllamaMCPAgent", lambda timeout: object())

    async def fake_workflow(
        question: str,
        llm: Any,
        mcp_client: Any,
        thread_id: str,
        force_general_sql: bool = False,
    ) -> dict[str, Any]:
        calls.append(question)
        return state

    monkeypatch.setattr(api, "run_multi_agent_workflow", fake_workflow)
    return fake_client, calls


def test_health_endpoint() -> None:
    with TestClient(api.app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_analysis_rejects_invalid_question_without_running_workflow() -> None:
    with TestClient(api.app) as client:
        response = client.post(
            "/api/v1/analyze",
            json={"question": "short"},
        )

    assert response.status_code == 422


def test_analysis_returns_verified_result_and_closes_mcp(
    monkeypatch: Any,
) -> None:
    fake_client, calls = install_fake_runtime(monkeypatch, make_state(approved=True))

    with TestClient(api.app) as client:
        response = client.post(
            "/api/v1/analyze",
            json={"question": "How many orders were returned by the query?"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["workflow_completed"] is True
    assert payload["workflow_success"] is True
    assert payload["verification"]["approved"] is True
    assert payload["data"]["row_count"] == 51
    assert len(payload["data"]["rows"]) == 50
    assert payload["data"]["preview_truncated"] is True
    assert len(calls) == 1
    assert fake_client.closed is True


def test_analysis_does_not_report_success_without_verifier_approval(
    monkeypatch: Any,
) -> None:
    install_fake_runtime(monkeypatch, make_state(approved=False))

    with TestClient(api.app) as client:
        response = client.post(
            "/api/v1/analyze",
            json={"question": "Compare the requested sales metrics."},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "not_verified"
    assert payload["workflow_completed"] is True
    assert payload["workflow_success"] is False


def test_analysis_fails_when_required_mcp_tool_is_missing(
    monkeypatch: Any,
) -> None:
    fake_client, calls = install_fake_runtime(
        monkeypatch,
        make_state(),
        tool_names={"search_business_knowledge"},
    )

    with TestClient(api.app) as client:
        response = client.post(
            "/api/v1/analyze",
            json={"question": "How many orders are in the database?"},
        )

    assert response.status_code == 502
    assert calls == []
    assert fake_client.closed is True


def test_general_sql_mode_is_forwarded_to_workflow(
    monkeypatch: Any,
) -> None:
    install_fake_runtime(monkeypatch, make_state(approved=True))
    original_workflow = api.run_multi_agent_workflow
    received_modes: list[bool] = []

    async def capture_workflow(
        question: str,
        llm: Any,
        mcp: Any,
        thread_id: str,
        force_general_sql: bool = False,
    ) -> dict[str, Any]:
        received_modes.append(force_general_sql)
        return await original_workflow(
            question,
            llm,
            mcp,
            thread_id,
            force_general_sql,
        )

    monkeypatch.setattr(api, "run_multi_agent_workflow", capture_workflow)

    with TestClient(api.app) as client:
        response = client.post(
            "/api/v1/analyze",
            json={
                "question": "Compare customer segment sales across quarters.",
                "force_general_sql": True,
            },
        )

    assert response.status_code == 200
    assert received_modes == [True]


@pytest.fixture(autouse=True)
def disable_auth_for_existing_tests(monkeypatch: Any) -> None:
    monkeypatch.setenv("APP_AUTH_REQUIRED", "false")
    monkeypatch.setenv("APP_ENV", "development")


def configure_auth_for_tests(monkeypatch: Any) -> tuple[str, str]:
    username = "demo-user"
    password = "local-demo-password-2026"
    salt = bytes(range(16))
    iterations = 100_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    salt_text = base64.urlsafe_b64encode(salt).decode("ascii").rstrip("=")
    digest_text = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    encoded = f"pbkdf2_sha256${iterations}${salt_text}${digest_text}"
    monkeypatch.setenv("APP_AUTH_REQUIRED", "true")
    monkeypatch.setenv("APP_AUTH_USERNAME", username)
    monkeypatch.setenv("APP_PASSWORD_HASH", encoded)
    return username, password


def test_auth_status_reports_local_development_mode() -> None:
    with TestClient(api.app) as client:
        response = client.get("/api/v1/auth/status")
    assert response.status_code == 200
    assert response.json() == {"auth_required": False}


def test_analysis_requires_valid_credentials(monkeypatch: Any) -> None:
    username, password = configure_auth_for_tests(monkeypatch)
    fake_client, calls = install_fake_runtime(monkeypatch, make_state())
    question = "How many orders are in the database?"

    with TestClient(api.app) as client:
        status = client.get("/api/v1/auth/status")
        assert status.json() == {"auth_required": True}

        rejected = client.post("/api/v1/analyze", json={"question": question})
        assert rejected.status_code == 401
        assert calls == []

        login = client.post("/api/v1/auth/login", auth=(username, password))
        assert login.status_code == 200
        assert login.json()["authenticated"] is True

        accepted = client.post(
            "/api/v1/analyze",
            json={"question": question},
            auth=(username, password),
        )
        assert accepted.status_code == 200
        assert accepted.json()["workflow_success"] is True
        assert calls == [question]
        assert fake_client.closed is True


def test_failed_authentication_attempts_are_throttled(
    monkeypatch: Any,
) -> None:
    username, _ = configure_auth_for_tests(monkeypatch)

    with TestClient(api.app) as client:
        for _ in range(5):
            response = client.post(
                "/api/v1/auth/login",
                auth=(username, "incorrect-password-2026"),
            )
            assert response.status_code == 401

        limited = client.post(
            "/api/v1/auth/login",
            auth=(username, "incorrect-password-2026"),
        )
        assert limited.status_code == 429
        assert limited.headers["retry-after"] == "900"


def test_production_refuses_to_start_without_authentication(
    monkeypatch: Any,
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("APP_AUTH_REQUIRED", "false")

    with pytest.raises(RuntimeError, match="APP_AUTH_REQUIRED"):
        with TestClient(api.app):
            pass
