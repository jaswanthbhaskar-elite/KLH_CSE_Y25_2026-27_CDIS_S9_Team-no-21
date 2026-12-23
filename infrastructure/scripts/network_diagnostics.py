"""Non-invasive DNS, TCP, HTTP, and application-health diagnostics."""

import argparse
import json
import socket
import sys
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlparse


def check_dns(host: str) -> dict[str, Any]:
    try:
        addresses = sorted({item[4][0] for item in socket.getaddrinfo(host, None)})
        return {"name": "DNS", "target": host, "status": "pass", "detail": ", ".join(addresses)}
    except socket.gaierror as exc:
        return {"name": "DNS", "target": host, "status": "fail", "detail": str(exc)}


def check_tcp(host: str, port: int, timeout: float) -> dict[str, Any]:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return {"name": "TCP", "target": f"{host}:{port}", "status": "pass", "detail": "Connection established"}
    except OSError as exc:
        return {"name": "TCP", "target": f"{host}:{port}", "status": "fail", "detail": str(exc)}


def check_http(url: str, timeout: float) -> dict[str, Any]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return {"name": "HTTP", "target": url, "status": "pass" if 200 <= response.status < 400 else "fail", "detail": f"HTTP {response.status}"}
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return {"name": "HTTP", "target": url, "status": "fail", "detail": str(exc)}


def run_checks(url: str, timeout: float) -> list[dict[str, Any]]:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL must be an absolute http:// or https:// URL")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    checks = [check_dns(parsed.hostname), check_tcp(parsed.hostname, port, timeout), check_http(url, timeout)]
    health_url = f"{parsed.scheme}://{parsed.netloc}/health"
    checks.append(check_http(health_url, timeout) | {"name": "Application health"})
    return checks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Application or load-balancer URL, for example http://example.elb.amazonaws.com")
    parser.add_argument("--timeout", type=float, default=3.0, help="Per-check timeout in seconds")
    args = parser.parse_args()
    try:
        checks = run_checks(args.url, args.timeout)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(checks, indent=2))
    return 0 if all(check["status"] == "pass" for check in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
