import { createContext, useContext } from 'react'
import type { Admin } from './api'

export type Session = { admin: Admin; signOut: () => void }

export const SessionContext = createContext<Session | null>(null)

/** The signed-in admin; only usable below <AuthGate>. */
export function useSession(): Session {
  const session = useContext(SessionContext)
  if (!session) throw new Error('useSession must be used inside <AuthGate>')
  return session
}
