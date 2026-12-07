from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "version" in data


def test_openapi_schema_generated():
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    data = response.json()
    assert data["info"]["title"] == "Comic & Manga Inventory API"
    assert "/api/v1/products/" in data["paths"]
    assert "/api/v1/products/low-stock" in data["paths"]
    assert "/api/v1/auth/login" in data["paths"]
    assert "/api/v1/auth/me" in data["paths"]
    assert "get" in data["paths"]["/api/v1/auth/me"]
    assert "/api/v1/stock/movements" in data["paths"]


def test_root_and_demo_panel_routes():
    root_response = client.get("/")
    assert root_response.status_code == 200
    root_data = root_response.json()
    assert root_data["panel_url"] == "/panel"

    panel_response = client.get("/panel")
    assert panel_response.status_code == 200
    assert "text/html" in panel_response.headers["content-type"]
    assert "Panel Demo" in panel_response.text


def test_products_endpoint_in_openapi():
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert set(paths["/api/v1/products/"].keys()) >= {"get", "post"}
    assert "get" in paths["/api/v1/products/search"]
    assert set(paths["/api/v1/products/{product_id}"].keys()) >= {"get", "put", "delete"}


def test_low_stock_and_reports_endpoints_in_openapi():
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]

    expected_get_paths = [
        "/api/v1/products/low-stock",
        "/api/v1/reports/inventory-summary",
        "/api/v1/reports/top-selling",
        "/api/v1/reports/inventory-export",
    ]
    for path in expected_get_paths:
        assert path in paths
        assert "get" in paths[path]
        assert "security" in paths[path]["get"]
