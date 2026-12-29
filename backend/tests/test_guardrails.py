from __future__ import annotations

import io
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import HTTPException, UploadFile

from agents import risk_aggregator
from agents.compliance_agent import normalise_findings
from agents.orchestrator import Intent, _detect_intent, classify_node
from api.auth import (
    SESSION_TTL_SECONDS,
    _failed_logins,
    _session_cookie,
    _valid_session,
)
from api.routes import (
    _score_findings,
    _store_upload,
    _validate_compliance_documents,
    _validate_dashboard_metrics,
)
from config import settings
from main import UploadBodyLimitMiddleware, app
from models import Document


class AuthRouteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.previous_secret = settings.api_auth_secret
        self.previous_secure = settings.api_auth_cookie_secure
        settings.api_auth_secret = "test-only-shared-secret-value-32chars"
        settings.api_auth_cookie_secure = False
        _failed_logins.clear()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        )

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        settings.api_auth_secret = self.previous_secret
        settings.api_auth_cookie_secure = self.previous_secure
        _failed_logins.clear()

    async def test_login_sets_http_only_session_and_protects_api(self) -> None:
        self.assertEqual((await self.client.get("/api/health")).status_code, 200)
        self.assertEqual((await self.client.get("/api/projects")).status_code, 401)

        rejected = await self.client.post(
            "/api/auth/login", json={"secret": "wrong-secret"}
        )
        self.assertEqual(rejected.status_code, 401)

        accepted = await self.client.post(
            "/api/auth/login",
            json={"secret": settings.api_auth_secret},
        )
        self.assertEqual(accepted.status_code, 200)
        set_cookie = accepted.headers["set-cookie"].lower()
        self.assertIn("httponly", set_cookie)
        self.assertIn("samesite=strict", set_cookie)
        self.assertEqual((await self.client.get("/api/orchestrate/graph")).status_code, 200)

        await self.client.post("/api/auth/logout")
        self.assertEqual((await self.client.get("/api/projects")).status_code, 401)

    async def test_dashboard_intent_rejects_missing_metrics(self) -> None:
        await self.client.post(
            "/api/auth/login", json={"secret": settings.api_auth_secret}
        )
        response = await self.client.post(
            "/api/orchestrate",
            json={
                "project_id": "ee602050-3962-4f40-8a48-3f17a14cc64c",
                "intent": "dashboard",
                "metrics": {},
            },
        )
        self.assertEqual(response.status_code, 422)

    async def test_authenticated_state_change_rejects_foreign_origin(self) -> None:
        await self.client.post(
            "/api/auth/login", json={"secret": settings.api_auth_secret}
        )
        response = await self.client.post(
            "/api/projects",
            json={"name": "unwanted"},
            headers={"origin": "https://attacker.example"},
        )
        self.assertEqual(response.status_code, 403)

    async def test_failed_login_attempts_are_rate_limited(self) -> None:
        for _ in range(5):
            response = await self.client.post(
                "/api/auth/login", json={"secret": "wrong-secret"}
            )
            self.assertEqual(response.status_code, 401)
        limited = await self.client.post(
            "/api/auth/login", json={"secret": settings.api_auth_secret}
        )
        self.assertEqual(limited.status_code, 429)


class AuthCookieTests(unittest.TestCase):
    def test_cookie_is_signed_and_expires(self) -> None:
        now = int(time.time())
        secret = "test-only-shared-secret-value-32chars"
        cookie = _session_cookie(secret, now)
        self.assertTrue(_valid_session(cookie, secret, now + 1))
        self.assertFalse(_valid_session(cookie + "bad", secret, now + 1))
        self.assertFalse(_valid_session(cookie, secret, now + SESSION_TTL_SECONDS))
        self.assertFalse(_valid_session(None, secret, now))

class UploadGuardrailTests(unittest.IsolatedAsyncioTestCase):
    async def test_pdf_is_stored_atomically_and_oversize_upload_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = str(Path(directory) / "document.pdf")
            upload = UploadFile(
                filename="document.pdf",
                file=io.BytesIO(b"%PDF-1.7\nsynthetic test document"),
            )
            await _store_upload(upload, target, ".pdf")
            self.assertTrue(Path(target).is_file())

            oversized_target = str(Path(directory) / "oversized.pdf")
            oversized = UploadFile(
                filename="oversized.pdf",
                file=io.BytesIO(b"%PDF-1.7\nsynthetic test document"),
            )
            with patch("api.routes.MAX_UPLOAD_BYTES", 8):
                with self.assertRaises(HTTPException) as raised:
                    await _store_upload(oversized, oversized_target, ".pdf")
            self.assertEqual(raised.exception.status_code, 413)
            self.assertFalse(Path(oversized_target).exists())


class UploadRequestMiddlewareTests(unittest.IsolatedAsyncioTestCase):
    async def test_chunked_request_body_is_limited_before_parsing(self) -> None:
        downstream_called = False

        async def downstream(_scope, receive, _send):
            nonlocal downstream_called
            downstream_called = True
            await receive()
            await receive()

        middleware = UploadBodyLimitMiddleware(downstream, max_bytes=8)
        messages = iter(
            [
                {"type": "http.request", "body": b"12345", "more_body": True},
                {"type": "http.request", "body": b"67890", "more_body": False},
            ]
        )
        responses = []

        async def receive():
            return next(messages)

        async def send(message):
            responses.append(message)

        await middleware(
            {
                "type": "http",
                "method": "POST",
                "path": "/api/documents/upload",
                "headers": [],
            },
            receive,
            send,
        )
        self.assertTrue(downstream_called)
        self.assertEqual(responses[0]["status"], 413)


class ComplianceGuardrailTests(unittest.IsolatedAsyncioTestCase):
    async def test_compliance_requires_documents_from_the_requested_project(self) -> None:
        project_id = uuid.uuid4()
        foreign_project_id = uuid.uuid4()
        spec_id = uuid.uuid4()
        submittal_id = uuid.uuid4()
        spec = Document(
            id=spec_id,
            project_id=foreign_project_id,
            doc_type="spec",
            ingestion_status="ready",
        )
        submittal = Document(
            id=submittal_id,
            project_id=project_id,
            doc_type="submittal",
            ingestion_status="ready",
        )

        class FakeScalars:
            def all(self):
                return [spec, submittal]

        class FakeResult:
            def scalars(self):
                return FakeScalars()

        class FakeSession:
            async def execute(self, _statement):
                return FakeResult()

        with self.assertRaises(HTTPException) as raised:
            await _validate_compliance_documents(
                FakeSession(), project_id, spec_id, submittal_id  # type: ignore[arg-type]
            )
        self.assertEqual(raised.exception.status_code, 404)


class ComplianceOutputTests(unittest.TestCase):
    def test_empty_or_invalid_findings_never_score_as_pass(self) -> None:
        with self.assertRaises(ValueError):
            normalise_findings({"findings": []})
        with self.assertRaises(ValueError):
            normalise_findings(
                {
                    "findings": [
                        {
                            "parameter": "capacity",
                            "spec_value": "1000 kVA",
                            "submittal_value": "800 kVA",
                            "severity": "UNKNOWN",
                            "verdict": "FAIL",
                            "note": "Mismatch",
                        }
                    ]
                }
            )
        self.assertIsNone(_score_findings([])["compliance_score"])

    def test_valid_findings_keep_their_declared_severity(self) -> None:
        findings = normalise_findings(
            {
                "findings": [
                    {
                        "parameter": "capacity",
                        "spec_value": "1000 kVA",
                        "submittal_value": "800 kVA",
                        "severity": "CRITICAL",
                        "verdict": "FAIL",
                        "note": "Below specified capacity.",
                    }
                ]
            }
        )
        self.assertEqual(findings[0]["severity"], "CRITICAL")
        self.assertEqual(findings[0]["verdict"], "FAIL")


class BriefingFallbackTests(unittest.TestCase):
    def test_empty_llm_reply_uses_deterministic_briefing(self) -> None:
        metrics = {
            "critical_findings": 2,
            "open_rfis": 3,
            "at_risk_activities": 4,
        }
        with patch("agents.risk_aggregator.grok_client.chat", return_value="  "):
            briefing = risk_aggregator.build_briefing(metrics)
        self.assertIn("2 critical", briefing)
        self.assertIn("3 RFI(s)", briefing)


class DashboardMetricTests(unittest.TestCase):
    def test_missing_and_invalid_metrics_are_rejected(self) -> None:
        with self.assertRaises(HTTPException) as missing:
            _validate_dashboard_metrics(None)
        self.assertEqual(missing.exception.status_code, 422)

        with self.assertRaises(HTTPException) as invalid:
            _validate_dashboard_metrics(
                {
                    "health_score": 101,
                    "compliance_score": 50,
                    "critical_findings": 0,
                    "major_findings": 0,
                    "open_rfis": 0,
                    "at_risk_activities": 0,
                    "top_risks": [],
                }
            )
        self.assertEqual(invalid.exception.status_code, 422)

    def test_null_scores_are_allowed_for_not_evaluated_metrics(self) -> None:
        _validate_dashboard_metrics(
            {
                "health_score": None,
                "compliance_score": None,
                "critical_findings": 0,
                "major_findings": 0,
                "open_rfis": 0,
                "at_risk_activities": 0,
                "top_risks": [],
            }
        )


class OrchestratorIntentTests(unittest.IsolatedAsyncioTestCase):
    async def test_status_without_metrics_falls_back_to_rag(self) -> None:
        self.assertEqual(
            _detect_intent("What is required UPS backup per spec?"), Intent.RAG
        )
        state = {"question": "show status"}
        classified = await classify_node(state)
        self.assertEqual(classified["intent"], Intent.RAG)

    async def test_status_with_metrics_routes_to_dashboard(self) -> None:
        state = {"question": "show status", "metrics": {"health_score": 50}}
        classified = await classify_node(state)
        self.assertEqual(classified["intent"], Intent.DASHBOARD)


if __name__ == "__main__":
    unittest.main()
