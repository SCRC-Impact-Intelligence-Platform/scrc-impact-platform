"""Admin sign-in with the "Sign in with Google" button.

The frontend shows Google's button and posts the ID token it gets to /auth/google.
Following Google's guide (https://developers.google.com/identity/gsi/web/guides/verify-google-id-token),
the backend verifies the token, checks it is a uci.edu account, and checks the email
is on the admin list. The session is Starlette's SessionMiddleware cookie (see main.py).
"""

import os

from fastapi import APIRouter, Depends, HTTPException, Request
from google.auth.exceptions import GoogleAuthError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser

DOMAIN = "uci.edu"

router = APIRouter(prefix="/auth", tags=["Auth"])


class Credential(BaseModel):
    credential: str


class AdminMe(BaseModel):
    email: str


def require_admin(request: Request, db: Session = Depends(get_db)) -> AdminUser:
    """The signed-in admin, or 401. Removing someone from the admin list signs them out."""
    admin = db.get(AdminUser, request.session.get("admin_id", 0))
    if admin is None:
        raise HTTPException(401, "Not signed in")
    return admin


@router.post("/google", response_model=AdminMe)
def google_sign_in(payload: Credential, request: Request, db: Session = Depends(get_db)):
    try:
        info = id_token.verify_oauth2_token(
            payload.credential, google_requests.Request(), os.environ["GOOGLE_CLIENT_ID"]
        )
    except (ValueError, GoogleAuthError):  # bad token, or Google's keys unreachable
        raise HTTPException(401, "Invalid Google sign-in")
    if info.get("hd") != DOMAIN:
        raise HTTPException(403, f"Sign in with your {DOMAIN} account")
    admin = db.scalar(select(AdminUser).where(AdminUser.email == info["email"].lower()))
    if admin is None:
        raise HTTPException(403, f"{info['email']} is not on the admin list")
    request.session["admin_id"] = admin.id
    return AdminMe(email=admin.email)


@router.post("/logout", status_code=204)
def logout(request: Request):
    request.session.clear()


@router.get("/me", response_model=AdminMe)
def me(admin: AdminUser = Depends(require_admin)):
    return AdminMe(email=admin.email)
