# Verify the Compose API credential boundary without starting services or reading real secrets.
from pathlib import Path  # Use isolated paths.
from tempfile import TemporaryDirectory  # Delete the synthetic token after testing.
from unittest import TestCase  # Run with offline checks.

from unittest.mock import patch  # Assert the public profile never opens storage.

from fastapi.testclient import TestClient  # Exercise requests in memory.

from knowledgeiq.api.app import create_app  # Test actual routing boundaries.
from knowledgeiq.storage.vector_schema import TextSpace, schema  # Private text publication.
from tools.stack import operator_token  # Only validate mounted token contents.


class StackTests(TestCase):  # Exercise authentication setup.
    # A single generated operator token may have a trailing newline.
    def test_token(self):  # Never depend on developer environment variables.
        with TemporaryDirectory() as folder:  # Store only test data.
            path = Path(folder) / "token"  # Stand in for the secret mount.
            path.write_text("a" * 32 + "\n", encoding="ascii")  # Simulate a mounted text file.
            self.assertEqual(operator_token(path), "a" * 32)  # Trim the final newline.

    # A missing or malformed secret must block private service startup.
    def test_invalid_token(self):  # No fallback credential.
        with TemporaryDirectory() as folder:  # Isolate files.
            path = Path(folder) / "token"  # Initially missing.
            with self.assertRaises(FileNotFoundError):  # Require an explicit mount.
                operator_token(path)  # Refuse missing configuration.
            for value in ("", "a" * 31, "a" * 129, "a" * 32 + "\nsecond"):  # Reject unsafe formats.
                path.write_text(value, encoding="ascii")  # No real operator credentials.
                with self.assertRaises(ValueError):  # Fail before serving.
                    operator_token(path)  # Never silently truncate the secret.

    # Public startup cannot inherit private credentials or expose private operations.
    def test_public_boundary(self):  # Health checks only until R1-26.
        with patch("knowledgeiq.api.app.configured_client") as connect:  # No real storage.
            with TestClient(create_app("public")) as api:  # Use the isolated configuration.
                self.assertEqual(api.get("/api/v1/health/live").status_code, 200)  # Probes remain available.
                self.assertEqual(api.get("/api/v1/sources?mode=private").status_code, 404)  # No private route.
                self.assertEqual(api.post("/api/v1/answers", json={}).status_code, 404)  # No provider.
                self.assertFalse(api.app.state.source_token)  # No inherited token.
            connect.assert_not_called()  # No database pool.

    # Never expose the isolated pilot by changing a URL or selecting an unknown profile.
    def test_profile_routes(self):  # No provider or service startup.
        route = "/api/v1/videos/{identity}/pilot/{action}"  # Controlled pilot actions.
        for profile in ("private", "development", "public"):  # Ordinary deployments.
            self.assertNotIn(route, create_app(profile).openapi()["paths"])  # No hosted endpoint.
        self.assertIn(route, create_app("pilot").openapi()["paths"])  # Separate controlled test only.
        with self.assertRaises(ValueError):  # Never loosen authorization for an unknown mode.
            create_app("invalid")  # Fail immediately.

    # Keep original document bytes out of public, development and hosted pilot profiles.
    def test_original_boundary(self):  # Only private sessions can request an original.
        for profile in ("private", "development", "pilot", "public"):  # Check the real route tables.
            paths = create_app(profile).openapi()["paths"]  # No database startup.
            self.assertEqual("/api/v1/original" in paths, profile == "private")  # Never expose public data.

    # Check the private validator actually forbids writing coordinates.
    def test_private_text(self):  # No embedding placeholder.
        rules = schema(TextSpace(), heads=False)["$jsonSchema"]  # Get the private chunk validator.
        self.assertNotIn("vector", rules["properties"])  # No vectors.
        self.assertFalse(rules["additionalProperties"])  # No undeclared fields.
        self.assertIn("chunk", rules["required"])  # Retain the evidence.
