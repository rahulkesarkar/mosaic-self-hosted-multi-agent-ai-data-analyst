import asyncio
from types import SimpleNamespace

from mcp import Client

from multi_agent_ai_data_analyst.knowledge.retrieval import RetrievalHit
from multi_agent_ai_data_analyst.mcp_server import create_mcp_server
from multi_agent_ai_data_analyst.sql_validation import SQLValidationError


class FakeExecutor:
    def __init__(self):
        self.calls = []

    def execute(self, sql):
        self.calls.append(sql)

        if (
            sql.lstrip()
            .upper()
            .startswith(("DROP", "DELETE", "UPDATE", "INSERT", "ALTER"))
        ):
            raise SQLValidationError("Rejected by read-only SQL validator")

        if "WITH SALES_LINES AS" in sql.upper():
            normalized = sql.upper()

            if "GROUP BY SEGMENT, CATEGORY" in normalized:
                name = "enterprise x Electronics"
            elif "GROUP BY SEGMENT" in normalized:
                name = "enterprise"
            elif "GROUP BY CATEGORY" in normalized:
                name = "Electronics"
            elif "GROUP BY PRODUCT" in normalized:
                name = "Professional Workstation"
            else:
                return SimpleNamespace(
                    rows=(
                        {
                            "q2_sales_usd": "2032623.76",
                            "q3_sales_usd": "1105289.11",
                        },
                    )
                )

            return SimpleNamespace(
                rows=(
                    {
                        "dimension_name": name,
                        "q2_sales_usd": "2032623.76",
                        "q3_sales_usd": "1105289.11",
                    },
                )
            )

        return SimpleNamespace(
            sql=sql,
            submitted_sql=sql,
            sql_has_explicit_limit=False,
            columns=("answer",),
            rows=({"answer": "42"},),
            row_count=1,
            elapsed_ms=1.2,
            result_bytes=12,
            referenced_tables=("business.orders",),
            applied_row_limit=500,
        )


class FakeRetriever:
    def __init__(self):
        self.calls = []

    def search(self, query, top_k=5):
        self.calls.append((query, top_k))
        return (
            RetrievalHit(
                chunk_id="test-chunk-1",
                source_type="schema_reference",
                source_key="business.orders",
                title="Orders table",
                source_uri="project://business/orders",
                chunk_index=0,
                content="Orders contain order IDs, timestamps and customer IDs.",
                cosine_distance=0.12,
            ),
        )


def make_server():
    executor = FakeExecutor()
    retriever = FakeRetriever()
    return create_mcp_server(executor, retriever), executor, retriever


def call_tool(server, name, arguments):
    async def invoke():
        async with Client(server) as client:
            return await client.call_tool(name, arguments)

    return asyncio.run(invoke())


def list_tools(server):
    async def invoke():
        async with Client(server) as client:
            return await client.list_tools()

    return asyncio.run(invoke())


def tool_data(result):
    assert not result.is_error, result.content
    assert result.structured_content is not None
    return result.structured_content


def test_mcp_server_discovers_three_expected_tools():
    server, _, _ = make_server()
    result = list_tools(server)

    assert {tool.name for tool in result.tools} == {
        "search_business_knowledge",
        "execute_readonly_sql",
        "analyze_sales_decline",
    }


def test_knowledge_search_returns_structured_retrieval_results():
    server, _, retriever = make_server()

    data = tool_data(
        call_tool(
            server,
            "search_business_knowledge",
            {"query": "orders and customers", "top_k": 3},
        )
    )

    assert data["ok"] is True
    assert data["result_count"] == 1
    assert data["hits"][0]["source_key"] == "business.orders"
    assert retriever.calls == [("orders and customers", 3)]


def test_readonly_sql_tool_returns_structured_query_result():
    server, executor, _ = make_server()

    data = tool_data(
        call_tool(
            server,
            "execute_readonly_sql",
            {"sql": "SELECT 42 AS answer"},
        )
    )

    assert data["ok"] is True
    assert data["rows"] == [{"answer": "42"}]
    assert data["referenced_tables"] == ["business.orders"]
    assert data["submitted_sql"] == "SELECT 42 AS answer"
    assert data["executed_sql"] == "SELECT 42 AS answer"
    assert data["sql_has_explicit_limit"] is False
    assert data["applied_row_limit"] == 500
    assert len(executor.calls) == 1


def test_readonly_sql_tool_surfaces_validator_rejection():
    server, executor, _ = make_server()

    data = tool_data(
        call_tool(
            server,
            "execute_readonly_sql",
            {"sql": "DROP TABLE business.orders"},
        )
    )

    assert data["ok"] is False
    assert data["error_type"] == "SQLValidationError"
    assert len(executor.calls) == 1


def test_sales_analysis_tool_runs_five_queries_and_returns_report():
    server, executor, _ = make_server()

    data = tool_data(
        call_tool(
            server,
            "analyze_sales_decline",
            {},
        )
    )

    assert data["ok"] is True
    assert data["scope"] == "synthetic_ecommerce_benchmark"
    assert data["overall"]["q2_sales_usd"] == "2032623.76"
    assert data["overall"]["q3_sales_usd"] == "1105289.11"
    assert data["overall"]["change_pct"] == "-45.6225"
    assert data["all_reconciliations_pass"] is True
    assert len(data["reconciliations"]) == 4
    assert len(executor.calls) == 5
