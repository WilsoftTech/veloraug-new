from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health_returns_ok(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_service_info_identifies_the_service(client):
    response = client.get("/api/v1")

    assert response.status_code == 200
    assert response.json() == {
        "service": "veloraug-api",
        "api_version": "v1",
        "environment": "development",
    }


def test_service_info_reports_the_configured_environment():
    settings = Settings(
        environment="production",
        passes_required=True,
        neon_auth_url="https://auth.example.test/neondb/auth",
        api_resource="https://api.example.invalid",
        neon_auth_client_ids=["client-1"],
        database_url="postgresql://veloraug_app:pw@127.0.0.1:1/test",
        playback_signing_key="k" * 43,
        media_gateway_url="https://media.example",
    )
    client = TestClient(create_app(settings))

    assert client.get("/api/v1").json()["environment"] == "production"
    # Production has no documentation pages.
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404
    assert client.get("/health").status_code == 200


def test_docs_page_is_served(client):
    response = client.get("/docs")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "swagger-ui" in response.text


def test_openapi_describes_the_endpoints(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert {
        "/health",
        "/api/v1",
        "/api/v1/me",
        "/api/v1/editions",
        "/api/v1/editions/{edition_id}",
    } <= response.json()["paths"].keys()


def test_me_without_sign_in_settings_is_unavailable(client):
    # Development without the settings starts, but can't check anyone.
    response = client.get("/api/v1/me", headers={"Authorization": "Bearer x"})

    assert response.status_code == 503


def test_the_catalogue_without_a_database_is_unavailable(client):
    assert client.get("/api/v1/editions").status_code == 503
    assert (
        client.get(f"/api/v1/editions/{'0' * 8}-0000-0000-0000-{'0' * 12}").status_code
        == 503
    )


def test_api_response_is_private_and_cannot_be_framed(client):
    headers = client.get("/health").headers
    assert headers["cache-control"] == "no-store"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in headers["content-security-policy"]
