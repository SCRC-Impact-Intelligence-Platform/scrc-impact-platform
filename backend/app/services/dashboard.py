"""All-time figures for the dashboard."""

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.enums import PublicationStatus
from app.models.publication import Publication
from app.models.researcher import Researcher
from app.models.resource import Resource
from app.services.report_data import attributed_counts


def dashboard_data(db: Session) -> dict:
    return {"totals": _totals(db)}


def _totals(db: Session) -> dict:
    attributed, grant_attributed = attributed_counts(db, [])
    discovered, verified = db.execute(
        # CASE, not COUNT(...) FILTER, which SQL Server lacks.
        select(func.count(), func.count(case((Publication.status == PublicationStatus.CONFIRMED, 1))))
        .select_from(Publication)
    ).one()
    return {
        "attributed_publications": attributed,
        "grant_attributed_publications": grant_attributed,
        "verified_publications": verified,
        "discovered_publications": discovered,
        "active_researchers": db.scalar(select(func.count()).where(Researcher.is_active)),
        "active_resources": db.scalar(select(func.count()).where(Resource.is_active)),
    }
