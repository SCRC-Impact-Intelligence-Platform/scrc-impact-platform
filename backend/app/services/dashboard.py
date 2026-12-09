"""All-time figures for the dashboard."""

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.enums import FormBatchState, PublicationStatus
from app.models.forms import FormBatch, SyncedFormResponse
from app.models.publication import Publication
from app.models.researcher import Researcher
from app.models.resource import Resource
from app.services.report_data import attributed_counts

# Statuses a form answer sets (app.services.form_sync); a publication's status only changes that way.
_ANSWERED = [
    PublicationStatus.CONFIRMED, PublicationStatus.NEEDS_REVIEW, PublicationStatus.UNSURE,
    PublicationStatus.REJECTED,
]
_SENT_BATCHES = [FormBatchState.SENT, FormBatchState.COMPLETED]


def dashboard_data(db: Session) -> dict:
    totals = _totals(db)
    return {
        "totals": totals,
        "responses": _responses(db),
        "pipeline": _pipeline(db, totals),
        "actions": _actions(db),
        "recent_publications": _recent(db),
    }


def _count_if(condition):
    # CASE, not COUNT(...) FILTER, which SQL Server lacks.
    return func.count(case((condition, 1)))


def _totals(db: Session) -> dict:
    attributed, grant_attributed = attributed_counts(db, [])
    discovered, verified = db.execute(
        select(func.count(), _count_if(Publication.status == PublicationStatus.CONFIRMED)).select_from(Publication)
    ).one()
    return {
        "attributed_publications": attributed,
        "grant_attributed_publications": grant_attributed,
        "verified_publications": verified,
        "discovered_publications": discovered,
        "active_researchers": db.scalar(select(func.count()).where(Researcher.is_active)),
        "active_resources": db.scalar(select(func.count()).where(Resource.is_active)),
    }


def _pipeline(db: Session, totals: dict) -> dict:
    status = Publication.status
    sent, answered = db.execute(
        select(_count_if(status.in_([PublicationStatus.SENT, *_ANSWERED])), _count_if(status.in_(_ANSWERED)))
        .select_from(Publication)
    ).one()
    return {
        "discovered": totals["discovered_publications"],
        "sent": sent,
        "answered": answered,
        "confirmed": totals["verified_publications"],
        "attributed": totals["attributed_publications"],
    }


def _actions(db: Session) -> dict:
    status, state = Publication.status, FormBatch.state
    needs_review, unsure, not_sent, awaiting_reply = db.execute(
        select(*(_count_if(status == s) for s in (
            PublicationStatus.NEEDS_REVIEW, PublicationStatus.UNSURE, PublicationStatus.PENDING, PublicationStatus.SENT,
        ))).select_from(Publication)
    ).one()
    forms_ready, forms_failed = db.execute(
        select(_count_if(state == FormBatchState.READY), _count_if(state == FormBatchState.FAILED)).select_from(FormBatch)
    ).one()
    return {
        "needs_review": needs_review,
        "unsure": unsure,
        "not_sent": not_sent,
        "awaiting_reply": awaiting_reply,
        "forms_ready": forms_ready,
        "forms_failed": forms_failed,
    }


def _recent(db: Session, limit: int = 5) -> list[Publication]:
    """Verified publications by PubMed date, newest first; those with no readable year are left out."""
    P = Publication
    return db.scalars(
        select(P)
        .where(P.status == PublicationStatus.CONFIRMED, P.publication_year.is_not(None))
        .order_by(
            P.publication_year.desc(),
            # A missing month or day sorts after the dated ones in its year or month.
            # CASE is portable (no NULLS LAST on SQL Server).
            case((P.publication_month.is_(None), 0), else_=P.publication_month).desc(),
            case((P.publication_day.is_(None), 0), else_=P.publication_day).desc(),
            P.id.desc(),
        )
        .limit(limit)
    ).all()


def _responses(db: Session) -> dict:
    sent, answered = db.execute(
        select(func.count(), _count_if(FormBatch.state == FormBatchState.COMPLETED))
        .where(FormBatch.state.in_(_SENT_BATCHES))
    ).one()
    # Emailed invitations only: a batch marked sent by hand has no invitation time.
    # The gap is worked out here, since date arithmetic differs between SQLite and SQL Server.
    timings = db.execute(
        select(FormBatch.invitation_sent_at, func.min(SyncedFormResponse.processed_at))
        .join(SyncedFormResponse, SyncedFormResponse.batch_id == FormBatch.id)
        .where(FormBatch.invitation_sent_at.is_not(None))
        .group_by(FormBatch.id, FormBatch.invitation_sent_at)
    ).all()
    days = [(answered_at - sent_at).total_seconds() / 86400 for sent_at, answered_at in timings]
    return {
        "invitations_sent": sent,
        "invitations_answered": answered,
        "average_response_days": round(sum(days) / len(days), 1) if days else None,
    }
