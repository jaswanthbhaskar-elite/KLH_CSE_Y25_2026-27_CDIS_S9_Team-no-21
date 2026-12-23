from app.aws_data import clear_inventory_cache, get_dashboard_data
from app.config import Settings


def test_demo_inventory_includes_healthy_target_count() -> None:
    clear_inventory_cache()
    data = get_dashboard_data(Settings(demo_mode=True))

    assert data["load_balancers"][0]["healthy_targets"] == 1
    assert data["route_tables"]
    assert data["discovery"]["availability_zones"]["status"] == "available"
