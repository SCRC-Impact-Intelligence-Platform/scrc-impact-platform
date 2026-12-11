"""Settings page: the admin list, and read-only integration status.

Every route requires a signed-in admin (see main.py). The admin list can also be
managed from the server with `python -m app.admin_cli`.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import DOMAIN, require_admin
from app.database import get_db
from app.models.admin_user import AdminUser
from app.services.google_forms import TOKEN_PATH
from app.services.smtp_mail import smtp_configured

router = APIRouter(prefix="/settings", tags=["Settings"])


class AdminResponse(BaseModel):
    id: int
    email: str


class AdminCreate(BaseModel):
    email: str


class StatusResponse(BaseModel):
    google_forms_connected: bool
    email_sending_enabled: bool


@router.get("/admins", response_model=list[AdminResponse])
def list_admins(db: Session = Depends(get_db)):
    return db.scalars(select(AdminUser).order_by(AdminUser.email)).all()


@router.post("/admins", response_model=AdminResponse, status_code=201)
def add_admin(payload: AdminCreate, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    local, _, domain = email.partition("@")
    if not local or domain != DOMAIN:
        # Sign-in only accepts uci.edu Google accounts, so any other address could never sign in.
        raise HTTPException(422, f"Enter a {DOMAIN} email address")
    if db.scalar(select(AdminUser).where(AdminUser.email == email)):
        raise HTTPException(409, f"{email} is already an admin")
    admin = AdminUser(email=email)
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


@router.delete("/admins/{admin_id}", status_code=204)
def remove_admin(admin_id: int, db: Session = Depends(get_db), me: AdminUser = Depends(require_admin)):
    if admin_id == me.id:
        raise HTTPException(409, "You can't remove yourself")
    admin = db.get(AdminUser, admin_id)
    if admin is None:
        raise HTTPException(404, "Admin not found")
    db.delete(admin)
    db.commit()


@router.get("/status", response_model=StatusResponse)
def status():
    return StatusResponse(
        google_forms_connected=TOKEN_PATH.exists(),
        email_sending_enabled=smtp_configured(),
    )
