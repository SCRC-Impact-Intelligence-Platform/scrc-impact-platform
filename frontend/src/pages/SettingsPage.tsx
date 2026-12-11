import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2 } from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { useSession } from '../features/auth/session'
import { Feedback, inputClass, primaryButton } from '../features/directory/DirectoryUI'
import { adminsKey, settingsApi } from '../features/settings/api'

export default function SettingsPage() {
  return (
    <section className="space-y-6">
      <PageHeader title="Settings" description="Who can sign in, and integration status." />
      <AdminsPanel />
      <StatusPanel />
    </section>
  )
}

function AdminsPanel() {
  const { admin: me } = useSession()
  const queryClient = useQueryClient()
  const query = useQuery({ queryKey: adminsKey, queryFn: settingsApi.admins })
  const [email, setEmail] = useState('')
  const [error, setError] = useState<string | null>(null)
  const onSuccess = () => queryClient.invalidateQueries({ queryKey: adminsKey })
  const onError = (reason: Error) => setError(reason.message)
  const add = useMutation({
    mutationFn: settingsApi.addAdmin,
    onSuccess: async () => {
      await onSuccess()
      setEmail('')
    },
    onError,
  })
  const remove = useMutation({ mutationFn: settingsApi.removeAdmin, onSuccess, onError })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setError(null)
    add.mutate(email)
  }

  return (
    <div className="panel space-y-3 p-5">
      <div>
        <h2 className="text-base font-semibold text-slate-900">Admins</h2>
        <p className="text-sm text-slate-500">
          These uci.edu accounts can sign in. Every admin can use every page.
        </p>
      </div>
      {query.isPending ? (
        <p className="text-sm text-slate-500">Loading admins…</p>
      ) : query.isError ? (
        <Feedback message={query.error.message} />
      ) : (
        <ul className="divide-y divide-slate-100">
          {query.data.map((admin) => (
            <li key={admin.id} className="flex items-center justify-between gap-2 py-2">
              <span className="text-sm text-slate-800">
                {admin.email}
                {admin.email === me.email && <span className="ml-2 text-slate-500">(you)</span>}
              </span>
              {admin.email !== me.email && (
                <button
                  aria-label={`Remove ${admin.email}`}
                  className="rounded-md p-1.5 text-red-600 hover:bg-red-50 disabled:opacity-50"
                  disabled={remove.isPending}
                  onClick={() => {
                    setError(null)
                    if (window.confirm(`Remove ${admin.email}? They will be signed out.`))
                      remove.mutate(admin.id)
                  }}
                >
                  <Trash2 size={15} />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      <Feedback message={error} />
      <form className="flex gap-2" onSubmit={submit}>
        <input
          required
          type="email"
          placeholder="name@uci.edu"
          aria-label="New admin email"
          className={`${inputClass} max-w-xs`}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <button className={`${primaryButton} shrink-0`} disabled={add.isPending}>
          <Plus size={16} className="mr-1.5" />
          Add admin
        </button>
      </form>
    </div>
  )
}

function StatusPanel() {
  const query = useQuery({ queryKey: ['settings', 'status'], queryFn: settingsApi.status })
  const rows = query.data && [
    {
      label: 'Google Forms',
      on: query.data.google_forms_connected,
      yes: 'Connected',
      no: 'Not connected. The server operator must add a Google token (see deploy/README.md).',
    },
    {
      label: 'Email invitations',
      on: query.data.email_sending_enabled,
      yes: 'Sending is on',
      no: 'Sending is off. Copy the draft and email it yourself, then click "I emailed it myself".',
    },
  ]

  return (
    <div className="panel space-y-3 p-5">
      <div>
        <h2 className="text-base font-semibold text-slate-900">Integrations</h2>
        <p className="text-sm text-slate-500">
          Configured on the server; shown here for reference.
        </p>
      </div>
      {query.isPending ? (
        <p className="text-sm text-slate-500">Loading status…</p>
      ) : query.isError ? (
        <Feedback message={query.error.message} />
      ) : (
        <dl className="divide-y divide-slate-100">
          {rows?.map((row) => (
            <div key={row.label} className="grid gap-1 py-2 sm:grid-cols-[12rem_1fr]">
              <dt className="text-sm font-medium text-slate-800">{row.label}</dt>
              <dd className={`text-sm ${row.on ? 'text-emerald-700' : 'text-slate-500'}`}>
                {row.on ? row.yes : row.no}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  )
}
