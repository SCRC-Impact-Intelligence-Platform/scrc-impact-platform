"""Settings page: managing the admin list, and integration status."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SECRET_KEY", "test-secret")  # main.py's SessionMiddleware needs one

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models.admin_user import AdminUser


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)

        def session():
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[get_db] = session
        self.client = TestClient(app)
        with Session(self.engine) as db:
            db.add(AdminUser(email="me@uci.edu"))
            db.commit()
        self.sign_in("me@uci.edu")

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()
        self.engine.dispose()

    def sign_in(self, email):
        with patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "client-id"}), \
                patch("app.auth.id_token.verify_oauth2_token", return_value={"email": email, "hd": "uci.edu"}):
            return self.client.post("/auth/google", json={"credential": "id-token"})

    def emails(self):
        return [admin["email"] for admin in self.client.get("/settings/admins").json()]

    def test_add_and_remove_an_admin(self):
        added = self.client.post("/settings/admins", json={"email": " New@UCI.edu "})
        self.assertEqual(added.status_code, 201)
        self.assertEqual(self.emails(), ["me@uci.edu", "new@uci.edu"])

        removed = self.client.delete(f"/settings/admins/{added.json()['id']}")
        self.assertEqual(removed.status_code, 204)
        self.assertEqual(self.emails(), ["me@uci.edu"])

    def test_added_admin_can_sign_in(self):
        self.client.post("/settings/admins", json={"email": "new@uci.edu"})
        self.assertEqual(self.sign_in("new@uci.edu").status_code, 200)

    def test_only_new_uci_edu_addresses_can_be_added(self):
        cases = {
            "UCI Health address": ("someone@hs.uci.edu", 422),
            "personal address": ("someone@gmail.com", 422),
            "domain only": ("@uci.edu", 422),
            "already an admin": ("ME@uci.edu", 409),
        }
        for name, (email, status) in cases.items():
            with self.subTest(name):
                self.assertEqual(self.client.post("/settings/admins", json={"email": email}).status_code, status)
        self.assertEqual(self.emails(), ["me@uci.edu"])

    def test_cannot_remove_yourself(self):
        me = self.client.get("/settings/admins").json()[0]
        self.assertEqual(self.client.delete(f"/settings/admins/{me['id']}").status_code, 409)
        self.assertEqual(self.client.get("/auth/me").status_code, 200)

    def test_status(self):
        with tempfile.TemporaryDirectory() as folder:
            token = Path(folder) / "google_token.json"
            with patch("app.api.settings.TOKEN_PATH", token), \
                    patch.dict(os.environ, {"SMTP_ENABLE_SEND": "false"}):
                self.assertEqual(
                    self.client.get("/settings/status").json(),
                    {"google_forms_connected": False, "email_sending_enabled": False},
                )
                token.write_text("{}")
                os.environ.update(SMTP_ENABLE_SEND="true", SMTP_ALLOWED_RECIPIENTS="*")
                self.assertEqual(
                    self.client.get("/settings/status").json(),
                    {"google_forms_connected": True, "email_sending_enabled": True},
                )


if __name__ == "__main__":
    unittest.main()
