"""Read-only AWS inventory discovery and normalized dashboard snapshots."""

from copy import deepcopy
from datetime import datetime, timezone
import re
from threading import Lock
from time import monotonic
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.cloudwatch_adapter import collect_cloudwatch, demo_cloudwatch, unavailable_cloudwatch
from app.config import Settings

COLLECTIONS = (
    "vpcs",
    "subnets",
    "availability_zones",
    "security_groups",
    "route_tables",
    "instances",
    "auto_scaling_groups",
    "load_balancers",
    "target_groups",
    "target_health",
)

_INVENTORY_CACHE: dict[tuple[bool, str], tuple[float, dict[str, Any]]] = {}
_LAST_SUCCESSFUL: dict[tuple[bool, str], str] = {}
_CACHE_LOCK = Lock()


def _session(settings: Settings) -> boto3.Session:
    return boto3.Session(region_name=settings.aws_region)


def _error_code(error: Exception) -> str:
    if isinstance(error, ClientError):
        code = error.response.get("Error", {}).get("Code", "AWS_ERROR")
        if isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", code):
            return code
    if isinstance(error, RuntimeError):
        match = re.fullmatch(r"AWS [A-Za-z0-9_]+ failed \(([A-Za-z0-9_.-]{1,80})\)", str(error))
        if match:
            return match.group(1)
    return "AWS_ERROR"


def _safe_error(operation: str, error: Exception) -> str:
    return f"AWS {operation} failed ({_error_code(error)})"


def _read_collection(
    client: Any,
    operation: str,
    result_key: str,
    **kwargs: Any,
) -> list[dict[str, Any]]:
    try:
        if client.can_paginate(operation):
            pages = client.get_paginator(operation).paginate(**kwargs)
        else:
            pages = [getattr(client, operation)(**kwargs)]
        return [item for page in pages for item in page.get(result_key, [])]
    except (ClientError, BotoCoreError) as error:
        raise RuntimeError(_safe_error(operation, error)) from error


def _collection(
    name: str,
    service: str,
    client: Any,
    operation: str,
    result_key: str,
    discovery: dict[str, dict[str, Any]],
    errors: list[str],
    **kwargs: Any,
) -> list[dict[str, Any]]:
    if client is None:
        error = f"AWS {service} client unavailable (AWS_ERROR)"
        discovery[name] = {"status": "unavailable", "count": None, "error": error}
        errors.append(error)
        return []
    try:
        resources = _read_collection(client, operation, result_key, **kwargs)
    except (RuntimeError, ClientError, BotoCoreError) as exception:
        error = _safe_error(operation, exception)
        discovery[name] = {"status": "unavailable", "count": None, "error": error}
        errors.append(error)
        return []
    discovery[name] = {
        "status": "available" if resources else "empty",
        "count": len(resources),
        "error": None,
    }
    return resources


def _unavailable_inventory(error: str) -> dict[str, Any]:
    discovery = {
        collection: {"status": "unavailable", "count": None, "error": error}
        for collection in COLLECTIONS
    }
    discovery["cloudwatch_alarms"] = {"status": "unavailable", "count": None, "error": error}
    discovery["cloudwatch_metrics"] = {"status": "unavailable", "count": None, "error": error}
    return {
        **{collection: [] for collection in COLLECTIONS if collection != "target_health"},
        "target_health": {},
        "cloudwatch": unavailable_cloudwatch(error),
        "discovery": discovery,
        "errors": [error],
    }


def load_inventory(settings: Settings) -> dict[str, Any]:
    try:
        session = _session(settings)
    except (BotoCoreError, ClientError) as error:
        return _unavailable_inventory(_safe_error("session initialization", error))

    clients: dict[str, Any | None] = {}
    for service in ("ec2", "elbv2", "autoscaling"):
        try:
            clients[service] = session.client(service)
        except (BotoCoreError, ClientError):
            clients[service] = None
    try:
        cloudwatch_client = session.client(
            "cloudwatch",
            config=Config(retries={"mode": "standard", "max_attempts": 5}),
        )
    except (BotoCoreError, ClientError):
        cloudwatch_client = None

    discovery: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    ec2 = clients["ec2"]
    elbv2 = clients["elbv2"]
    autoscaling = clients["autoscaling"]

    vpcs = _collection("vpcs", "EC2", ec2, "describe_vpcs", "Vpcs", discovery, errors)
    subnets = _collection("subnets", "EC2", ec2, "describe_subnets", "Subnets", discovery, errors)
    availability_zones = _collection(
        "availability_zones",
        "EC2",
        ec2,
        "describe_availability_zones",
        "AvailabilityZones",
        discovery,
        errors,
    )
    security_groups = _collection(
        "security_groups",
        "EC2",
        ec2,
        "describe_security_groups",
        "SecurityGroups",
        discovery,
        errors,
    )
    route_tables = _collection(
        "route_tables", "EC2", ec2, "describe_route_tables", "RouteTables", discovery, errors
    )
    reservations = _collection(
        "instances", "EC2", ec2, "describe_instances", "Reservations", discovery, errors
    )
    instances = [
        instance
        for reservation in reservations
        for instance in reservation.get("Instances", [])
    ]
    discovery["instances"]["count"] = (
        len(instances) if discovery["instances"]["status"] != "unavailable" else None
    )
    if discovery["instances"]["status"] != "unavailable":
        discovery["instances"]["status"] = "available" if instances else "empty"

    cloudwatch = collect_cloudwatch(
        cloudwatch_client,
        instances,
        instance_inventory_available=discovery["instances"]["status"] != "unavailable",
    )
    discovery["cloudwatch_alarms"] = cloudwatch["discovery"]["alarms"]
    discovery["cloudwatch_metrics"] = cloudwatch["discovery"]["metrics"]
    errors.extend(cloudwatch["errors"])

    auto_scaling_groups = _collection(
        "auto_scaling_groups",
        "Auto Scaling",
        autoscaling,
        "describe_auto_scaling_groups",
        "AutoScalingGroups",
        discovery,
        errors,
    )
    load_balancers = _collection(
        "load_balancers",
        "ELBv2",
        elbv2,
        "describe_load_balancers",
        "LoadBalancers",
        discovery,
        errors,
    )
    target_groups = _collection(
        "target_groups",
        "ELBv2",
        elbv2,
        "describe_target_groups",
        "TargetGroups",
        discovery,
        errors,
    )

    target_health: dict[str, list[dict[str, Any]]] = {}
    if discovery["target_groups"]["status"] == "unavailable":
        error = "AWS target health unavailable because target groups could not be discovered."
        discovery["target_health"] = {"status": "unavailable", "count": None, "error": error}
    elif not target_groups:
        discovery["target_health"] = {"status": "empty", "count": 0, "error": None}
    elif elbv2 is None:
        error = "AWS ELBv2 client unavailable (AWS_ERROR)"
        discovery["target_health"] = {"status": "unavailable", "count": None, "error": error}
        errors.append(error)
    else:
        target_count = 0
        target_errors: list[str] = []
        for target_group in target_groups:
            target_group_arn = target_group.get("TargetGroupArn")
            if not target_group_arn:
                target_errors.append("AWS describe_target_health failed (AWS_ERROR)")
                continue
            try:
                targets = _read_collection(
                    elbv2,
                    "describe_target_health",
                    "TargetHealthDescriptions",
                    TargetGroupArn=target_group_arn,
                )
            except (RuntimeError, ClientError, BotoCoreError) as exception:
                target_errors.append(_safe_error("describe_target_health", exception))
                continue
            target_health[target_group_arn] = targets
            target_count += len(targets)
        if target_errors:
            errors.extend(target_errors)
            discovery["target_health"] = {
                "status": "unavailable",
                "count": None,
                "partial_count": target_count,
                "error": "; ".join(dict.fromkeys(target_errors)),
            }
        else:
            discovery["target_health"] = {
                "status": "available" if target_count else "empty",
                "count": target_count,
                "error": None,
            }

    return {
        "vpcs": vpcs,
        "subnets": subnets,
        "availability_zones": availability_zones,
        "security_groups": security_groups,
        "route_tables": route_tables,
        "instances": instances,
        "auto_scaling_groups": auto_scaling_groups,
        "load_balancers": load_balancers,
        "target_groups": target_groups,
        "target_health": target_health,
        "cloudwatch": cloudwatch,
        "discovery": discovery,
        "errors": list(dict.fromkeys(errors)),
    }


def _tags(resource: dict[str, Any]) -> dict[str, str]:
    return {tag["Key"]: tag["Value"] for tag in resource.get("Tags", [])}


def _demo_collection_status(raw: dict[str, Any]) -> dict[str, dict[str, Any]]:
    statuses = {
        name: {
            "status": "available" if raw[name] else "empty",
            "count": len(raw[name]),
            "error": None,
        }
        for name in COLLECTIONS
        if name != "target_health"
    }
    statuses["target_health"] = {
        "status": "available" if any(raw["target_health"].values()) else "empty",
        "count": sum(len(targets) for targets in raw["target_health"].values()),
        "error": None,
    }
    return statuses


def _mock_inventory() -> dict[str, Any]:
    raw = {
        "vpcs": [
            {
                "VpcId": "vpc-demo01",
                "CidrBlock": "10.20.0.0/16",
                "State": "available",
                "Tags": [{"Key": "Name", "Value": "cdr-demo-vpc"}],
            }
        ],
        "subnets": [
            {
                "SubnetId": "subnet-pub-a",
                "VpcId": "vpc-demo01",
                "CidrBlock": "10.20.1.0/24",
                "AvailabilityZone": "ap-south-1a",
                "Tags": [{"Key": "Name", "Value": "public-a"}],
            },
            {
                "SubnetId": "subnet-priv-a",
                "VpcId": "vpc-demo01",
                "CidrBlock": "10.20.11.0/24",
                "AvailabilityZone": "ap-south-1a",
                "Tags": [{"Key": "Name", "Value": "private-a"}],
            },
            {
                "SubnetId": "subnet-priv-b",
                "VpcId": "vpc-demo01",
                "CidrBlock": "10.20.12.0/24",
                "AvailabilityZone": "ap-south-1b",
                "Tags": [{"Key": "Name", "Value": "private-b"}],
            },
        ],
        "availability_zones": [
            {"ZoneName": "ap-south-1a", "ZoneId": "aps1-az1", "State": "available"},
            {"ZoneName": "ap-south-1b", "ZoneId": "aps1-az3", "State": "available"},
        ],
        "security_groups": [
            {
                "GroupId": "sg-demo01",
                "GroupName": "application",
                "Description": "Port 8080 from load balancer only",
                "VpcId": "vpc-demo01",
                "IpPermissions": [
                    {
                        "IpProtocol": "tcp",
                        "FromPort": 8080,
                        "ToPort": 8080,
                        "UserIdGroupPairs": [{"GroupId": "sg-alb-demo"}],
                    }
                ],
                "IpPermissionsEgress": [{"IpProtocol": "-1"}],
            }
        ],
        "route_tables": [
            {
                "RouteTableId": "rtb-demo-public",
                "VpcId": "vpc-demo01",
                "Associations": [{"SubnetId": "subnet-pub-a", "Main": False}],
                "Routes": [
                    {
                        "DestinationCidrBlock": "0.0.0.0/0",
                        "GatewayId": "igw-demo",
                        "State": "active",
                    }
                ],
            },
            {
                "RouteTableId": "rtb-demo-private",
                "VpcId": "vpc-demo01",
                "Associations": [
                    {"SubnetId": "subnet-priv-a", "Main": False},
                    {"SubnetId": "subnet-priv-b", "Main": False},
                ],
                "Routes": [{"DestinationCidrBlock": "10.20.0.0/16", "GatewayId": "local", "State": "active"}],
            },
        ],
        "instances": [
            {
                "InstanceId": "i-demo01",
                "InstanceType": "t3.micro",
                "State": {"Name": "running"},
                "Placement": {"AvailabilityZone": "ap-south-1a"},
                "VpcId": "vpc-demo01",
                "SubnetId": "subnet-priv-a",
                "PrivateIpAddress": "10.20.11.42",
                "Tags": [{"Key": "Name", "Value": "cdr-app-demo"}],
            }
        ],
        "auto_scaling_groups": [
            {
                "AutoScalingGroupName": "cdr-demo-asg",
                "MinSize": 0,
                "MaxSize": 2,
                "DesiredCapacity": 1,
                "Instances": [{"InstanceId": "i-demo01"}],
            }
        ],
        "load_balancers": [
            {
                "LoadBalancerName": "cdr-demo-alb",
                "DNSName": "cdr-demo-alb.ap-south-1.elb.amazonaws.com",
                "State": {"Code": "active"},
                "Scheme": "internet-facing",
                "VpcId": "vpc-demo01",
                "AvailabilityZones": [{"ZoneName": "ap-south-1a"}, {"ZoneName": "ap-south-1b"}],
                "LoadBalancerArn": "lb-demo-arn",
            }
        ],
        "target_groups": [
            {"TargetGroupArn": "tg-demo-arn", "TargetGroupName": "cdr-demo-tg", "LoadBalancerArns": ["lb-demo-arn"]}
        ],
        "target_health": {
            "tg-demo-arn": [{"TargetHealth": {"State": "healthy"}}],
        },
        "errors": [],
    }
    raw["discovery"] = _demo_collection_status(raw)
    return raw


def _route_table_for_subnet(
    subnet: dict[str, Any],
    route_tables: list[dict[str, Any]],
) -> dict[str, Any] | None:
    for route_table in route_tables:
        for association in route_table.get("Associations", []):
            state = association.get("AssociationState", {}).get("State", "associated")
            if association.get("SubnetId") == subnet.get("SubnetId") and state == "associated":
                return route_table
    for route_table in route_tables:
        if route_table.get("VpcId") != subnet.get("VpcId"):
            continue
        if any(
            association.get("Main") and association.get("AssociationState", {}).get("State", "associated") == "associated"
            for association in route_table.get("Associations", [])
        ):
            return route_table
    return None


def _has_internet_gateway_route(route_table: dict[str, Any]) -> bool:
    return any(
        route.get("State") == "active"
        and route.get("GatewayId", "").startswith("igw-")
        and (
            route.get("DestinationCidrBlock") == "0.0.0.0/0"
            or route.get("DestinationIpv6CidrBlock") == "::/0"
        )
        for route in route_table.get("Routes", [])
    )


def _normalized_route_tables(route_tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    target_fields = (
        "GatewayId",
        "NatGatewayId",
        "TransitGatewayId",
        "NetworkInterfaceId",
        "VpcPeeringConnectionId",
        "EgressOnlyInternetGatewayId",
        "InstanceId",
    )
    normalized = []
    for route_table in route_tables:
        associations = route_table.get("Associations", [])
        routes = route_table.get("Routes", [])
        normalized.append(
            {
                "id": route_table.get("RouteTableId"),
                "vpc_id": route_table.get("VpcId"),
                "is_main": any(association.get("Main") for association in associations),
                "associations": [
                    {
                        "subnet_id": association.get("SubnetId"),
                        "main": association.get("Main", False),
                        "state": association.get("AssociationState", {}).get("State", "associated"),
                    }
                    for association in associations
                ],
                "routes": [
                    {
                        "destination": route.get("DestinationCidrBlock")
                        or route.get("DestinationIpv6CidrBlock"),
                        "target": next((route[field] for field in target_fields if route.get(field)), "local"),
                        "state": route.get("State", "unknown"),
                    }
                    for route in routes
                ],
            }
        )
    return normalized


def _normalize(raw: dict[str, Any], settings: Settings, demo: bool) -> dict[str, Any]:
    discovery = dict(raw["discovery"])
    cloudwatch = raw.get("cloudwatch")
    if cloudwatch is None:
        cloudwatch = demo_cloudwatch() if demo else unavailable_cloudwatch(
            "CloudWatch monitoring result unavailable (AWS_ERROR)"
        )
    discovery["cloudwatch_alarms"] = cloudwatch["discovery"]["alarms"]
    discovery["cloudwatch_metrics"] = cloudwatch["discovery"]["metrics"]
    route_tables = raw["route_tables"]
    subnets = []
    for subnet in raw["subnets"]:
        route_table = (
            _route_table_for_subnet(subnet, route_tables)
            if discovery["route_tables"]["status"] != "unavailable"
            else None
        )
        reachability = (
            "unknown"
            if route_table is None
            else "public"
            if _has_internet_gateway_route(route_table)
            else "private"
        )
        subnets.append(
            {
                "id": subnet.get("SubnetId"),
                "vpc_id": subnet.get("VpcId"),
                "cidr": subnet.get("CidrBlock"),
                "availability_zone": subnet.get("AvailabilityZone"),
                "type": reachability,
                "route_table_id": route_table.get("RouteTableId") if route_table else None,
                "name": _tags(subnet).get("Name", "—"),
            }
        )

    instances = [
        {
            "id": item.get("InstanceId"),
            "type": item.get("InstanceType"),
            "state": item.get("State", {}).get("Name", "unknown"),
            "availability_zone": item.get("Placement", {}).get("AvailabilityZone"),
            "vpc_id": item.get("VpcId"),
            "subnet_id": item.get("SubnetId"),
            "private_ip": item.get("PrivateIpAddress"),
            "name": _tags(item).get("Name", "—"),
        }
        for item in raw["instances"]
    ]
    groups = [
        {
            "name": group.get("AutoScalingGroupName"),
            "min": group.get("MinSize"),
            "max": group.get("MaxSize"),
            "desired": group.get("DesiredCapacity"),
            "instance_count": len(group.get("Instances", [])),
        }
        for group in raw["auto_scaling_groups"]
    ]
    target_groups = [
        {
            "arn": group.get("TargetGroupArn"),
            "name": group.get("TargetGroupName"),
            "load_balancer_arns": group.get("LoadBalancerArns", []),
            "target_type": group.get("TargetType"),
            "protocol": group.get("Protocol"),
            "port": group.get("Port"),
        }
        for group in raw["target_groups"]
    ]
    load_balancers = []
    for lb in raw["load_balancers"]:
        attached_target_groups = [
            group
            for group in raw["target_groups"]
            if lb.get("LoadBalancerArn") in group.get("LoadBalancerArns", [])
        ]
        healthy_targets = (
            None
            if discovery["target_health"]["status"] == "unavailable"
            else sum(
                1
                for group in attached_target_groups
                for target in raw["target_health"].get(group.get("TargetGroupArn"), [])
                if target.get("TargetHealth", {}).get("State") == "healthy"
            )
        )
        load_balancers.append(
            {
                "name": lb.get("LoadBalancerName"),
                "dns_name": lb.get("DNSName"),
                "state": lb.get("State", {}).get("Code", "unknown"),
                "scheme": lb.get("Scheme"),
                "vpc_id": lb.get("VpcId"),
                "availability_zones": [
                    zone["ZoneName"] for zone in lb.get("AvailabilityZones", []) if zone.get("ZoneName")
                ],
                "healthy_targets": healthy_targets,
            }
        )

    return {
        "region": settings.aws_region,
        "mode": "demo" if demo else "aws",
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "last_successful_at": None,
        "vpcs": [
            {
                "id": vpc.get("VpcId"),
                "cidr": vpc.get("CidrBlock"),
                "state": vpc.get("State"),
                "name": _tags(vpc).get("Name", "—"),
            }
            for vpc in raw["vpcs"]
        ],
        "subnets": subnets,
        "availability_zones": [
            {
                "name": zone.get("ZoneName"),
                "zone_id": zone.get("ZoneId"),
                "state": zone.get("State"),
            }
            for zone in raw["availability_zones"]
        ],
        "route_tables": _normalized_route_tables(route_tables),
        "instances": instances,
        "auto_scaling_groups": groups,
        "load_balancers": load_balancers,
        "target_groups": target_groups,
        "security_groups": [
            {
                "id": group.get("GroupId"),
                "name": group.get("GroupName"),
                "description": group.get("Description"),
                "vpc_id": group.get("VpcId"),
                "ingress_rules": group.get("IpPermissions", []),
                "egress_rules": group.get("IpPermissionsEgress", []),
            }
            for group in raw["security_groups"]
        ],
        "cloudwatch": {
            "alarms": cloudwatch["alarms"],
            "metrics": cloudwatch["metrics"],
            "errors": cloudwatch["errors"],
        },
        "discovery": discovery,
        "errors": list(dict.fromkeys(raw["errors"] + ([] if demo or raw.get("cloudwatch") else cloudwatch["errors"]))),
    }


def clear_inventory_cache() -> None:
    with _CACHE_LOCK:
        _INVENTORY_CACHE.clear()
        _LAST_SUCCESSFUL.clear()


def get_dashboard_data(settings: Settings, force_refresh: bool = False) -> dict[str, Any]:
    cache_key = (settings.demo_mode, settings.aws_region)
    request_started = monotonic()
    with _CACHE_LOCK:
        cached = _INVENTORY_CACHE.get(cache_key)
        if cached is not None:
            cached_at, snapshot = cached
            if (
                cached_at >= request_started
                or (not force_refresh and request_started - cached_at < settings.inventory_cache_seconds)
            ):
                return deepcopy(snapshot)

        checked_at = datetime.now(timezone.utc).isoformat()
        if settings.demo_mode:
            raw = _mock_inventory()
            snapshot = _normalize(raw, settings, demo=True)
            _LAST_SUCCESSFUL[cache_key] = checked_at
        else:
            try:
                raw = load_inventory(settings)
            except (RuntimeError, ClientError, BotoCoreError) as error:
                raw = _unavailable_inventory(_safe_error("inventory initialization", error))
            snapshot = _normalize(raw, settings, demo=False)
            if all(state["status"] != "unavailable" for state in snapshot["discovery"].values()):
                _LAST_SUCCESSFUL[cache_key] = checked_at

        snapshot["checked_at"] = checked_at
        snapshot["last_successful_at"] = _LAST_SUCCESSFUL.get(cache_key)
        _INVENTORY_CACHE[cache_key] = (monotonic(), snapshot)
        return deepcopy(snapshot)
