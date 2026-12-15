"""Register all SQLAlchemy tables on the shared Base.metadata."""

from app.models.admin_user import AdminUser
from app.models.department import Department, researcher_departments
from app.models.researcher import Researcher
from app.models.resource import Resource
from app.models.publication import Publication
from app.models.publication_resource import PublicationResource
from app.models.forms import FormBatch, FormQuestion, SyncedFormResponse

__all__ = [
    "AdminUser",
    "Department",
    "researcher_departments",
    "Researcher",
    "Resource",
    "Publication",
    "PublicationResource",
    "FormBatch",
    "FormQuestion",
    "SyncedFormResponse",
]
