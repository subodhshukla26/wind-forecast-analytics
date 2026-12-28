"""Exercise the actual ASGI application without a live upstream or HTTP client."""

import importlib.util
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import pandas as pd
from fastapi import HTTPException

from config import LOCAL_ORIGINS, get_cors_origins


PRODUCTION_ORIGIN = "https://wind-forecast-analytics-zeta.vercel.app"


class TestCorsConfiguration(unittest.TestCase):
    def test_local_origins_are_always_preserved(self):
        for value in ("", PRODUCTION_ORIGIN):
            with self.subTest(value=value), patch.dict(os.environ, {"CORS_ORIGINS": value}):
                self.assertTrue(set(LOCAL_ORIGINS).issubset(get_cors_origins()))

    def test_configurable_origins_are_normalized_and_deduplicated(self):
        with patch.dict(os.environ, {"CORS_ORIGINS": f" {PRODUCTION_ORIGIN}/, {PRODUCTION_ORIGIN},https://EXAMPLE.com:443, "}):
            self.assertEqual(get_cors_origins(), [*LOCAL_ORIGINS, PRODUCTION_ORIGIN, "https://example.com"])

    def test_rejects_invalid_origins(self):
        for origin in ("*", "https://*.vercel.app", "example.com", "https://example.com/path", "https://user:secret@example.com", "https://example.com?q=1", "https://example.com#x", "https://example.com:invalid"):
            with self.subTest(origin=origin), patch.dict(os.environ, {"CORS_ORIGINS": origin}):
                with self.assertRaises(ValueError):
                    get_cors_origins()


class TestDeploymentCors(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        # Import a separate application instance with the real production config.
        spec = importlib.util.spec_from_file_location("deployment_test_main", Path(__file__).parents[1] / "main.py")
        cls.module = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, {"CORS_ORIGINS": PRODUCTION_ORIGIN}):
            spec.loader.exec_module(cls.module)

    async def request(self, origin, method="GET", path="/api/health", requested_method="GET", requested_headers="content-type"):
        headers = [(b"host", b"backend.example"), (b"origin", origin.encode())]
        if method == "OPTIONS":
            headers += [(b"access-control-request-method", requested_method.encode()), (b"access-control-request-headers", requested_headers.encode())]
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "https", "path": path, "raw_path": path.encode(), "query_string": b"start_date=2026-01-15&end_date=2026-01-15", "root_path": "", "headers": headers, "server": ("backend.example", 443), "client": ("127.0.0.1", 12345)}
        messages = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            messages.append(message)

        try:
            await self.module.app(scope, receive, send)
        except RuntimeError:
            # ServerErrorMiddleware re-raises after sending its 500 response.
            if not any(m.get("status") == 500 for m in messages):
                raise
        response = next(m for m in messages if m["type"] == "http.response.start")
        self.last_body = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
        return response["status"], {k.decode(): v.decode() for k, v in response["headers"]}

    async def test_production_and_local_preflights(self):
        for origin in (*LOCAL_ORIGINS, PRODUCTION_ORIGIN):
            with self.subTest(origin=origin):
                status, headers = await self.request(origin, "OPTIONS", "/api/errors")
                self.assertEqual(status, 200)
                self.assertEqual(headers.get("access-control-allow-origin"), origin)
                self.assertNotIn("access-control-allow-credentials", headers)
                self.assertIn("content-type", headers["access-control-allow-headers"].lower())

    async def test_production_get_can_be_read_by_browser(self):
        status, headers = await self.request(PRODUCTION_ORIGIN)
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("access-control-allow-origin"), PRODUCTION_ORIGIN)

    async def test_untrusted_origin_is_rejected(self):
        status, headers = await self.request("https://untrusted.example", "OPTIONS")
        self.assertEqual(status, 400)
        self.assertNotIn("access-control-allow-origin", headers)
        _, headers = await self.request("https://untrusted.example")
        self.assertNotIn("access-control-allow-origin", headers)

    async def test_unused_methods_and_headers_are_rejected(self):
        status, _ = await self.request(PRODUCTION_ORIGIN, "OPTIONS", requested_method="POST")
        self.assertEqual(status, 400)
        status, _ = await self.request(PRODUCTION_ORIGIN, "OPTIONS", requested_headers="x-unexpected")
        self.assertEqual(status, 400)

    async def test_upstream_failure_retains_cors(self):
        with patch.object(self.module, "load_processed_data", side_effect=HTTPException(status_code=502, detail="Upstream unavailable")):
            status, headers = await self.request(PRODUCTION_ORIGIN, path="/api/errors")
        self.assertEqual(status, 502)
        self.assertEqual(headers.get("access-control-allow-origin"), PRODUCTION_ORIGIN)

    async def test_unhandled_failure_retains_cors(self):
        with patch.object(self.module, "load_processed_data", side_effect=RuntimeError("Unexpected failure")):
            status, headers = await self.request(PRODUCTION_ORIGIN, path="/api/errors")
        self.assertEqual(status, 500)
        self.assertEqual(headers.get("access-control-allow-origin"), PRODUCTION_ORIGIN)

    async def test_analytics_endpoints_remain_available(self):
        frame = pd.DataFrame([{"deliveryTime": "2026-01-15T00:00:00Z", "selectedPublishTime": "2026-01-14T09:00:00Z", "forecastGeneration": 110.0, "actualGeneration": 100.0}])
        with patch.object(self.module, "build_processed_wind_dataset", return_value=frame):
            for path in ("/api/errors", "/api/accuracy/summary", "/api/comparison", "/api/processed", "/api/forecasts/latest"):
                with self.subTest(path=path):
                    status, headers = await self.request(PRODUCTION_ORIGIN, path=path)
                    self.assertEqual(status, 200)
                    self.assertEqual(headers.get("access-control-allow-origin"), PRODUCTION_ORIGIN)

    async def test_errors_include_the_same_metrics_as_the_summary(self):
        frame = pd.DataFrame([
            {"deliveryTime": "2026-01-15T00:00:00Z", "selectedPublishTime": "2026-01-14T09:00:00Z", "forecastGeneration": 110.0, "actualGeneration": 100.0},
            {"deliveryTime": "2026-01-15T00:30:00Z", "selectedPublishTime": "2026-01-14T09:00:00Z", "forecastGeneration": 80.0, "actualGeneration": 100.0},
        ])
        with patch.object(self.module, "build_processed_wind_dataset", return_value=frame):
            await self.request(PRODUCTION_ORIGIN, path="/api/errors")
            errors = json.loads(self.last_body)
            await self.request(PRODUCTION_ORIGIN, path="/api/accuracy/summary")
            summary = json.loads(self.last_body)
        self.assertEqual(errors["metrics"], summary["metrics"])
        self.assertEqual(errors["metrics"]["maeMW"], 15.0)
        self.assertEqual(errors["metrics"]["evaluatedPeriods"], 2)
        self.assertEqual(errors["count"], 2)
