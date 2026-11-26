import pytest


@pytest.mark.sla
@pytest.mark.smoke
def test_idempotency_key_replay_prevents_double_charge(api_service, auth_headers):
    headers = {**auth_headers, "Idempotency-Key": "idem-abc-001"}
    payload = {"order_id": "ORD-2001", "customer_id": "CUST-102", "currency": "USD", "amount": 250.00}

    first = api_service.create_order(headers, payload)
    second = api_service.create_order(headers, payload)
    assert first.status_code == 201 and first.body["idempotent_replay"] is False
    assert second.status_code == 200 and second.body["idempotent_replay"] is True

    # Reusing the same Idempotency-Key with a modified amount must raise 409 Conflict
    tampered = api_service.create_order(headers, {**payload, "amount": 999.00})
    assert tampered.status_code == 409


@pytest.mark.sla
def test_double_refund_blocked_with_409_conflict(api_service, auth_headers):
    api_service.create_order(
        auth_headers, {"order_id": "ORD-2002", "customer_id": "CUST-103", "currency": "EUR", "amount": 750.0}
    )
    assert api_service.refund_order(auth_headers, "ORD-2002").status_code == 200
    assert api_service.refund_order(auth_headers, "ORD-2002").status_code == 409


@pytest.mark.sla
def test_batch_create_and_fetch_p95_latency_under_50ms(api_service, auth_headers):
    latencies = []
    for idx in range(200):
        res = api_service.create_order(
            auth_headers,
            {"order_id": f"ORD-PERF-{idx:03d}", "customer_id": "CUST-101", "currency": "INR", "amount": 100.0 + idx},
        )
        assert res.status_code == 201
        latencies.append(res.latency_ms)

    latencies.sort()
    p95 = latencies[int(0.95 * len(latencies)) - 1]
    assert p95 < 50.0, f"p95 latency {p95}ms exceeded 50ms SLA"
