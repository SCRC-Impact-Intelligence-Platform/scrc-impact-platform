from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

# Trimmed before the length check, so "   " is rejected rather than saved.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class ResearcherCreate(BaseModel):
    name: Name
    email: EmailStr
    orcid: str | None = Field(
        default=None, pattern=r"^\d{4}-\d{4}-\d{4}-[\dX]{4}$"
    )
    department_ids: list[int] = []


class ResearcherUpdate(BaseModel):
    name: Name | None = None
    email: EmailStr | None = None
    orcid: str | None = Field(
        default=None, pattern=r"^\d{4}-\d{4}-\d{4}-[\dX]{4}$"
    )
    is_active: bool | None = None
    # Replaces the researcher's departments.
    department_ids: list[int] | None = None


class ResearcherResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    orcid: str | None
    email: EmailStr
    is_active: bool
    department_ids: list[int]


class ResearcherImportResponse(BaseModel):
    created: int
    updated: int
    skipped: int
