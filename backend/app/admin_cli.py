"""Manage the admin allowlist: the uci.edu Google accounts that may sign in.

    python -m app.admin_cli add someone@uci.edu
    python -m app.admin_cli remove someone@uci.edu
    python -m app.admin_cli list
"""

import argparse

from sqlalchemy import select

from app.database import SessionLocal, init_db
from app.models.admin_user import AdminUser


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Manage the admin sign-in allowlist")
    parser.add_argument("command", choices=["add", "remove", "list"])
    parser.add_argument("email", nargs="?")
    args = parser.parse_args(argv)
    if args.command != "list" and not args.email:
        parser.error(f"{args.command} needs an email address")

    init_db()
    with SessionLocal() as db:
        if args.command == "list":
            for email in db.scalars(select(AdminUser.email).order_by(AdminUser.email)):
                print(email)
            return
        email = args.email.strip().lower()
        user = db.scalar(select(AdminUser).where(AdminUser.email == email))
        if args.command == "add":
            if user is not None:
                raise SystemExit(f"{email} is already on the list")
            db.add(AdminUser(email=email))
        else:
            if user is None:
                raise SystemExit(f"{email} is not on the list")
            db.delete(user)
        db.commit()
        print(f"{args.command}: {email}")


if __name__ == "__main__":
    main()
