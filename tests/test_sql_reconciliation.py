import pytest

from src.sql_checks import (
    find_duplicate_captures,
    find_orphan_settlements,
    reconcile_order_balances,
)


@pytest.mark.sql
@pytest.mark.smoke
def test_sql_orphan_and_duplicate_checks_clean_after_mixed_lifecycle(api_service, auth_headers):
    orders = [
        {"order_id": "ORD-SQL-1", "customer_id": "CUST-101", "currency": "USD", "amount": 320.50},
        {"order_id": "ORD-SQL-2", "customer_id": "CUST-102", "currency": "USD", "amount": 815.00},
        {"order_id": "ORD-SQL-3", "customer_id": "CUST-103", "currency": "EUR", "amount": 140.25},
    ]
    for o in orders:
        assert api_service.create_order(auth_headers, o).status_code == 201

    assert api_service.refund_order(auth_headers, "ORD-SQL-2").status_code == 200

    assert find_orphan_settlements(api_service.conn) == []
    assert find_duplicate_captures(api_service.conn) == []
    assert reconcile_order_balances(api_service.conn) == []


@pytest.mark.sql
def test_foreign_key_constraint_prevents_unlinked_settlement_insert(api_service):
    import sqlite3

    with pytest.raises(sqlite3.IntegrityError):
        api_service.conn.execute(
            "INSERT INTO fact_settlements (settlement_id, order_id, entry_type, signed_amount) VALUES ('SET-ORPHAN', 'ORD-NOPE', 'CAPTURE', 100.0)"
        )
