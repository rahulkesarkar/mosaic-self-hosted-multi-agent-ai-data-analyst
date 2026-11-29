from __future__ import annotations

import asyncio

from mcp import Client

from multi_agent_ai_data_analyst.database.config import DatabaseSettings
from multi_agent_ai_data_analyst.database.engine import create_database_engine
from multi_agent_ai_data_analyst.database.executor import (
    create_read_only_query_executor,
)
from multi_agent_ai_data_analyst.knowledge.embeddings import OllamaEmbeddingClient
from multi_agent_ai_data_analyst.knowledge.retrieval import KnowledgeRetriever
from multi_agent_ai_data_analyst.mcp_server import create_mcp_server

EXPECTED_TOOLS = {
    "search_business_knowledge",
    "execute_readonly_sql",
    "analyze_sales_decline",
}


def read_result(result, label: str) -> dict:
    if result.is_error:
        raise RuntimeError(f"{label} returned an MCP error: {result.content}")

    data = result.structured_content
    if not isinstance(data, dict):
        raise RuntimeError(f"{label} returned no structured result.")

    return data


async def main() -> None:
    settings = DatabaseSettings.from_environment()
    engine = create_database_engine(settings)

    try:
        executor = create_read_only_query_executor(engine)
        embedding_client = OllamaEmbeddingClient()
        retriever = KnowledgeRetriever(engine, embedding_client)
        server = create_mcp_server(executor, retriever)

        async with Client(server) as client:
            print("===== LIVE MCP VERIFICATION =====")

            discovered = await client.list_tools()
            names = {tool.name for tool in discovered.tools}
            if not EXPECTED_TOOLS.issubset(names):
                raise RuntimeError(f"Missing MCP tools: {EXPECTED_TOOLS - names}")

            print("Tool discovery: PASS")

            knowledge = read_result(
                await client.call_tool(
                    "search_business_knowledge",
                    {
                        "query": "orders table columns and customer relationships",
                        "top_k": 3,
                    },
                ),
                "Knowledge search",
            )

            if not knowledge.get("ok") or not knowledge.get("hits"):
                raise RuntimeError("Live knowledge retrieval returned no results.")

            print("Live knowledge retrieval: PASS")
            print("Retrieved documents:", knowledge["result_count"])
            print("Top result:", knowledge["hits"][0]["title"])

            query = "SELECT COUNT(*) AS order_count FROM business.orders"
            sql_data = read_result(
                await client.call_tool(
                    "execute_readonly_sql",
                    {"sql": query},
                ),
                "Safe SQL execution",
            )

            if not sql_data.get("ok"):
                raise RuntimeError(f"Safe SQL execution failed: {sql_data}")

            order_count = int(sql_data["rows"][0]["order_count"])
            if order_count != 2618:
                raise RuntimeError(f"Expected 2618 orders, received {order_count}.")

            print("Safe SQL execution: PASS")
            print("Orders in database:", order_count)
            print("SQL referenced tables:", sql_data["referenced_tables"])

            rejected = read_result(
                await client.call_tool(
                    "execute_readonly_sql",
                    {"sql": "DELETE FROM business.orders"},
                ),
                "Unsafe SQL rejection",
            )

            if rejected.get("ok") or rejected.get("error_type") != "SQLValidationError":
                raise RuntimeError(
                    f"Unsafe SQL was not rejected as expected: {rejected}"
                )

            print("Unsafe SQL rejection: PASS")

            after = read_result(
                await client.call_tool(
                    "execute_readonly_sql",
                    {"sql": query},
                ),
                "Post-rejection database check",
            )

            if int(after["rows"][0]["order_count"]) != order_count:
                raise RuntimeError("Database row count changed after rejected SQL.")

            print("Database unchanged after rejected SQL: PASS")

            analysis = read_result(
                await client.call_tool("analyze_sales_decline", {}),
                "Sales analysis",
            )

            overall = analysis["overall"]
            if overall["q2_sales_usd"] != "2032623.76":
                raise RuntimeError("Q2 sales did not match the verified result.")
            if overall["q3_sales_usd"] != "1105289.11":
                raise RuntimeError("Q3 sales did not match the verified result.")
            if overall["change_pct"] != "-45.6225":
                raise RuntimeError("Sales percentage change did not match.")
            if not analysis["all_reconciliations_pass"]:
                raise RuntimeError("At least one reconciliation check failed.")

            print("Live sales-analysis tool: PASS")
            print("Q2 sales USD:", overall["q2_sales_usd"])
            print("Q3 sales USD:", overall["q3_sales_usd"])
            print("Percentage change:", overall["change_pct"])
            print("Reconciliation checks:", len(analysis["reconciliations"]))

            print("LIVE MCP VERIFICATION: SUCCESS")

    finally:
        engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
