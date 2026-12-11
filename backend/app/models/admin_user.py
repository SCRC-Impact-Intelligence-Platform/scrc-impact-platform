from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AdminUser(Base):
    """The admin list: uci.edu Google accounts that may sign in. All admins have full access."""

    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Stored lower-cased; compared case-insensitively.
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
