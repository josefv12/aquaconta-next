from uuid import UUID

from app.main import cash_transfer_idempotency_keys


def test_cash_transfer_idempotency_keys_are_stable_and_distinct():
    request_key = UUID("11111111-1111-4111-8111-111111111111")
    source_key, destination_key = cash_transfer_idempotency_keys(request_key)

    assert source_key == cash_transfer_idempotency_keys(request_key)[0]
    assert destination_key == cash_transfer_idempotency_keys(request_key)[1]
    assert source_key != destination_key
    assert source_key != request_key
    assert destination_key != request_key
