"""Assembles the data behind a report and its exports."""

from sqlalchemy import Select, and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.enums import PublicationStatus, ResourceType
from app.models.department import Department, researcher_departments
from app.models.publication import Publication
from app.models.publication_resource import PublicationResource
from app.models.researcher import Researcher
from app.models.resource import Resource
from app.services.periods import MonthRange


def report_data(
    db: Session, period: MonthRange, resource: Resource | None = None, department: Department | None = None
) -> dict:
    """Verified (CONFIRMED) publications whose PubMed date falls in a range of months.

    Uses the stored date parts (a date range counts in the month it starts in).
    A publication dated only by year ("2026", "2026 Spring") is included when the
    period covers that whole calendar year. When the period covers the year only in
    part, it can't be placed, so it is returned in ``undated_publications``.
    Publications with no readable year at all belong to no period, so they are
    returned as ``no_date_publications`` on every report.

    With a ``resource``, every list and count only covers publications attributed to it.
    With a ``department``, only publications found for researchers in that department.
    """
    P = Publication
    filters = _filters(resource, department)
    confirmed = select(P).where(P.status == PublicationStatus.CONFIRMED, *filters)
    month_index = P.publication_year * 12 + P.publication_month - 1
    full_years = period.full_years()
    partial_years = sorted(set(period.touched_years()) - set(full_years))
    in_period = confirmed.where(or_(
        month_index.between(period.start_index, period.end_index),
        and_(P.publication_month.is_(None), P.publication_year.in_(full_years)),
    ))
    publications = db.scalars(
        in_period.order_by(
            P.publication_year,
            # Year-only dates last within their year, and a missing day first within its month.
            # CASE is portable (no NULLS FIRST on SQL Server).
            case((P.publication_month.is_(None), 13), else_=P.publication_month),
            case((P.publication_day.is_(None), 0), else_=1),
            P.publication_day,
            P.id,
        )
    ).all()
    undated = db.scalars(
        confirmed.where(P.publication_month.is_(None), P.publication_year.in_(partial_years)).order_by(P.id)
    ).all()
    no_date = db.scalars(confirmed.where(P.publication_year.is_(None)).order_by(P.id)).all()
    # A subquery, not a literal id list: SQL Server allows at most 2100 bound parameters.
    resources = _attributions(db, in_period.with_only_columns(P.id))
    attributed = [p for p in publications if p.id in resources]
    attributed_total, grant_attributed_total = attributed_counts(db, filters)
    return {
        "start": period.start,
        "end": period.end,
        "period_label": period.label(),
        "resource_id": resource.id if resource else None,
        "resource_name": resource.name if resource else None,
        "department_id": department.id if department else None,
        "department_name": department.name if department else None,
        "publications": publications,
        "undated_publications": undated,
        "no_date_publications": no_date,
        "attributed_publications": [
            {"publication": p, "resources": resources[p.id]} for p in attributed
        ],
        "attribution_summary": {
            "attributed_in_period": len(attributed),
            "grant_attributed_in_period": sum(1 for p in attributed if any(map(is_grant, resources[p.id]))),
            "attributed_total": attributed_total,
            "grant_attributed_total": grant_attributed_total,
        },
    }


def is_grant(resource: dict) -> bool:
    """Whether an attributed resource (as returned in ``attributed_publications``) is a grant."""
    return resource["resource_type"] == ResourceType.FUNDING


def _attributions(db: Session, publication_ids: Select) -> dict[int, list[dict]]:
    """The resources attributed to each publication in the id subquery (unattributed ones absent)."""
    rows = db.execute(
        select(PublicationResource.publication_id, Resource.id, Resource.name, Resource.type,
               PublicationResource.criticality)
        .join(Resource, Resource.id == PublicationResource.resource_id)
        .where(PublicationResource.publication_id.in_(publication_ids))
        .order_by(Resource.name, Resource.id)
    ).all()
    result: dict[int, list[dict]] = {}
    for publication_id, resource_id, name, resource_type, criticality in rows:
        result.setdefault(publication_id, []).append({
            "resource_id": resource_id, "resource_name": name,
            "resource_type": resource_type, "criticality": criticality,
        })
    return result


def _filters(resource: Resource | None, department: Department | None) -> list:
    """Conditions on Publication for the report's resource and department filters."""
    filters = []
    if resource is not None:
        filters.append(Publication.id.in_(
            select(PublicationResource.publication_id).where(PublicationResource.resource_id == resource.id)
        ))
    if department is not None:
        # The researcher whose search found the publication; it is the only researcher link stored.
        filters.append(Publication.first_discovered_researcher_id.in_(
            select(researcher_departments.c.researcher_id)
            .where(researcher_departments.c.department_id == department.id)
        ))
    return filters


def attributed_counts(db: Session, filters: list) -> tuple[int, int]:
    """All-time CONFIRMED publications attributed to any resource, and to a grant (FUNDING).

    ``filters`` (from ``_filters``) narrow the publications counted.
    """
    publication_id = PublicationResource.publication_id
    query = (
        select(
            func.count(func.distinct(publication_id)),
            func.count(func.distinct(case((Resource.type == ResourceType.FUNDING.value, publication_id)))),
        )
        .select_from(PublicationResource)
        .join(Resource, Resource.id == PublicationResource.resource_id)
        .join(Publication, Publication.id == publication_id)
        .where(Publication.status == PublicationStatus.CONFIRMED, *filters)
    )
    total, grants = db.execute(query).one()
    return total, grants


_IN_BATCH = 1000  # SQL Server allows at most 2100 bound parameters per statement.


def department_names(db: Session, publications: list[Publication]) -> dict[int, str]:
    """Each finding researcher's departments, as "A, B" sorted by name (researchers with none are left out)."""
    ids = sorted({p.first_discovered_researcher_id for p in publications} - {None})
    result: dict[int, list[str]] = {}
    # Batched by researcher, so each researcher's departments come from one query, already sorted.
    for start in range(0, len(ids), _IN_BATCH):
        batch = ids[start:start + _IN_BATCH]
        rows = db.execute(
            select(researcher_departments.c.researcher_id, Department.name)
            .join(Department, Department.id == researcher_departments.c.department_id)
            .where(researcher_departments.c.researcher_id.in_(batch))
            .order_by(Department.name)
        ).all()
        for researcher_id, name in rows:
            result.setdefault(researcher_id, []).append(name)
    return {researcher_id: ", ".join(names) for researcher_id, names in result.items()}


def researcher_names(db: Session, publications: list[Publication]) -> dict[int, str]:
    ids = sorted({p.first_discovered_researcher_id for p in publications} - {None})
    names: dict[int, str] = {}
    for start in range(0, len(ids), _IN_BATCH):
        batch = ids[start:start + _IN_BATCH]
        names.update(db.execute(select(Researcher.id, Researcher.name).where(Researcher.id.in_(batch))).all())
    return names
