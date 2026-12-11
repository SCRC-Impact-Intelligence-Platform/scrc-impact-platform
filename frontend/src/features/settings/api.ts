import { apiRequest } from '../../app/api'

export type AdminEntry = { id: number; email: string }
export type Status = { google_forms_connected: boolean; email_sending_enabled: boolean }

export const adminsKey = ['settings', 'admins'] as const

export const settingsApi = {
  admins: () => apiRequest<AdminEntry[]>('/settings/admins'),
  addAdmin: (email: string) =>
    apiRequest<AdminEntry>('/settings/admins', { method: 'POST', body: JSON.stringify({ email }) }),
  removeAdmin: (id: number) => apiRequest<void>(`/settings/admins/${id}`, { method: 'DELETE' }),
  status: () => apiRequest<Status>('/settings/status'),
}
