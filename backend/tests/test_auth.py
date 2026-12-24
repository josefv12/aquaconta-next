import jwt
import pytest
from fastapi import HTTPException

from app.main import issue_token, select_business_membership, validate_email


def test_email_is_normalized():
    assert validate_email("  Owner@Example.com ") == "owner@example.com"


@pytest.mark.parametrize("email", ["", "owner", "owner@", "@example.com", "owner@invalid"])
def test_invalid_email_is_rejected(email):
    with pytest.raises(HTTPException) as error:
        validate_email(email)
    assert error.value.status_code == 422


def test_access_token_contains_owner_scope(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "a" * 64)
    monkeypatch.setenv("AUTH_TOKEN_TTL_MINUTES", "60")
    token = issue_token(
        user_id="00000000-0000-0000-0000-000000000001",
        business_id="00000000-0000-0000-0000-000000000002",
        role="OWNER",
    )
    payload = jwt.decode(token, "a" * 64, algorithms=["HS256"])
    assert payload["role"] == "OWNER"
    assert payload["business_id"] == "00000000-0000-0000-0000-000000000002"


def test_missing_token_is_rejected():
    from app.main import current_identity

    with pytest.raises(HTTPException) as error:
        current_identity(None)
    assert error.value.status_code == 401



def test_single_business_membership_is_selected_automatically():
    membership = {"business_id": "business-a", "business_name": "Empresa A", "role": "OWNER"}
    assert select_business_membership([membership]) is membership


def test_multiple_business_memberships_require_explicit_selection():
    memberships = [
        {"business_id": "business-a", "business_name": "Empresa A", "role": "OWNER"},
        {"business_id": "business-b", "business_name": "Empresa B", "role": "ADMIN"},
    ]
    with pytest.raises(HTTPException) as error:
        select_business_membership(memberships)
    assert error.value.status_code == 409
    assert error.value.detail["code"] == "BUSINESS_SELECTION_REQUIRED"
    assert [item["id"] for item in error.value.detail["businesses"]] == ["business-a", "business-b"]


def test_business_selection_rejects_membership_from_another_tenant():
    memberships = [{"business_id": "business-a", "business_name": "Empresa A", "role": "OWNER"}]
    with pytest.raises(HTTPException) as error:
        select_business_membership(memberships, "business-b")
    assert error.value.status_code == 403
