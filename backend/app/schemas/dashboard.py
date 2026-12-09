from pydantic import BaseModel

from app.schemas.publication import PublicationResponse


class DashboardTotals(BaseModel):
    # CONFIRMED publications attributed to at least one resource, and to a grant (FUNDING).
    attributed_publications: int
    grant_attributed_publications: int
    # CONFIRMED publications, attributed or not.
    verified_publications: int
    # Every discovered publication, whatever its status.
    discovered_publications: int
    active_researchers: int
    active_resources: int


class DashboardResponses(BaseModel):
    # Form invitations sent (SENT or COMPLETED batches), and those a researcher has answered.
    invitations_sent: int
    invitations_answered: int
    # Mean days from an emailed invitation to its answer being synced; None until one is answered.
    # Sync time, not submission time, so it reads slightly long.
    average_response_days: float | None


class DashboardPipeline(BaseModel):
    """Publications by how far through verification they have got; each stage contains the next."""

    discovered: int
    # Sent to a researcher in a verification form.
    sent: int
    # The researcher answered (CONFIRMED, NEEDS_REVIEW, UNSURE or REJECTED).
    answered: int
    confirmed: int
    # CONFIRMED and attributed to at least one resource.
    attributed: int


class DashboardActions(BaseModel):
    """Work waiting on staff or researchers."""

    # Publications: the answer named an unlisted ("Other") resource, so staff must resolve it.
    needs_review: int
    # Publications the researcher answered "Unsure" about.
    unsure: int
    # Publications discovered but not yet sent in a form.
    not_sent: int
    # Publications sent in a form that hasn't been answered.
    awaiting_reply: int
    # Form batches created but not yet sent, and those whose Google Form couldn't be created.
    forms_ready: int
    forms_failed: int


class DashboardResponse(BaseModel):
    totals: DashboardTotals
    responses: DashboardResponses
    pipeline: DashboardPipeline
    actions: DashboardActions
    # The most recently published verified publications, newest first.
    recent_publications: list[PublicationResponse]
