# Check the versioned HTTP contract entirely in process with synthetic requests.
import os  # Override only the test environment.
import unittest  # Use the project's standard test runner.
from unittest.mock import patch  # Test an unsupported startup setting.
from uuid import UUID  # Validate the request ID format.

from fastapi.testclient import TestClient  # Call the ASGI application without a listening port.

from knowledgeiq.api.app import create_app  # Build a fresh isolated service for each case.

VALIDATE = "/api/v1/answers/validate"  # Test the published client path.
SAMPLE = {"question": "Which queue?", "source_ids": ["manual"]}  # Use only fictional inputs.


class ApiTests(unittest.TestCase):  # Exercise the application as a caller would.
    # Start and stop each app through its actual lifespan.
    def setUp(self):  # Give every test an independent application.
        self.app = create_app()  # No external services are needed.
        self.client = self.enterContext(TestClient(self.app))  # Run shutdown automatically after the test.

    # Check that the public header and JSON body identify the same request.
    def check_id(self, response):  # Validate traceability on all response paths.
        identifier = response.headers["X-Request-ID"]  # Read the server-generated header.
        self.assertEqual(UUID(identifier).version, 4)  # Check that this is a random UUID.
        self.assertEqual(identifier, response.json()["request_id"])  # Require an exact match.
        return identifier  # Allow comparisons between requests.

    # A live process can be unready without exposing infrastructure details.
    def test_health(self):  # Verify separate probes and retry guidance.
        response = self.client.get("/api/v1/health/ready")  # Startup should be complete.
        self.assertEqual(response.status_code, 200)  # Ready is a successful probe.
        self.assertEqual(response.json()["status"], "ready")  # Check the public status.
        self.check_id(response)  # Require a trace identifier.
        self.app.state.ready = False  # Simulate temporary unavailability.
        waiting = self.client.get("/api/v1/health/ready")  # Probe again.
        self.assertEqual(waiting.status_code, 503)  # Signal that traffic should wait.
        self.assertEqual(waiting.headers["Retry-After"], "5")  # Return the delay in seconds.
        self.check_id(waiting)  # Preserve correlation on failures.
        live = self.client.get("/api/v1/health/live")  # The process itself remains up.
        self.assertEqual(live.json()["status"], "alive")  # Keep liveness independent.
        self.check_id(live)  # Match header and body.

    # A valid request should confirm only its shape and ignore a spoofed trace identifier.
    def test_valid(self):  # No retrieval or generation should occur.
        response = self.client.post(VALIDATE, json=SAMPLE, headers={"X-Request-ID": "caller"})  # Spoof an ID.
        self.assertEqual(response.status_code, 200)  # Input validation succeeded.
        first = self.check_id(response)  # Require a server-generated UUID.
        self.assertEqual(response.json(), dict(status="valid", source_count=1, request_id=first))  # No echo.
        self.assertNotEqual(first, self.check_id(self.client.post(VALIDATE, json=SAMPLE)))  # Keep IDs independent.

    # Exercise all upper bounds and reject malformed or privileged input.
    def test_limits(self):  # Verify lengths, types and extra fields.
        maximum = dict(question="q" * 2000, source_ids=[str(i).zfill(128) for i in range(20)])  # Exact boundaries.
        self.assertEqual(self.client.post(VALIDATE, json=maximum).status_code, 200)  # Allow the documented maximum.
        invalid = [  # Each variation should produce the same safe shape.
            {},  # Omitted fields.
            {"question": " \t "},  # Whitespace alone.
            {"question": 42},  # Incorrect type.
            {"question": "x" * 2001},  # Question exceeds its limit.
            {"source_ids": []},  # Missing selection.
            {"source_ids": ["x"] * 21},  # Too many sources.
            {"source_ids": ["x" * 129]},  # Oversized identifier.
            {"source_ids": ["two words"]},  # Whitespace in an identifier.
            {"role": "private-marker"},  # Client must not grant itself a role.
        ]  # Use only synthetic examples.
        for index, case in enumerate(invalid):  # Exercise each invalid payload separately.
            payload = {**SAMPLE, **case} if case else {}  # Preserve the omitted-fields case.
            with self.subTest(index=index):  # Identify failures without logging input values.
                response = self.client.post(VALIDATE, json=payload)  # Trigger validation.
                self.assertEqual(response.status_code, 422)  # Reject the request.
                self.assertEqual(response.json()["code"], "invalid_request")  # Stable error code.
                self.assertNotIn("private-marker", response.text)  # Never expose the rejected value.
                self.check_id(response)  # The caller can reference this failure.

    # Do not expose parser details, unknown paths or stack traces.
    def test_errors(self):  # Exercise errors from parsing, routing and application logic.
        headers = {"Content-Type": "application/json"}  # Request JSON parsing.
        malformed = self.client.post(VALIDATE, content='{"private-marker":', headers=headers)  # Supply truncated JSON.
        missing = self.client.get("/private-marker")  # Simulate a missing resource.
        wrong = self.client.get(VALIDATE)  # Send the wrong method.
        self.assertEqual(wrong.headers["Allow"], "POST")  # Preserve the permitted method.
        del self.app.state.ready  # Cause an unexpected internal error in this test app only.
        failed = self.client.get("/api/v1/health/ready")  # Exercise the generic 500 handler.
        for response, status in [(malformed, 422), (missing, 404), (wrong, 405), (failed, 500)]:  # Verify all errors.
            self.assertEqual(response.status_code, status)  # Keep the HTTP meaning.
            self.assertEqual(set(response.json()), {"request_id", "code", "message"})  # No detailed errors.
            self.assertNotIn("private-marker", response.text)  # Do not reflect input.
            self.assertNotIn("AttributeError", response.text)  # Do not expose exception types.
            self.check_id(response)  # Preserve correlation.

    # Compare public documentation with the actual validation contract.
    def test_contract(self):  # Verify local assets and model references.
        docs = self.client.get("/api/v1/docs").text  # Load Swagger HTML.
        for asset in ("swagger-ui.css", "swagger-ui-bundle.js", "favicon.png"):  # Require local assets.
            path = f"/api/v1/assets/{asset}"  # Resolve the documented URL.
            self.assertIn(path, docs)  # Verify the HTML reference.
            self.assertEqual(self.client.get(path).status_code, 200)  # Check that the file exists.
        self.assertIn('"validatorUrl": null', docs)  # Disable external schema validation.
        spec = self.client.get("/api/v1/openapi.json").json()  # Read machine-readable documentation.
        operation = spec["paths"][VALIDATE]["post"]  # Inspect the validation route.
        body = operation["requestBody"]["content"]["application/json"]["schema"]  # Inspect the input model.
        self.assertEqual(body["$ref"], "#/components/schemas/QuestionRequest")  # Require the typed input.
        for status, name in [("200", "Validated"), ("422", "ApiError"), ("500", "ApiError")]:  # Check output models.
            response = operation["responses"][status]  # Inspect a documented outcome.
            self.assertIn("X-Request-ID", response["headers"])  # Document the tracing header.
            schema = response["content"]["application/json"]["schema"]  # Inspect the JSON response.
            self.assertEqual(schema["$ref"], f"#/components/schemas/{name}")  # Match the actual model.
        self.assertIn("503", spec["paths"]["/api/v1/health/ready"]["get"]["responses"])  # Include readiness failure.

    # Reject unsupported configurations at startup and clear readiness after shutdown.
    def test_lifecycle(self):  # No hosted mode is supported.
        other = create_app()  # Exercise a separate process lifecycle.
        with TestClient(other):  # Enter startup in offline mode.
            self.assertTrue(other.state.ready)  # The local app is initialized.
        self.assertFalse(other.state.ready)  # Shutdown removed readiness.
        with patch.dict(os.environ, KIQ_MODE="live"):  # Simulate an accidental configuration change.
            with self.assertRaisesRegex(ValueError, "offline"), TestClient(other):  # Fail before serving traffic.
                self.fail("Unexpected live startup")  # This line must never execute.
