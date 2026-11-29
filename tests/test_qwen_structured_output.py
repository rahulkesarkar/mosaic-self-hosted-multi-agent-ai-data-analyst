import pytest

from multi_agent_ai_data_analyst.agents.qwen_mcp_agent import (
    AgentError,
    OllamaMCPAgent,
)


class JsonScriptedAgent(OllamaMCPAgent):
    def __init__(self, content):
        super().__init__()
        self.content = content
        self.last_payload = None

    def _chat_completion(self, payload):
        self.last_payload = payload
        return {"content": self.content}


def test_generate_json_uses_schema_constrained_output():
    agent = JsonScriptedAgent('{"next_node":"planner"}')
    schema = {
        "type": "object",
        "properties": {"next_node": {"type": "string"}},
        "required": ["next_node"],
        "additionalProperties": False,
    }

    result = agent.generate_json("Supervisor", "Choose next node", schema)

    assert result == {"next_node": "planner"}
    assert agent.last_payload["format"] == schema
    assert agent.last_payload["stream"] is False
    assert agent.last_payload["think"] is False
    assert agent.last_payload["options"] == {
        "temperature": 0.1,
        "num_ctx": 8192,
        "num_predict": 1200,
    }


def test_generate_json_forwards_reproducible_generation_options():
    agent = JsonScriptedAgent('{"tool_name":"execute_readonly_sql"}')

    agent.generate_json(
        "SQL Specialist",
        "Generate SQL",
        {"type": "object"},
        generation_options={"temperature": 0.0, "seed": 42},
    )

    assert agent.last_payload["options"] == {
        "temperature": 0.0,
        "num_ctx": 8192,
        "num_predict": 1200,
        "seed": 42,
    }


@pytest.mark.parametrize(
    "generation_options",
    [
        {"temperature": -0.1},
        {"temperature": 2.1},
        {"temperature": True},
        {"seed": -1},
        {"seed": True},
        {"top_p": 0.9},
    ],
)
def test_generate_json_rejects_invalid_generation_options(generation_options):
    agent = JsonScriptedAgent("{}")

    with pytest.raises(ValueError, match="generation_options"):
        agent.generate_json(
            "SQL Specialist",
            "Generate SQL",
            {"type": "object"},
            generation_options=generation_options,
        )

    assert agent.last_payload is None


def test_generate_json_rejects_invalid_json():
    agent = JsonScriptedAgent("not JSON")
    with pytest.raises(AgentError, match="invalid structured JSON"):
        agent.generate_json("system", "question", {"type": "object"})


def test_generate_json_rejects_non_object_response():
    agent = JsonScriptedAgent('["not", "an", "object"]')
    with pytest.raises(AgentError, match="must be a JSON object"):
        agent.generate_json("system", "question", {"type": "object"})


def test_generate_json_rejects_invalid_token_limit():
    agent = JsonScriptedAgent("{}")
    with pytest.raises(ValueError, match="max_tokens"):
        agent.generate_json("system", "question", {"type": "object"}, max_tokens=9000)


def test_text_to_sql_tracing_agent_forwards_generation_options(monkeypatch):
    import runpy
    from pathlib import Path

    script_path = (
        Path(__file__).resolve().parents[1] / "scripts" / "evaluate_text_to_sql_qwen.py"
    )
    script_namespace = runpy.run_path(str(script_path))
    TracingOllamaAgent = script_namespace["TracingOllamaAgent"]

    agent = TracingOllamaAgent()
    captured_payload = {}

    def fake_chat_completion(payload):
        captured_payload.update(payload)
        return {"content": '{"ok":true}'}

    monkeypatch.setattr(agent, "_chat_completion", fake_chat_completion)

    result = agent.generate_json(
        "You are the SQL Specialist Agent.",
        "Generate one SQL query.",
        {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}},
            "required": ["ok"],
        },
        generation_options={"temperature": 0.0, "seed": 42},
    )

    assert result == {"ok": True}
    assert captured_payload["options"]["temperature"] == 0.0
    assert captured_payload["options"]["seed"] == 42
    assert agent.calls[-1]["role"] == "sql_specialist"
    assert agent.calls[-1]["success"] is True


def test_chat_completion_preserves_allowlisted_ollama_metadata(monkeypatch):
    from multi_agent_ai_data_analyst.agents import qwen_mcp_agent

    body = (
        b'{"message":{"content":"not JSON"},'
        b'"done_reason":"length","done":true,'
        b'"eval_count":600,"prompt_eval_count":1200,'
        b'"model":"ignored"}'
    )

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, *args, **kwargs):
            return body

    def fake_urlopen(*args, **kwargs):
        return FakeResponse()

    monkeypatch.setattr(qwen_mcp_agent.urllib.request, "urlopen", fake_urlopen)
    message = OllamaMCPAgent()._chat_completion({"model": "test"})

    assert message["content"] == "not JSON"
    assert message["_ollama_metadata"] == {
        "done_reason": "length",
        "done": True,
        "eval_count": 600,
        "prompt_eval_count": 1200,
    }


def test_invalid_json_error_includes_safe_completion_diagnostics():
    class MetadataScriptedAgent(JsonScriptedAgent):
        def _chat_completion(self, payload):
            self.last_payload = payload
            return {
                "content": '{"broken":',
                "_ollama_metadata": {
                    "done_reason": "length",
                    "done": True,
                    "eval_count": 600,
                    "prompt_eval_count": 1500,
                },
            }

    agent = MetadataScriptedAgent("unused")
    with pytest.raises(AgentError) as captured:
        agent.generate_json(
            "SQL Specialist",
            "Generate SQL",
            {"type": "object"},
            max_tokens=1200,
        )

    message = str(captured.value)
    assert "done_reason=length" in message
    assert "done=true" in message
    assert "eval_count=600" in message
    assert "prompt_eval_count=1500" in message
    assert "num_predict=1200" in message
    assert "json_error_line=1" in message
    assert '{"broken":' not in message


def test_invalid_json_preview_is_opt_in_and_bounded(monkeypatch):
    content = '{"tool_name":"execute_readonly_sql","sql":"' + "SELECT 1; " * 100
    monkeypatch.delenv("QWEN_DIAGNOSTIC_PREVIEW", raising=False)
    agent = JsonScriptedAgent(content)

    with pytest.raises(AgentError) as ordinary_error:
        agent.generate_json("system", "question", {"type": "object"})

    assert ordinary_error.value.diagnostic_preview is None

    monkeypatch.setenv("QWEN_DIAGNOSTIC_PREVIEW", "1")
    diagnostic_agent = JsonScriptedAgent(content)

    with pytest.raises(AgentError) as diagnostic_error:
        diagnostic_agent.generate_json("system", "question", {"type": "object"})

    preview = diagnostic_error.value.diagnostic_preview
    assert isinstance(preview, str)
    assert len(preview) <= 700
    assert preview.startswith(content[:320])
    assert preview.endswith(content[-320:])
    assert "[middle omitted]" in preview
