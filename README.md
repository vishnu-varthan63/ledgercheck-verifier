# LedgerCheck Verifier

![LedgerCheck QA CI](https://github.com/vishnu-varthan63/ledgercheck-verifier/actions/workflows/qa_ci.yml/badge.svg)

Automated **API Contract**, **Idempotency-Key & Double-Refund Guard**, **Batch Latency SLA (`p95 < 50ms`)**, and **SQL Star-Schema Reconciliation** verifier built with Python, Pytest, and SQLite.

![LedgerCheck Exhibit](assets/ledgercheck_exhibit.png)

## Architecture

```text
ledgercheck-verifier/
├── src/
│   ├── order_ledger_api.py              # REST contract engine (200/201/400/401/404/409 + Idempotency)
│   └── sql_checks.py                    # LEFT JOIN orphan checks, GROUP BY HAVING & balance reconciliation
├── tests/
│   ├── conftest.py
│   ├── test_api_contracts_and_auth.py   # Auth guards, schema fuzzing & boundary payload validation
│   ├── test_idempotency_and_sla.py      # Replay idempotency, double-refund 409 & 200-req p95 latency SLA
│   └── test_sql_reconciliation.py       # Star-schema FK constraint & financial net balance audit
├── scripts/generate_exhibit.py
└── .github/workflows/qa_ci.yml
```

## Verification Gates
- **REST Contract & Auth Enforcement:** Asserts strict JSON types, currency enums (`USD/EUR/INR`), `401 Unauthorized` without valid bearer token, and `400/404/409` guards.
- **SQL Financial Reconciliation:** Executes `LEFT JOIN` queries for orphan settlements, `GROUP BY ... HAVING COUNT(*) > 1` for duplicate captures, and `SUM(signed_amount)` matching net order liability down to `$0.001`.
- **Performance SLA Check:** Measures per-call latency across 200 sequential order captures and enforces `p95 < 50.0ms`.

## Local Execution

```bash
pip install -r requirements.txt
python -m pytest -v --html=reports/ledgercheck_report.html --self-contained-html
```
