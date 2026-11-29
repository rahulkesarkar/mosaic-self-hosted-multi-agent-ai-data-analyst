import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

from multi_agent_ai_data_analyst.evaluation.text_to_sql import BenchmarkCase

SCRIPT_PATH = (
    Path(__file__).resolve().parents[1] / "scripts" / "evaluate_text_to_sql_qwen.py"
)
SPEC = importlib.util.spec_from_file_location(
    "qwen_text_to_sql_evaluator",
    SCRIPT_PATH,
)
if SPEC is None or SPEC.loader is None:
    raise ImportError(f"Cannot load evaluator script: {SCRIPT_PATH}")

EVALUATOR = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = EVALUATOR
SPEC.loader.exec_module(EVALUATOR)

build_metrics = EVALUATOR.build_metrics
capture_mcp_result = EVALUATOR.capture_mcp_result
evaluate_workflow_case = EVALUATOR.evaluate_workflow_case


def test_capture_mcp_result_preserves_validation_error() -> None:
    entry = {}
    result = SimpleNamespace(
        structured_content={
            "ok": False,
            "error_type": "SQLValidationError",
            "error": "Tables must be explicitly qualified with the business schema.",
        }
    )

    capture_mcp_result(entry, result)

    assert entry["result_ok"] is False
    assert entry["error_type"] == "SQLValidationError"
    assert "explicitly qualified" in entry["error"]


def test_capture_mcp_result_supports_camel_case_sdk_field() -> None:
    entry = {}
    result = SimpleNamespace(structuredContent={"ok": True})

    capture_mcp_result(entry, result)

    assert entry["result_ok"] is True


def test_metrics_count_rejected_attempt_even_when_repair_succeeds() -> None:
    record = {
        "execution_success": True,
        "result_correct": True,
        "tables_match": True,
        "passed": True,
        "sql_generated": True,
        "sql_tool_called": True,
        "sql_validation_rejected": False,
        "workflow_elapsed_ms": 1200.0,
        "model_inference_ms": 900.0,
        "database_execution_ms": 4.0,
        "model_calls": [{"role": "sql_specialist", "elapsed_ms": 900.0}],
        "mcp_calls": [
            {
                "tool": "execute_readonly_sql",
                "result_ok": False,
                "error_type": "SQLValidationError",
            },
            {
                "tool": "execute_readonly_sql",
                "result_ok": True,
            },
        ],
    }

    metrics = build_metrics([record])

    assert metrics["passed_cases"] == 1
    assert metrics["sql_validation_rejections"] == 0
    assert metrics["sql_execution_attempts"] == 2
    assert metrics["sql_validation_rejected_attempts"] == 1
    assert metrics["successful_sql_attempts"] == 1


def test_case_report_preserves_observed_result_values() -> None:
    case = BenchmarkCase(
        case_id="VALUE-REPORT-001",
        question="How many orders exist?",
        category="record_count",
        difficulty="easy",
        gold_sql="SELECT COUNT(*) AS total_orders FROM business.orders",
        expected_columns=("total_orders",),
        expected_rows=((42,),),
        expected_tables=("orders",),
    )
    sql = "SELECT COUNT(*) AS total_order_records FROM business.orders"
    result = {
        "ok": True,
        "submitted_sql": sql,
        "executed_sql": sql + " LIMIT 500",
        "columns": ["total_order_records"],
        "rows": [{"total_order_records": 42}],
        "row_count": 1,
        "referenced_tables": ["orders"],
        "elapsed_ms": 2.5,
    }
    state = {
        "sql_decision": {
            "tool_name": "execute_readonly_sql",
            "sql": sql,
        },
        "evidence": {
            "tool_name": "execute_readonly_sql",
            "result": result,
        },
        "sql_repair_attempts": 0,
    }
    mcp_calls = [
        {
            "tool": "execute_readonly_sql",
            "arguments": {"sql": sql},
            "success": True,
            "result_ok": True,
            "elapsed_ms": 3.0,
        }
    ]

    record = evaluate_workflow_case(
        case,
        state,
        [],
        mcp_calls,
        10.0,
        None,
    )

    assert record["columns_match"] is False
    assert record["rows_match"] is False
    assert record["result_correct"] is False
    assert record["value_match_by_position"] is True
    assert record["value_level_passed"] is True
    assert record["observed_columns"] == ["total_order_records"]
    assert record["observed_rows_preview"] == [{"total_order_records": 42}]
    assert record["observed_row_count"] == 1


def test_evaluator_preserves_bounded_verification_diagnostics() -> None:
    case = BenchmarkCase(
        case_id="VERIFICATION-DIAGNOSTICS-001",
        question="How many orders exist?",
        category="record_count",
        difficulty="easy",
        gold_sql="SELECT COUNT(*) AS total_orders FROM business.orders",
        expected_columns=("total_orders",),
        expected_rows=((42,),),
        expected_tables=("orders",),
    )
    verification = {
        "approved": False,
        "model_approved": True,
        "deterministic_evidence_check": False,
        "sql_limit_provenance_valid": False,
        "unsupported_claims": [f"claim-{i}" for i in range(10)],
        "missing_evidence": [f"missing-{i}" for i in range(10)],
        "verification_notes": "x" * 1500,
    }

    record = evaluate_workflow_case(
        case,
        {
            "last_agent": "finalizer",
            "verification": verification,
            "analysis": {
                "summary": "s" * 1200,
                "findings": [f"finding-{i}" for i in range(15)],
                "limitations": [f"limitation-{i}" for i in range(10)],
                "needs_more_evidence": True,
                "follow_up_query": "q" * 700,
            },
        },
        [],
        [],
        10.0,
        None,
    )

    diagnostics = record["verification_diagnostics"]
    assert diagnostics["approved"] is False
    assert diagnostics["model_approved"] is True
    assert diagnostics["deterministic_evidence_check"] is False
    assert diagnostics["sql_limit_provenance_valid"] is False
    assert diagnostics["unsupported_claims"] == [f"claim-{i}" for i in range(8)]
    assert diagnostics["missing_evidence"] == [f"missing-{i}" for i in range(8)]
    assert len(diagnostics["verification_notes"]) == 1000

    analyst = record["analyst_report"]
    assert len(analyst["summary"]) == 1000
    assert analyst["findings"] == [f"finding-{i}" for i in range(12)]
    assert analyst["limitations"] == [f"limitation-{i}" for i in range(8)]
    assert analyst["needs_more_evidence"] is True
    assert len(analyst["follow_up_query"]) == 500
    assert record["workflow_completed"] is True
    assert record["workflow_success"] is False


def test_sql_result_survives_downstream_workflow_failure() -> None:
    case = BenchmarkCase(
        case_id="DOWNSTREAM-FAIL-001",
        question="How many orders exist?",
        category="record_count",
        difficulty="easy",
        gold_sql="SELECT COUNT(*) AS total_orders FROM business.orders",
        expected_columns=("total_orders",),
        expected_rows=((42,),),
        expected_tables=("orders",),
    )
    sql = "SELECT COUNT(*) AS total_orders FROM business.orders"
    result = {
        "ok": True,
        "submitted_sql": sql,
        "executed_sql": sql + " LIMIT 500",
        "columns": ["total_orders"],
        "rows": [{"total_orders": 42}],
        "row_count": 1,
        "referenced_tables": ["orders"],
        "elapsed_ms": 2.5,
    }
    calls = [
        {
            "tool": "execute_readonly_sql",
            "arguments": {"sql": sql},
            "success": True,
            "result_ok": True,
            "elapsed_ms": 3.0,
        }
    ]
    record = evaluate_workflow_case(
        case,
        {},
        [],
        calls,
        10.0,
        RuntimeError("Business Analyst returned invalid JSON"),
        sql_results=[result],
    )
    assert record["execution_success"] is True
    assert record["result_correct"] is True
    assert record["tables_match"] is True
    assert record["passed"] is True
    assert record["workflow_completed"] is False
    assert record["workflow_success"] is False
    assert record["observed_rows_preview"] == [{"total_orders": 42}]
    assert "rows" not in record["mcp_calls"][0]
    metrics = build_metrics([record])
    assert metrics["execution_successes"] == 1
    assert metrics["passed_cases"] == 1
    assert metrics["workflow_completed_cases"] == 0
    assert metrics["workflow_successes"] == 0
    assert metrics["end_to_end_passed_cases"] == 0
    successful_record = {
        **record,
        "workflow_completed": True,
        "workflow_success": True,
        "end_to_end_passed": True,
    }
    successful_metrics = build_metrics([successful_record])
    assert successful_metrics["end_to_end_passed_cases"] == 1
    assert successful_metrics["end_to_end_pass_rate"] == 1.0
