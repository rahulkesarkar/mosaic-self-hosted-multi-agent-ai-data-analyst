from __future__ import annotations

import asyncio
from collections import Counter
from types import SimpleNamespace
from typing import Any

import sqlglot
from sqlglot import exp

from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
    run_multi_agent_workflow,
)
from multi_agent_ai_data_analyst.agents.qwen_mcp_agent import OllamaMCPAgent

QUESTION = (
    "How many orders are in the business database? State the count and any limitations."
)
SYNTHETIC_ORDER_COUNT = 42


class TracingOllamaAgent(OllamaMCPAgent):
    """Use real local Qwen inference and record role invocation metadata."""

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


class SimulatedMCPClient:
    """Simulated MCP boundary. This client never connects to PostgreSQL."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.executed_sql: list[str] = []

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> Any:
        self.calls.append({"tool": name, "arguments": arguments})

        if name == "search_business_knowledge":
            return SimpleNamespace(
                is_error=False,
                structured_content={
                    "ok": True,
                    "hits": [
                        {
                            "title": "Synthetic business.orders schema excerpt",
                            "source_uri": "simulation://business/orders",
                            "content": (
                                "The business.orders table stores one row per order. "
                                "order_id is its primary key (BIGINT). order_ts is "
                                "the order timestamp. For an unfiltered order count, "
                                "use COUNT(*) over business.orders. This is simulated "
                                "schema context for an orchestration test."
                            ),
                        }
                    ],
                },
            )

        if name == "execute_readonly_sql":
            sql = arguments.get("sql")
            if not isinstance(sql, str) or not sql.strip() or len(sql) > 20000:
                return SimpleNamespace(
                    is_error=False,
                    structured_content={
                        "ok": False,
                        "error": "Simulation rejected missing or oversized SQL.",
                        "columns": [],
                        "rows": [],
                        "row_count": 0,
                    },
                )

            self.executed_sql.append(sql)
            try:
                parsed = sqlglot.parse(sql, read="postgres")
                if len(parsed) != 1 or not isinstance(parsed[0], exp.Select):
                    raise ValueError("Expected exactly one SELECT statement.")

                query = parsed[0]
                tables = list(query.find_all(exp.Table))
                valid_table = (
                    len(tables) == 1
                    and tables[0].name.lower() == "orders"
                    and (tables[0].db or "").lower() == "business"
                )
                has_filter_or_grouping = (
                    query.args.get("where") is not None
                    or query.args.get("group") is not None
                    or bool(query.args.get("joins"))
                )
                projections = query.expressions
                projection = projections[0] if len(projections) == 1 else None
                output_column_name = (
                    projection.alias if isinstance(projection, exp.Alias) else "count"
                )
                if isinstance(projection, exp.Alias):
                    projection = projection.this
                valid_count = isinstance(projection, exp.Count) and isinstance(
                    projection.this, exp.Star
                )
                if not valid_table or has_filter_or_grouping or not valid_count:
                    raise ValueError(
                        "Expected an unfiltered COUNT(*) from business.orders."
                    )
            except (sqlglot.errors.ParseError, ValueError) as exc:
                return SimpleNamespace(
                    is_error=False,
                    structured_content={
                        "ok": False,
                        "error": f"Simulation rejected SQL shape: {exc}",
                        "columns": [],
                        "rows": [],
                        "row_count": 0,
                    },
                )

            column_name = output_column_name
            if not column_name:
                raise ValueError("Could not derive the SQL output column name.")
            return SimpleNamespace(
                is_error=False,
                structured_content={
                    "ok": True,
                    "sql": sql,
                    "columns": [column_name],
                    "rows": [{column_name: SYNTHETIC_ORDER_COUNT}],
                    "row_count": 1,
                    "referenced_tables": ["business.orders"],
                    "simulation": True,
                },
            )

        raise AssertionError(f"Unexpected simulated MCP tool: {name}")


def main() -> int:
    print("===== REAL QWEN + LANGGRAPH / SIMULATED MCP =====")
    print("Model: qwen3.5:2b-q4_K_M")
    print("Database connection: NONE")
    print("MCP mode: SIMULATED")
    print(f"Synthetic order count: {SYNTHETIC_ORDER_COUNT}")
    print(f"Question: {QUESTION}\n")

    llm = TracingOllamaAgent()
    mcp = SimulatedMCPClient()

    try:
        state = asyncio.run(
            run_multi_agent_workflow(
                QUESTION,
                llm,
                mcp,
                thread_id="qwen-langgraph-simulation",
            )
        )
    except Exception as exc:
        print(
            "\nWORKFLOW FAILED:",
            type(exc).__name__,
            str(exc)[:1000],
        )
        return 1

    verification = state.get("verification", {})
    evidence_result = state.get("evidence", {}).get("result", {})
    result_columns = evidence_result.get("columns")
    result_rows = evidence_result.get("rows")
    expected_column = "count"
    if mcp.executed_sql:
        output_projection = sqlglot.parse_one(
            mcp.executed_sql[-1], read="postgres"
        ).expressions[0]
        if isinstance(output_projection, exp.Alias):
            expected_column = output_projection.alias
    result_schema_consistent = (
        result_columns == [expected_column]
        and isinstance(result_rows, list)
        and all(
            isinstance(row, dict) and set(row) == {expected_column}
            for row in result_rows
        )
        and isinstance(evidence_result.get("row_count"), int)
        and not isinstance(evidence_result.get("row_count"), bool)
        and evidence_result["row_count"] == len(result_rows)
    )
    trace = state.get("agent_trace", [])
    agent_events = [
        item.get("agent")
        for item in trace
        if isinstance(item, dict) and item.get("agent")
    ]
    tool_counts = Counter(item["tool"] for item in mcp.calls)

    print("\n===== EXECUTION SUMMARY =====")
    print("Qwen agent calls:", dict(Counter(llm.roles)))
    print("Simulated MCP tool calls:", dict(tool_counts))
    print(
        "Generated SQL:",
        mcp.executed_sql[-1] if mcp.executed_sql else "(none)",
    )
    print("Graph trace agents:", agent_events)
    print("Verification approved:", verification.get("approved"))
    print(
        "Deterministic evidence check:",
        verification.get("deterministic_evidence_check"),
    )
    print("SQL/result schema consistent:", result_schema_consistent)
    print("Final answer:")
    print(state.get("final_answer", "(no final answer)"))

    required_roles = {
        "supervisor",
        "planner",
        "schema_researcher",
        "sql_specialist",
        "business_analyst",
        "verification_agent",
    }
    missing_roles = sorted(required_roles - set(llm.roles))
    required_tools = {"search_business_knowledge", "execute_readonly_sql"}
    missing_tools = sorted(required_tools - set(tool_counts))

    passed = (
        not missing_roles
        and not missing_tools
        and verification.get("approved") is True
        and verification.get("deterministic_evidence_check") is True
        and result_schema_consistent
        and bool(state.get("final_answer"))
    )

    print("\n===== ACCEPTANCE =====")
    print("Missing LLM roles:", missing_roles)
    print("Missing MCP tools:", missing_tools)
    print("LIVE QWEN LANGGRAPH SIMULATION:", "PASS" if passed else "NOT PASSED")
    print("The value 42 is synthetic test data, not a database finding.")
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
