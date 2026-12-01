from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


class DepartmentWrite(BaseModel):
    # Trimmed before the length check, so "   " is rejected rather than saved as "".
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class DepartmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
