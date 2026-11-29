from __future__ import annotations

import asyncio
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters

ALLOWED_TOOLS = frozenset(
    {
        "search_business_knowledge",
        "execute_readonly_sql",
        "analyze_sales_decline",
    }
)


class AgentError(RuntimeError):
    diagnostic_preview: str | None = None


def build_ollama_tool_definitions(tools: list[Any]) -> list[dict[str, Any]]:
    """Convert discovered MCP tool schemas to Ollama function tools."""
    definitions = []
    discovered = set()

    for tool in tools:
        if tool.name not in ALLOWED_TOOLS:
            continue

        schema = tool.input_schema
        if not isinstance(schema, dict):
            raise AgentError(f"Invalid input schema for tool: {tool.name}")

        discovered.add(tool.name)
        definitions.append(
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or tool.name,
                    "parameters": schema,
                },
            }
        )

    missing = ALLOWED_TOOLS - discovered
    if missing:
        raise AgentError(
            "MCP server is missing required tools: " + ", ".join(sorted(missing))
        )

    return definitions


class OllamaMCPAgent:
    """Bounded local Qwen tool-calling loop over a real MCP stdio client."""

    def __init__(
        self,
        model: str = "qwen3.5:2b-q4_K_M",
        base_url: str = "http://127.0.0.1:11434",
        timeout: float = 240.0,
        max_tool_rounds: int = 4,
        max_tool_calls: int = 6,
        max_tool_result_chars: int = 18000,
    ) -> None:
        parsed = urllib.parse.urlsplit(base_url)
        if parsed.scheme != "http" or parsed.hostname not in {
            "127.0.0.1",
            "localhost",
            "::1",
        }:
            raise ValueError("Ollama must use a local HTTP loopback address.")
        if not model.strip():
            raise ValueError("Model name must not be empty.")
        if timeout <= 0:
            raise ValueError("Timeout must be positive.")
        if not 1 <= max_tool_rounds <= 8:
            raise ValueError("max_tool_rounds must be between 1 and 8.")
        if not 1 <= max_tool_calls <= 12:
            raise ValueError("max_tool_calls must be between 1 and 12.")
        if max_tool_result_chars < 1000:
            raise ValueError("Tool result limit must be at least 1000 characters.")

        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_tool_rounds = max_tool_rounds
        self.max_tool_calls = max_tool_calls
        self.max_tool_result_chars = max_tool_result_chars

    def _chat_completion(self, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + "/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(2_000_001)
        except urllib.error.HTTPError as exc:
            detail = exc.read(1000).decode("utf-8", errors="replace")
            raise AgentError(f"Ollama returned HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise AgentError(
                "Could not reach the local Ollama chat API. "
                "Check that Ollama is running."
            ) from exc

        if len(raw) > 2_000_000:
            raise AgentError("Ollama response exceeded the 2 MB limit.")

        try:
            result = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AgentError("Ollama returned invalid JSON.") from exc

        if not isinstance(result, dict):
            raise AgentError("Ollama returned an invalid response object.")

        message = result.get("message")
        if not isinstance(message, dict):
            raise AgentError("Ollama response did not contain a message.")

        metadata: dict[str, Any] = {}
        done_reason = result.get("done_reason")
        if isinstance(done_reason, str):
            metadata["done_reason"] = done_reason[:40]
        done = result.get("done")
        if type(done) is bool:
            metadata["done"] = done
        for key in ("eval_count", "prompt_eval_count"):
            value = result.get(key)
            if type(value) is int and value >= 0:
                metadata[key] = value
        return {**message, "_ollama_metadata": metadata}

    def _serialize_tool_result(self, value: Any) -> str:
        try:
            encoded = json.dumps(
                value,
                ensure_ascii=False,
                default=str,
                separators=(",", ":"),
            )
        except (TypeError, ValueError):
            encoded = json.dumps(
                {
                    "ok": False,
                    "error": "Tool result could not be serialized.",
                }
            )

        if len(encoded) > self.max_tool_result_chars:
            return json.dumps(
                {
                    "ok": False,
                    "error": "Tool result exceeded the configured size limit.",
                    "limit_chars": self.max_tool_result_chars,
                }
            )

        return encoded

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
        max_tokens: int = 1200,
        generation_options: dict[str, int | float] | None = None,
    ) -> dict[str, Any]:
        if not system_prompt.strip() or not user_prompt.strip():
            raise ValueError("Prompts must not be empty.")
        if not isinstance(response_schema, dict):
            raise ValueError("A JSON response schema is required.")
        if not 128 <= max_tokens <= 2048:
            raise ValueError("max_tokens must be between 128 and 2048.")
        options: dict[str, int | float] = {
            "temperature": 0.1,
            "num_ctx": 8192,
            "num_predict": max_tokens,
        }
        if generation_options is not None:
            if not isinstance(generation_options, dict):
                raise ValueError("generation_options must be a dictionary.")
            unknown_options = set(generation_options) - {"temperature", "seed"}
            if unknown_options:
                raise ValueError("generation_options contains unsupported keys.")
            if "temperature" in generation_options:
                temperature = generation_options["temperature"]
                if (
                    type(temperature) not in (int, float)
                    or not 0.0 <= temperature <= 2.0
                ):
                    raise ValueError(
                        "generation_options temperature must be from 0.0 to 2.0."
                    )
            if "seed" in generation_options:
                seed = generation_options["seed"]
                if type(seed) is not int or seed < 0:
                    raise ValueError(
                        "generation_options seed must be a non-negative integer."
                    )
            options.update(generation_options)

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "format": response_schema,
            "think": False,
            "stream": False,
            "keep_alive": "5m",
            "options": options,
        }
        message = self._chat_completion(payload)
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise AgentError("Ollama returned an empty structured response.")
        try:
            result = json.loads(content)
        except json.JSONDecodeError as exc:
            metadata = message.get("_ollama_metadata", {})
            if not isinstance(metadata, dict):
                metadata = {}
            reason = metadata.get("done_reason")
            if reason not in {"stop", "length"}:
                reason = "other" if isinstance(reason, str) else "unknown"
            done = metadata.get("done")
            done_label = str(done).lower() if type(done) is bool else "unknown"
            eval_count = metadata.get("eval_count")
            eval_label = (
                eval_count if type(eval_count) is int and eval_count >= 0 else "unknown"
            )
            prompt_count = metadata.get("prompt_eval_count")
            prompt_label = (
                prompt_count
                if type(prompt_count) is int and prompt_count >= 0
                else "unknown"
            )
            error = AgentError(
                "Ollama returned invalid structured JSON "
                f"(done_reason={reason}, done={done_label}, "
                f"eval_count={eval_label}, prompt_eval_count={prompt_label}, "
                f"num_predict={max_tokens}, content_chars={len(content)}, "
                f"json_error_line={exc.lineno}, json_error_column={exc.colno})."
            )
            if os.environ.get("QWEN_DIAGNOSTIC_PREVIEW") == "1":
                preview = (
                    content
                    if len(content) <= 640
                    else content[:320] + "\n...[middle omitted]...\n" + content[-320:]
                )
                error.diagnostic_preview = preview
            raise error from exc
        if not isinstance(result, dict):
            raise AgentError("Structured response must be a JSON object.")
        return result

    async def run(self, question: str) -> dict[str, Any]:
        """Launch the MCP server subprocess and ask Qwen to use its tools."""
        if not isinstance(question, str) or not question.strip():
            raise ValueError("Question must not be empty.")
        if len(question) > 4000:
            raise ValueError("Question exceeds 4000 characters.")

        root = Path(__file__).resolve().parents[3]
        server_script = root / "scripts" / "run_mcp_server.py"
        if not server_script.is_file():
            raise AgentError("MCP server runner was not found.")

        parameters = StdioServerParameters(
            command=sys.executable,
            args=[str(server_script)],
            cwd=str(root),
        )

        async with Client(parameters) as client:
            return await self.run_with_client(question, client)

    async def run_with_client(
        self,
        question: str,
        client: Any,
    ) -> dict[str, Any]:
        """Run the bounded tool loop using an already connected MCP client."""
        if not isinstance(question, str) or not question.strip():
            raise ValueError("Question must not be empty.")
        if len(question) > 4000:
            raise ValueError("Question exceeds 4000 characters.")

        discovered = await client.list_tools()
        definitions = build_ollama_tool_definitions(discovered.tools)
        available = {item["function"]["name"] for item in definitions}

        system_prompt = (
            "You are a local business data analyst working with a synthetic "
            "e-commerce PostgreSQL database. Use the provided MCP tools to "
            "retrieve evidence. For the fixed Q2 versus Q3 2026 sales-decline "
            "investigation, prefer analyze_sales_decline. For other questions, "
            "search schema knowledge before generating SQL, then use "
            "execute_readonly_sql. Never claim a query succeeded unless its "
            "tool result confirms success. SQL rejection is a hard boundary; "
            "do not try to bypass it. Distinguish sales, payment collections "
            "and refunds. Do not invent causal explanations unsupported by "
            "the retrieved data. Explain which tools you used and state "
            "limitations in your final answer."
        )

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question.strip()},
        ]
        tool_trace: list[dict[str, Any]] = []
        total_tool_calls = 0
        tool_rounds = 0
        request_count = 0

        for _ in range(self.max_tool_rounds + 1):
            payload = {
                "model": self.model,
                "messages": messages,
                "tools": definitions,
                "stream": False,
                "keep_alive": "5m",
                "options": {
                    "temperature": 0.1,
                    "num_ctx": 8192,
                    "num_predict": 900,
                },
            }

            request_count += 1
            message = await asyncio.to_thread(
                self._chat_completion,
                payload,
            )

            content = message.get("content", "")
            calls = message.get("tool_calls") or []

            if not isinstance(calls, list):
                raise AgentError("Qwen returned an invalid tool_calls field.")

            if not calls:
                if not isinstance(content, str) or not content.strip():
                    raise AgentError(
                        "Qwen returned neither a final answer nor tool calls."
                    )

                return {
                    "answer": content.strip(),
                    "model": self.model,
                    "tool_rounds": tool_rounds,
                    "tool_call_count": total_tool_calls,
                    "request_count": request_count,
                    "tool_trace": tool_trace,
                }

            if tool_rounds >= self.max_tool_rounds:
                raise AgentError("Qwen exceeded the permitted tool rounds.")

            if total_tool_calls + len(calls) > self.max_tool_calls:
                raise AgentError("Qwen exceeded the permitted tool-call count.")

            tool_rounds += 1

            assistant_message = {
                "role": "assistant",
                "content": content if isinstance(content, str) else "",
                "tool_calls": calls,
            }
            messages.append(assistant_message)

            for call in calls:
                function = call.get("function", {})
                if not isinstance(function, dict):
                    raise AgentError("Qwen returned a malformed function call.")

                name = function.get("name")
                arguments = function.get("arguments", {})

                if not isinstance(name, str) or not isinstance(arguments, dict):
                    raise AgentError("Qwen returned invalid tool arguments.")

                if name not in available or name not in ALLOWED_TOOLS:
                    result_data = {
                        "ok": False,
                        "error": "Tool is not in the approved MCP allowlist.",
                    }
                    success = False
                else:
                    try:
                        result = await client.call_tool(name, arguments)
                        if result.is_error:
                            result_data = {
                                "ok": False,
                                "error": "MCP tool reported an execution error.",
                            }
                            success = False
                        elif result.structured_content is not None:
                            result_data = result.structured_content
                            success = (
                                isinstance(result_data, dict)
                                and result_data.get("ok") is not False
                            )
                        else:
                            result_data = {
                                "ok": True,
                                "content": [
                                    getattr(item, "text", str(item))
                                    for item in result.content
                                ],
                            }
                            success = True
                    except Exception as exc:
                        result_data = {
                            "ok": False,
                            "error_type": type(exc).__name__,
                            "error": str(exc)[:1000],
                        }
                        success = False

                total_tool_calls += 1
                tool_trace.append(
                    {
                        "tool": name,
                        "success": success,
                    }
                )

                tool_content = self._serialize_tool_result(result_data)
                messages.append(
                    {
                        "role": "tool",
                        "tool_name": name,
                        "content": tool_content,
                    }
                )

        raise AgentError("Qwen did not produce a final answer within the limits.")
