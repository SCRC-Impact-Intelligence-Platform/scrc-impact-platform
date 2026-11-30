from pydantic import BaseModel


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


class DashboardResponse(BaseModel):
    totals: DashboardTotals
