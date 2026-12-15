"""Google sign-in, the admin list, and the auth requirement on every data route.

Google's token check is mocked.
"""

import io
import os
import re
import unittest
from contextlib import redirect_stdout
from unittest.mock import ANY, patch

os.environ.setdefault("SECRET_KEY", "test-secret")  # main.py's SessionMiddleware needs one

from fastapi.testclient import TestClient
from google.auth.exceptions import GoogleAuthError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import admin_cli
from app.database import Base, get_db
from app.main import app
from app.models.admin_user import AdminUser

PUBLIC_PATHS = {"/", "/health/db", "/auth/google", "/auth/logout"}
VERIFY = "app.auth.id_token.verify_oauth2_token"


@patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "client-id"})
class AuthTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)

        def session():
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[get_db] = session
        self.client = TestClient(app)  # no lifespan: the real database is never touched
        self.db = Session(self.engine)
        self.db.add(AdminUser(email="admin@uci.edu"))
        self.db.commit()

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()
        self.db.close()
        self.engine.dispose()

    def sign_in(self, email="admin@uci.edu", hd="uci.edu"):
        """Sign in as if Google had verified an account with this email and domain."""
        with patch(VERIFY, return_value={"email": email, "hd": hd}) as verify:
            response = self.client.post("/auth/google", json={"credential": "id-token"})
        verify.assert_called_once_with("id-token", ANY, "client-id")
        return response

    def cli(self, *args):
        """Run admin_cli against the test database; returns what it printed."""
        with patch.object(admin_cli, "SessionLocal", lambda: Session(self.engine)), \
                patch.object(admin_cli, "init_db"), redirect_stdout(io.StringIO()) as out:
            admin_cli.main(list(args))
        return out.getvalue()

    def test_admin_signs_in_and_out(self):
        self.assertEqual(self.sign_in().json(), {"email": "admin@uci.edu"})
        self.assertEqual(self.client.get("/auth/me").json(), {"email": "admin@uci.edu"})
        self.assertEqual(self.client.get("/researchers").status_code, 200)
        self.assertEqual(self.client.post("/auth/logout").status_code, 204)
        self.assertEqual(self.client.get("/auth/me").status_code, 401)

    def test_email_match_ignores_case(self):
        self.assertEqual(self.sign_in(email="Admin@UCI.edu").status_code, 200)

    def test_refused_sign_ins_leave_you_signed_out(self):
        cases = {
            "not on the admin list": {"email": "stranger@uci.edu"},
            "personal Google account": {"hd": None},
            "another organization": {"hd": "example.edu"},
        }
        for name, account in cases.items():
            with self.subTest(name):
                self.assertEqual(self.sign_in(**account).status_code, 403)
                self.assertEqual(self.client.get("/auth/me").status_code, 401)

    def test_invalid_google_token(self):
        for error in (ValueError("bad signature"), GoogleAuthError("wrong issuer")):
            with self.subTest(error=error), patch(VERIFY, side_effect=error):
                self.assertEqual(self.client.post("/auth/google", json={"credential": "x"}).status_code, 401)
                self.assertEqual(self.client.get("/auth/me").status_code, 401)

    def test_every_data_route_requires_admin(self):
        """Call every operation in the OpenAPI schema without signing in, so a new
        router that forgets the admin requirement fails here."""
        checked = 0
        for path, operations in app.openapi()["paths"].items():
            if path in PUBLIC_PATHS:
                continue
            for method in operations:
                response = self.client.request(method.upper(), re.sub(r"\{[^}]+\}", "1", path))
                self.assertEqual(response.status_code, 401, f"{method.upper()} {path} is not protected")
                checked += 1
        self.assertGreater(checked, 20)

    def test_cli_add_list_remove(self):
        self.cli("add", " New@UCI.edu ")
        self.assertEqual(self.cli("list").splitlines(), ["admin@uci.edu", "new@uci.edu"])
        self.cli("remove", "new@uci.edu")
        self.assertEqual(self.cli("list").splitlines(), ["admin@uci.edu"])

    def test_cli_refuses_duplicates_and_unknown_emails(self):
        with self.assertRaisesRegex(SystemExit, "already on the list"):
            self.cli("add", "admin@uci.edu")
        with self.assertRaisesRegex(SystemExit, "not on the list"):
            self.cli("remove", "nobody@uci.edu")

    def test_removing_an_admin_signs_them_out(self):
        self.sign_in()
        self.cli("remove", "admin@uci.edu")
        self.assertEqual(self.client.get("/auth/me").status_code, 401)
        self.assertEqual(self.sign_in().status_code, 403)


if __name__ == "__main__":
    unittest.main()
