import asyncio
from types import SimpleNamespace

import pytest

from multi_agent_ai_data_analyst.agents.qwen_mcp_agent import (
    ALLOWED_TOOLS,
    AgentError,
    OllamaMCPAgent,
    build_ollama_tool_definitions,
)

TOOLS = [
    SimpleNamespace(
        name=name,
        description=f"Test description for {name}",
        input_schema={
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    )
    for name in sorted(ALLOWED_TOOLS)
]


class FakeClient:
    def __init__(self):
        self.calls = []

    async def list_tools(self):
        return SimpleNamespace(tools=TOOLS)

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return SimpleNamespace(
            is_error=False,
            structured_content={"ok": True, "result": "verified"},
            content=[],
        )


class ScriptedAgent(OllamaMCPAgent):
    def __init__(self, responses, **kwargs):
        super().__init__(**kwargs)
        self.responses = list(responses)
        self.payloads = []

    def _chat_completion(self, payload):
        self.payloads.append(payload)
        if not self.responses:
            raise AssertionError("Unexpected additional model request.")
        return self.responses.pop(0)


def tool_call(name="analyze_sales_decline", arguments=None):
    return {
        "function": {
            "name": name,
            "arguments": arguments or {},
        }
    }


def test_mcp_schemas_convert_to_ollama_function_tools():
    definitions = build_ollama_tool_definitions(TOOLS)
    names = {item["function"]["name"] for item in definitions}

    assert names == ALLOWED_TOOLS
    for item in definitions:
        assert item["type"] == "function"
        assert item["function"]["parameters"]["type"] == "object"


def test_missing_mcp_tools_are_rejected():
    with pytest.raises(AgentError, match="missing required tools"):
        build_ollama_tool_definitions(TOOLS[:1])


def test_qwen_tool_call_is_executed_and_result_is_returned():
    agent = ScriptedAgent(
        [
            {"content": "", "tool_calls": [tool_call()]},
            {"content": "The sales analysis shows a decline.", "tool_calls": []},
        ]
    )
    client = FakeClient()

    result = asyncio.run(
        agent.run_with_client("Investigate the sales decline.", client)
    )

    assert result["answer"] == "The sales analysis shows a decline."
    assert result["tool_call_count"] == 1
    assert result["tool_rounds"] == 1
    assert result["tool_trace"] == [{"tool": "analyze_sales_decline", "success": True}]
    assert client.calls == [("analyze_sales_decline", {})]

    follow_up = agent.payloads[1]["messages"]
    tool_messages = [m for m in follow_up if m.get("role") == "tool"]
    assert len(tool_messages) == 1
    assert tool_messages[0]["tool_name"] == "analyze_sales_decline"
    assert "verified" in tool_messages[0]["content"]


def test_unapproved_model_tool_is_never_invoked():
    agent = ScriptedAgent(
        [
            {"content": "", "tool_calls": [tool_call("run_shell_command")]},
            {"content": "The requested tool was unavailable.", "tool_calls": []},
        ]
    )
    client = FakeClient()

    result = asyncio.run(agent.run_with_client("Inspect the database.", client))

    assert client.calls == []
    assert result["tool_trace"] == [{"tool": "run_shell_command", "success": False}]
    assert (
        "not in the approved MCP allowlist"
        in agent.payloads[1]["messages"][-1]["content"]
    )


def test_tool_call_limit_is_enforced_before_execution():
    agent = ScriptedAgent(
        [{"content": "", "tool_calls": [tool_call(), tool_call()]}],
        max_tool_calls=1,
    )
    client = FakeClient()

    with pytest.raises(AgentError, match="tool-call count"):
        asyncio.run(agent.run_with_client("Run the analysis.", client))

    assert client.calls == []


def test_tool_round_limit_is_enforced():
    agent = ScriptedAgent(
        [
            {"content": "", "tool_calls": [tool_call()]},
            {"content": "", "tool_calls": [tool_call()]},
        ],
        max_tool_rounds=1,
    )
    client = FakeClient()

    with pytest.raises(AgentError, match="tool rounds"):
        asyncio.run(agent.run_with_client("Run the analysis.", client))

    assert len(client.calls) == 1


def test_remote_ollama_endpoint_is_rejected():
    with pytest.raises(ValueError, match="loopback"):
        OllamaMCPAgent(base_url="http://example.com:11434")


def test_tool_result_size_is_bounded():
    agent = OllamaMCPAgent(max_tool_result_chars=1000)
    result = agent._serialize_tool_result({"data": "x" * 2000})

    assert len(result) < 1000
    assert "exceeded the configured size limit" in result


def test_empty_question_is_rejected_before_tool_discovery():
    agent = ScriptedAgent([])
    client = FakeClient()

    with pytest.raises(ValueError, match="must not be empty"):
        asyncio.run(agent.run_with_client("   ", client))

    assert client.calls == []
