from app import aws_data
from app.aws_data import clear_inventory_cache
from app.config import Settings


class FakePaginator:
    def __init__(self, pages):
        self.pages = pages

    def paginate(self, **_kwargs):
        return iter(self.pages)


class FakeClient:
    def __init__(self, responses=None, paginated=None, failures=None):
        self.responses = responses or {}
        self.paginated = paginated or {}
        self.failures = failures or {}
        self.calls = []

    def can_paginate(self, operation):
        return operation in self.paginated

    def get_paginator(self, operation):
        self.calls.append((operation, "paginator"))
        if operation in self.failures:
            raise self.failures[operation]
        return FakePaginator(self.paginated[operation])

    def __getattr__(self, operation):
        if operation.startswith("_"):
            raise AttributeError(operation)

        def call(**kwargs):
            self.calls.append((operation, kwargs))
            if operation in self.failures:
                raise self.failures[operation]
            return self.responses.get(operation, {})

        return call


class FakeSession:
    def __init__(self, clients):
        self.clients = clients
        self.client_options = {}

    def client(self, service, **_kwargs):
        self.client_options[service] = _kwargs
        return self.clients[service]


def inventory_clients():
    ec2 = FakeClient(
        paginated={
            "describe_vpcs": [
                {"Vpcs": [{"VpcId": "vpc-1", "CidrBlock": "10.0.0.0/16", "State": "available"}]},
                {"Vpcs": [{"VpcId": "vpc-2", "CidrBlock": "10.1.0.0/16", "State": "available"}]},
            ],
            "describe_subnets": [
                {
                    "Subnets": [
                        {
                            "SubnetId": "subnet-public",
                            "VpcId": "vpc-1",
                            "CidrBlock": "10.0.1.0/24",
                            "AvailabilityZone": "ap-south-1a",
                            "MapPublicIpOnLaunch": False,
                        },
                        {
                            "SubnetId": "subnet-private",
                            "VpcId": "vpc-1",
                            "CidrBlock": "10.0.2.0/24",
                            "AvailabilityZone": "ap-south-1b",
                            "MapPublicIpOnLaunch": True,
                        },
                    ]
                }
            ],
            "describe_availability_zones": [
                {
                    "AvailabilityZones": [
                        {"ZoneName": "ap-south-1a", "ZoneId": "aps1-az1", "State": "available"},
                        {"ZoneName": "ap-south-1b", "ZoneId": "aps1-az3", "State": "available"},
                    ]
                }
            ],
            "describe_security_groups": [
                {
                    "SecurityGroups": [
                        {
                            "GroupId": "sg-1",
                            "GroupName": "web",
                            "Description": "web tier",
                            "VpcId": "vpc-1",
                            "IpPermissions": [{"IpProtocol": "tcp", "FromPort": 443, "ToPort": 443}],
                            "IpPermissionsEgress": [{"IpProtocol": "-1", "IpRanges": [{"CidrIp": "0.0.0.0/0"}]}],
                        }
                    ]
                }
            ],
            "describe_route_tables": [
                {
                    "RouteTables": [
                        {
                            "RouteTableId": "rtb-public",
                            "VpcId": "vpc-1",
                            "Associations": [
                                {"SubnetId": "subnet-public", "Main": False, "AssociationState": {"State": "associated"}}
                            ],
                            "Routes": [
                                {
                                    "DestinationCidrBlock": "0.0.0.0/0",
                                    "GatewayId": "igw-1",
                                    "State": "active",
                                }
                            ],
                        },
                        {
                            "RouteTableId": "rtb-main",
                            "VpcId": "vpc-1",
                            "Associations": [{"Main": True, "AssociationState": {"State": "associated"}}],
                            "Routes": [
                                {
                                    "DestinationCidrBlock": "10.0.0.0/16",
                                    "GatewayId": "local",
                                    "State": "active",
                                }
                            ],
                        },
                    ]
                }
            ],
            "describe_instances": [
                {
                    "Reservations": [
                        {
                            "Instances": [
                                {
                                    "InstanceId": "i-1",
                                    "InstanceType": "t3.micro",
                                    "State": {"Name": "running"},
                                    "Placement": {"AvailabilityZone": "ap-south-1a"},
                                    "VpcId": "vpc-1",
                                    "SubnetId": "subnet-public",
                                    "PrivateIpAddress": "10.0.1.4",
                                    "Tags": [{"Key": "Name", "Value": "web-1"}],
                                }
                            ]
                        }
                    ]
                }
            ],
        }
    )
    elbv2 = FakeClient(
        responses={
            "describe_load_balancers": {
                "LoadBalancers": [
                    {
                        "LoadBalancerName": "web-alb",
                        "LoadBalancerArn": "lb-arn",
                        "DNSName": "web.example.invalid",
                        "State": {"Code": "active"},
                        "Scheme": "internet-facing",
                        "VpcId": "vpc-1",
                        "AvailabilityZones": [{"ZoneName": "ap-south-1a"}],
                    }
                ]
            },
            "describe_target_groups": {
                "TargetGroups": [
                    {"TargetGroupArn": "tg-arn", "TargetGroupName": "web-tg", "LoadBalancerArns": ["lb-arn"]}
                ]
            },
            "describe_target_health": {
                "TargetHealthDescriptions": [{"TargetHealth": {"State": "healthy"}}]
            },
        }
    )
    autoscaling = FakeClient(
        responses={
            "describe_auto_scaling_groups": {
                "AutoScalingGroups": [
                    {
                        "AutoScalingGroupName": "web-asg",
                        "MinSize": 1,
                        "MaxSize": 3,
                        "DesiredCapacity": 2,
                        "Instances": [{"InstanceId": "i-1"}],
                    }
                ]
            }
        }
    )
    cloudwatch = FakeClient(
        paginated={"describe_alarms": [{"MetricAlarms": [], "CompositeAlarms": []}]},
        responses={
            "get_metric_data": {
                "MetricDataResults": [
                    {"Id": f"q000000{index}", "Timestamps": [], "Values": [], "StatusCode": "Complete"}
                    for index in range(4)
                ]
            }
        },
    )
    return {"ec2": ec2, "elbv2": elbv2, "autoscaling": autoscaling, "cloudwatch": cloudwatch}


def patch_session(monkeypatch, clients):
    session = FakeSession(clients)
    monkeypatch.setattr(aws_data, "_session", lambda _settings: session)
    return session


def test_aws_discovery_collects_services_and_paginates(monkeypatch):
    clients = inventory_clients()
    session = patch_session(monkeypatch, clients)

    raw = aws_data.load_inventory(Settings(demo_mode=False))
    data = aws_data._normalize(raw, Settings(demo_mode=False), demo=False)

    assert len(data["vpcs"]) == 2
    assert clients["ec2"].calls.count(("describe_vpcs", "paginator")) == 1
    assert [subnet["type"] for subnet in data["subnets"]] == ["public", "private"]
    assert data["subnets"][0]["route_table_id"] == "rtb-public"
    assert data["availability_zones"][0]["zone_id"] == "aps1-az1"
    assert data["security_groups"][0]["egress_rules"][0]["IpProtocol"] == "-1"
    assert data["instances"][0]["state"] == "running"
    assert data["route_tables"][0]["id"] == "rtb-public"
    assert data["target_groups"][0]["name"] == "web-tg"
    assert data["load_balancers"][0]["healthy_targets"] == 1
    assert data["auto_scaling_groups"][0]["desired"] == 2
    assert data["discovery"]["cloudwatch_alarms"]["status"] == "empty"
    assert data["discovery"]["cloudwatch_metrics"]["status"] == "available"
    assert session.client_options["cloudwatch"]["config"].retries == {
        "mode": "standard",
        "max_attempts": 5,
    }
    assert all(
        state["status"] in {"available", "empty"}
        for state in data["discovery"].values()
    )


def test_empty_aws_responses_are_distinct_from_unavailable(monkeypatch):
    clients = {
        "ec2": FakeClient(
            responses={
                "describe_vpcs": {"Vpcs": []},
                "describe_subnets": {"Subnets": []},
                "describe_availability_zones": {"AvailabilityZones": []},
                "describe_security_groups": {"SecurityGroups": []},
                "describe_route_tables": {"RouteTables": []},
                "describe_instances": {"Reservations": []},
            }
        ),
        "elbv2": FakeClient(
            responses={
                "describe_load_balancers": {"LoadBalancers": []},
                "describe_target_groups": {"TargetGroups": []},
            }
        ),
        "autoscaling": FakeClient(
            responses={"describe_auto_scaling_groups": {"AutoScalingGroups": []}}
        ),
        "cloudwatch": FakeClient(
            paginated={"describe_alarms": [{"MetricAlarms": [], "CompositeAlarms": []}]}
        ),
    }
    patch_session(monkeypatch, clients)

    data = aws_data._normalize(
        aws_data.load_inventory(Settings(demo_mode=False)),
        Settings(demo_mode=False),
        demo=False,
    )

    assert not data["vpcs"]
    assert all(state["status"] == "empty" for state in data["discovery"].values())


def test_one_collection_failure_does_not_discard_successful_aws_data(monkeypatch):
    clients = inventory_clients()
    clients["ec2"].failures["describe_instances"] = RuntimeError(
        "AWS describe_instances failed (AccessDenied)"
    )
    patch_session(monkeypatch, clients)

    raw = aws_data.load_inventory(Settings(demo_mode=False))
    data = aws_data._normalize(raw, Settings(demo_mode=False), demo=False)

    assert len(data["vpcs"]) == 2
    assert data["discovery"]["vpcs"]["status"] == "available"
    assert data["discovery"]["instances"]["status"] == "unavailable"
    assert data["instances"] == []
    assert data["errors"]
    assert all("credential" not in error.lower() for error in data["errors"])


def test_load_balancer_and_scaling_failures_are_reported_independently(monkeypatch):
    clients = inventory_clients()
    clients["elbv2"].failures["describe_load_balancers"] = RuntimeError(
        "AWS load balancer request failed (AccessDenied)"
    )
    clients["autoscaling"].failures["describe_auto_scaling_groups"] = RuntimeError(
        "AWS scaling request failed (AccessDenied)"
    )
    patch_session(monkeypatch, clients)

    data = aws_data._normalize(
        aws_data.load_inventory(Settings(demo_mode=False)),
        Settings(demo_mode=False),
        demo=False,
    )

    assert data["discovery"]["vpcs"]["status"] == "available"
    assert data["discovery"]["load_balancers"]["status"] == "unavailable"
    assert data["discovery"]["auto_scaling_groups"]["status"] == "unavailable"
    assert data["discovery"]["target_groups"]["status"] == "available"
    assert all("AccessDenied" not in error for error in data["errors"])


def test_top_level_failure_marks_discovery_unavailable(monkeypatch):
    clear_inventory_cache()

    def fail(_settings):
        raise RuntimeError("AWS inventory initialization failed (AWS_ERROR)")

    monkeypatch.setattr(aws_data, "load_inventory", fail)
    data = aws_data.get_dashboard_data(Settings(demo_mode=False, aws_region="eu-test-1"))

    assert data["mode"] == "aws"
    assert data["discovery"]["vpcs"]["status"] == "unavailable"
    assert data["discovery"]["instances"]["status"] == "unavailable"
    assert data["vpcs"] == []
    assert data["errors"] == ["AWS inventory initialization failed (AWS_ERROR)"]
    clear_inventory_cache()
