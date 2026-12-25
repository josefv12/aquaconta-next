from fastapi.testclient import TestClient

from app.main import app


def test_api_responses_include_security_headers_and_disable_caching():
    response = TestClient(app).get("/")

    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"
    assert response.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"


def test_api_responses_are_not_cached():
    response = TestClient(app).get("/api/openapi.json")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["pragma"] == "no-cache"
