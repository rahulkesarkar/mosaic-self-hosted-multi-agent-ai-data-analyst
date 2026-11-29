from __future__ import annotations

import asyncio
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import sqlglot
from mcp import Client, StdioServerParameters
from run_qwen_langgraph_live import (
    REQUIRED_ROLES,
    REQUIRED_TOOLS,
    TracingMCPClient,
    TracingOllamaAgent,
)
from sqlglot import exp

from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
    run_multi_agent_workflow,
)
from multi_agent_ai_data_analyst.sql_validation import MAX_RESULT_ROWS

QUESTION = (
    "Show the total number of orders in each calendar month across the entire "
    "business.orders table. Include every order status and every month present "
    "in the table; do not apply any date range or order-status filter. Identify "
    "the month or months with the highest and lowest monthly order counts."
)

EXPECTED = dict(
    zip(
        (
            "2025-01 2025-02 2025-03 2025-04 2025-05 2025-06 2025-07 2025-08 "
            "2025-09 2025-10 2025-11 2025-12 2026-01 2026-02 2026-03 2026-04 "
            "2026-05 2026-06 2026-07 2026-08 2026-09 2026-10 2026-11"
        ).split(),
        (
            75,
            74,
            71,
            71,
            84,
            88,
            76,
            72,
            87,
            103,
            79,
            95,
            105,
            94,
            99,
            182,
            198,
            220,
            166,
            157,
            152,
            142,
            128,
        ),
        strict=True,
    )
)


def sql_key(node: exp.Expression) -> str:
    return re.sub(r"\s+", "", node.sql(dialect="postgres")).lower()


def valid_monthly_sql(sql: str) -> bool:
    try:
        parsed = sqlglot.parse(sql, read="postgres")
    except sqlglot.errors.ParseError:
        return False

    if len(parsed) != 1 or not isinstance(parsed[0], exp.Select):
        return False

    query = parsed[0]
    if (
        sum(1 for _ in query.find_all(exp.Select)) != 1
        or any(
            query.args.get(key) is not None
            for key in ("where", "having", "qualify", "limit", "offset", "distinct")
        )
        or query.args.get("joins")
    ):
        return False

    tables = list(query.find_all(exp.Table))
    if (
        len(tables) != 1
        or tables[0].name.lower() != "orders"
        or (tables[0].db or "").lower() != "business"
    ):
        return False

    projections = query.expressions
    if len(projections) != 2 or [p.alias_or_name.lower() for p in projections] != [
        "month",
        "total_orders",
    ]:
        return False

    month = (
        projections[0].this if isinstance(projections[0], exp.Alias) else projections[0]
    )
    count = (
        projections[1].this if isinstance(projections[1], exp.Alias) else projections[1]
    )
    month_sql = sql_key(month)
    month_columns = list(month.find_all(exp.Column))

    if not (
        month_sql.startswith("date_trunc(")
        and "'month'" in month_sql
        and len(month_columns) == 1
        and month_columns[0].name.lower() == "order_ts"
    ):
        return False

    if not (isinstance(count, exp.Count) and isinstance(count.this, exp.Star)):
        return False

    group = query.args.get("group")
    if (
        not group
        or len(group.expressions) != 1
        or sql_key(group.expressions[0]) != month_sql
    ):
        return False

    order = query.args.get("order")
    if not order or len(order.expressions) != 1:
        return False

    ordered = order.expressions[0]
    order_expression = ordered.this if isinstance(ordered, exp.Ordered) else ordered
    return not (
        isinstance(ordered, exp.Ordered) and ordered.args.get("desc")
    ) and sql_key(order_expression) in {"month", month_sql}


def month_key(value: Any) -> str | None:
    match = re.match(r"^(\d{4})-(\d{2})", str(value).strip())
    return f"{match[1]}-{match[2]}" if match else None


def int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


async def run_live(llm: TracingOllamaAgent):
    root = Path(__file__).resolve().parents[1]
    server = root / "scripts" / "run_mcp_server.py"
    if not server.is_file():
        raise FileNotFoundError("MCP server entry point was not found.")

    params = StdioServerParameters(
        command=sys.executable,
        args=[str(server)],
        cwd=str(root),
    )

    async with Client(params) as client:
        tools = {tool.name for tool in (await client.list_tools()).tools}
        missing = REQUIRED_TOOLS - tools
        if missing:
            raise RuntimeError(f"Missing MCP tools: {sorted(missing)}")

        traced = TracingMCPClient(client)
        state = await run_multi_agent_workflow(
            QUESTION,
            llm,
            traced,
            thread_id="qwen-postgres-live-monthly-trend",
        )
        return state, traced, tools


def main() -> int:
    print("===== LIVE QWEN + LANGGRAPH + MCP + POSTGRESQL: MONTHLY TREND =====")
    print("Question:", QUESTION)

    try:
        llm = TracingOllamaAgent()
        state, mcp, tools = asyncio.run(run_live(llm))
    except Exception as exc:
        print("LIVE WORKFLOW FAILED:", type(exc).__name__, str(exc)[:700])
        return 1

    verification = state.get("verification", {})
    evidence = state.get("evidence", {})
    result = evidence.get("result", {})
    sql = state.get("sql_decision", {}).get("sql")
    submitted = result.get("submitted_sql")
    executed = result.get("executed_sql")
    columns = result.get("columns")
    rows = result.get("rows")
    row_count = result.get("row_count")

    shape_ok = (
        result.get("ok") is True
        and columns == ["month", "total_orders"]
        and isinstance(rows, list)
        and all(isinstance(row, dict) and set(row) == set(columns) for row in rows)
        and isinstance(row_count, int)
        and not isinstance(row_count, bool)
        and row_count == len(rows)
    )
    scope_ok = isinstance(sql, str) and valid_monthly_sql(sql)
    provenance_ok = (
        isinstance(submitted, str)
        and isinstance(sql, str)
        and submitted.strip().rstrip(";").strip() == sql.strip().rstrip(";").strip()
        and isinstance(executed, str)
        and result.get("sql") == executed
        and result.get("sql_has_explicit_limit") is False
        and type(result.get("applied_row_limit")) is int
        and result.get("applied_row_limit") == MAX_RESULT_ROWS
        and verification.get("sql_limit_provenance_valid") is True
    )

    actual = {}
    if shape_ok:
        for row in rows:
            month = month_key(row["month"])
            count = int_value(row["total_orders"])
            if month is None or count is None or month in actual:
                actual = {}
                break
            actual[month] = count

    monthly_ok = (
        actual == EXPECTED and len(actual) == 23 and sum(actual.values()) == 2618
    )
    peak = (
        [month for month, count in actual.items() if count == max(actual.values())]
        if actual
        else []
    )
    minimum = (
        [month for month, count in actual.items() if count == min(actual.values())]
        if actual
        else []
    )
    extrema_ok = peak == ["2026-06"] and minimum == ["2025-03", "2025-04"]

    answer = state.get("final_answer") or ""
    answer_lc = re.sub(r"\s+", " ", answer.lower())
    peak_text = any(
        term in answer_lc for term in ("june 2026", "jun 2026", "2026-06")
    ) and bool(re.search(r"\b220\b", answer_lc))
    minimum_text = (
        any(term in answer_lc for term in ("march 2025", "mar 2025", "2025-03"))
        and any(term in answer_lc for term in ("april 2025", "apr 2025", "2025-04"))
        and bool(re.search(r"\b71\b", answer_lc))
    )
    answer_ok = peak_text and minimum_text

    calls = Counter(llm.roles)
    used_tools = Counter(call["tool"] for call in mcp.calls)
    missing_roles = sorted(REQUIRED_ROLES - set(calls))
    missing_tools = sorted(REQUIRED_TOOLS - set(used_tools))
    live = result.get("simulation") is not True

    passed = (
        not missing_roles
        and not missing_tools
        and scope_ok
        and provenance_ok
        and shape_ok
        and monthly_ok
        and extrema_ok
        and answer_ok
        and live
        and verification.get("approved") is True
        and verification.get("deterministic_evidence_check") is True
        and evidence.get("tool_name") == "execute_readonly_sql"
        and bool(answer)
    )

    print("\nQwen agent calls:", dict(calls))
    print(
        "Business Analyst / Verifier calls:",
        calls.get("business_analyst", 0),
        "/",
        calls.get("verification_agent", 0),
    )
    print("Real MCP calls:", dict(used_tools))
    print("Discovered MCP tools:", sorted(tools))
    print("Generated SQL:\n", sql)
    print("Submitted SQL matches generated SQL:", provenance_ok)
    print("Unfiltered monthly SQL scope:", scope_ok)
    print("Returned rows:", row_count, "| Exact 23-month evidence match:", monthly_ok)
    print("Monthly total:", sum(actual.values()) if actual else "invalid")
    print("Peak / minimum months:", peak, "/", minimum)
    print("Final answer includes correct extrema:", answer_ok)
    print(
        "Live PostgreSQL:",
        live,
        "| Verifier approved:",
        verification.get("approved"),
        "| Deterministic evidence:",
        verification.get("deterministic_evidence_check"),
    )
    print("Final answer:\n", answer or "(none)")
    print("Missing roles/tools:", missing_roles, "/", missing_tools)
    print("LIVE MONTHLY-TREND ACCEPTANCE:", "PASS" if passed else "NOT PASSED")
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
