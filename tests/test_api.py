import pytest
from fastapi.testclient import TestClient

from app import aws_data, main
from app.aws_data import clear_inventory_cache
from app.config import Settings


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "get_settings", lambda: Settings(demo_mode=True))
    clear_inventory_cache()
    with TestClient(main.app) as test_client:
        yield test_client
    clear_inventory_cache()


def test_health_endpoint(client) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_dashboard_demo_has_infrastructure_shape(client) -> None:
    response = client.get("/api/dashboard")
    assert response.status_code == 200
    body = response.json()
    assert body["region"] == "ap-south-1"
    assert body["mode"] == "demo"
    assert len(body["vpcs"]) == 1
    assert {subnet["type"] for subnet in body["subnets"]} == {"public", "private"}
    assert body["instances"][0]["state"] == "running"
    assert body["discovery"]["vpcs"]["status"] == "available"
    assert body["cloudwatch"]["alarms"] == []
    assert body["discovery"]["cloudwatch_metrics"]["status"] == "empty"
    assert "not queried in demo mode" in body["discovery"]["cloudwatch_metrics"]["reason"]
    assert body["last_successful_at"]


def test_page_endpoints_return_expected_subsets(client) -> None:
    overview = client.get("/api/overview")
    assert overview.status_code == 200
    assert "discovery" in overview.json()
    compute = client.get("/api/compute").json()
    assert "auto_scaling_groups" in compute
    assert "cloudwatch" in compute
    assert "security_groups" in client.get("/api/networking").json()
    assert "checks" in client.get("/api/activity").json()
    diagnostic_checks = client.get("/api/diagnostics").json()["checks"]
    assert len(diagnostic_checks) >= 3
    assert any(check["name"] == "CloudWatch alarm discovery" for check in diagnostic_checks)


def test_cloudvault_api_is_not_mounted_on_dashboard(client) -> None:
    assert client.get("/api/cloudvault/health").status_code == 404


def test_dashboard_and_diagnostics_share_one_inventory_scan(monkeypatch) -> None:
    settings = Settings(demo_mode=False)
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    original_load = aws_data.load_inventory
    calls = 0

    def counted_load(current_settings):
        nonlocal calls
        calls += 1
        return aws_data._mock_inventory()

    monkeypatch.setattr(aws_data, "load_inventory", counted_load)
    clear_inventory_cache()
    with TestClient(main.app) as test_client:
        dashboard_response = test_client.get("/api/dashboard")
        diagnostics_response = test_client.get("/api/diagnostics")

    monkeypatch.setattr(aws_data, "load_inventory", original_load)
    clear_inventory_cache()
    assert dashboard_response.status_code == 200
    assert dashboard_response.json()["diagnostics"]["checks"]
    assert diagnostics_response.status_code == 200
    assert calls == 1
