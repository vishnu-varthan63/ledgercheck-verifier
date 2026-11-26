from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


VALID_TOKEN = "Bearer qa-internal-token-2026"


@dataclass
class ApiResponse:
    status_code: int
    body: Dict[str, Any]
    latency_ms: float


def validate_order_schema(payload: Dict[str, Any]) -> Tuple[bool, str]:
    required = {
        "order_id": str,
        "customer_id": str,
        "currency": str,
        "amount": (int, float),
    }
    for key, expected_type in required.items():
        if key not in payload:
            return False, f"Missing required field: {key}"
        if not isinstance(payload[key], expected_type):
            return False, f"Invalid type for {key}"
        if isinstance(payload[key], str) and not payload[key].strip():
            return False, f"Empty value for {key}"
    if payload["currency"] not in ("USD", "EUR", "INR"):
        return False, f"Unsupported currency: {payload['currency']}"
    if round(float(payload["amount"]), 2) <= 0:
        return False, "Order amount must be > 0"
    return True, "OK"


class OrderLedgerService:
    """In-process Order & Settlement microservice backed by normalized SQLite tables."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.conn = sqlite3.connect(db_path)
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self._init_schema()
        self._idempotency_store: Dict[str, Tuple[Dict[str, Any], Dict[str, Any]]] = {}

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS dim_customers (
                customer_id TEXT PRIMARY KEY,
                account_tier TEXT NOT NULL CHECK(account_tier IN ('STANDARD', 'ENTERPRISE')),
                country_code TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS fact_orders (
                order_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                currency TEXT NOT NULL,
                gross_amount REAL NOT NULL,
                status TEXT NOT NULL,
                FOREIGN KEY (customer_id) REFERENCES dim_customers(customer_id)
            );

            CREATE TABLE IF NOT EXISTS fact_settlements (
                settlement_id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL,
                entry_type TEXT NOT NULL CHECK(entry_type IN ('CAPTURE', 'REFUND')),
                signed_amount REAL NOT NULL,
                FOREIGN KEY (order_id) REFERENCES fact_orders(order_id)
            );
            """
        )
        self.conn.executemany(
            "INSERT INTO dim_customers (customer_id, account_tier, country_code) VALUES (?, ?, ?)",
            [
                ("CUST-101", "ENTERPRISE", "IN"),
                ("CUST-102", "STANDARD", "US"),
                ("CUST-103", "ENTERPRISE", "NL"),
            ],
        )
        self.conn.commit()

    def _elapsed_ms(self, start_ns: int) -> float:
        return round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 3)

    def create_order(self, headers: Dict[str, str], payload: Dict[str, Any]) -> ApiResponse:
        t0 = time.perf_counter_ns()
        if headers.get("Authorization") != VALID_TOKEN:
            return ApiResponse(401, {"error": "UNAUTHORIZED"}, self._elapsed_ms(t0))

        ok, msg = validate_order_schema(payload)
        if not ok:
            return ApiResponse(400, {"error": msg}, self._elapsed_ms(t0))

        idem_key = headers.get("Idempotency-Key")
        if idem_key and idem_key in self._idempotency_store:
            prev_payload, prev_body = self._idempotency_store[idem_key]
            if prev_payload != payload:
                return ApiResponse(409, {"error": "IDEMPOTENCY_PAYLOAD_MISMATCH"}, self._elapsed_ms(t0))
            return ApiResponse(200, {**prev_body, "idempotent_replay": True}, self._elapsed_ms(t0))

        cust_exists = self.conn.execute(
            "SELECT 1 FROM dim_customers WHERE customer_id = ?", (payload["customer_id"],)
        ).fetchone()
        if not cust_exists:
            return ApiResponse(404, {"error": "CUSTOMER_NOT_FOUND"}, self._elapsed_ms(t0))

        dup_order = self.conn.execute(
            "SELECT 1 FROM fact_orders WHERE order_id = ?", (payload["order_id"],)
        ).fetchone()
        if dup_order:
            return ApiResponse(409, {"error": "DUPLICATE_ORDER_ID"}, self._elapsed_ms(t0))

        amount = round(float(payload["amount"]), 2)
        self.conn.execute(
            "INSERT INTO fact_orders (order_id, customer_id, currency, gross_amount, status) VALUES (?, ?, ?, ?, 'CAPTURED')",
            (payload["order_id"], payload["customer_id"], payload["currency"], amount),
        )
        self.conn.execute(
            "INSERT INTO fact_settlements (settlement_id, order_id, entry_type, signed_amount) VALUES (?, ?, 'CAPTURE', ?)",
            (f"SET-{payload['order_id']}", payload["order_id"], amount),
        )
        self.conn.commit()

        res_body = {
            "order_id": payload["order_id"],
            "customer_id": payload["customer_id"],
            "currency": payload["currency"],
            "gross_amount": amount,
            "status": "CAPTURED",
            "idempotent_replay": False,
        }
        if idem_key:
            self._idempotency_store[idem_key] = (dict(payload), dict(res_body))
        return ApiResponse(201, res_body, self._elapsed_ms(t0))

    def get_order(self, headers: Dict[str, str], order_id: str) -> ApiResponse:
        t0 = time.perf_counter_ns()
        if headers.get("Authorization") != VALID_TOKEN:
            return ApiResponse(401, {"error": "UNAUTHORIZED"}, self._elapsed_ms(t0))
        row = self.conn.execute(
            "SELECT order_id, customer_id, currency, gross_amount, status FROM fact_orders WHERE order_id = ?",
            (order_id,),
        ).fetchone()
        if not row:
            return ApiResponse(404, {"error": "ORDER_NOT_FOUND"}, self._elapsed_ms(t0))
        return ApiResponse(
            200,
            {
                "order_id": row[0],
                "customer_id": row[1],
                "currency": row[2],
                "gross_amount": row[3],
                "status": row[4],
            },
            self._elapsed_ms(t0),
        )

    def refund_order(self, headers: Dict[str, str], order_id: str) -> ApiResponse:
        t0 = time.perf_counter_ns()
        if headers.get("Authorization") != VALID_TOKEN:
            return ApiResponse(401, {"error": "UNAUTHORIZED"}, self._elapsed_ms(t0))

        row = self.conn.execute(
            "SELECT gross_amount, status FROM fact_orders WHERE order_id = ?", (order_id,)
        ).fetchone()
        if not row:
            return ApiResponse(404, {"error": "ORDER_NOT_FOUND"}, self._elapsed_ms(t0))
        if row[1] == "REFUNDED":
            return ApiResponse(409, {"error": "ALREADY_REFUNDED"}, self._elapsed_ms(t0))

        self.conn.execute(
            "INSERT INTO fact_settlements (settlement_id, order_id, entry_type, signed_amount) VALUES (?, ?, 'REFUND', ?)",
            (f"REF-{order_id}", order_id, -row[0]),
        )
        self.conn.execute("UPDATE fact_orders SET status = 'REFUNDED' WHERE order_id = ?", (order_id,))
        self.conn.commit()
        return ApiResponse(200, {"order_id": order_id, "status": "REFUNDED"}, self._elapsed_ms(t0))

    def close(self) -> None:
        self.conn.close()
