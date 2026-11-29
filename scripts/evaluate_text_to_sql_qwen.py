from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
from collections import Counter
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

from mcp import Client, StdioServerParameters

from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
    run_multi_agent_workflow,
)
from multi_agent_ai_data_analyst.agents.qwen_mcp_agent import OllamaMCPAgent
from multi_agent_ai_data_analyst.evaluation.catalog import (
    BENCHMARK_VERSION,
    DEFAULT_GROUND_TRUTH,
    load_initial_benchmark,
)
from multi_agent_ai_data_analyst.evaluation.text_to_sql import (
    evaluate_execution_result,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODEL_NAME = "qwen3.5:2b-q4_K_M"
REQUIRED_TOOLS = {
    "search_business_knowledge",
    "execute_readonly_sql",
}

ROLE_MARKERS = (
    ("langgraph supervisor", "supervisor"),
    ("planner agent", "planner"),
    ("schema research agent", "schema_researcher"),
    ("sql specialist agent", "sql_specialist"),
    ("business analyst agent", "business_analyst"),
    ("verification agent", "verification_agent"),
)


def as_mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def safe_rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)


def number_or_none(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


class TracingOllamaAgent(OllamaMCPAgent):
    """Run the configured local model and record per-role inference timings."""

    def __init__(self) -> None:
        super().__init__(timeout=240.0)
        self.calls: list[dict[str, Any]] = []

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
        max_tokens: int = 1200,
        generation_options: dict[str, int | float] | None = None,
    ) -> dict[str, Any]:
        prompt = system_prompt.lower()
        role = next(
            (name for marker, name in ROLE_MARKERS if marker in prompt),
            "unknown",
        )

        started = perf_counter()
        succeeded = False
        error_type: str | None = None

        print(
            f"QWEN_CALL {len(self.calls) + 1}: {role}",
            flush=True,
        )

        try:
            result = super().generate_json(
                system_prompt,
                user_prompt,
                response_schema,
                max_tokens,
                generation_options=generation_options,
            )
            succeeded = True
            print(f"QWEN_RESULT {role}: valid JSON object", flush=True)
            return result
        except Exception as exc:
            error_type = type(exc).__name__
            preview = getattr(exc, "diagnostic_preview", None)
            if role == "sql_specialist" and isinstance(preview, str):
                print(
                    f"QWEN_DIAGNOSTIC_PREVIEW {role}: {preview!r}",
                    flush=True,
                )
            raise
        finally:
            elapsed_ms = (perf_counter() - started) * 1000
            self.calls.append(
                {
                    "role": role,
                    "elapsed_ms": round(elapsed_ms, 3),
                    "success": succeeded,
                    "error_type": error_type,
                }
            )


def capture_mcp_result(entry: dict[str, Any], result: Any) -> Mapping[str, Any] | None:
    """Capture structured MCP status and errors without copying result rows."""
    structured = getattr(result, "structured_content", None)
    if structured is None:
        structured = getattr(result, "structuredContent", None)
    if structured is None and isinstance(result, Mapping):
        structured = result.get(
            "structured_content",
            result.get("structuredContent"),
        )
    if not isinstance(structured, Mapping):
        return None

    if "ok" in structured:
        entry["result_ok"] = structured["ok"]
    if structured.get("error_type"):
        entry["error_type"] = str(structured["error_type"])[:200]
    if structured.get("error"):
        entry["error"] = str(structured["error"])[:1000]
    sqlstate = structured.get("sqlstate")
    if (
        isinstance(sqlstate, str)
        and len(sqlstate) == 5
        and sqlstate.isascii()
        and sqlstate.isalnum()
    ):
        entry["sqlstate"] = sqlstate
    return structured


class TracingMCPClient:
    """Record calls and structured outcomes while forwarding to real MCP."""

    def __init__(self, client: Any) -> None:
        self.client = client
        self.calls: list[dict[str, Any]] = []
        self.sql_results: list[dict[str, Any] | None] = []

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> Any:
        entry: dict[str, Any] = {
            "tool": name,
            "arguments": dict(arguments),
        }
        self.calls.append(entry)
        started = perf_counter()
        try:
            result = await self.client.call_tool(name, arguments)
            entry["success"] = True
            structured = capture_mcp_result(entry, result)
            if name == "execute_readonly_sql":
                self.sql_results.append(
                    dict(structured) if structured is not None else None
                )
            return result
        except Exception as exc:
            if name == "execute_readonly_sql":
                self.sql_results.append(None)
            entry["success"] = False
            entry["error_type"] = type(exc).__name__
            entry["error"] = str(exc)[:1000]
            raise
        finally:
            entry["elapsed_ms"] = round(
                (perf_counter() - started) * 1000,
                3,
            )
            print(f"REAL_MCP_CALL: {name}", flush=True)


def is_sql_validation_rejection(result: Mapping[str, Any]) -> bool:
    error_type = str(result.get("error_type", "")).lower()
    return any(
        marker in error_type for marker in ("sqlvalidation", "sqlpolicy", "sqlsecurity")
    )


def failed_execution_result(
    error_type: str,
    message: str,
) -> dict[str, Any]:
    return {
        "ok": False,
        "error_type": error_type,
        "error": message[:500],
        "elapsed_ms": 0.0,
    }


def evaluate_workflow_case(
    case: Any,
    state: Mapping[str, Any],
    model_calls: list[dict[str, Any]],
    mcp_calls: list[dict[str, Any]],
    workflow_elapsed_ms: float,
    workflow_error: Exception | None,
    sql_results: list[dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    decision = as_mapping(state.get("sql_decision"))
    evidence = as_mapping(state.get("evidence"))
    raw_result = evidence.get("result")
    result_mapping = as_mapping(raw_result)

    sql_tool_calls = [
        call for call in mcp_calls if call.get("tool") == "execute_readonly_sql"
    ]

    submitted_sql = str(
        decision.get("sql")
        or result_mapping.get("submitted_sql")
        or result_mapping.get("sql")
        or ""
    )

    if not submitted_sql:
        for call in reversed(sql_tool_calls):
            arguments = as_mapping(call.get("arguments"))
            candidate = arguments.get("sql")
            if candidate:
                submitted_sql = str(candidate)
                break

    if sql_tool_calls and sql_results is not None:
        latest_sql_result = sql_results[-1] if sql_results else None
        if isinstance(latest_sql_result, Mapping):
            comparable_result = latest_sql_result
        else:
            comparable_result = failed_execution_result(
                "MissingSQLExecutionResult",
                "The most recent SQL tool call returned no structured result.",
            )
    elif isinstance(raw_result, Mapping):
        comparable_result = raw_result
    elif workflow_error is not None:
        comparable_result = failed_execution_result(
            "WorkflowExecutionError",
            f"{type(workflow_error).__name__}: {workflow_error}",
        )
    elif not sql_tool_calls:
        comparable_result = failed_execution_result(
            "SQLToolNotInvoked",
            "The workflow did not invoke execute_readonly_sql.",
        )
    else:
        comparable_result = failed_execution_result(
            "MissingSQLExecutionResult",
            "The workflow did not return a structured SQL execution result.",
        )

    evaluation = evaluate_execution_result(
        case,
        submitted_sql,
        comparable_result,
    )
    from multi_agent_ai_data_analyst.evaluation.text_to_sql import (
        values_match_by_position,
    )

    value_match = values_match_by_position(case, comparable_result)
    columns_value = comparable_result.get("columns")
    rows_value = comparable_result.get("rows")
    observed_columns = (
        list(columns_value)
        if isinstance(columns_value, (list, tuple))
        and all(isinstance(column, str) for column in columns_value)
        else None
    )
    observed_rows_preview = (
        [dict(row) for row in rows_value[:20]]
        if isinstance(rows_value, (list, tuple))
        and all(isinstance(row, Mapping) for row in rows_value[:20])
        else None
    )
    observed_row_count = comparable_result.get("row_count")

    selected_tool = str(decision.get("tool_name") or "")
    if not selected_tool and sql_tool_calls:
        selected_tool = "execute_readonly_sql"

    db_elapsed_ms = number_or_none(comparable_result.get("elapsed_ms"))

    sql_attempt_records = []
    for call in sql_tool_calls:
        arguments = as_mapping(call.get("arguments"))
        sql_attempt_records.append(
            {
                "submitted_sql": arguments.get("sql"),
                "mcp_call_success": call.get("success"),
                "result_ok": call.get("result_ok"),
                "error_type": call.get("error_type"),
                "error": call.get("error"),
                "elapsed_ms": call.get("elapsed_ms"),
            }
        )

    execution_error = comparable_result.get("error")
    execution_error_message = (
        str(execution_error)[:1000] if execution_error is not None else None
    )

    analysis_state = as_mapping(state.get("analysis"))
    summary = analysis_state.get("summary")
    findings = analysis_state.get("findings")
    limitations = analysis_state.get("limitations")
    follow_up_query = analysis_state.get("follow_up_query")
    analyst_report = {
        "summary": summary[:1000] if isinstance(summary, str) else None,
        "findings": (
            [str(item)[:500] for item in findings[:12]]
            if isinstance(findings, list)
            else []
        ),
        "limitations": (
            [str(item)[:500] for item in limitations[:8]]
            if isinstance(limitations, list)
            else []
        ),
        "needs_more_evidence": (
            analysis_state.get("needs_more_evidence")
            if isinstance(analysis_state.get("needs_more_evidence"), bool)
            else None
        ),
        "follow_up_query": (
            follow_up_query[:500] if isinstance(follow_up_query, str) else None
        ),
    }

    verification_state = as_mapping(state.get("verification"))
    unsupported_claims = verification_state.get("unsupported_claims")
    missing_evidence = verification_state.get("missing_evidence")
    verification_notes = verification_state.get("verification_notes")

    verification_diagnostics = {
        "approved": (
            verification_state.get("approved")
            if isinstance(verification_state.get("approved"), bool)
            else None
        ),
        "model_approved": (
            verification_state.get("model_approved")
            if isinstance(verification_state.get("model_approved"), bool)
            else None
        ),
        "deterministic_evidence_check": (
            verification_state.get("deterministic_evidence_check")
            if isinstance(verification_state.get("deterministic_evidence_check"), bool)
            else None
        ),
        "sql_limit_provenance_valid": (
            verification_state.get("sql_limit_provenance_valid")
            if isinstance(verification_state.get("sql_limit_provenance_valid"), bool)
            else None
        ),
        "unsupported_claims": (
            [str(item)[:500] for item in unsupported_claims[:8]]
            if isinstance(unsupported_claims, list)
            else []
        ),
        "missing_evidence": (
            [str(item)[:500] for item in missing_evidence[:8]]
            if isinstance(missing_evidence, list)
            else []
        ),
        "verification_notes": (
            str(verification_notes)[:1000] if verification_notes is not None else None
        ),
    }

    record = evaluation.to_dict()
    record.update(
        {
            "workflow_completed": workflow_error is None
            and state.get("last_agent") == "finalizer",
            "workflow_success": workflow_error is None
            and state.get("last_agent") == "finalizer"
            and as_mapping(state.get("verification")).get("approved") is True,
            "end_to_end_passed": bool(evaluation.passed)
            and workflow_error is None
            and state.get("last_agent") == "finalizer"
            and as_mapping(state.get("verification")).get("approved") is True,
            "analyst_report": analyst_report,
            "verification_diagnostics": verification_diagnostics,
            "selected_tool": selected_tool or None,
            "sql_generated": bool(submitted_sql.strip()),
            "sql_tool_called": bool(sql_tool_calls),
            "value_match_by_position": value_match,
            "value_level_passed": value_match and evaluation.tables_match,
            "observed_columns": observed_columns,
            "observed_rows_preview": observed_rows_preview,
            "observed_row_count": observed_row_count,
            "model_generated_sql": decision.get("sql"),
            "sql_submitted_to_mcp": decision.get("sql_submitted_to_mcp"),
            "sql_normalization_applied": bool(
                decision.get("sql_normalization_applied", False)
            ),
            "sql_normalization_reason": decision.get("sql_normalization_reason"),
            "sql_repair_attempts": state.get("sql_repair_attempts", 0),
            "sql_validation_rejected": is_sql_validation_rejection(comparable_result),
            "execution_error_message": execution_error_message,
            "sql_attempts": sql_attempt_records,
            "workflow_elapsed_ms": round(workflow_elapsed_ms, 3),
            "database_execution_ms": db_elapsed_ms,
            "model_inference_ms": round(
                sum(call["elapsed_ms"] for call in model_calls),
                3,
            ),
            "model_calls": model_calls,
            "mcp_calls": mcp_calls,
            "workflow_error_type": (
                type(workflow_error).__name__ if workflow_error is not None else None
            ),
            "workflow_error": (
                str(workflow_error)[:500] if workflow_error is not None else None
            ),
        }
    )
    return record


async def run_workflow_cases(
    cases: tuple[Any, ...],
    run_id: str,
) -> tuple[list[dict[str, Any]], set[str], TracingOllamaAgent]:
    server_script = PROJECT_ROOT / "scripts" / "run_mcp_server.py"
    if not server_script.is_file():
        raise FileNotFoundError(f"MCP server entry point not found: {server_script}")

    parameters = StdioServerParameters(
        command=sys.executable,
        args=[str(server_script)],
        cwd=str(PROJECT_ROOT),
    )

    llm = TracingOllamaAgent()
    records: list[dict[str, Any]] = []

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

        for index, case in enumerate(cases, start=1):
            print(
                f"\n===== QWEN CASE {index}/{len(cases)}: {case.case_id} =====",
                flush=True,
            )

            model_start = len(llm.calls)
            mcp_start = len(traced_client.calls)
            sql_result_start = len(traced_client.sql_results)
            workflow_started = perf_counter()
            state: Mapping[str, Any] = {}
            workflow_error: Exception | None = None

            try:
                state = await run_multi_agent_workflow(
                    case.question,
                    llm,
                    traced_client,
                    thread_id=(
                        f"qwen-text-to-sql-{BENCHMARK_VERSION}-{case.case_id}-{run_id}"
                    ),
                    force_general_sql=True,
                )
            except Exception as exc:
                workflow_error = exc
                print(
                    f"WORKFLOW_ERROR {case.case_id}: "
                    f"{type(exc).__name__}: {str(exc)[:300]}",
                    file=sys.stderr,
                    flush=True,
                )

            workflow_elapsed_ms = (perf_counter() - workflow_started) * 1000

            case_model_calls = llm.calls[model_start:]
            case_mcp_calls = traced_client.calls[mcp_start:]

            record = evaluate_workflow_case(
                case=case,
                state=state,
                model_calls=case_model_calls,
                mcp_calls=case_mcp_calls,
                workflow_elapsed_ms=workflow_elapsed_ms,
                sql_results=traced_client.sql_results[sql_result_start:],
                workflow_error=workflow_error,
            )
            records.append(record)

            status = "PASS" if record["passed"] else "FAIL"
            print(
                f"{status} {case.case_id}: "
                f"execution={record['execution_success']}, "
                f"result={record['result_correct']}, "
                f"tables={record['tables_match']}, "
                f"sql_tool={record['sql_tool_called']}",
                flush=True,
            )
            if record["error_type"]:
                print(
                    f"  Error: {record['error_type']}",
                    flush=True,
                )

    return records, tool_names, llm


def build_metrics(
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    total = len(records)
    executions = sum(bool(item["execution_success"]) for item in records)
    workflow_completed = sum(item.get("workflow_completed") is True for item in records)
    workflow_successes = sum(item.get("workflow_success") is True for item in records)
    correct = sum(bool(item["result_correct"]) for item in records)
    table_matches = sum(bool(item["tables_match"]) for item in records)
    passed = sum(bool(item["passed"]) for item in records)
    end_to_end_passed = sum(item.get("end_to_end_passed") is True for item in records)
    generated = sum(bool(item["sql_generated"]) for item in records)
    sql_tool_cases = sum(bool(item["sql_tool_called"]) for item in records)
    validation_rejections = sum(
        bool(item["sql_validation_rejected"]) for item in records
    )
    value_matches = sum(
        bool(item.get("value_match_by_position", False)) for item in records
    )
    value_level_passes = sum(
        bool(item.get("value_level_passed", False)) for item in records
    )

    all_model_calls = [call for item in records for call in item["model_calls"]]
    all_mcp_calls = [call for item in records for call in item["mcp_calls"]]
    sql_attempts = [
        call for call in all_mcp_calls if call.get("tool") == "execute_readonly_sql"
    ]
    validation_rejected_attempts = sum(
        call.get("result_ok") is False
        and call.get("error_type") == "SQLValidationError"
        for call in sql_attempts
    )
    successful_sql_attempts = sum(
        call.get("result_ok") is True for call in sql_attempts
    )

    model_latencies = [float(call["elapsed_ms"]) for call in all_model_calls]
    workflow_latencies = [float(item["workflow_elapsed_ms"]) for item in records]
    per_case_model_latencies = [float(item["model_inference_ms"]) for item in records]
    db_latencies = [
        float(item["database_execution_ms"])
        for item in records
        if item["database_execution_ms"] is not None
    ]

    roles = Counter(str(call["role"]) for call in all_model_calls)
    tools = Counter(str(call["tool"]) for call in all_mcp_calls)

    return {
        "total_cases": total,
        "sql_generated_cases": generated,
        "sql_generation_rate": safe_rate(generated, total),
        "sql_tool_invocation_cases": sql_tool_cases,
        "sql_tool_invocation_rate": safe_rate(sql_tool_cases, total),
        "execution_successes": executions,
        "execution_success_rate": safe_rate(executions, total),
        "workflow_completed_cases": workflow_completed,
        "workflow_completion_rate": safe_rate(workflow_completed, total),
        "workflow_successes": workflow_successes,
        "workflow_success_rate": safe_rate(workflow_successes, total),
        "correct_results": correct,
        "result_accuracy": safe_rate(correct, total),
        "value_matches_by_position": value_matches,
        "value_match_by_position_accuracy": safe_rate(value_matches, total),
        "value_level_passed_cases": value_level_passes,
        "value_level_pass_rate": safe_rate(value_level_passes, total),
        "result_accuracy_among_successful_executions": safe_rate(
            correct,
            executions,
        ),
        "table_scope_matches": table_matches,
        "table_scope_accuracy": safe_rate(table_matches, total),
        "passed_cases": passed,
        "pass_rate": safe_rate(passed, total),
        "end_to_end_passed_cases": end_to_end_passed,
        "end_to_end_pass_rate": safe_rate(end_to_end_passed, total),
        "sql_validation_rejections": validation_rejections,
        "sql_execution_attempts": len(sql_attempts),
        "sql_validation_rejected_attempts": validation_rejected_attempts,
        "successful_sql_attempts": successful_sql_attempts,
        "model_call_count": len(all_model_calls),
        "mean_model_inference_call_ms": (
            round(statistics.fmean(model_latencies), 3) if model_latencies else None
        ),
        "mean_model_inference_ms_per_case": (
            round(statistics.fmean(per_case_model_latencies), 3)
            if per_case_model_latencies
            else None
        ),
        "mean_workflow_ms": (
            round(statistics.fmean(workflow_latencies), 3)
            if workflow_latencies
            else None
        ),
        "mean_database_execution_ms": (
            round(statistics.fmean(db_latencies), 3) if db_latencies else None
        ),
        "model_role_counts": dict(sorted(roles.items())),
        "mcp_tool_call_counts": dict(sorted(tools.items())),
        "mcp_tool_call_count": len(all_mcp_calls),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate real Qwen-generated SQL through the LangGraph, "
            "MCP stdio, and PostgreSQL workflow."
        )
    )
    parser.add_argument(
        "--case",
        action="append",
        default=[],
        help=(
            "Evaluate a specific case ID. Repeat the option for multiple "
            "cases. Omit it to run the full benchmark."
        ),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional JSON report path.",
    )
    args = parser.parse_args()

    temporary: Path | None = None

    try:
        ground_truth = json.loads(DEFAULT_GROUND_TRUTH.read_text(encoding="utf-8"))
        all_cases = load_initial_benchmark()

        if args.case:
            requested = set(args.case)
            known = {case.case_id for case in all_cases}
            unknown = requested - known
            if unknown:
                raise ValueError(
                    "Unknown benchmark case IDs: " + ", ".join(sorted(unknown))
                )
            cases = tuple(case for case in all_cases if case.case_id in requested)
        else:
            cases = all_cases

        if not cases:
            raise ValueError("No benchmark cases were selected.")

        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        records, tool_names, llm = asyncio.run(run_workflow_cases(cases, run_id))

        metrics = build_metrics(records)
        is_full_benchmark = len(cases) == len(all_cases)

        payload = {
            "metadata": {
                "evaluation_type": "qwen_generated_sql",
                "evaluation_scope": (
                    "full_benchmark" if is_full_benchmark else "selected_cases_or_pilot"
                ),
                "benchmark_version": BENCHMARK_VERSION,
                "dataset_seed": ground_truth["seed"],
                "generator_version": ground_truth["generator_version"],
                "data_cutoff_exclusive": ground_truth["data_cutoff_exclusive"],
                "model_provider": "local_ollama",
                "model_name": getattr(llm, "model", MODEL_NAME),
                "workflow": "LangGraph -> MCP stdio -> PostgreSQL",
                "database_execution_reused_for_scoring": True,
                "gold_sql_exposed_to_model": False,
                "expected_rows_exposed_to_model": False,
                "discovered_mcp_tools": sorted(tool_names),
                "selected_case_ids": [case.case_id for case in cases],
                "generated_at_utc": datetime.now(UTC).isoformat(),
            },
            "summary": metrics,
            "cases": records,
        }

        output = args.output or (
            PROJECT_ROOT
            / "artifacts"
            / "evaluation-reports"
            / f"text-to-sql-qwen-{run_id}.json"
        )
        if not output.is_absolute():
            output = PROJECT_ROOT / output

        output.parent.mkdir(parents=True, exist_ok=True)
        if output.exists():
            raise FileExistsError(
                f"Refusing to overwrite an existing evaluation report: {output}"
            )

        temporary = output.with_name(f".{output.name}.{run_id}.tmp")
        if temporary.exists():
            raise FileExistsError(f"Temporary report already exists: {temporary}")

        temporary.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temporary.replace(output)
        temporary = None

        print("\n===== QWEN TEXT-TO-SQL EVALUATION =====")
        print("Benchmark:", BENCHMARK_VERSION)
        print("Model:", payload["metadata"]["model_name"])
        print("Dataset seed:", ground_truth["seed"])
        print("Scope:", payload["metadata"]["evaluation_scope"])
        print("Cases:", metrics["total_cases"])
        print("SQL generated:", metrics["sql_generated_cases"])
        print("SQL tool invoked:", metrics["sql_tool_invocation_cases"])
        print("Execution successes:", metrics["execution_successes"])
        print("Correct results:", metrics["correct_results"])
        print("Table-scope matches:", metrics["table_scope_matches"])
        print("SQL-correct cases:", metrics["passed_cases"])
        print("SQL pass rate:", metrics["pass_rate"])
        print("End-to-end passed cases:", metrics["end_to_end_passed_cases"])
        print("End-to-end pass rate:", metrics["end_to_end_pass_rate"])
        print("Execution success rate:", metrics["execution_success_rate"])
        print("Result accuracy:", metrics["result_accuracy"])
        print("Table-scope accuracy:", metrics["table_scope_accuracy"])
        print("Overall pass rate:", metrics["pass_rate"])
        print(
            "Mean model inference per call (ms):",
            metrics["mean_model_inference_call_ms"],
        )
        print(
            "Mean workflow time (ms):",
            metrics["mean_workflow_ms"],
        )
        print(
            "Mean database execution time (ms):",
            metrics["mean_database_execution_ms"],
        )
        print("Model role calls:", metrics["model_role_counts"])
        print("MCP tool calls:", metrics["mcp_tool_call_counts"])

        print("\nPer-case results:")
        for record in records:
            status = "SQL_PASS" if record["passed"] else "SQL_FAIL"
            workflow_status = (
                "PASS" if record.get("workflow_success") is True else "FAIL"
            )
            print(
                f"{status} {record['case_id']}: "
                f"execution={record['execution_success']}, "
                f"result={record['result_correct']}, "
                f"tables={record['tables_match']}, "
                f"workflow={workflow_status}, "
                f"model_calls={len(record['model_calls'])}"
            )
            if record["error_type"]:
                print("  Error type:", record["error_type"])

        print("\nReport:", output)

        if metrics["passed_cases"] != metrics["total_cases"]:
            print("SQL RESULT VALIDATION: NOT PASSED")
        else:
            print("SQL RESULT VALIDATION: PASS")

        if metrics["end_to_end_passed_cases"] != metrics["total_cases"]:
            print("END-TO-END WORKFLOW VALIDATION: NOT PASSED")
            print("QWEN TEXT-TO-SQL VALIDATION: NOT PASSED")
            return 1

        print("END-TO-END WORKFLOW VALIDATION: PASS")
        print("QWEN TEXT-TO-SQL VALIDATION: PASS")
        return 0

    except Exception as exc:
        print(
            "QWEN TEXT-TO-SQL EVALUATION FAILED:",
            type(exc).__name__,
            str(exc)[:500],
            file=sys.stderr,
        )
        return 2
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


if __name__ == "__main__":
    raise SystemExit(main())
