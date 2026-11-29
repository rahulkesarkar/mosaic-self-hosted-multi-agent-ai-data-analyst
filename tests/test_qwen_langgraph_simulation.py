import asyncio
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

_script_path = (
    Path(__file__).resolve().parents[1] / "scripts" / "run_qwen_langgraph_simulation.py"
)
_spec = spec_from_file_location("qwen_langgraph_simulation", _script_path)
assert _spec is not None and _spec.loader is not None
_simulation = module_from_spec(_spec)
_spec.loader.exec_module(_simulation)
SimulatedMCPClient = _simulation.SimulatedMCPClient


def execute(sql: str) -> dict:
    client = SimulatedMCPClient()
    result = asyncio.run(client.call_tool("execute_readonly_sql", {"sql": sql}))
    return result.structured_content


def test_simulation_preserves_explicit_sql_alias() -> None:
    result = execute("SELECT COUNT(*) AS total_orders FROM business.orders")
    assert result["ok"] is True
    assert result["columns"] == ["total_orders"]
    assert result["rows"] == [{"total_orders": 42}]
    assert result["row_count"] == 1
    assert result["simulation"] is True


def test_simulation_uses_postgres_count_label_without_alias() -> None:
    result = execute("SELECT COUNT(*) FROM business.orders")
    assert result["ok"] is True
    assert result["columns"] == ["count"]
    assert result["rows"] == [{"count": 42}]
