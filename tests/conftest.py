import pytest

from src.order_ledger_api import OrderLedgerService, VALID_TOKEN


@pytest.fixture
def api_service() -> OrderLedgerService:
    svc = OrderLedgerService(":memory:")
    yield svc
    svc.close()


@pytest.fixture
def auth_headers() -> dict:
    return {"Authorization": VALID_TOKEN}
