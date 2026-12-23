from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.aws_data import get_dashboard_data
from app.config import get_settings

settings = get_settings()
app = FastAPI(title=settings.app_title, version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["Accept", "Content-Type"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "checked_at": datetime.now(timezone.utc).isoformat()}


def _inventory_checks(data: dict[str, Any]) -> list[dict[str, str]]:
    checks = [
        {"name": "Dashboard service", "status": "pass", "detail": "API is responding"},
    ]
    for resource, label in (
        ("vpcs", "VPC"),
        ("subnets", "Subnet"),
        ("availability_zones", "Availability zone"),
        ("route_tables", "Route table"),
        ("instances", "EC2 instance"),
        ("security_groups", "Security group"),
        ("load_balancers", "ELBv2 load balancer"),
        ("target_groups", "ELBv2 target group"),
        ("target_health", "Load balancer target health"),
        ("auto_scaling_groups", "Auto Scaling group"),
        ("cloudwatch_alarms", "CloudWatch alarm"),
        ("cloudwatch_metrics", "CloudWatch EC2 metric"),
    ):
        state = data["discovery"][resource]
        if state["status"] in {"unavailable", "partial"}:
            detail = state.get("error") or f"{label} discovery failed."
            status = "warning"
        elif state["status"] == "empty":
            detail = state.get("reason") or f"AWS returned no {label.lower()} resources."
            status = "pass"
        else:
            detail = f"{state['count']} {label.lower()} resource(s) discovered."
            status = "pass"
        checks.append({"name": f"{label} discovery", "status": status, "detail": detail})
    return checks


def _add_diagnostics(data: dict[str, Any]) -> dict[str, Any]:
    data["diagnostics"] = {"checks": _inventory_checks(data)}
    return data


@app.get("/api/dashboard")
def dashboard() -> dict[str, Any]:
    return _add_diagnostics(get_dashboard_data(get_settings(), force_refresh=True))


@app.get("/api/overview")
def overview() -> dict[str, Any]:
    data = get_dashboard_data(get_settings())
    return {
        key: data[key]
        for key in (
            "region",
            "mode",
            "checked_at",
            "last_successful_at",
            "discovery",
            "vpcs",
            "instances",
            "errors",
        )
    }


@app.get("/api/compute")
def compute() -> dict[str, Any]:
    data = get_dashboard_data(get_settings())
    return {
        key: data[key]
        for key in (
            "region",
            "mode",
            "checked_at",
            "last_successful_at",
            "discovery",
            "instances",
            "auto_scaling_groups",
            "load_balancers",
            "target_groups",
            "cloudwatch",
            "errors",
        )
    }


@app.get("/api/networking")
def networking() -> dict[str, Any]:
    data = get_dashboard_data(get_settings())
    return {
        key: data[key]
        for key in (
            "region",
            "mode",
            "checked_at",
            "last_successful_at",
            "discovery",
            "vpcs",
            "subnets",
            "availability_zones",
            "route_tables",
            "security_groups",
            "errors",
        )
    }


@app.get("/api/activity")
def activity() -> dict[str, Any]:
    data = get_dashboard_data(get_settings())
    discovery = data["discovery"]
    healthy_targets = sum(
        lb["healthy_targets"] or 0
        for lb in data["load_balancers"]
        if lb["healthy_targets"] is not None
    )
    target_status = discovery["target_health"]["status"]
    checks = [
        {"name": "Dashboard API", "status": "healthy", "detail": "API is responding"},
        {
            "name": "AWS inventory",
            "status": "demo" if data["mode"] == "demo" else "warning" if data["errors"] else "healthy",
            "detail": data["errors"][0] if data["errors"] else f"Inventory source: {data['mode']}",
        },
        {
            "name": "Application targets",
            "status": "unknown" if target_status in {"empty", "unavailable"} else "healthy" if healthy_targets else "warning",
            "detail": (
                "Target health is unavailable."
                if target_status == "unavailable"
                else "No target groups were returned."
                if target_status == "empty"
                else f"{healthy_targets} healthy load balancer targets"
            ),
        },
    ]
    return {
        "region": data["region"],
        "mode": data["mode"],
        "checked_at": data["checked_at"],
        "last_successful_at": data["last_successful_at"],
        "discovery": discovery,
        "checks": checks,
        "errors": data["errors"],
    }


@app.get("/api/diagnostics")
def diagnostics() -> dict[str, Any]:
    data = get_dashboard_data(get_settings())
    return {
        "region": data["region"],
        "mode": data["mode"],
        "checked_at": data["checked_at"],
        "last_successful_at": data["last_successful_at"],
        "discovery": data["discovery"],
        "checks": _inventory_checks(data),
        "errors": data["errors"],
    }
