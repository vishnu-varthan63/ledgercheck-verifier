from __future__ import annotations

import sqlite3
from typing import List, Tuple


def find_orphan_settlements(conn: sqlite3.Connection) -> List[Tuple[str, str]]:
    """Verify zero settlement ledger entries exist without a parent order (LEFT JOIN check)."""
    return conn.execute(
        """
        SELECT s.settlement_id, s.order_id
        FROM fact_settlements s
        LEFT JOIN fact_orders o ON s.order_id = o.order_id
        WHERE o.order_id IS NULL
        """
    ).fetchall()


def find_duplicate_captures(conn: sqlite3.Connection) -> List[Tuple[str, int]]:
    """Audit for accidental double CAPTURE records on the same order (GROUP BY ... HAVING)."""
    return conn.execute(
        """
        SELECT order_id, COUNT(*) AS capture_count
        FROM fact_settlements
        WHERE entry_type = 'CAPTURE'
        GROUP BY order_id
        HAVING COUNT(*) > 1
        """
    ).fetchall()


def reconcile_order_balances(conn: sqlite3.Connection) -> List[Tuple[str, float, float]]:
    """Confirm every CAPTURED order matches SUM(settlements) and REFUNDED orders net to 0.00."""
    return conn.execute(
        """
        SELECT o.order_id,
               CASE WHEN o.status = 'REFUNDED' THEN 0.0 ELSE o.gross_amount END AS expected_net,
               ROUND(COALESCE(SUM(s.signed_amount), 0.0), 2) AS actual_net
        FROM fact_orders o
        LEFT JOIN fact_settlements s ON o.order_id = s.order_id
        GROUP BY o.order_id, o.status, o.gross_amount
        HAVING ABS(expected_net - actual_net) > 0.001
        """
    ).fetchall()
