from __future__ import annotations

import asyncio
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import sqlglot
from mcp import Client, StdioServerParameters
from sqlglot import exp

from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
    run_multi_agent_workflow,
)
from multi_agent_ai_data_analyst.agents.qwen_mcp_agent import OllamaMCPAgent
from multi_agent_ai_data_analyst.sql_validation import MAX_RESULT_ROWS

QUESTION = (
    "How many order records are currently in the business.orders table? "
    "State the count and limitations supported by the query scope and evidence."
)
REQUIRED_ROLES = {
    "supervisor",
    "planner",
    "schema_researcher",
    "sql_specialist",
    "business_analyst",
    "verification_agent",
}
REQUIRED_TOOLS = {"search_business_knowledge", "execute_readonly_sql"}


class TracingOllamaAgent(OllamaMCPAgent):
    """Use real local Qwen inference and record the roles invoked by LangGraph."""

    def __init__(self) -> None:
        super().__init__(timeout=240.0)
        self.roles: list[str] = []

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
        max_tokens: int = 1200,
        generation_options: dict[str, int | float] | None = None,
    ) -> dict[str, Any]:
        prompt = system_prompt.lower()
        role_markers = (
            ("langgraph supervisor", "supervisor"),
            ("planner agent", "planner"),
            ("schema research agent", "schema_researcher"),
            ("sql specialist agent", "sql_specialist"),
            ("business analyst agent", "business_analyst"),
            ("verification agent", "verification_agent"),
        )
        role = next(
            (name for marker, name in role_markers if marker in prompt),
            "unknown",
        )
        self.roles.append(role)
        print(f"QWEN_CALL {len(self.roles)}: {role}", flush=True)
        result = super().generate_json(
            system_prompt,
            user_prompt,
            response_schema,
            max_tokens,
            generation_options=generation_options,
        )
        print(f"QWEN_RESULT {role}: valid JSON object", flush=True)
        return result


class TracingMCPClient:
    """Record calls while forwarding them to the real stdio MCP client."""

    def __init__(self, client: Any) -> None:
        self.client = client
        self.calls: list[dict[str, Any]] = []

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> Any:
        self.calls.append({"tool": name, "arguments": arguments})
        print(f"REAL_MCP_CALL: {name}", flush=True)
        return await self.client.call_tool(name, arguments)


def is_unfiltered_order_count(sql: str) -> bool:
    """Check that the task executed one unfiltered COUNT(*) on business.orders."""
    try:
        statements = sqlglot.parse(sql, read="postgres")
    except sqlglot.errors.ParseError:
        return False
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        return False
    query = statements[0]
    tables = list(query.find_all(exp.Table))
    if not (
        len(tables) == 1
        and tables[0].name.lower() == "orders"
        and (tables[0].db or "").lower() == "business"
    ):
        return False
    if any(
        query.args.get(key) is not None
        for key in ("where", "group", "having", "qualify", "limit", "offset")
    ):
        return False
    if query.args.get("joins"):
        return False
    projections = query.expressions
    if len(projections) != 1:
        return False
    projection = projections[0]
    if isinstance(projection, exp.Alias):
        projection = projection.this
    return isinstance(projection, exp.Count) and isinstance(projection.this, exp.Star)


async def execute_live_workflow(
    llm: TracingOllamaAgent,
) -> tuple[dict[str, Any], TracingMCPClient, set[str]]:
    root = Path(__file__).resolve().parents[1]
    server_script = root / "scripts" / "run_mcp_server.py"
    if not server_script.is_file():
        raise FileNotFoundError("The MCP server entry point was not found.")

    parameters = StdioServerParameters(
        command=sys.executable,
        args=[str(server_script)],
        cwd=str(root),
    )

    async with Client(parameters) as client:
        discovered = await client.list_tools()
        tool_names = {tool.name for tool in discovered.tools}
        missing = REQUIRED_TOOLS - tool_names
        if missing:
            raise RuntimeError(
                "Live MCP server is missing required tools: "
                + ", ".join(sorted(missing))
            )
        traced_client = TracingMCPClient(client)
        state = await run_multi_agent_workflow(
            QUESTION,
            llm,
            traced_client,
            thread_id="qwen-postgres-live-orders",
        )
        return state, traced_client, tool_names


def main() -> int:
    print("===== REAL QWEN + LANGGRAPH + LIVE MCP/POSTGRESQL =====")
    print("Model: qwen3.5:2b-q4_K_M")
    print("Database: local synthetic ecommerce PostgreSQL")
    print("MCP mode: REAL stdio subprocess")
    print("Question:", QUESTION)
    llm = TracingOllamaAgent()

    try:
        state, mcp, discovered_tools = asyncio.run(execute_live_workflow(llm))
    except Exception as exc:
        print(
            "\nLIVE WORKFLOW FAILED:",
            type(exc).__name__,
            str(exc)[:700],
        )
        return 1

    verification = state.get("verification", {})
    evidence = state.get("evidence", {})
    result = evidence.get("result", {})
    sql_decision = state.get("sql_decision", {})
    sql = sql_decision.get("sql")
    submitted_sql = result.get("submitted_sql")
    executed_sql = result.get("executed_sql")
    sql_has_explicit_limit = result.get("sql_has_explicit_limit")
    applied_row_limit = result.get("applied_row_limit")
    rows = result.get("rows")
    columns = result.get("columns")
    row_count = result.get("row_count")

    result_shape_ok = (
        result.get("ok") is True
        and isinstance(columns, list)
        and all(isinstance(column, str) and column for column in columns)
        and len(columns) == len(set(columns))
        and isinstance(rows, list)
        and all(isinstance(row, dict) and set(row) == set(columns) for row in rows)
        and isinstance(row_count, int)
        and not isinstance(row_count, bool)
        and row_count == len(rows)
    )
    count_query_ok = isinstance(sql, str) and is_unfiltered_order_count(sql)
    sql_provenance_ok = (
        isinstance(sql, str)
        and isinstance(submitted_sql, str)
        and submitted_sql.strip().rstrip(";").strip() == sql.strip().rstrip(";").strip()
        and isinstance(executed_sql, str)
        and result.get("sql") == executed_sql
        and sql_has_explicit_limit is False
        and type(applied_row_limit) is int
        and applied_row_limit == MAX_RESULT_ROWS
        and verification.get("sql_limit_provenance_valid") is True
    )
    live_result = result.get("simulation") is not True
    used_tools = Counter(item["tool"] for item in mcp.calls)
    missing_roles = sorted(REQUIRED_ROLES - set(llm.roles))
    missing_tools = sorted(REQUIRED_TOOLS - set(used_tools))
    trace = state.get("agent_trace", [])
    trace_agents = [
        item.get("agent")
        for item in trace
        if isinstance(item, dict) and item.get("agent")
    ]

    print("\n===== LIVE EXECUTION SUMMARY =====")
    print("Discovered MCP tools:", sorted(discovered_tools))
    print("Qwen agent calls:", dict(Counter(llm.roles)))
    print("Real MCP tool calls:", dict(used_tools))
    print("Generated SQL:", sql or "(none)")
    print("Submitted SQL:", submitted_sql)
    print("Executed SQL:", executed_sql)
    print("SQL contained explicit LIMIT:", sql_has_explicit_limit)
    print("Applied result-row limit:", applied_row_limit)
    print("SQL limit provenance valid:", verification.get("sql_limit_provenance_valid"))
    print("SQL provenance acceptance:", sql_provenance_ok)
    print("Unfiltered business.orders COUNT(*) query:", count_query_ok)
    print("Referenced tables:", result.get("referenced_tables"))
    print("Returned columns:", columns)
    print("Returned rows:", rows)
    print("Returned row count:", row_count)
    print("SQL result structure consistent:", result_shape_ok)
    print("Live result marker check:", live_result)
    print("Graph trace agents:", trace_agents)
    print("Verification approved:", verification.get("approved"))
    print(
        "Deterministic evidence check:",
        verification.get("deterministic_evidence_check"),
    )
    print("Final answer:")
    print(state.get("final_answer", "(no final answer)"))

    passed = (
        not missing_roles
        and not missing_tools
        and count_query_ok
        and sql_provenance_ok
        and result_shape_ok
        and live_result
        and verification.get("approved") is True
        and verification.get("deterministic_evidence_check") is True
        and evidence.get("tool_name") == "execute_readonly_sql"
        and bool(state.get("final_answer"))
    )

    print("\n===== ACCEPTANCE =====")
    print("Missing LLM roles:", missing_roles)
    print("Missing MCP tools:", missing_tools)
    print("Real PostgreSQL evidence:", result.get("simulation") is not True)
    print(
        "LIVE QWEN LANGGRAPH + MCP + POSTGRESQL:",
        "PASS" if passed else "NOT PASSED",
    )
    print("Dataset note: this is the project's local synthetic ecommerce dataset.")
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
