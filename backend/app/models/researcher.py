from sqlalchemy import Boolean, Index, String, Unicode, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.department import Department, researcher_departments


class Researcher(Base):
    __tablename__ = "researchers"
    # Filtered so SQL Server allows many researchers without an ORCID (a plain UNIQUE
    # constraint there treats NULLs as equal). SQLite unique indexes already ignore NULLs.
    __table_args__ = (
        Index("uq_researchers_orcid", "orcid", unique=True, mssql_where=text("orcid IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    name: Mapped[str] = mapped_column(
        Unicode(255),  # NVARCHAR on SQL Server
        nullable=False,
    )

    email: Mapped[str] = mapped_column(
        String(320),
        unique=True,
        nullable=False,
    )

    orcid: Mapped[str | None] = mapped_column(
        String(19),
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    departments: Mapped[list[Department]] = relationship(
        secondary=researcher_departments, order_by=Department.name, lazy="selectin"
    )

    @property
    def department_ids(self) -> list[int]:
        return [d.id for d in self.departments]