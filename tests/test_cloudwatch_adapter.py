from datetime import datetime, timedelta, timezone

from botocore.exceptions import ClientError

from app.cloudwatch_adapter import collect_cloudwatch


class FakePaginator:
    def __init__(self, client, operation):
        self.client = client
        self.operation = operation

    def paginate(self, **kwargs):
        if self.operation == "describe_alarms":
            self.client.alarm_requests.append(kwargs)
            if self.client.alarm_error:
                raise self.client.alarm_error
            return iter(self.client.alarm_pages)

        self.client.metric_requests.append(kwargs)
        if self.client.metric_error:
            raise self.client.metric_error
        return iter(self.client.metric_page_factory(kwargs["MetricDataQueries"]))


class FakeCloudWatchClient:
    def __init__(
        self,
        alarm_pages=None,
        metric_page_factory=None,
        alarm_error=None,
        metric_error=None,
    ):
        self.alarm_pages = alarm_pages or [{"MetricAlarms": [], "CompositeAlarms": []}]
        self.metric_page_factory = metric_page_factory or (lambda _queries: [])
        self.alarm_error = alarm_error
        self.metric_error = metric_error
        self.alarm_requests = []
        self.metric_requests = []

    def can_paginate(self, operation):
        return operation in {"describe_alarms", "get_metric_data"}

    def get_paginator(self, operation):
        return FakePaginator(self, operation)


def aws_error(operation, code, message="test-only sensitive error detail"):
    return ClientError({"Error": {"Code": code, "Message": message}}, operation)


def current_instance(instance_id="i-current", state="running"):
    return {"InstanceId": instance_id, "State": {"Name": state}, "Tags": [{"Key": "Name", "Value": "app"}]}


def metric_page_factory(status_by_name=None, include_points=True):
    status_by_name = status_by_name or {}
    first = datetime(2026, 12, 23, 8, 0, tzinfo=timezone.utc)
    latest = first + timedelta(minutes=5)

    def build(queries):
        older_page = []
        latest_page = []
        for index, query in enumerate(queries):
            metric_name = query["MetricStat"]["Metric"]["MetricName"]
            status = status_by_name.get(metric_name, "Complete")
            timestamps = [first, latest] if include_points else []
            values = [10.0 + index, 20.0 + index] if include_points else []
            older_page.append(
                {"Id": query["Id"], "Timestamps": timestamps[:1], "Values": values[:1], "StatusCode": status}
            )
            latest_page.append(
                {"Id": query["Id"], "Timestamps": timestamps[1:], "Values": values[1:], "StatusCode": status}
            )
        return [{"MetricDataResults": older_page}, {"MetricDataResults": latest_page}]

    return build


def test_cloudwatch_alarm_and_metric_paginators_collect_current_instances():
    client = FakeCloudWatchClient(
        alarm_pages=[
            {
                "MetricAlarms": [
                    {
                        "AlarmName": "cpu-high",
                        "StateValue": "ALARM",
                        "MetricName": "CPUUtilization",
                        "Namespace": "AWS/EC2",
                    }
                ],
                "CompositeAlarms": [],
            },
            {
                "MetricAlarms": [],
                "CompositeAlarms": [{"AlarmName": "service-health", "StateValue": "OK"}],
            },
        ],
        metric_page_factory=metric_page_factory(),
    )

    data = collect_cloudwatch(client, [current_instance()], instance_inventory_available=True)

    assert [alarm["state"] for alarm in data["alarms"]] == ["ALARM", "OK"]
    assert len(client.alarm_requests) == 1
    assert client.alarm_requests[0]["AlarmTypes"] == ["MetricAlarm", "CompositeAlarm"]
    assert len(data["metrics"]) == 4
    assert {metric["status"] for metric in data["metrics"]} == {"OK"}
    assert all(metric["instance_id"] == "i-current" for metric in data["metrics"])
    assert all(metric["timestamp"] == "2026-12-23T08:05:00+00:00" for metric in data["metrics"])
    assert data["metrics"][0]["unit"] == "Percent"
    assert len(client.metric_requests) == 1


def test_empty_alarms_and_missing_metric_points_are_not_reported_as_zero():
    client = FakeCloudWatchClient(metric_page_factory=metric_page_factory(include_points=False))

    data = collect_cloudwatch(client, [current_instance()], instance_inventory_available=True)

    assert data["discovery"]["alarms"]["status"] == "empty"
    assert data["alarms"] == []
    assert all(metric["status"] == "NO_DATA" for metric in data["metrics"])
    assert all(metric["value"] is None for metric in data["metrics"])
    assert data["discovery"]["metrics"]["status"] == "available"


def test_metrics_are_requested_only_for_current_ec2_ids():
    client = FakeCloudWatchClient(metric_page_factory=metric_page_factory())

    data = collect_cloudwatch(
        client,
        [current_instance("i-current"), current_instance("i-terminated", "terminated")],
        instance_inventory_available=True,
    )

    requested_ids = {
        dimension["Value"]
        for request in client.metric_requests
        for query in request["MetricDataQueries"]
        for dimension in query["MetricStat"]["Metric"]["Dimensions"]
    }
    assert requested_ids == {"i-current"}
    assert {metric["instance_id"] for metric in data["metrics"]} == {"i-current"}


def test_metric_data_requests_are_batched_below_the_cloudwatch_query_limit():
    client = FakeCloudWatchClient(metric_page_factory=metric_page_factory())
    instances = [current_instance(f"i-{index}") for index in range(126)]

    data = collect_cloudwatch(client, instances, instance_inventory_available=True)

    assert [len(request["MetricDataQueries"]) for request in client.metric_requests] == [500, 4]
    assert len(data["metrics"]) == 504


def test_cloudwatch_permission_errors_are_safe_and_reported():
    sensitive_detail = "authorization header included in rejected request"
    client = FakeCloudWatchClient(
        alarm_error=aws_error("DescribeAlarms", "AccessDenied", sensitive_detail),
        metric_error=aws_error("GetMetricData", "AccessDenied", sensitive_detail),
    )

    data = collect_cloudwatch(client, [current_instance()], instance_inventory_available=True)

    assert data["discovery"]["alarms"]["status"] == "unavailable"
    assert data["discovery"]["metrics"]["status"] == "unavailable"
    assert all(metric["status"] == "UNAVAILABLE" for metric in data["metrics"])
    assert all("AccessDenied" in error for error in data["errors"])
    assert all(sensitive_detail not in error for error in data["errors"])


def test_partial_metric_errors_preserve_successful_series():
    client = FakeCloudWatchClient(
        metric_page_factory=metric_page_factory({"NetworkOut": "InternalError"})
    )

    data = collect_cloudwatch(client, [current_instance()], instance_inventory_available=True)

    assert data["discovery"]["metrics"]["status"] == "partial"
    assert sum(metric["status"] == "OK" for metric in data["metrics"]) == 3
    failed = [metric for metric in data["metrics"] if metric["metric_name"] == "NetworkOut"]
    assert len(failed) == 1
    assert failed[0]["status"] == "UNAVAILABLE"
    assert failed[0]["value"] is None


def test_no_active_instances_skip_metric_requests_and_inventory_failure_is_not_empty():
    client = FakeCloudWatchClient()

    empty = collect_cloudwatch(client, [current_instance("i-old", "terminated")], True)
    unavailable = collect_cloudwatch(client, [], instance_inventory_available=False)

    assert empty["discovery"]["metrics"]["status"] == "empty"
    assert "No current EC2 instances" in empty["discovery"]["metrics"]["reason"]
    assert unavailable["discovery"]["metrics"]["status"] == "unavailable"
    assert not client.metric_requests
