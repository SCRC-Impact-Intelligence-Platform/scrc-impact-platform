import { useEffect, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { GoogleLogin } from '@react-oauth/google'
import { setUnauthorizedListener } from '../../app/api'
import { authApi, meKey } from './api'
import { SessionContext } from './session'

/** Shows the app to a signed-in admin, otherwise the Sign in with Google screen. */
export function AuthGate({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const me = useQuery({ queryKey: meKey, queryFn: authApi.me, staleTime: Infinity })

  // A 401 from any request means the session ended: show the sign-in screen.
  useEffect(() => {
    setUnauthorizedListener(() => queryClient.setQueryData(meKey, null))
    return () => setUnauthorizedListener(null)
  }, [queryClient])

  const signIn = useMutation({
    mutationFn: authApi.signIn,
    onSuccess: (admin) => queryClient.setQueryData(meKey, admin),
  })
  const signOut = useMutation({
    mutationFn: authApi.logout,
    onSuccess: () => {
      queryClient.clear()
      queryClient.setQueryData(meKey, null)
    },
  })

  if (me.isPending) return null
  if (me.data) {
    return (
      <SessionContext.Provider value={{ admin: me.data, signOut: () => signOut.mutate() }}>
        {children}
      </SessionContext.Provider>
    )
  }

  return (
    <div className="grid min-h-screen place-items-center bg-[#f5f8fc] px-5">
      <div className="panel w-full max-w-sm space-y-5 p-8 text-center">
        <div>
          <div className="text-sm font-semibold text-slate-900">SCRC Impact Intelligence</div>
          <div className="text-xs text-slate-500">Sign in with your uci.edu account</div>
        </div>
        <div className="flex justify-center">
          <GoogleLogin
            hosted_domain="uci.edu"
            onSuccess={({ credential }) => credential && signIn.mutate(credential)}
            onError={() => signIn.reset()}
          />
        </div>
        {signIn.isError && (
          <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
            {signIn.error.message}
          </p>
        )}
      </div>
    </div>
  )
}
