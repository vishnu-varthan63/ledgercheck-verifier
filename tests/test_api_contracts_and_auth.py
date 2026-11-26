import pytest


@pytest.mark.smoke
@pytest.mark.contract
def test_create_and_fetch_order_contract(api_service, auth_headers):
    payload = {"order_id": "ORD-1001", "customer_id": "CUST-101", "currency": "USD", "amount": 499.95}
    res = api_service.create_order(auth_headers, payload)
    assert res.status_code == 201
    assert set(res.body.keys()) == {"order_id", "customer_id", "currency", "gross_amount", "status", "idempotent_replay"}
    assert res.body["status"] == "CAPTURED"

    fetched = api_service.get_order(auth_headers, "ORD-1001")
    assert fetched.status_code == 200
    assert fetched.body["gross_amount"] == 499.95


@pytest.mark.contract
def test_missing_or_invalid_bearer_token_returns_401(api_service):
    payload = {"order_id": "ORD-1002", "customer_id": "CUST-101", "currency": "USD", "amount": 50.0}
    res = api_service.create_order({}, payload)
    assert res.status_code == 401
    assert res.body["error"] == "UNAUTHORIZED"


@pytest.mark.contract
@pytest.mark.parametrize(
    "bad_payload",
    [
        {"customer_id": "CUST-101", "currency": "USD", "amount": 100},                 # missing order_id
        {"order_id": "", "customer_id": "CUST-101", "currency": "USD", "amount": 100}, # blank order_id
        {"order_id": "ORD-1", "customer_id": "CUST-101", "currency": "BTC", "amount": 100}, # bad currency
        {"order_id": "ORD-2", "customer_id": "CUST-101", "currency": "USD", "amount": 0},   # boundary 0
        {"order_id": "ORD-3", "customer_id": "CUST-101", "currency": "USD", "amount": -25}, # negative amount
    ],
)
def test_negative_schema_payloads_return_400(api_service, auth_headers, bad_payload):
    res = api_service.create_order(auth_headers, bad_payload)
    assert res.status_code == 400


@pytest.mark.contract
def test_unknown_customer_and_missing_order_return_404(api_service, auth_headers):
    res = api_service.create_order(
        auth_headers,
        {"order_id": "ORD-404", "customer_id": "CUST-999", "currency": "EUR", "amount": 120},
    )
    assert res.status_code == 404
    assert api_service.get_order(auth_headers, "ORD-MISSING").status_code == 404
