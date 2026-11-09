"""Phase-1 security hardening contract (B-S1-1 / B-S1-2 / B-S1-3).

Issue #30 full-stack plan, §4. These tests are written to fail against the
un-hardened app and pin the behaviour that must survive every later change:

* baseline response headers on *every* response, including 413 / 404 / SSE /
  static assets, without breaking the CORS-outermost 413 fix;
* interactive API docs closed by default when bound to a non-loopback address;
* credentialed CORS narrowed to the methods and headers the real client uses,
  while arbitrary origins stay rejected.

The workbench stays local-first and single-user: this adds no authentication
and no rate-limiting framework (see SECURITY.md).
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

BASELINE_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
}


def _client(monkeypatch, tmp_path, **env):
    from primer3.web.app import create_app

    monkeypatch.setenv("PRIMER_DATA_DIR", str(tmp_path / "data"))
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return TestClient(create_app())


def _assert_baseline(response):
    for header, expected in BASELINE_HEADERS.items():
        assert response.headers.get(header) == expected, (
            header, dict(response.headers)
        )


class TestBaselineSecurityHeaders:
    """B-S1-1: no response escapes without the three baseline headers."""

    def test_health_carries_baseline_headers(self, monkeypatch, tmp_path):
        client = _client(monkeypatch, tmp_path)
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        _assert_baseline(response)

    @pytest.mark.parametrize("path", ["/api/v1/does-not-exist", "/", "/favicon.ico"])
    def test_not_found_index_and_favicon_carry_baseline_headers(self, monkeypatch, tmp_path, path):
        client = _client(monkeypatch, tmp_path)
        response = client.get(path)
        _assert_baseline(response)

    def test_rejected_oversize_request_keeps_baseline_headers_and_cors(self, monkeypatch, tmp_path):
        client = _client(
            monkeypatch,
            tmp_path,
            PRIMER_MAX_UPLOAD_SIZE="1024",
            PRIMER_MAX_PARSE_SIZE="1024",
        )
        response = client.post(
            "/api/v1/sequence/analyze",
            content=b"x" * 4096,
            headers={"Content-Type": "application/json", "Origin": "http://localhost:5173"},
        )
        assert response.status_code == 413
        # The historical P2-1 fix: CORS must still decorate a 413.
        assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
        assert response.headers.get("x-request-id")
        _assert_baseline(response)

    def test_cors_preflight_carries_baseline_headers(self, monkeypatch, tmp_path):
        client = _client(monkeypatch, tmp_path)
        response = client.options(
            "/api/v1/sequence/analyze",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert response.status_code == 200
        _assert_baseline(response)

    def test_docs_pages_get_a_csp_baseline(self, monkeypatch, tmp_path):
        client = _client(monkeypatch, tmp_path)
        for path in ("/docs", "/redoc"):
            response = client.get(path)
            assert response.status_code == 200
            _assert_baseline(response)
            csp = response.headers.get("content-security-policy", "")
            assert "default-src" in csp and "script-src" in csp, (path, csp)


class TestDocsExposure:
    """B-S1-2: interactive docs are disabled on non-loopback binds by default."""

    def test_loopback_keeps_docs_available(self, monkeypatch, tmp_path):
        client = _client(monkeypatch, tmp_path, PRIMER_WEB_HOST="127.0.0.1")
        assert client.get("/docs").status_code == 200
        assert client.get("/redoc").status_code == 200
        assert client.get("/openapi.json").status_code == 200

    @pytest.mark.parametrize("host", ["0.0.0.0", "10.0.0.7", "::"])
    def test_non_loopback_disables_docs_but_keeps_openapi(self, monkeypatch, tmp_path, host):
        client = _client(monkeypatch, tmp_path, PRIMER_WEB_HOST=host)
        assert client.get("/docs").status_code == 404
        assert client.get("/redoc").status_code == 404
        # The schema stays available for a reverse proxy to decide about.
        assert client.get("/openapi.json").status_code == 200

    def test_explicit_expose_docs_flag_overrides_non_loopback(self, monkeypatch, tmp_path):
        client = _client(
            monkeypatch, tmp_path,
            PRIMER_WEB_HOST="0.0.0.0",
            PRIMER_EXPOSE_DOCS="true",
        )
        assert client.get("/docs").status_code == 200
        assert client.get("/redoc").status_code == 200

    def test_non_loopback_does_not_disable_business_endpoints(self, monkeypatch, tmp_path):
        client = _client(monkeypatch, tmp_path, PRIMER_WEB_HOST="0.0.0.0")
        assert client.get("/api/v1/health").status_code == 200


class TestNarrowedCredentialedCors:
    """B-S1-3: allow_methods/headers are explicit, not ``*``."""

    def test_preflight_allows_every_method_the_client_uses(self, monkeypatch, tmp_path):
        client = _client(monkeypatch, tmp_path)
        for method in ("GET", "POST", "PUT", "PATCH", "DELETE"):
            response = client.options(
                "/api/v1/sequence/analyze",
                headers={
                    "Origin": "http://localhost:5173",
                    "Access-Control-Request-Method": method,
                },
            )
            assert response.status_code == 200, (method, response.text)
            assert method in response.headers["access-control-allow-methods"]
            assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
            assert response.headers["access-control-allow-credentials"] == "true"

    def test_preflight_allows_every_header_the_client_sends(self, monkeypatch, tmp_path):
        client = _client(monkeypatch, tmp_path)
        response = client.options(
            "/api/v1/uploads/chunks",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": (
                    "content-type,x-request-id,x-chunk-sha256"
                ),
            },
        )
        assert response.status_code == 200, response.text
        allowed = response.headers["access-control-allow-headers"].lower()
        for header in ("content-type", "x-request-id", "x-chunk-sha256"):
            assert header in allowed, (header, allowed)

    def test_preflight_rejects_an_unlisted_method(self, monkeypatch, tmp_path):
        client = _client(monkeypatch, tmp_path)
        response = client.options(
            "/api/v1/sequence/analyze",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "TRACE",
            },
        )
        assert response.status_code == 400
        assert "method" in response.text.lower()

    def test_preflight_rejects_an_unlisted_header(self, monkeypatch, tmp_path):
        client = _client(monkeypatch, tmp_path)
        response = client.options(
            "/api/v1/sequence/analyze",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "x-made-up-header",
            },
        )
        assert response.status_code == 400
        assert "header" in response.text.lower()

    def test_disallowed_origin_is_still_rejected_on_preflight(self, monkeypatch, tmp_path):
        client = _client(monkeypatch, tmp_path)
        response = client.options(
            "/api/v1/sequence/analyze",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert response.status_code == 400
        assert "access-control-allow-origin" not in response.headers


class TestStreamingResponseCoverage:
    """The middleware injects at http.response.start, so SSE/streaming is covered.

    A real job event stream needs a running scheduler; this pins the structural
    guarantee directly against the pure-ASGI middleware with a tiny streaming
    app (multiple body chunks after one response.start).
    """

    def test_streaming_response_start_carries_baseline_headers(self):
        import asyncio

        from primer3.web.app import SecurityHeadersMiddleware

        async def streaming_app(scope, receive, send):
            await send({
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"text/event-stream")],
            })
            for chunk in (b"data: one\n\n", b"data: two\n\n"):
                await send({"type": "http.response.body", "body": chunk, "more_body": True})
            await send({"type": "http.response.body", "body": b"", "more_body": False})

        captured = {}

        async def send(message):
            if message["type"] == "http.response.start":
                captured["headers"] = dict(message["headers"])

        asyncio.run(SecurityHeadersMiddleware(streaming_app)(
            {"type": "http", "path": "/api/v1/jobs/x/events"}, None, send
        ))
        for key, value in BASELINE_HEADERS.items():
            assert captured["headers"].get(key.encode()) == value.encode()


class TestLoopbackClassification:
    """The helper classifies *bind addresses*, so wildcards are non-loopback."""

    def test_loopback_names_and_addresses(self):
        from primer3.web.app import _is_loopback_host

        for host in ("127.0.0.1", "::1", "localhost", "LOCALHOST", " 127.0.0.1 "):
            assert _is_loopback_host(host) is True, host

    @pytest.mark.parametrize("host", ["0.0.0.0", "::", "10.0.0.7", "192.168.1.5", "", "example.com"])
    def test_non_loopback_and_unknown_are_closed(self, host):
        from primer3.web.app import _is_loopback_host

        assert _is_loopback_host(host) is False, host


class TestCliHostIsPublishedToTheFactory:
    """`primer --host` must not leave /docs open behind a non-loopback bind."""

    def test_explicit_host_flag_is_published_before_uvicorn_runs(self, monkeypatch):
        import primer3.web as web
        from primer3.web import settings as settings_module

        captured = {}

        class FakeSettings:
            web_host = "127.0.0.1"
            web_port = 8000
            open_browser = False

        monkeypatch.setattr(settings_module, "Settings", lambda: FakeSettings())
        monkeypatch.setattr(web, "_resolve_data_dir", lambda: None)
        monkeypatch.setattr(web, "should_open_browser", lambda args, settings: False)

        def fake_run(*args, **kwargs):
            captured["env_host"] = __import__("os").environ.get("PRIMER_WEB_HOST")
            captured["host"] = kwargs.get("host")

        import uvicorn

        monkeypatch.setattr(uvicorn, "run", fake_run)
        monkeypatch.delenv("PRIMER_WEB_HOST", raising=False)
        web.main(["--host", "0.0.0.0", "--port", "9000"])
        assert captured["host"] == "0.0.0.0"
        assert captured["env_host"] == "0.0.0.0"


class TestExposeDocsSetting:
    """Config-contract glue: the new flag is a real, documented setting."""

    def test_default_is_false(self):
        from primer3.web.settings import Settings

        assert Settings(_env_file=None).expose_docs is False

    def test_resolves_from_environment(self, monkeypatch):
        from primer3.web.settings import Settings

        monkeypatch.setenv("PRIMER_EXPOSE_DOCS", "true")
        assert Settings(_env_file=None).expose_docs is True
