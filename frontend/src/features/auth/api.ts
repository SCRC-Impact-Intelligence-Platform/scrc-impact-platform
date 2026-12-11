import { ApiError, apiRequest } from '../../app/api'

export type Admin = { email: string }

export const meKey = ['auth', 'me'] as const

export const authApi = {
  /** The signed-in admin, or null when not signed in. */
  me: async (): Promise<Admin | null> => {
    try {
      return await apiRequest<Admin>('/auth/me')
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return null
      throw error
    }
  },
  /** Send the Google button's ID token to the backend, which sets the session cookie. */
  signIn: (credential: string) =>
    apiRequest<Admin>('/auth/google', { method: 'POST', body: JSON.stringify({ credential }) }),
  logout: () => apiRequest<void>('/auth/logout', { method: 'POST' }),
}
