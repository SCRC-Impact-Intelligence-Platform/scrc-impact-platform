from sqlalchemy import Column, ForeignKey, Table, Unicode
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Unicode(255), unique=True, nullable=False)


# Which departments each researcher belongs to; a researcher can have several.
researcher_departments = Table(
    "researcher_departments",
    Base.metadata,
    Column("researcher_id", ForeignKey("researchers.id", ondelete="CASCADE"), primary_key=True),
    Column("department_id", ForeignKey("departments.id"), primary_key=True, index=True),
)
