from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from infrastructure.scripts import network_diagnostics


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, _format: str, *_args: object) -> None:
        pass


def test_run_checks_probes_dns_tcp_http_and_health(monkeypatch) -> None:
    calls = []

    def passing_check(name):
        def check(target, *args):
            calls.append((name, target))
            return {"name": name, "target": target, "status": "pass", "detail": "ok"}

        return check

    monkeypatch.setattr(network_diagnostics, "check_dns", passing_check("DNS"))
    monkeypatch.setattr(network_diagnostics, "check_tcp", passing_check("TCP"))
    monkeypatch.setattr(network_diagnostics, "check_http", passing_check("HTTP"))

    results = network_diagnostics.run_checks("https://service.example:8443/app", 2)

    assert [result["name"] for result in results] == ["DNS", "TCP", "HTTP", "Application health"]
    assert calls == [
        ("DNS", "service.example"),
        ("TCP", "service.example"),
        ("HTTP", "https://service.example:8443/app"),
        ("HTTP", "https://service.example:8443/health"),
    ]


def test_run_checks_rejects_non_http_urls() -> None:
    try:
        network_diagnostics.run_checks("not-a-url", 1)
    except ValueError as exc:
        assert "absolute http://" in str(exc)
    else:
        raise AssertionError("Invalid URL should be rejected")


def test_diagnostics_work_against_local_http_service() -> None:
    server = HTTPServer(("127.0.0.1", 0), HealthHandler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        results = network_diagnostics.run_checks(f"http://127.0.0.1:{server.server_port}", 1)
        assert [result["status"] for result in results] == ["pass", "pass", "pass", "pass"]
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
