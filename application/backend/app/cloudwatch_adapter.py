"""Read-only CloudWatch alarm and EC2 metric collection."""

from datetime import datetime, timedelta, timezone
import re
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

METRIC_SPECS = (
    {"name": "CPUUtilization", "stat": "Average", "unit": "Percent"},
    {"name": "StatusCheckFailed", "stat": "Maximum", "unit": "Count"},
    {"name": "NetworkIn", "stat": "Sum", "unit": "Bytes"},
    {"name": "NetworkOut", "stat": "Sum", "unit": "Bytes"},
)
METRIC_NAMESPACE = "AWS/EC2"
METRIC_PERIOD_SECONDS = 300
METRIC_WINDOW = timedelta(hours=1)
MAX_METRIC_QUERIES = 500
EXCLUDED_INSTANCE_STATES = {"shutting-down", "terminated"}
ALARM_STATES = {"OK", "ALARM", "INSUFFICIENT_DATA"}
METRIC_FAILURE_STATES = {
    "AccountSetupInProgress",
    "AccountTemporarilyDisabled",
    "Forbidden",
    "InternalError",
}


def _error_code(error: Exception) -> str:
    if isinstance(error, ClientError):
        code = error.response.get("Error", {}).get("Code", "AWS_ERROR")
        if isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", code):
            return code
    return "AWS_ERROR"


def _safe_error(operation: str, error: Exception) -> str:
    return f"CloudWatch {operation} failed ({_error_code(error)})"


def _safe_response_error(operation: str, code: str) -> str:
    safe_code = (
        code
        if isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", code)
        else "AWS_ERROR"
    )
    return f"CloudWatch {operation} returned an error ({safe_code})"


def _pages(client: Any, operation: str, **kwargs: Any):
    if client.can_paginate(operation):
        yield from client.get_paginator(operation).paginate(**kwargs)
        return

    next_token = None
    while True:
        request = dict(kwargs)
        if next_token:
            request["NextToken"] = next_token
        page = getattr(client, operation)(**request)
        yield page
        next_token = page.get("NextToken")
        if not next_token:
            break


def _current_instances(instances: list[dict[str, Any]]) -> list[dict[str, str]]:
    current: dict[str, dict[str, str]] = {}
    for instance in instances:
        instance_id = instance.get("InstanceId") or instance.get("id")
        raw_state = instance.get("State", instance.get("state"))
        state = raw_state.get("Name") if isinstance(raw_state, dict) else raw_state
        if not instance_id or state in EXCLUDED_INSTANCE_STATES:
            continue
        tags = instance.get("Tags", [])
        name = instance.get("name") or next(
            (tag.get("Value") for tag in tags if tag.get("Key") == "Name"),
            None,
        ) or "—"
        current.setdefault(instance_id, {"id": instance_id, "name": name})
    return list(current.values())


def _iso_timestamp(value: Any) -> str | None:
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _alarms(client: Any) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    alarms: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        for page in _pages(client, "describe_alarms", AlarmTypes=["MetricAlarm", "CompositeAlarm"]):
            for alarm in page.get("MetricAlarms", []) + page.get("CompositeAlarms", []):
                state = alarm.get("StateValue")
                error = None
                if state not in ALARM_STATES:
                    state = "UNAVAILABLE"
                    error = "CloudWatch alarm state was missing or unrecognized (AWS_ERROR)"
                    errors.append(error)
                alarms.append(
                    {
                        "name": alarm.get("AlarmName", "Unnamed alarm"),
                        "description": alarm.get("AlarmDescription", ""),
                        "state": state,
                        "metric_name": alarm.get("MetricName"),
                        "namespace": alarm.get("Namespace"),
                        "threshold": alarm.get("Threshold"),
                        "updated_at": _iso_timestamp(alarm.get("StateUpdatedTimestamp")),
                        "error": error,
                    }
                )
    except (BotoCoreError, ClientError) as error:
        safe_error = _safe_error("DescribeAlarms", error)
        errors.append(safe_error)
        state = {
            "status": "partial" if alarms else "unavailable",
            "count": len(alarms) if alarms else None,
            "error": safe_error,
        }
        return alarms, state, errors

    state_name = "partial" if errors else "available" if alarms else "empty"
    return alarms, {"status": state_name, "count": len(alarms), "error": None}, errors


def _metric_queries(instances: list[dict[str, str]]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    queries = []
    metadata = {}
    for instance in instances:
        for spec in METRIC_SPECS:
            query_id = f"q{len(queries):07d}"
            queries.append(
                {
                    "Id": query_id,
                    "MetricStat": {
                        "Metric": {
                            "Namespace": METRIC_NAMESPACE,
                            "MetricName": spec["name"],
                            "Dimensions": [{"Name": "InstanceId", "Value": instance["id"]}],
                        },
                        "Period": METRIC_PERIOD_SECONDS,
                        "Stat": spec["stat"],
                    },
                    "ReturnData": True,
                }
            )
            metadata[query_id] = {
                "instance_id": instance["id"],
                "instance_name": instance["name"],
                "metric_name": spec["name"],
                "unit": spec["unit"],
            }
    return queries, metadata


def _unavailable_metric(metadata: dict[str, Any], error: str) -> dict[str, Any]:
    return {
        **metadata,
        "value": None,
        "timestamp": None,
        "status": "UNAVAILABLE",
        "error": error,
    }


def _metric_from_result(
    metadata: dict[str, Any],
    result: dict[str, Any] | None,
    batch_error: str | None = None,
) -> tuple[dict[str, Any], list[str]]:
    if batch_error:
        return _unavailable_metric(metadata, batch_error), [batch_error]
    if result is None:
        error = "CloudWatch GetMetricData omitted a metric result (AWS_ERROR)"
        return _unavailable_metric(metadata, error), [error]

    status_codes = result.get("status_codes", [])
    failures = [
        code
        for code in status_codes
        if code in METRIC_FAILURE_STATES or code not in {"Complete", "PartialData"}
    ]
    if failures or not status_codes:
        error = _safe_response_error("GetMetricData", failures[0] if failures else "AWS_ERROR")
        return _unavailable_metric(metadata, error), [error]

    points = [
        (timestamp, value)
        for timestamp, value in zip(result.get("timestamps", []), result.get("values", []))
        if isinstance(timestamp, datetime)
    ]
    response_errors = []
    if "PartialData" in status_codes:
        response_errors.append(_safe_response_error("GetMetricData", "PartialData"))
    response_errors.extend(
        _safe_response_error("GetMetricData", code)
        for code in result.get("message_codes", [])
        if code not in {"", "Info"}
    )
    response_errors = list(dict.fromkeys(response_errors))
    if not points:
        return (
            {
                **metadata,
                "value": None,
                "timestamp": None,
                "status": "NO_DATA",
                "error": "; ".join(response_errors) or None,
            },
            response_errors,
        )

    timestamp, value = max(points, key=lambda point: point[0])
    return (
        {
            **metadata,
            "value": value,
            "timestamp": _iso_timestamp(timestamp),
            "status": "OK",
            "error": "; ".join(response_errors) or None,
        },
        response_errors,
    )


def _collect_metrics(client: Any, instances: list[dict[str, str]]) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    queries, metadata = _metric_queries(instances)
    now = datetime.now(timezone.utc)
    metric_rows: list[dict[str, Any]] = []
    errors: list[str] = []

    for start in range(0, len(queries), MAX_METRIC_QUERIES):
        batch = queries[start : start + MAX_METRIC_QUERIES]
        batch_metadata = {query["Id"]: metadata[query["Id"]] for query in batch}
        results: dict[str, dict[str, Any]] = {}
        batch_error = None
        try:
            for page in _pages(
                client,
                "get_metric_data",
                MetricDataQueries=batch,
                StartTime=now - METRIC_WINDOW,
                EndTime=now,
                ScanBy="TimestampDescending",
            ):
                for item in page.get("MetricDataResults", []):
                    query_id = item.get("Id")
                    if query_id not in batch_metadata:
                        continue
                    result = results.setdefault(
                        query_id,
                        {"timestamps": [], "values": [], "status_codes": [], "message_codes": []},
                    )
                    result["timestamps"].extend(item.get("Timestamps", []))
                    result["values"].extend(item.get("Values", []))
                    if item.get("StatusCode"):
                        result["status_codes"].append(item["StatusCode"])
                    result["message_codes"].extend(
                        message.get("Code", "")
                        for message in item.get("Messages", [])
                        if isinstance(message, dict)
                    )
        except (BotoCoreError, ClientError) as error:
            batch_error = _safe_error("GetMetricData", error)
            errors.append(batch_error)

        for query_id, query_metadata in batch_metadata.items():
            row, row_errors = _metric_from_result(
                query_metadata,
                results.get(query_id),
                batch_error,
            )
            metric_rows.append(row)
            errors.extend(row_errors)

    errors = list(dict.fromkeys(errors))
    unavailable_count = sum(row["status"] == "UNAVAILABLE" for row in metric_rows)
    state_name = (
        "unavailable"
        if unavailable_count == len(metric_rows)
        else "partial"
        if unavailable_count or errors
        else "available"
    )
    return metric_rows, {"status": state_name, "count": len(metric_rows), "error": "; ".join(errors) or None}, errors


def collect_cloudwatch(
    client: Any | None,
    instances: list[dict[str, Any]],
    instance_inventory_available: bool,
) -> dict[str, Any]:
    """Collect all CloudWatch data for the current EC2 inventory only."""
    errors: list[str] = []

    if client is None:
        alarm_error = "CloudWatch client unavailable (AWS_ERROR)"
        alarms: list[dict[str, Any]] = []
        alarm_state = {"status": "unavailable", "count": None, "error": alarm_error}
        errors.append(alarm_error)
    else:
        alarms, alarm_state, alarm_errors = _alarms(client)
        errors.extend(alarm_errors)

    current_instances = _current_instances(instances)
    if not instance_inventory_available:
        metric_error = "EC2 instance inventory unavailable; CloudWatch metrics were not queried."
        metrics: list[dict[str, Any]] = []
        metric_state = {"status": "unavailable", "count": None, "error": metric_error}
        errors.append(metric_error)
    elif not current_instances:
        metrics = []
        metric_state = {
            "status": "empty",
            "count": 0,
            "error": None,
            "reason": "No current EC2 instances were discovered; metrics were not queried.",
        }
    elif client is None:
        metric_error = "CloudWatch client unavailable (AWS_ERROR)"
        metrics = [
            _unavailable_metric(metadata, metric_error)
            for _, metadata in _metric_queries(current_instances)[1].items()
        ]
        metric_state = {"status": "unavailable", "count": None, "error": metric_error}
    else:
        metrics, metric_state, metric_errors = _collect_metrics(client, current_instances)
        errors.extend(metric_errors)

    return {
        "alarms": alarms,
        "metrics": metrics,
        "discovery": {"alarms": alarm_state, "metrics": metric_state},
        "errors": list(dict.fromkeys(errors)),
    }


def demo_cloudwatch() -> dict[str, Any]:
    """Return explicit no-query states for the dashboard's demo mode."""
    reason = "CloudWatch is not queried in demo mode."
    return {
        "alarms": [],
        "metrics": [],
        "discovery": {
            "alarms": {"status": "empty", "count": 0, "error": None, "reason": reason},
            "metrics": {"status": "empty", "count": 0, "error": None, "reason": reason},
        },
        "errors": [],
    }


def unavailable_cloudwatch(error: str) -> dict[str, Any]:
    return {
        "alarms": [],
        "metrics": [],
        "discovery": {
            "alarms": {"status": "unavailable", "count": None, "error": error},
            "metrics": {"status": "unavailable", "count": None, "error": error},
        },
        "errors": [error],
    }
