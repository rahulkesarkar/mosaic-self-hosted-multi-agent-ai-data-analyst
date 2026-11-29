"""Run the gold SQL benchmark against the local read-only PostgreSQL database."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from multi_agent_ai_data_analyst.database.config import DatabaseSettings
from multi_agent_ai_data_analyst.database.engine import create_database_engine
from multi_agent_ai_data_analyst.database.executor import (
    create_read_only_query_executor,
)
from multi_agent_ai_data_analyst.evaluation.catalog import (
    BENCHMARK_VERSION,
    DEFAULT_GROUND_TRUTH,
    load_initial_benchmark,
)
from multi_agent_ai_data_analyst.evaluation.text_to_sql import run_benchmark

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate gold Text-to-SQL benchmark queries against PostgreSQL."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional JSON report path. Defaults to artifacts/evaluation-reports.",
    )
    args = parser.parse_args()

    try:
        ground_truth = json.loads(DEFAULT_GROUND_TRUTH.read_text(encoding="utf-8"))
        cases = load_initial_benchmark()
        settings = DatabaseSettings.from_environment()
        engine = create_database_engine(settings)

        try:
            executor = create_read_only_query_executor(engine)
            report = run_benchmark(
                executor,
                cases,
                benchmark_version=BENCHMARK_VERSION,
                dataset_seed=ground_truth["seed"],
            )
        finally:
            engine.dispose()

        payload = {
            "metadata": {
                "evaluation_type": "gold_sql_execution",
                "benchmark_version": BENCHMARK_VERSION,
                "dataset_seed": ground_truth["seed"],
                "generator_version": ground_truth["generator_version"],
                "data_cutoff_exclusive": ground_truth["data_cutoff_exclusive"],
                "database_role": settings.username,
                "generated_at_utc": datetime.now(UTC).isoformat(),
            },
            "results": report.to_dict(),
        }

        output = args.output
        if output is None:
            timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            output = (
                PROJECT_ROOT
                / "artifacts"
                / "evaluation-reports"
                / f"text-to-sql-gold-{timestamp}.json"
            )
        elif not output.is_absolute():
            output = PROJECT_ROOT / output

        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_name(output.name + ".tmp")
        if output.exists() or temporary.exists():
            raise FileExistsError(
                "Refusing to overwrite an existing evaluation report."
            )

        temporary.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temporary.replace(output)

        summary = report.to_dict()["summary"]

        print("===== GOLD TEXT-TO-SQL EVALUATION =====")
        print("Benchmark:", BENCHMARK_VERSION)
        print("Dataset seed:", ground_truth["seed"])
        print("Database role:", settings.username)
        print("Cases:", report.total_cases)
        print("Execution successes:", report.execution_successes)
        print("Correct results:", report.correct_results)
        print("Passed cases:", report.passed_cases)
        print("Execution success rate:", summary["execution_success_rate"])
        print("Result accuracy:", summary["result_accuracy"])
        print("Table-scope accuracy:", summary["table_scope_accuracy"])
        print("Overall pass rate:", summary["pass_rate"])
        print("Mean execution time (ms):", summary["mean_execution_ms"])

        print("\nPer-case results:")
        for case in report.cases:
            status = "PASS" if case.passed else "FAIL"
            print(
                f"{status} {case.case_id}: "
                f"execution={case.execution_success}, "
                f"result={case.result_correct}, "
                f"tables={case.tables_match}, "
                f"rows={case.actual_row_count}"
            )
            if case.error_type:
                print("  Error type:", case.error_type)

        print("\nReport:", output)
        if report.passed_cases != report.total_cases:
            print("GOLD SQL VALIDATION: NOT PASSED")
            return 1

        print("GOLD SQL VALIDATION: PASS")
        return 0

    except Exception as exc:
        print(
            "GOLD SQL EVALUATION FAILED:",
            type(exc).__name__,
            str(exc)[:500],
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
