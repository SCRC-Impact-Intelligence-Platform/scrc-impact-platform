import { apiRequest } from '../../app/api'
import type { Publication } from '../publications/api'

/** All-time headline figures. */
export type DashboardTotals = {
  /** Verified (CONFIRMED) publications attributed to at least one resource... */
  attributed_publications: number
  /** ...and to a grant (FUNDING resource). */
  grant_attributed_publications: number
  /** Verified publications, attributed or not. */
  verified_publications: number
  /** Every discovered publication, whatever its status. */
  discovered_publications: number
  active_researchers: number
  active_resources: number
}

export type DashboardResponses = {
  /** Form batches sent to researchers, and those answered. */
  invitations_sent: number
  invitations_answered: number
  /** Mean days from invitation email to the answer being synced; null until one is answered. */
  average_response_days: number | null
}

/** Publications by how far through verification they have got; each stage contains the next. */
export type DashboardPipeline = {
  discovered: number
  sent: number
  answered: number
  confirmed: number
  attributed: number
}

export type DashboardActions = {
  needs_review: number
  unsure: number
  not_sent: number
  awaiting_reply: number
  forms_ready: number
  forms_failed: number
}

export type Dashboard = {
  totals: DashboardTotals
  responses: DashboardResponses
  pipeline: DashboardPipeline
  actions: DashboardActions
  /** The most recently published verified publications, newest first. */
  recent_publications: Publication[]
}

export const dashboardKey = ['dashboard'] as const

export const dashboardApi = {
  get: () => apiRequest<Dashboard>('/dashboard'),
}
