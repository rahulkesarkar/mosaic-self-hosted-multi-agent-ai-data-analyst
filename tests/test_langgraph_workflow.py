from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any

import pytest

from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
    AgentWorkflowError,
    _evidence_for_llm,
    _result_below_server_row_limit,
    _unsupported_top_n_claims,
    run_multi_agent_workflow,
)
from multi_agent_ai_data_analyst.sql_validation import ReadOnlySQLValidator


class FakeLLM:
    def __init__(
        self,
        *,
        analyst_more_evidence: list[bool] | None = None,
        verifier_approvals: list[bool] | None = None,
        invalid_supervisor_decision: bool = False,
        analyst_limitations: list[str] | None = None,
        analyst_follow_up_query: str = (
            "Which additional evidence would help explain this result?"
        ),
        sql_query: str = "SELECT COUNT(*) AS order_count FROM business.orders",
        analysis_type: str = "general_sql",
    ) -> None:
        self.analyst_more_evidence = list(analyst_more_evidence or [])
        self.verifier_approvals = list(verifier_approvals or [])
        self.invalid_supervisor_decision = invalid_supervisor_decision
        self.analyst_limitations = list(analyst_limitations or [])
        self.analyst_follow_up_query = analyst_follow_up_query
        self.sql_query = sql_query
        self.analysis_type = analysis_type
        self.calls: list[str] = []
        self.prompt_records: list[tuple[str, str]] = []
        self.sql_prompts: list[str] = []
        self.generation_options_calls: list[
            tuple[str, dict[str, int | float] | None]
        ] = []

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
        max_tokens: int,
        generation_options: dict[str, int | float] | None = None,
    ) -> dict[str, Any]:
        self.calls.append(system_prompt)
        self.prompt_records.append((system_prompt, user_prompt))
        self.generation_options_calls.append((system_prompt, generation_options))
        role = system_prompt.lower()

        if "langgraph supervisor" in role:
            request = json.loads(user_prompt)
            allowed = request["allowed_next_agents"]
            selected = (
                "not_an_agent" if self.invalid_supervisor_decision else allowed[0]
            )
            return {"next_agent": selected, "rationale": "Deterministic test routing."}

        if "planner agent" in role:
            return {
                "analysis_type": self.analysis_type,
                "research_query": "business.orders table and order count",
                "required_dimensions": ["order count"],
            }

        if "schema research agent" in role:
            return {
                "summary": "The business.orders table contains order records.",
                "relevant_tables": ["business.orders"],
                "relevant_columns": ["order_id"],
                "relationships": [],
                "caveats": [],
            }

        if "sql specialist agent" in role:
            self.sql_prompts.append(user_prompt)
            return {
                "tool_name": "execute_readonly_sql",
                "sql": self.sql_query,
                "reason": "Count order records using the researched business schema.",
            }

        if "business analyst agent" in role:
            more = (
                self.analyst_more_evidence.pop(0)
                if self.analyst_more_evidence
                else False
            )
            return {
                "summary": "The query returned an order count of 42.",
                "findings": ["The returned order count is 42."],
                "limitations": list(self.analyst_limitations),
                "needs_more_evidence": more,
                "follow_up_query": self.analyst_follow_up_query,
            }

        if "verification agent" in role:
            approved = (
                self.verifier_approvals.pop(0) if self.verifier_approvals else True
            )
            return {
                "approved": approved,
                "unsupported_claims": [],
                "missing_evidence": [],
                "verification_notes": "Scripted independent verification.",
            }

        raise AssertionError(f"Unexpected LLM role: {system_prompt}")


class FakeMCPClient:
    def __init__(
        self,
        *,
        reject_sql: bool = False,
        empty_sql_result: bool = False,
        inconsistent_row_count: bool = False,
        inconsistent_row_schema: bool = False,
        contradict_limit_metadata: bool = False,
        fail_knowledge: bool = False,
    ) -> None:
        self.reject_sql = reject_sql
        self.empty_sql_result = empty_sql_result
        self.inconsistent_row_count = inconsistent_row_count
        self.inconsistent_row_schema = inconsistent_row_schema
        self.contradict_limit_metadata = contradict_limit_metadata
        self.validator = ReadOnlySQLValidator({"orders"}, schema="business")
        self.fail_knowledge = fail_knowledge
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        self.calls.append((name, arguments))

        if name == "search_business_knowledge":
            if self.fail_knowledge:
                return SimpleNamespace(is_error=True, structured_content=None)
            return SimpleNamespace(
                is_error=False,
                structured_content={
                    "ok": True,
                    "hits": [
                        {
                            "title": "Orders table",
                            "content": "business.orders contains order records.",
                        }
                    ],
                },
            )

        if name == "execute_readonly_sql":
            if self.reject_sql:
                data = {
                    "ok": False,
                    "error_type": "SQLValidationError",
                    "error": "Rejected by the read-only SQL validator.",
                    "columns": [],
                    "rows": [],
                    "row_count": 0,
                }
            else:
                rows = [] if self.empty_sql_result else [{"order_count": 42}]
                row_count = 0 if self.empty_sql_result else 1
                if self.inconsistent_row_count:
                    row_count += 1
                validated = self.validator.validate(arguments["sql"])
                explicit_limit = validated.sql_has_explicit_limit
                if self.contradict_limit_metadata:
                    explicit_limit = not explicit_limit
                data = {
                    "ok": True,
                    "sql": validated.sql,
                    "executed_sql": validated.sql,
                    "submitted_sql": validated.submitted_sql,
                    "sql_has_explicit_limit": explicit_limit,
                    "applied_row_limit": validated.applied_row_limit,
                    "columns": ["order_count"],
                    "rows": rows,
                    "row_count": row_count,
                    "referenced_tables": list(validated.referenced_tables),
                }
            if self.inconsistent_row_schema:
                data["rows"] = [{"unexpected_column": 42}]
            return SimpleNamespace(is_error=False, structured_content=data)

        raise AssertionError(f"Unexpected MCP tool: {name}")


def run_workflow(
    llm: FakeLLM,
    mcp: FakeMCPClient,
    *,
    question: str = "How many orders are in the business database?",
    force_general_sql: bool = False,
) -> dict[str, Any]:
    return asyncio.run(
        run_multi_agent_workflow(
            question,
            llm,
            mcp,
            thread_id="langgraph-test-thread",
            force_general_sql=force_general_sql,
        )
    )


def _row_limit_test_result(
    *,
    row_count: int = 6,
    explicit_limit: int | None = None,
) -> dict[str, Any]:
    submitted = "SELECT category_name FROM business.categories ORDER BY category_name"
    if explicit_limit is not None:
        submitted += f" LIMIT {explicit_limit}"
        executed = submitted
        applied = min(explicit_limit, 500)
    else:
        executed = submitted + " LIMIT 500"
        applied = 500

    return {
        "ok": True,
        "sql": executed,
        "submitted_sql": submitted,
        "executed_sql": executed,
        "sql_has_explicit_limit": explicit_limit is not None,
        "applied_row_limit": applied,
        "columns": ["category_name"],
        "rows": [{"category_name": f"category-{index}"} for index in range(row_count)],
        "row_count": row_count,
    }


def test_period_comparison_verification_note_correctly_describes_executor_cap() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _period_comparison_verification_note,
    )

    result = _row_limit_test_result(row_count=3)
    submitted = (
        "SELECT customer_segment, "
        "SUM(q2_sales_usd) AS q2_sales_usd, "
        "SUM(q3_sales_usd) AS q3_sales_usd "
        "FROM comparison GROUP BY customer_segment "
        "ORDER BY customer_segment"
    )
    executed = submitted + " LIMIT 500"
    result.update(
        {
            "sql": executed,
            "submitted_sql": submitted,
            "executed_sql": executed,
            "sql_has_explicit_limit": False,
            "applied_row_limit": 500,
            "columns": [
                "customer_segment",
                "q2_sales_usd",
                "q3_sales_usd",
            ],
            "rows": [
                {
                    "customer_segment": "consumer",
                    "q2_sales_usd": "187326.62",
                    "q3_sales_usd": "157817.71",
                },
                {
                    "customer_segment": "enterprise",
                    "q2_sales_usd": "1249253.80",
                    "q3_sales_usd": "476056.68",
                },
                {
                    "customer_segment": "small_business",
                    "q2_sales_usd": "596043.34",
                    "q3_sales_usd": "471414.73",
                },
            ],
            "row_count": 3,
        }
    )
    evidence = {"tool_name": "execute_readonly_sql", "result": result}

    note = _period_comparison_verification_note(evidence, True)

    assert note is not None
    assert "3 returned grouped rows" in note
    assert "500 rows" in note
    assert "did not truncate" in note
    assert "ORDER BY sorts the grouped rows" in note
    assert "does not select a top-N subset" in note
    assert "filters and joins" in note
    assert _period_comparison_verification_note(evidence, False) is None

    explicit = dict(result, sql_has_explicit_limit=True)
    assert (
        _period_comparison_verification_note(
            {"tool_name": "execute_readonly_sql", "result": explicit},
            True,
        )
        is None
    )


def test_unlimited_query_below_automatic_cap_is_proven_complete() -> None:
    result = _row_limit_test_result(row_count=6)
    assert _result_below_server_row_limit(result) is True

    projected = _evidence_for_llm(
        {"tool_name": "execute_readonly_sql", "result": result}
    )
    assert projected["result_below_server_row_limit"] is True


def test_reaching_automatic_cap_does_not_prove_result_completeness() -> None:
    result = _row_limit_test_result(row_count=500)
    assert _result_below_server_row_limit(result) is False


def test_explicit_sql_limit_does_not_prove_full_result_completeness() -> None:
    result = _row_limit_test_result(row_count=6, explicit_limit=10)
    assert _result_below_server_row_limit(result) is False


def test_inconsistent_row_count_does_not_prove_result_completeness() -> None:
    result = _row_limit_test_result(row_count=6)
    result["row_count"] = 7
    assert _result_below_server_row_limit(result) is None


def test_agent_prompts_respect_question_scope_and_row_limit_provenance() -> None:
    llm = FakeLLM()
    mcp = FakeMCPClient()

    run_workflow(
        llm,
        mcp,
        question="Compare Q2 and Q3 sales by customer segment.",
    )

    analyst_user_prompt = next(
        user_prompt
        for system_prompt, user_prompt in llm.prompt_records
        if "business analyst agent" in system_prompt.lower()
    )
    analyst_instruction = json.loads(analyst_user_prompt)["instruction"].lower()
    assert "exactly its requested scope" in analyst_instruction
    assert (
        "do not expand a descriptive comparison into a causal investigation"
        in analyst_instruction
    )
    assert "applied_row_limit" in analyst_instruction
    assert "result_below_server_row_limit" in analyst_instruction
    assert "do not call results top n" in analyst_instruction
    assert "separate finding for every returned group" in analyst_instruction
    assert "plain natural language" in analyst_instruction
    assert "never sql or code" in analyst_instruction

    verifier_user_prompt = next(
        user_prompt
        for system_prompt, user_prompt in llm.prompt_records
        if "verification agent" in system_prompt.lower()
    )
    verifier_instruction = json.loads(verifier_user_prompt)["instructions"].lower()
    assert "cause is unknown is not a causal attribution" in verifier_instruction
    assert "top-n claim is supported only" in verifier_instruction
    assert "actual question" in verifier_instruction
    assert "applied_row_limit" in verifier_instruction
    assert "result_below_server_row_limit" in verifier_instruction


def test_business_analyst_sql_follow_up_is_rejected() -> None:
    llm = FakeLLM(
        analyst_follow_up_query=(
            "SELECT * FROM business.orders WHERE order_status = 'completed'"
        )
    )
    state = run_workflow(llm, FakeMCPClient())

    assert state["analysis"]["follow_up_query"] == ""
    assert state["analysis"]["follow_up_query_rejected_as_sql"] is True


def test_top_n_claim_requires_explicit_ordered_sql_selection() -> None:
    analysis = {
        "summary": "This result covers the top 500 customer segments.",
        "findings": ["Enterprise sales were higher than consumer sales."],
        "limitations": [],
    }
    unordered_sql = {
        "submitted_sql": (
            "SELECT customer_segment, SUM(net_sales) "
            "FROM business.orders GROUP BY customer_segment"
        )
    }
    ranked_sql = {
        "submitted_sql": (
            "SELECT customer_segment, SUM(net_sales) AS sales "
            "FROM business.orders GROUP BY customer_segment "
            "ORDER BY sales DESC LIMIT 5"
        )
    }

    claims = _unsupported_top_n_claims(analysis, unordered_sql)
    assert len(claims) == 1
    assert "does not explicitly order and limit" in claims[0]
    assert _unsupported_top_n_claims(analysis, ranked_sql) == []


def test_graph_runs_all_specialists_and_verifies_before_finalizing() -> None:
    llm = FakeLLM()
    mcp = FakeMCPClient()

    state = run_workflow(llm, mcp)

    assert [name for name, _ in mcp.calls] == [
        "search_business_knowledge",
        "execute_readonly_sql",
    ]
    assert state["verification"]["approved"] is True
    assert "Verification: passed" in state["final_answer"]
    assert [item["after"] for item in state["supervisor_decisions"]] == [
        "start",
        "planner",
        "schema_researcher",
        "sql_specialist",
        "business_analyst",
        "verification_agent",
    ]


def test_graph_performs_at_most_one_additional_research_cycle() -> None:
    llm = FakeLLM(analyst_more_evidence=[True, False])
    mcp = FakeMCPClient()

    state = run_workflow(llm, mcp)

    assert state["research_loops"] == 1
    assert [name for name, _ in mcp.calls].count("search_business_knowledge") == 2
    assert [name for name, _ in mcp.calls].count("execute_readonly_sql") == 2
    assert state["verification"]["approved"] is True


def test_graph_retries_sql_once_after_verification_rejection() -> None:
    llm = FakeLLM(verifier_approvals=[False, True])
    mcp = FakeMCPClient()

    state = run_workflow(llm, mcp)

    assert state["verification_retries"] == 1
    assert [name for name, _ in mcp.calls].count("execute_readonly_sql") == 2
    rejected_route = next(
        item
        for item in state["supervisor_decisions"]
        if item["after"] == "verification_agent"
    )
    assert rejected_route["selected"] == "sql_specialist"
    assert state["verification"]["approved"] is True
    assert "Verification: passed" in state["final_answer"]


def test_monthly_analysis_is_deterministically_reconciled_without_retry() -> None:
    question = (
        "Show monthly order counts across the entire business.orders table. "
        "Include every order and apply no status filters."
    )
    sql = (
        "SELECT DATE_TRUNC('month', order_ts) AS month, "
        "COUNT(*) AS total_orders FROM business.orders "
        "GROUP BY DATE_TRUNC('month', order_ts) ORDER BY month ASC"
    )
    monthly_counts = [
        ("2025-01-01T00:00:00+00:00", 75),
        ("2025-02-01T00:00:00+00:00", 74),
        ("2025-03-01T00:00:00+00:00", 71),
        ("2025-04-01T00:00:00+00:00", 71),
        ("2025-05-01T00:00:00+00:00", 84),
        ("2025-06-01T00:00:00+00:00", 88),
        ("2025-07-01T00:00:00+00:00", 76),
        ("2025-08-01T00:00:00+00:00", 72),
        ("2025-09-01T00:00:00+00:00", 87),
        ("2025-10-01T00:00:00+00:00", 103),
        ("2025-11-01T00:00:00+00:00", 79),
        ("2025-12-01T00:00:00+00:00", 95),
        ("2026-01-01T00:00:00+00:00", 105),
        ("2026-02-01T00:00:00+00:00", 94),
        ("2026-03-01T00:00:00+00:00", 99),
        ("2026-04-01T00:00:00+00:00", 182),
        ("2026-05-01T00:00:00+00:00", 198),
        ("2026-06-01T00:00:00+00:00", 220),
        ("2026-07-01T00:00:00+00:00", 166),
        ("2026-08-01T00:00:00+00:00", 157),
        ("2026-09-01T00:00:00+00:00", 152),
        ("2026-10-01T00:00:00+00:00", 142),
        ("2026-11-01T00:00:00+00:00", 128),
    ]
    rows = [{"month": month, "total_orders": count} for month, count in monthly_counts]
    assert len(rows) == 23
    assert sum(row["total_orders"] for row in rows) == 2618

    rejected_claims = [
        "The report incorrectly describes all monthly orders as completed.",
        "The reported peak and minimum values contradict the returned rows.",
    ]
    missing_items = [
        "Reconcile all 23 monthly groups before asserting totals and extrema."
    ]
    rejection_notes = (
        "Use the complete returned monthly result to recompute totals and extrema."
    )

    class MonthlyTrendLLM(FakeLLM):
        def __init__(self) -> None:
            super().__init__(sql_query=sql)
            self.analyst_reports = [
                {
                    "summary": "Completed orders peaked in May 2026 at 185.",
                    "findings": [
                        "Only completed orders are represented.",
                        "February 2025 had the lowest count: 70.",
                    ],
                    "limitations": [],
                    "needs_more_evidence": False,
                    "follow_up_query": "",
                },
                {
                    "summary": (
                        "All statuses are represented in 23 monthly groups "
                        "totaling 2,618 orders. June 2026 was highest at 220. "
                        "March and April 2025 tied for lowest at 71 each."
                    ),
                    "findings": [
                        "The monthly counts reconcile to 2,618 orders.",
                        "June 2026 had the highest count: 220.",
                        "March and April 2025 tied for lowest: 71 each.",
                        "No order-status filter was applied.",
                    ],
                    "limitations": [
                        "The results are descriptive and do not establish causes."
                    ],
                    "needs_more_evidence": False,
                    "follow_up_query": "",
                },
            ]
            self.verifier_reviews = [
                {
                    "approved": False,
                    "unsupported_claims": rejected_claims,
                    "missing_evidence": missing_items,
                    "verification_notes": rejection_notes,
                },
                {
                    "approved": True,
                    "unsupported_claims": [],
                    "missing_evidence": [],
                    "verification_notes": (
                        "Corrected report supported by all result rows."
                    ),
                },
            ]

        def generate_json(
            self,
            system_prompt: str,
            user_prompt: str,
            response_schema: dict[str, Any],
            max_tokens: int,
            generation_options: dict[str, int | float] | None = None,
        ) -> dict[str, Any]:
            role = system_prompt.lower()
            if "business analyst agent" in role or "verification agent" in role:
                self.calls.append(system_prompt)
                self.prompt_records.append((system_prompt, user_prompt))
                self.generation_options_calls.append(
                    (system_prompt, generation_options)
                )
                if "business analyst agent" in role:
                    return self.analyst_reports.pop(0)
                return self.verifier_reviews.pop(0)
            return super().generate_json(
                system_prompt,
                user_prompt,
                response_schema,
                max_tokens,
                generation_options,
            )

    class MonthlyTrendMCP(FakeMCPClient):
        async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
            result = await super().call_tool(name, arguments)
            if name == "execute_readonly_sql" and not result.is_error:
                result.structured_content.update(
                    {
                        "columns": ["month", "total_orders"],
                        "rows": rows,
                        "row_count": len(rows),
                    }
                )
            return result

    llm = MonthlyTrendLLM()
    mcp = MonthlyTrendMCP()
    state = run_workflow(llm, mcp, question=question)

    analyst_prompts = [
        json.loads(user_prompt)
        for system_prompt, user_prompt in llm.prompt_records
        if "business analyst agent" in system_prompt.lower()
    ]
    assert len(analyst_prompts) == 1
    assert state["verification_retries"] == 0
    assert state["verification"]["model_approved"] is False
    assert state["verification"]["approved"] is True
    assert state["verification"]["deterministic_evidence_check"] is True
    assert (
        state["verification"]["all_status_monthly_order_trend_contract_valid"] is True
    )

    expected_sql = (
        "SELECT DATE_TRUNC('month', order_ts) AS month, "
        "COUNT(*) AS total_orders FROM business.orders "
        "GROUP BY DATE_TRUNC('month', order_ts) ORDER BY month ASC"
    )
    assert state["sql_decision"]["sql"] == expected_sql
    assert state["evidence"]["result"]["submitted_sql"] == expected_sql
    assert "WHERE" not in expected_sql.upper()

    summary = state["analysis"]["summary"]
    assert "23 calendar months" in summary
    assert "2,618 orders" in summary
    assert "June 2026 (220)" in summary
    assert "March 2025, April 2025 (71)" in summary

    assert [name for name, _ in mcp.calls].count("execute_readonly_sql") == 1
    assert "Verification: passed" in state["final_answer"]


def test_verification_retry_completes_after_additional_research_cycle() -> None:
    llm = FakeLLM(
        analyst_more_evidence=[True, False, False],
        verifier_approvals=[False, True],
    )
    mcp = FakeMCPClient()

    state = run_workflow(llm, mcp)

    assert state["route_count"] == 12
    assert state["route_count"] > 10
    assert state["verification_retries"] == 1
    assert [name for name, _ in mcp.calls].count("execute_readonly_sql") == 3

    verification_routes = [
        item
        for item in state["supervisor_decisions"]
        if item["after"] == "verification_agent"
    ]
    assert [item["selected"] for item in verification_routes] == [
        "sql_specialist",
        "finalizer",
    ]
    assert state["verification"]["approved"] is True
    assert "Verification: passed" in state["final_answer"]


def test_rejected_sql_is_repaired_once_then_fails_closed() -> None:
    llm = FakeLLM()
    mcp = FakeMCPClient(reject_sql=True)
    state = run_workflow(llm, mcp)

    assert state["sql_repair_attempts"] == 1
    assert [name for name, _ in mcp.calls].count("execute_readonly_sql") == 2
    assert not any("verification agent" in call.lower() for call in llm.calls)
    assert "SQL validator rejected the submitted query" in state["final_answer"]
    assert "Rejected by the read-only SQL validator." in state["final_answer"]
    assert "No business finding was inferred" in state["final_answer"]
    assert "Verification: passed" not in state["final_answer"]


def test_empty_query_result_with_valid_columns_is_valid_evidence() -> None:
    llm = FakeLLM()
    mcp = FakeMCPClient(empty_sql_result=True)

    state = run_workflow(llm, mcp)

    assert state["verification"]["approved"] is True
    assert state["evidence"]["result"]["rows"] == []
    assert state["evidence"]["result"]["columns"] == ["order_count"]


def test_inconsistent_query_row_count_fails_deterministic_verification() -> None:
    llm = FakeLLM()
    mcp = FakeMCPClient(inconsistent_row_count=True)

    state = run_workflow(llm, mcp)

    assert state["verification"]["model_approved"] is True
    assert state["verification"]["deterministic_evidence_check"] is False
    assert state["verification"]["approved"] is False
    assert "Unverified findings are withheld." in state["final_answer"]


def test_invalid_supervisor_route_falls_back_to_an_allowed_agent() -> None:
    llm = FakeLLM(invalid_supervisor_decision=True)
    mcp = FakeMCPClient()

    state = run_workflow(llm, mcp)

    first_decision = state["supervisor_decisions"][0]
    assert first_decision["model_decision_valid"] is False
    assert first_decision["selected"] == "planner"
    assert state["verification"]["approved"] is True


def test_mcp_transport_error_fails_closed() -> None:
    llm = FakeLLM()
    mcp = FakeMCPClient(fail_knowledge=True)

    with pytest.raises(AgentWorkflowError, match="reported an error"):
        run_workflow(llm, mcp)


def test_general_sql_finalizer_ignores_unsupported_analyst_limitations() -> None:
    llm = FakeLLM(
        analyst_limitations=[
            "Orders may have been archived or deleted after the query."
        ]
    )
    state = run_workflow(llm, FakeMCPClient())
    answer = state["final_answer"]

    assert state["verification"]["approved"] is True
    assert "order_count = 42" in answer
    assert "archived" not in answer.casefold()
    assert "deleted" not in answer.casefold()
    assert "source-table completeness" in answer
    assert "business validity" in answer


def test_query_row_keys_must_match_declared_columns() -> None:
    llm = FakeLLM(verifier_approvals=[True, True])
    mcp = FakeMCPClient(inconsistent_row_schema=True)
    state = run_workflow(llm, mcp)

    assert state["verification"]["model_approved"] is True
    assert state["verification"]["deterministic_evidence_check"] is False
    assert state["verification"]["approved"] is False
    assert "Unverified findings are withheld." in state["final_answer"]


def test_general_sql_finalizer_reports_submitted_and_executed_sql_separately() -> None:
    state = run_workflow(FakeLLM(), FakeMCPClient())
    result = state["evidence"]["result"]
    submitted_sql = result["submitted_sql"]
    executed_sql = result["executed_sql"]

    assert submitted_sql != executed_sql
    assert f"Submitted SQL: {submitted_sql}" in state["final_answer"]
    assert f"Executed SQL: {executed_sql}" in state["final_answer"]
    assert f"Executed SQL: {submitted_sql}" not in state["final_answer"].splitlines()


def test_default_executor_limit_is_not_an_explicit_sql_limit() -> None:
    state = run_workflow(FakeLLM(), FakeMCPClient())
    result = state["evidence"]["result"]
    assert "LIMIT" not in result["submitted_sql"].upper()
    assert "LIMIT 500" in result["executed_sql"].upper()
    assert result["sql_has_explicit_limit"] is False
    assert result["applied_row_limit"] == 500
    assert state["verification"]["sql_limit_provenance_valid"] is True
    assert state["verification"]["approved"] is True


def test_explicit_small_sql_limit_is_preserved() -> None:
    query = "SELECT COUNT(*) AS order_count FROM business.orders LIMIT 25"
    state = run_workflow(FakeLLM(sql_query=query), FakeMCPClient())
    result = state["evidence"]["result"]
    assert result["sql_has_explicit_limit"] is True
    assert result["applied_row_limit"] == 25
    assert "LIMIT 25" in result["executed_sql"].upper()
    assert state["verification"]["sql_limit_provenance_valid"] is True
    assert state["verification"]["approved"] is True


def test_explicit_large_sql_limit_is_capped_and_identified() -> None:
    query = "SELECT COUNT(*) AS order_count FROM business.orders LIMIT 1000"
    state = run_workflow(FakeLLM(sql_query=query), FakeMCPClient())
    result = state["evidence"]["result"]
    assert result["sql_has_explicit_limit"] is True
    assert "LIMIT 1000" in result["submitted_sql"].upper()
    assert "LIMIT 500" in result["executed_sql"].upper()
    assert result["applied_row_limit"] == 500
    assert state["verification"]["sql_limit_provenance_valid"] is True
    assert state["verification"]["approved"] is True


def test_contradictory_sql_limit_provenance_fails_closed() -> None:
    state = run_workflow(FakeLLM(), FakeMCPClient(contradict_limit_metadata=True))
    assert state["verification"]["model_approved"] is True
    assert state["verification"]["sql_limit_provenance_valid"] is False
    assert state["verification"]["deterministic_evidence_check"] is False
    assert state["verification"]["approved"] is False
    assert "Unverified findings are withheld." in state["final_answer"]


class RepairFakeLLM(FakeLLM):
    """Return an unqualified query first, then repair it using workflow feedback."""

    def __init__(self) -> None:
        super().__init__(sql_query="SELECT COUNT(*) AS order_count FROM orders")
        self.sql_specialist_calls = 0
        self.sql_prompts: list[str] = []

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
        max_tokens: int,
        generation_options: dict[str, int | float] | None = None,
    ) -> dict[str, Any]:
        result = super().generate_json(
            system_prompt,
            user_prompt,
            response_schema,
            max_tokens,
            generation_options=generation_options,
        )
        if "sql specialist agent" in system_prompt.lower():
            self.sql_specialist_calls += 1
            self.sql_prompts.append(user_prompt)
            if self.sql_specialist_calls == 2:
                result["sql"] = "SELECT COUNT(*) AS order_count FROM business.orders"
        return result


class DatabaseErrorMCPClient(FakeMCPClient):
    def __init__(self, sqlstate: str, failures: int = 1) -> None:
        super().__init__()
        self.database_sqlstate = sqlstate
        self.database_failures = failures
        self.database_attempts = 0

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        if name != "execute_readonly_sql":
            return await super().call_tool(name, arguments)
        self.database_attempts += 1
        if self.database_attempts <= self.database_failures:
            self.calls.append((name, arguments))
            return SimpleNamespace(
                is_error=False,
                structured_content={
                    "ok": False,
                    "error_type": "QueryExecutionError",
                    "error": "Database query failed (simulated).",
                    "sqlstate": self.database_sqlstate,
                    "columns": [],
                    "rows": [],
                    "row_count": 0,
                },
            )
        return await super().call_tool(name, arguments)


class LargeRetrievalDatabaseErrorMCPClient(DatabaseErrorMCPClient):
    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        if name == "search_business_knowledge":
            self.calls.append((name, arguments))
            return SimpleNamespace(
                is_error=False,
                structured_content={
                    "ok": True,
                    "hits": [
                        {
                            "title": "Oversized retrieval record",
                            "content": "retrieved schema context " * 5000,
                        }
                    ],
                },
            )
        return await super().call_tool(name, arguments)


class QualificationRepairMCPClient(FakeMCPClient):
    """Reject unqualified tables as the real SQL validator does."""

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> Any:
        sql = str(arguments.get("sql", ""))
        if (
            name == "execute_readonly_sql"
            and "FROM orders" in sql
            and "FROM business.orders" not in sql
        ):
            self.calls.append((name, arguments))
            return SimpleNamespace(
                is_error=False,
                structured_content={
                    "ok": False,
                    "error_type": "SQLValidationError",
                    "error": (
                        "Tables must be explicitly qualified with "
                        "the 'business' schema."
                    ),
                    "columns": [],
                    "rows": [],
                    "row_count": 0,
                },
            )
        return await super().call_tool(name, arguments)


class SQLResearchQueryFakeLLM(FakeLLM):
    """Simulate a planner that incorrectly places SQL in research_query."""

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
        max_tokens: int,
        generation_options: dict[str, int | float] | None = None,
    ) -> dict[str, Any]:
        result = super().generate_json(
            system_prompt,
            user_prompt,
            response_schema,
            max_tokens,
            generation_options=generation_options,
        )
        if "planner agent" in system_prompt.lower():
            result["research_query"] = "SELECT COUNT(*) FROM orders;"
        return result


def test_sql_shaped_planner_research_query_falls_back_to_question() -> None:
    llm = SQLResearchQueryFakeLLM()
    mcp = FakeMCPClient()
    run_workflow(llm, mcp)

    knowledge_calls = [
        arguments
        for name, arguments in mcp.calls
        if name == "search_business_knowledge"
    ]
    assert len(knowledge_calls) == 1
    assert knowledge_calls[0]["query"] == (
        "How many orders are in the business database?"
    )


def test_sql_validation_rejection_gets_one_successful_repair() -> None:
    llm = RepairFakeLLM()
    mcp = QualificationRepairMCPClient()
    state = run_workflow(llm, mcp)

    assert state["sql_repair_attempts"] == 1
    assert llm.sql_specialist_calls == 2
    assert [name for name, _ in mcp.calls].count("execute_readonly_sql") == 2
    assert state["verification"]["approved"] is True
    assert state["evidence"]["result"]["ok"] is True
    assert state["evidence"]["result"]["submitted_sql"] == (
        "SELECT COUNT(*) AS order_count FROM business.orders"
    )

    captured_prompts = [json.loads(raw) for raw in llm.sql_prompts]
    repair_prompt = next(
        (prompt for prompt in captured_prompts if prompt.get("sql_repair_feedback")),
        None,
    )
    assert repair_prompt is not None
    feedback = repair_prompt["sql_repair_feedback"]
    assert feedback["attempt"] == 1
    assert feedback["previous_sql"] == ("SELECT COUNT(*) AS order_count FROM orders")
    assert "explicitly qualified" in feedback["validator_error"]
    assert "business.<table_name>" in repair_prompt["instructions"]


def test_allowlisted_postgres_error_gets_one_repair() -> None:
    llm = RepairFakeLLM()
    mcp = DatabaseErrorMCPClient("42703", failures=1)
    state = run_workflow(llm, mcp)

    assert state["sql_repair_attempts"] == 1
    assert llm.sql_specialist_calls == 2
    assert mcp.database_attempts == 2
    assert state["evidence"]["result"]["ok"] is True
    assert state["verification"]["approved"] is True

    prompts = [json.loads(raw) for raw in llm.sql_prompts]
    repair_prompt = next(
        (item for item in prompts if item.get("sql_repair_feedback")), None
    )
    assert repair_prompt is not None
    feedback = repair_prompt["sql_repair_feedback"]
    assert feedback["sqlstate"] == "42703"
    assert feedback["error_type"] == "QueryExecutionError"


def test_large_retrieval_context_preserves_sql_repair_feedback() -> None:
    llm = RepairFakeLLM()
    mcp = LargeRetrievalDatabaseErrorMCPClient("42703", failures=1)
    state = run_workflow(llm, mcp)

    assert state["sql_repair_attempts"] == 1
    assert mcp.database_attempts == 2
    assert state["evidence"]["result"]["ok"] is True

    prompts = [json.loads(raw) for raw in llm.sql_prompts]
    repair_prompt = next(
        (item for item in prompts if item.get("sql_repair_feedback")), None
    )
    assert repair_prompt is not None
    assert len(json.dumps(repair_prompt, ensure_ascii=False)) <= 8500
    assert repair_prompt["sql_repair_feedback"]["sqlstate"] == "42703"
    assert repair_prompt["sql_repair_feedback"]["previous_sql"] == (
        "SELECT COUNT(*) AS order_count FROM orders"
    )
    retrieved_excerpts = repair_prompt.get("retrieved_excerpts")
    assert retrieved_excerpts is None or retrieved_excerpts.get("truncated") is True
    instructions = repair_prompt["instructions"]
    assert "customer_segment_at_order" in instructions
    assert "SELECT COUNT(*) AS total_orders FROM business.orders" in instructions
    assert "SUM(CASE WHEN o.order_ts" in instructions
    assert "Do not use SQL FILTER clauses." in instructions
    assert "q2_net_merchandise_sales_usd" not in instructions
    assert "q3_net_merchandise_sales_usd" not in instructions
    assert "TO_CHAR(DATE_TRUNC(" not in instructions
    assert "top-five product decline" not in instructions


def test_allowlisted_postgres_error_is_retried_only_once() -> None:
    llm = RepairFakeLLM()
    mcp = DatabaseErrorMCPClient("42P01", failures=2)
    state = run_workflow(llm, mcp)

    assert state["sql_repair_attempts"] == 1
    assert llm.sql_specialist_calls == 2
    assert mcp.database_attempts == 2
    assert state["evidence"]["result"]["ok"] is False
    assert state["evidence"]["result"]["sqlstate"] == "42P01"
    assert "No business finding was inferred" in state["final_answer"]


def test_non_allowlisted_postgres_error_fails_closed_without_retry() -> None:
    llm = RepairFakeLLM()
    mcp = DatabaseErrorMCPClient("42501", failures=1)
    state = run_workflow(llm, mcp)

    assert state["sql_repair_attempts"] == 0
    assert llm.sql_specialist_calls == 1
    assert mcp.database_attempts == 1
    assert state["evidence"]["result"]["sqlstate"] == "42501"
    assert "No business finding was inferred" in state["final_answer"]


def test_repeated_unqualified_sql_is_normalized_on_the_bounded_retry() -> None:
    original_sql = "SELECT COUNT(*) AS order_count FROM orders"
    llm = FakeLLM(sql_query=original_sql)
    mcp = QualificationRepairMCPClient()

    state = run_workflow(llm, mcp)

    sql_calls = [
        arguments["sql"]
        for name, arguments in mcp.calls
        if name == "execute_readonly_sql"
    ]

    assert len(sql_calls) == 2
    assert sql_calls[0] == original_sql
    assert "FROM business.orders" in sql_calls[1]
    assert state["sql_repair_attempts"] == 1
    assert state["sql_decision"]["sql"] == original_sql
    assert state["sql_decision"]["sql_submitted_to_mcp"] == sql_calls[1]
    assert state["sql_decision"]["sql_normalization_applied"] is True
    assert state["evidence"]["result"]["ok"] is True
    assert state["verification"]["approved"] is True


def test_successful_sql_does_not_consume_repair_attempt() -> None:
    state = run_workflow(FakeLLM(), FakeMCPClient())

    assert state["sql_repair_attempts"] == 0
    assert state["verification"]["approved"] is True


def test_benchmark_sql_mode_overrides_sales_decline_planner_choice() -> None:
    llm = FakeLLM(analysis_type="sales_decline")
    mcp = FakeMCPClient()
    state = run_workflow(llm, mcp, force_general_sql=True)

    assert state["plan"]["model_selected_analysis_type"] == "sales_decline"
    assert state["plan"]["analysis_type"] == "general_sql"
    tool_names = [name for name, _ in mcp.calls]
    assert "execute_readonly_sql" in tool_names
    assert "analyze_sales_decline" not in tool_names


def test_sql_specialist_prompt_requires_aliases_and_grounded_sales_schema() -> None:
    llm = FakeLLM()
    run_workflow(llm, FakeMCPClient())
    assert len(llm.sql_prompts) == 1

    prompt = json.loads(llm.sql_prompts[0])
    instructions = prompt["instructions"]
    schema = prompt["authoritative_schema_reference"]

    assert "Explicitly alias every selected expression" in instructions
    assert "COUNT(*) AS total_orders" in instructions
    assert "no markdown, code fences, comments, prose" in instructions
    assert "order_status" in schema
    assert "customer_segment_at_order" in schema
    assert "category_id_at_order" in schema
    assert "discount_amount" in schema
    assert "2026-04-01 inclusive to 2026-07-01 exclusive" in schema


def test_sql_specialist_receives_reproducible_generation_options() -> None:
    llm = FakeLLM()
    run_workflow(llm, FakeMCPClient())

    sql_calls = [
        options
        for system_prompt, options in llm.generation_options_calls
        if "sql specialist agent" in system_prompt.lower()
    ]
    other_calls = [
        options
        for system_prompt, options in llm.generation_options_calls
        if "sql specialist agent" not in system_prompt.lower()
    ]

    assert sql_calls == [{"temperature": 0.0, "seed": 42}]
    assert other_calls
    assert all(options is None for options in other_calls)


def test_sql_specialist_schema_omits_free_form_reason():
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        SQL_SPECIALIST_SCHEMA,
    )

    assert set(SQL_SPECIALIST_SCHEMA["properties"]) == {"tool_name", "sql"}
    assert SQL_SPECIALIST_SCHEMA["required"] == ["tool_name", "sql"]
    assert SQL_SPECIALIST_SCHEMA["additionalProperties"] is False


@pytest.mark.parametrize(
    ("question", "required", "forbidden"),
    [
        (
            "How many order records exist in the orders table?",
            "SELECT COUNT(*) AS total_orders FROM business.orders",
            "SELECT COUNT(*) AS completed_orders",
        ),
        (
            "How many orders have completed status?",
            "SELECT COUNT(*) AS completed_orders",
            "SELECT COUNT(*) AS total_orders",
        ),
        (
            "How many completed orders were placed in each calendar quarter?",
            "DATE_TRUNC('quarter', o.order_ts AT TIME ZONE 'UTC')",
            "q2_sales_usd",
        ),
        (
            "What was Net Merchandise Sales (USD) in Q2 2026?",
            "q2_net_merchandise_sales_usd",
            "q3_net_merchandise_sales_usd",
        ),
        (
            "What was Net Merchandise Sales (USD) in Q3 2026?",
            "q3_net_merchandise_sales_usd",
            "q2_net_merchandise_sales_usd",
        ),
        (
            "Compare Q2 and Q3 2026 Net Merchandise Sales (USD), "
            "including absolute and percentage change.",
            "ROUND(q3_sales_usd - q2_sales_usd, 2)",
            "q2_net_merchandise_sales_usd",
        ),
        (
            "Compare Q2 and Q3 2026 Net Merchandise Sales (USD) "
            "by the customer segment recorded at order time.",
            "GROUP BY customer_segment",
            "GROUP BY category_name",
        ),
        (
            "Compare Q2 and Q3 2026 Net Merchandise Sales (USD) "
            "by historical product category.",
            "GROUP BY category_name",
            "GROUP BY customer_segment",
        ),
        (
            "Which five products had the largest absolute decline in "
            "Net Merchandise Sales (USD) from Q2 to Q3 2026?",
            "ORDER BY change_usd ASC",
            "GROUP BY category_name",
        ),
    ],
)
def test_sql_specialist_prompt_selects_relevant_metric_contract(
    question: str,
    required: str,
    forbidden: str,
) -> None:
    llm = FakeLLM()
    run_workflow(llm, FakeMCPClient(), question=question)

    prompts = [json.loads(raw) for raw in llm.sql_prompts]
    assert len(prompts) == 1
    prompt = prompts[0]
    instructions = prompt["instructions"]

    assert required in instructions
    assert forbidden not in instructions
    assert len(json.dumps(prompt, ensure_ascii=False)) <= 8500


def test_q2_q3_prompt_uses_single_aggregate_query_template() -> None:
    llm = FakeLLM()
    question = (
        "Compare Q2 and Q3 2026 Net Merchandise Sales (USD), "
        "including absolute and percentage change."
    )
    run_workflow(llm, FakeMCPClient(), question=question)
    prompt = json.loads(llm.sql_prompts[0])
    instructions = prompt["instructions"]

    assert "WITH period_sales AS (" in instructions
    assert "SUM(CASE" in instructions
    assert "AS q2_sales_usd" in instructions
    assert "AS q3_sales_usd" in instructions
    assert "AS absolute_change_usd" in instructions
    assert "AS percentage_change" in instructions
    assert "JOIN business.order_items AS oi ON oi.order_id = o.order_id" in instructions
    assert "FROM business.categories" not in instructions
    assert "FROM business.products" not in instructions
    assert "The CTE must aggregate to one row." in instructions
    assert "Do not append a closing brace." in instructions


@pytest.mark.parametrize(
    ("question", "required", "forbidden"),
    [
        (
            "How many orders have completed status?",
            (
                "SELECT COUNT(*) AS completed_orders",
                "WHERE order_status = 'completed'",
                "Count all completed orders across all dates.",
            ),
            ("order_ts >=", "2026-04-01"),
        ),
        (
            "How many completed orders were placed in each calendar quarter?",
            (
                "DATE_TRUNC('quarter', o.order_ts AT TIME ZONE 'UTC')",
                "'YYYY-\"Q\"Q'",
                "GROUP BY 1",
                "ORDER BY 1",
                "Do not add date filters",
            ),
            ("WHERE quarter", "TO_CHAR(o.order_ts"),
        ),
        (
            "Compare Q2 and Q3 2026 Net Merchandise Sales (USD) "
            "by the customer segment recorded at order time.",
            (
                "o.customer_segment_at_order::text AS customer_segment",
                "SUM(CASE WHEN order_ts <",
                "SUM(CASE WHEN order_ts >=",
                "GROUP BY customer_segment",
                "ORDER BY customer_segment",
            ),
            ("business.categories", "business.products"),
        ),
        (
            "Compare Q2 and Q3 2026 Net Merchandise Sales (USD) "
            "by historical product category.",
            (
                "c.category_name::text AS category_name",
                "c.category_id = oi.category_id_at_order",
                "GROUP BY category_name",
                "ORDER BY category_name",
            ),
            ("o.customer_segment_at_order", "p.category_id"),
        ),
        (
            "Which five products had the largest absolute decline in "
            "Net Merchandise Sales (USD) from Q2 to Q3 2026?",
            (
                "p.product_id = oi.product_id",
                "ROUND(oi.quantity * oi.unit_price, 2)",
                "GROUP BY product_name",
                "ROUND(q2_sales_raw, 2) AS q2_sales_usd",
                "ROUND(q3_sales_raw, 2) AS q3_sales_usd",
                "ROUND(q3_sales_raw - q2_sales_raw, 2) AS change_usd",
                "ORDER BY change_usd ASC, product_name ASC",
                "LIMIT 5",
            ),
            ("p.product_id = q2_sales", "ABS("),
        ),
    ],
)
def test_failed_case_contracts_follow_gold_aggregation_semantics(
    question: str,
    required: tuple[str, ...],
    forbidden: tuple[str, ...],
) -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _metric_specific_sql_instructions,
    )

    contract = _metric_specific_sql_instructions(question)
    for fragment in required:
        assert fragment in contract, f"Missing contract fragment: {fragment}"
    for fragment in forbidden:
        assert fragment not in contract, f"Unexpected contract fragment: {fragment}"


def test_deterministic_q2_q3_comparisons_correct_segment_arithmetic() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _apply_deterministic_period_comparisons,
        _derive_period_comparisons,
    )

    result = {
        "row_count": 3,
        "rows": [
            {
                "customer_segment": "consumer",
                "q2_sales_usd": "187326.62",
                "q3_sales_usd": "157817.71",
            },
            {
                "customer_segment": "enterprise",
                "q2_sales_usd": "1249253.80",
                "q3_sales_usd": "476056.68",
            },
            {
                "customer_segment": "small_business",
                "q2_sales_usd": "596043.34",
                "q3_sales_usd": "471414.73",
            },
        ],
    }
    comparisons = _derive_period_comparisons(result)
    assert [x["change_q3_minus_q2_usd"] for x in comparisons] == [
        "-29508.91",
        "-773197.12",
        "-124628.61",
    ]
    analysis = {
        "summary": "Wrong arithmetic",
        "findings": ["Wrong deltas"],
        "limitations": [],
    }
    assert _apply_deterministic_period_comparisons(analysis, {"result": result}) is True
    rendered = " ".join([analysis["summary"], *analysis["findings"]])
    for amount in ("$29,508.91", "$773,197.12", "$124,628.61"):
        assert amount in rendered
    assert "$2,544.91" not in rendered
    assert "$1,247.61" not in rendered
    assert len(analysis["findings"]) == 3


def test_verifier_normalization_removes_claims_outside_segment_evidence() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _normalize_analysis_for_verifier,
    )

    result = {
        "row_count": 3,
        "rows": [
            {
                "customer_segment": "consumer",
                "q2_sales_usd": "187326.62",
                "q3_sales_usd": "157817.71",
            },
            {
                "customer_segment": "enterprise",
                "q2_sales_usd": "1249253.80",
                "q3_sales_usd": "476056.68",
            },
            {
                "customer_segment": "small_business",
                "q2_sales_usd": "596043.34",
                "q3_sales_usd": "471414.73",
            },
        ],
    }
    original = {
        "summary": "Electronics and Professional Workstation drove the decline.",
        "findings": [
            "Electronics declined by an unsupported amount.",
            "Professional Workstation declined by an unsupported amount.",
        ],
        "limitations": ["The underlying cause of the decline is not established."],
    }

    normalized, applied = _normalize_analysis_for_verifier(original, {"result": result})

    rendered = " ".join([normalized["summary"], *normalized["findings"]])
    assert applied is True
    assert len(normalized["findings"]) == 3
    assert "Electronics" not in rendered
    assert "Professional Workstation" not in rendered
    assert "$29,508.91" in rendered
    assert "$773,197.12" in rendered
    assert "$124,628.61" in rendered
    assert (
        "decreased in all 3 returned customer segment groups" in normalized["summary"]
    )
    assert normalized["limitations"] == original["limitations"]


def test_row_cap_limitation_corrected_when_verified_cap_not_reached() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _correct_row_limit_limitations,
    )

    result = _row_limit_test_result(row_count=3)
    analysis = {
        "limitations": [
            "Other categories not included in the top 500 result are not reported."
        ]
    }
    assert _correct_row_limit_limitations(analysis, {"result": result}) is True
    text = " ".join(analysis["limitations"]).casefold()
    assert "top 500" not in text
    assert "returned 3 rows" in text
    assert "did not truncate" in text


def test_row_cap_normalizer_preserves_a_smaller_top_n_claim() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _correct_row_limit_limitations,
    )

    result = _row_limit_test_result(row_count=3)
    analysis = {"limitations": ["Only the top 5 rows are included."]}
    original = list(analysis["limitations"])

    assert _correct_row_limit_limitations(analysis, {"result": result}) is False
    assert analysis["limitations"] == original


def test_verifier_projection_excludes_prospective_follow_up() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _analyst_report_for_verifier,
    )

    report = _analyst_report_for_verifier(
        {
            "summary": "Sales decreased across the returned segments.",
            "findings": ["Enterprise decreased by $773,197.12."],
            "limitations": ["The query does not measure causal drivers."],
            "follow_up_query": "Investigate churn and discount rates.",
            "follow_up_query_rejected_as_sql": False,
            "needs_more_evidence": False,
        }
    )
    assert "summary" in report and "findings" in report
    assert "limitations" in report
    assert "follow_up_query" not in report
    assert "follow_up_query_rejected_as_sql" not in report
    assert "needs_more_evidence" not in report


def test_scope_only_driver_limitation_uses_neutral_wording() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _correct_scope_only_driver_limitation,
    )

    analysis = {
        "limitations": [
            "The decline is attributed to the specific time period filter; "
            "underlying drivers are not identified."
        ]
    }
    assert _correct_scope_only_driver_limitation(analysis) is True
    text = analysis["limitations"][0].casefold()
    assert "descriptive comparison" in text
    assert "do not measure" in text
    assert "attributed to" not in text


def test_deterministic_product_analysis_requires_verified_ordered_top_five() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _deterministic_top_product_analysis,
    )

    sql = (
        "SELECT product_name, q2_sales_usd, q3_sales_usd, change_usd "
        "FROM business.products ORDER BY change_usd ASC LIMIT 5"
    )
    rows = [
        {
            "product_name": f"Product {i}",
            "q2_sales_usd": str(100 - i),
            "q3_sales_usd": str(50 - i),
            "change_usd": str(-50 + i),
        }
        for i in range(5)
    ]
    result = {
        "ok": True,
        "sql": sql,
        "submitted_sql": sql,
        "executed_sql": sql,
        "sql_has_explicit_limit": True,
        "applied_row_limit": 5,
        "row_count": 5,
        "rows": rows,
    }
    report = _deterministic_top_product_analysis({"result": result})
    assert report is not None
    assert len(report["findings"]) == 5
    assert report["analysis_fallback_used"] is True
    assert "Product 0" in report["findings"][0]

    unranked = dict(
        result,
        submitted_sql=sql.replace(" ORDER BY change_usd ASC", ""),
        sql=sql.replace(" ORDER BY change_usd ASC", ""),
        executed_sql=sql.replace(" ORDER BY change_usd ASC", ""),
    )
    assert _deterministic_top_product_analysis({"result": unranked}) is None


def test_unfiltered_order_count_ignores_automatic_result_limit() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _normalize_unfiltered_order_count_analysis,
        _unfiltered_order_count_value,
    )

    submitted = "SELECT COUNT(*) AS total_order_records FROM business.orders"
    executed = submitted + " LIMIT 500"
    result = {
        "ok": True,
        "sql": executed,
        "submitted_sql": submitted,
        "executed_sql": executed,
        "sql_has_explicit_limit": False,
        "applied_row_limit": 500,
        "columns": ["total_order_records"],
        "rows": [{"total_order_records": 2618}],
        "row_count": 1,
    }
    assert _unfiltered_order_count_value(result) == 2618

    analysis = {
        "summary": "The count may have been truncated.",
        "findings": ["Only 500 records may have been counted."],
        "limitations": ["The result could be incomplete."],
        "follow_up_query": "Run another count without LIMIT.",
        "needs_more_evidence": True,
    }
    assert _normalize_unfiltered_order_count_analysis(analysis, {"result": result})
    assert "2,618" in analysis["summary"]
    assert analysis["findings"] == ["Total order records: 2,618."]
    assert analysis["follow_up_query"] == ""
    assert analysis["needs_more_evidence"] is False
    assert "does not limit the source rows counted" in analysis["limitations"][1]


def test_filtered_order_count_is_not_normalized_as_unfiltered() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _unfiltered_order_count_value,
    )

    submitted = (
        "SELECT COUNT(*) AS completed_orders FROM business.orders "
        "WHERE order_status = 'completed'"
    )
    executed = submitted + " LIMIT 500"
    result = {
        "ok": True,
        "sql": executed,
        "submitted_sql": submitted,
        "executed_sql": executed,
        "sql_has_explicit_limit": False,
        "applied_row_limit": 500,
        "columns": ["completed_orders"],
        "rows": [{"completed_orders": 2429}],
        "row_count": 1,
    }
    assert _unfiltered_order_count_value(result) is None


def test_unfiltered_order_count_request_detection_is_specific() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _is_unfiltered_order_count_request,
    )

    assert _is_unfiltered_order_count_request(
        "How many order records are currently in the business.orders table?"
    )
    assert not _is_unfiltered_order_count_request(
        "Compare revenue from completed orders in business.orders."
    )
    assert not _is_unfiltered_order_count_request(
        "How many customer records are in business.customers?"
    )


# Regression coverage for the November 29 Qwen verifier failures.
def test_single_row_q2_q3_comparison_is_reported_as_overall_not_one_group() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _apply_deterministic_period_comparisons,
    )

    result = {
        "row_count": 1,
        "rows": [
            {
                "q2_sales_usd": "2032623.76",
                "q3_sales_usd": "1105289.11",
                "absolute_change_usd": "-927334.65",
                "percentage_change": "-45.6225",
            }
        ],
    }
    analysis = {
        "summary": "Incorrectly described as one group.",
        "findings": [],
        "limitations": [
            "No causal drivers for the decline have been identified.",
            "The comparison covers Q2 and Q3 2026 completed orders.",
        ],
    }

    assert (
        _apply_deterministic_period_comparisons(
            analysis,
            {"result": result},
            "Compare Q2 and Q3 2026 Net Merchandise Sales (USD).",
        )
        is True
    )
    assert "1 returned group" not in analysis["summary"]
    assert "all 1 returned" not in analysis["summary"]
    assert "decreased by $927,334.65" in analysis["summary"]
    assert "Q2 $2,032,623.76" in analysis["findings"][0]
    assert "Q3 $1,105,289.11" in analysis["findings"][0]
    assert not any("causal" in item.casefold() for item in analysis["limitations"])
    assert any("completed orders" in item for item in analysis["limitations"])


def test_single_row_comparison_keeps_causal_limitation_for_why_question() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _apply_deterministic_period_comparisons,
    )

    result = {
        "row_count": 1,
        "rows": [{"q2_sales_usd": "100", "q3_sales_usd": "90"}],
    }
    limitation = "The causal drivers are not established by this evidence."
    analysis = {
        "summary": "Old summary.",
        "findings": [],
        "limitations": [limitation],
    }
    assert (
        _apply_deterministic_period_comparisons(
            analysis,
            {"result": result},
            "Why did Net Merchandise Sales change between Q2 and Q3 2026?",
        )
        is True
    )
    assert analysis["limitations"] == [limitation]


def test_q3_2026_scalar_normalizer_uses_full_calendar_quarter() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _normalize_q3_2026_net_sales_analysis,
    )

    sql = (
        "SELECT ROUND(SUM((oi.quantity * oi.unit_price - oi.discount_amount) "
        "* o.fx_rate_to_usd), 2) AS q3_net_merchandise_sales_usd "
        "FROM business.orders AS o "
        "JOIN business.order_items AS oi ON oi.order_id = o.order_id "
        "WHERE o.order_status = 'completed' "
        "AND o.order_ts >= CAST('2026-07-01 00:00:00+00' AS TIMESTAMPTZ) "
        "AND o.order_ts < CAST('2026-10-01 00:00:00+00' AS TIMESTAMPTZ)"
    )
    evidence = {
        "result": {
            "ok": True,
            "submitted_sql": sql,
            "sql_has_explicit_limit": False,
            "applied_row_limit": 500,
            "row_count": 1,
            "rows": [{"q3_net_merchandise_sales_usd": "1105289.11"}],
        }
    }
    question = "What was Net Merchandise Sales (USD) in Q3 2026?"
    analysis = {
        "summary": "Q3 was incorrectly interpreted as September.",
        "findings": [],
        "limitations": [
            "The specific September 2026 value is not provided.",
            "The query uses the July to October quarter window.",
        ],
    }

    assert _normalize_q3_2026_net_sales_analysis(analysis, evidence, question) is True
    assert "Q3 2026 (July–September)" in analysis["summary"]
    assert "$1,105,289.11" in analysis["summary"]
    assert not any("September 2026 value" in item for item in analysis["limitations"])

    september_only = {
        "result": {
            **evidence["result"],
            "submitted_sql": sql.replace("2026-07-01", "2026-09-01"),
        }
    }
    assert (
        _normalize_q3_2026_net_sales_analysis(
            {"summary": "unchanged", "findings": [], "limitations": []},
            september_only,
            question,
        )
        is False
    )

    wrong_metric = {
        "result": {
            **evidence["result"],
            "submitted_sql": sql.replace(
                "(oi.quantity * oi.unit_price - oi.discount_amount) * o.fx_rate_to_usd",
                "oi.quantity",
            ),
        }
    }
    assert (
        _normalize_q3_2026_net_sales_analysis(
            {"summary": "unchanged", "findings": [], "limitations": []},
            wrong_metric,
            question,
        )
        is False
    )


def test_calendar_period_context_defines_q3_2026_as_july_through_september() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _calendar_period_context,
    )

    context = _calendar_period_context(
        "What was Net Merchandise Sales (USD) in Q3 2026?"
    )
    assert "July 1 inclusive" in context
    assert "October 1 exclusive" in context
    assert "July, August, and September" in context
    assert "not September alone" in context


def test_row_cap_normalizer_corrects_category_and_segment_top_500_caveats() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _correct_row_limit_limitations,
    )

    result = _row_limit_test_result(row_count=6)
    analysis = {
        "limitations": [
            "The analysis covers only the top 500 customer segments by order volume.",
            "Categories outside the top 500 categories are not included.",
        ]
    }
    assert _correct_row_limit_limitations(analysis, {"result": result}) is True
    rendered = " ".join(analysis["limitations"]).casefold()
    assert "top 500" not in rendered
    assert rendered.count("returned 6 rows") == 2
    assert "did not truncate" in rendered


def test_q2_scalar_normalizer_removes_only_irrelevant_caveats() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _normalize_q2_2026_net_sales_analysis,
    )

    sql = (
        "SELECT ROUND(SUM((oi.quantity * oi.unit_price - oi.discount_amount) "
        "* o.fx_rate_to_usd), 2) AS q2_net_merchandise_sales_usd "
        "FROM business.orders AS o "
        "JOIN business.order_items AS oi ON oi.order_id = o.order_id "
        "WHERE o.order_status = 'completed' "
        "AND o.order_ts >= '2026-04-01' "
        "AND o.order_ts < '2026-07-01'"
    )
    evidence = {
        "result": {
            "ok": True,
            "submitted_sql": sql,
            "sql_has_explicit_limit": False,
            "applied_row_limit": 500,
            "row_count": 1,
            "rows": [{"q2_net_merchandise_sales_usd": "2032623.76"}],
        }
    }
    analysis = {
        "summary": "Incorrect model summary.",
        "findings": [
            "Comparative data for Q3 2025 was not provided to support a decline."
        ],
        "limitations": [
            "Comparative data for Q3 2025 is missing from the current evidence.",
            "Population coverage cannot be verified without a total count query.",
            "The query only includes completed orders.",
        ],
    }

    assert (
        _normalize_q2_2026_net_sales_analysis(
            analysis,
            evidence,
            "What was Net Merchandise Sales (USD) in Q2 2026?",
        )
        is True
    )
    assert "Q2 2026 (April–June)" in analysis["summary"]
    assert "$2,032,623.76" in analysis["summary"]
    assert analysis["findings"] == [analysis["summary"]]
    assert analysis["limitations"] == [
        "SQL scope: completed orders from 2026-04-01 inclusive "
        "to 2026-07-01 exclusive (UTC)."
    ]
    assert analysis["follow_up_query"] == ""
    assert analysis["needs_more_evidence"] is False


def test_q2_scalar_normalizer_rejects_wrong_quarter_or_metric_scope() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _normalize_q2_2026_net_sales_analysis,
    )

    sql = (
        "SELECT SUM((oi.quantity * oi.unit_price - oi.discount_amount) "
        "* o.fx_rate_to_usd) AS q2_net_merchandise_sales_usd "
        "FROM business.orders AS o "
        "JOIN business.order_items AS oi ON oi.order_id = o.order_id "
        "WHERE o.order_status = 'completed' "
        "AND o.order_ts >= '2026-04-01' "
        "AND o.order_ts < '2026-07-01'"
    )
    evidence = {
        "result": {
            "ok": True,
            "submitted_sql": sql,
            "sql_has_explicit_limit": False,
            "applied_row_limit": 500,
            "row_count": 1,
            "rows": [{"q2_net_merchandise_sales_usd": "2032623.76"}],
        }
    }

    for question in (
        "Compare Q2 and Q3 2026 Net Merchandise Sales (USD).",
        "What was Net Merchandise Sales (USD) in Q3 2026?",
    ):
        analysis = {"summary": "unchanged", "findings": [], "limitations": []}
        assert (
            _normalize_q2_2026_net_sales_analysis(analysis, evidence, question) is False
        )
        assert analysis["summary"] == "unchanged"

    wrong_dates = {
        "result": {
            **evidence["result"],
            "submitted_sql": sql.replace("2026-07-01", "2026-08-01"),
        }
    }
    analysis = {"summary": "unchanged", "findings": [], "limitations": []}
    assert (
        _normalize_q2_2026_net_sales_analysis(
            analysis,
            wrong_dates,
            "What was Net Merchandise Sales (USD) in Q2 2026?",
        )
        is False
    )


def test_q2_scalar_normalization_is_reused_by_verifier() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _normalize_analysis_for_verifier,
    )

    sql = (
        "SELECT SUM((oi.quantity * oi.unit_price - oi.discount_amount) "
        "* o.fx_rate_to_usd) AS q2_net_merchandise_sales_usd "
        "FROM business.orders AS o "
        "JOIN business.order_items AS oi ON oi.order_id = o.order_id "
        "WHERE o.order_status = 'completed' "
        "AND o.order_ts >= '2026-04-01' "
        "AND o.order_ts < '2026-07-01'"
    )
    evidence = {
        "result": {
            "ok": True,
            "submitted_sql": sql,
            "sql_has_explicit_limit": False,
            "applied_row_limit": 500,
            "row_count": 1,
            "rows": [{"q2_net_merchandise_sales_usd": "2032623.76"}],
        }
    }
    original = {
        "summary": "Incorrect Q2 summary.",
        "findings": ["Q3 2025 comparison was missing."],
        "limitations": [
            "Population coverage cannot be verified without a total count query."
        ],
    }

    normalized, comparison_applied = _normalize_analysis_for_verifier(
        original,
        evidence,
        "What was Net Merchandise Sales (USD) in Q2 2026?",
    )
    assert comparison_applied is False
    assert "Q2 2026 (April–June)" in normalized["summary"]
    assert "$2,032,623.76" in normalized["summary"]
    assert normalized["limitations"] == [
        "SQL scope: completed orders from 2026-04-01 inclusive "
        "to 2026-07-01 exclusive (UTC)."
    ]


def test_q2_q3_scope_normalization_and_top_five_report() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _normalize_analysis_for_verifier,
    )

    sql = (
        "SELECT SUM(q2_amount) AS q2_sales_usd, "
        "SUM(q3_amount) AS q3_sales_usd "
        "FROM business.orders AS o "
        "WHERE o.order_status = 'completed' "
        "AND o.order_ts >= TIMESTAMPTZ '2026-04-01 00:00:00+00' "
        "AND o.order_ts < TIMESTAMPTZ '2026-10-01 00:00:00+00'"
    )
    evidence = {
        "result": {
            "ok": True,
            "submitted_sql": sql,
            "row_count": 1,
            "rows": [
                {
                    "q2_sales_usd": "2032623.76",
                    "q3_sales_usd": "1105289.11",
                }
            ],
        }
    }
    original = {
        "summary": "Model summary.",
        "findings": [],
        "limitations": [
            "Population coverage of all completed orders cannot be verified.",
            "External factors such as market trends are not accounted for.",
        ],
    }

    normalized, _ = _normalize_analysis_for_verifier(
        original,
        evidence,
        "Compare Q2 and Q3 2026 Net Merchandise Sales (USD).",
    )
    assert normalized["limitations"] == [
        "SQL scope: completed orders with order timestamps from "
        "2026-04-01 inclusive to 2026-10-01 exclusive (UTC)."
    ]

    product_sql = (
        "SELECT product_name, q2_sales_usd, q3_sales_usd, change_usd "
        "FROM product_quarters "
        "ORDER BY change_usd ASC, product_name ASC LIMIT 5"
    )
    product_rows = [
        {
            "product_name": name,
            "q2_sales_usd": str(q2),
            "q3_sales_usd": str(q2 + change),
            "change_usd": str(change),
        }
        for name, q2, change in (
            ("Professional Workstation", 542226.71, -292062.89),
            ("Business Laptop", 379397.90, -180504.82),
            ("4K Monitor", 184046.08, -123899.13),
            ("Tablet Pro", 168774.85, -73390.28),
            ("Network Switch", 200522.64, -64821.45),
        )
    ]
    product_sql = (
        "WITH x AS (SELECT * FROM business.orders AS o "
        "JOIN business.order_items AS oi ON oi.order_id = o.order_id "
        "WHERE o.order_status = 'completed' "
        "AND o.order_ts >= TIMESTAMPTZ '2026-04-01 00:00:00+00' "
        "AND o.order_ts < TIMESTAMPTZ '2026-10-01 00:00:00+00') " + product_sql
    )
    product_evidence = {
        "result": {
            "ok": True,
            "sql": product_sql,
            "submitted_sql": product_sql,
            "executed_sql": product_sql,
            "sql_has_explicit_limit": True,
            "applied_row_limit": 5,
            "row_count": 5,
            "columns": ["product_name", "q2_sales_usd", "q3_sales_usd", "change_usd"],
            "rows": product_rows,
        }
    }
    product_report, _ = _normalize_analysis_for_verifier(
        {
            "summary": "Untrusted model summary.",
            "findings": [],
            "limitations": [
                "External factors such as market trends are not accounted for."
            ],
        },
        product_evidence,
        (
            "Which five products had the largest absolute decline in "
            "Net Merchandise Sales (USD) from Q2 to Q3 2026?"
        ),
    )
    assert len(product_report["findings"]) == 5
    assert "Professional Workstation" in product_report["findings"][0]
    assert product_report["follow_up_query"] == ""
    assert "external factors" not in " ".join(product_report["limitations"]).casefold()


def test_all_status_monthly_order_trend_validator_rejects_scope_drift() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _all_status_monthly_order_trend_sql,
        _all_status_monthly_order_trend_values,
        _is_all_status_monthly_order_trend_request,
    )

    question = (
        "Show the total number of orders in each calendar month across the "
        "entire business.orders table. Include every order status and every "
        "month present; do not apply date or order-status filters."
    )
    assert _is_all_status_monthly_order_trend_request(question)
    assert not _is_all_status_monthly_order_trend_request(
        "Show completed orders in each calendar month across the entire table."
    )
    assert not _is_all_status_monthly_order_trend_request(
        "Show all orders per month between January and March 2026."
    )

    canonical = _all_status_monthly_order_trend_sql()
    rows = [
        {"month": "2025-01-01T00:00:00+00:00", "total_orders": 10},
        {"month": "2025-02-01T00:00:00+00:00", "total_orders": 20},
    ]

    def make_evidence(submitted_sql: str) -> dict:
        executed_sql = submitted_sql + " LIMIT 500"
        return {
            "ok": True,
            "sql": executed_sql,
            "submitted_sql": submitted_sql,
            "executed_sql": executed_sql,
            "sql_has_explicit_limit": False,
            "applied_row_limit": 500,
            "columns": ["month", "total_orders"],
            "rows": rows,
            "row_count": len(rows),
        }

    assert _all_status_monthly_order_trend_values(make_evidence(canonical)) == [
        {"month": "2025-01", "count": 10},
        {"month": "2025-02", "count": 20},
    ]

    invalid_queries = [
        canonical.replace(
            "GROUP BY",
            "WHERE order_status = 'completed' GROUP BY",
        ),
        canonical.replace(
            "GROUP BY",
            "WHERE order_ts >= '2026-01-01' GROUP BY",
        ),
        canonical.replace(
            "GROUP BY DATE_TRUNC('month', order_ts)",
            "GROUP BY DATE_TRUNC('month', order_ts), order_status",
        ),
    ]
    for invalid_sql in invalid_queries:
        assert (
            _all_status_monthly_order_trend_values(make_evidence(invalid_sql)) is None
        )


def test_completed_status_count_contract_preserves_all_time_scope() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _completed_status_count_sql,
        _is_all_time_completed_status_count_request,
        _normalize_completed_status_count_plan,
    )

    question = "How many orders have completed status?"
    assert _is_all_time_completed_status_count_request(question)
    assert not _is_all_time_completed_status_count_request(
        "How many completed orders were placed in each calendar quarter?"
    )
    assert not _is_all_time_completed_status_count_request(
        "How many completed orders were placed in Q2 2026?"
    )

    plan = {
        "analysis_type": "general_sql",
        "objective": "Compare completed orders by quarter.",
        "research_query": "Count completed orders for each quarter in 2026.",
        "required_dimensions": ["quarter"],
    }
    assert _normalize_completed_status_count_plan(plan, question)
    assert plan["analysis_type"] == "general_sql"
    assert plan["required_dimensions"] == []
    assert "all available dates" in plan["objective"]
    assert "Do not add dates or grouping." in plan["research_query"]

    assert _completed_status_count_sql() == (
        "SELECT COUNT(*) AS completed_orders "
        "FROM business.orders WHERE order_status = 'completed'"
    )


def test_completed_status_count_validator_rejects_added_date_filters() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _completed_status_order_count_value,
    )

    submitted = _completed_status_count_sql_for_test()
    valid = {
        "ok": True,
        "sql": submitted + " LIMIT 500",
        "submitted_sql": submitted,
        "executed_sql": submitted + " LIMIT 500",
        "sql_has_explicit_limit": False,
        "applied_row_limit": 500,
        "columns": ["completed_orders"],
        "rows": [{"completed_orders": 2429}],
        "row_count": 1,
    }
    assert _completed_status_order_count_value(valid) == 2429

    dated_sql = submitted + (
        " AND order_ts >= '2026-04-01' AND order_ts < '2026-07-01'"
    )
    dated = {
        **valid,
        "sql": dated_sql + " LIMIT 500",
        "submitted_sql": dated_sql,
        "executed_sql": dated_sql + " LIMIT 500",
    }
    assert _completed_status_order_count_value(dated) is None

    grouped_sql = (
        "SELECT order_status, COUNT(*) AS completed_orders "
        "FROM business.orders WHERE order_status = 'completed' "
        "GROUP BY order_status"
    )
    grouped = {
        **valid,
        "sql": grouped_sql + " LIMIT 500",
        "submitted_sql": grouped_sql,
        "executed_sql": grouped_sql + " LIMIT 500",
    }
    assert _completed_status_order_count_value(grouped) is None


def _completed_status_count_sql_for_test() -> str:
    return (
        "SELECT COUNT(*) AS completed_orders "
        "FROM business.orders WHERE order_status = 'completed'"
    )


def test_completed_status_count_normalizer_replaces_model_scope_drift() -> None:
    from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
        _normalize_completed_status_count_analysis,
    )

    submitted = _completed_status_count_sql_for_test()
    evidence = {
        "result": {
            "ok": True,
            "sql": submitted + " LIMIT 500",
            "submitted_sql": submitted,
            "executed_sql": submitted + " LIMIT 500",
            "sql_has_explicit_limit": False,
            "applied_row_limit": 500,
            "columns": ["completed_orders"],
            "rows": [{"completed_orders": 2429}],
            "row_count": 1,
        }
    }
    analysis = {
        "summary": "Q2/Q3 completed-order comparison.",
        "findings": ["Q2 total: 556."],
        "limitations": ["The result only covers Q2 2026."],
        "follow_up_query": "Retrieve a quarterly breakdown.",
        "needs_more_evidence": True,
    }

    assert _normalize_completed_status_count_analysis(analysis, evidence)
    assert "2,429" in analysis["summary"]
    assert analysis["findings"] == ["Completed orders across all dates: 2,429."]
    assert analysis["limitations"] == [
        "The count reflects the business.orders table at query execution time."
    ]
    assert analysis["follow_up_query"] == ""
    assert analysis["needs_more_evidence"] is False
