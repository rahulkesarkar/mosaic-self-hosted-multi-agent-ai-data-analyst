import pytest
from sqlglot import exp, parse_one

from multi_agent_ai_data_analyst.agents.langgraph_workflow import (
    _qualify_unqualified_business_tables,
)


def test_unqualified_base_table_is_qualified() -> None:
    sql, changed = _qualify_unqualified_business_tables(
        "SELECT COUNT(*) AS total_orders FROM orders"
    )
    tree = parse_one(sql, read="postgres")
    tables = list(tree.find_all(exp.Table))

    assert changed is True
    assert len(tables) == 1
    assert tables[0].name == "orders"
    assert tables[0].db == "business"


def test_cte_reference_stays_unqualified() -> None:
    query = (
        "WITH order_counts AS ("
        "SELECT COUNT(*) AS total FROM orders"
        ") SELECT total FROM order_counts"
    )
    sql, changed = _qualify_unqualified_business_tables(query)
    tree = parse_one(sql, read="postgres")

    assert changed is True
    tables = {
        (table.name.casefold(), table.db.casefold() if table.db else None)
        for table in tree.find_all(exp.Table)
    }
    assert ("orders", "business") in tables
    assert ("order_counts", None) in tables


def test_existing_business_qualification_is_unchanged() -> None:
    query = "SELECT COUNT(*) FROM business.orders"
    sql, changed = _qualify_unqualified_business_tables(query)

    assert sql == query
    assert changed is False


@pytest.mark.parametrize(
    "query",
    [
        "DELETE FROM orders",
        "SELECT COUNT(*) FROM orders; DELETE FROM orders",
    ],
)
def test_non_select_and_multiple_statements_are_rejected(query: str) -> None:
    with pytest.raises(ValueError):
        _qualify_unqualified_business_tables(query)
