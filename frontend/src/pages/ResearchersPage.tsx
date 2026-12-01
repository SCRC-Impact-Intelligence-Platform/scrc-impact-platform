import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Pencil, Plus, Trash2, Upload } from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import {
  departmentsApi,
  departmentsKey,
  researchersApi,
  type Researcher,
} from '../features/directory/api'
import { DepartmentsPanel } from '../features/directory/DepartmentsPanel'
import {
  Dialog,
  Feedback,
  StatusBadge,
  inputClass,
  primaryButton,
  secondaryButton,
} from '../features/directory/DirectoryUI'

const key = ['researchers'] as const
const blank = { name: '', orcid: '', email: '', is_active: true, department_ids: [] as number[] }
type Draft = typeof blank

export default function ResearchersPage() {
  const queryClient = useQueryClient()
  const query = useQuery({ queryKey: key, queryFn: researchersApi.list })
  const departments = useQuery({ queryKey: departmentsKey, queryFn: departmentsApi.list })
  const departmentName = (id: number) =>
    departments.data?.find((d) => d.id === id)?.name ?? `Department #${id}`
  const [editing, setEditing] = useState<Researcher | null>(null)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [deleting, setDeleting] = useState<Researcher | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [importMessage, setImportMessage] = useState<string | null>(null)
  const [importFile, setImportFile] = useState<File | null>(null)
  const bulkImport = useMutation({
    mutationFn: async (file: File) => researchersApi.importCsv(await file.text()),
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({ queryKey: key })
      setImportMessage(
        `Imported: ${result.created} new, ${result.updated} updated (ORCID added), ${result.skipped} skipped.`,
      )
      setImportFile(null)
      setError(null)
    },
    onError: (reason: Error) => setError(reason.message),
  })
  const save = useMutation({
    mutationFn: (value: Draft) =>
      editing
        ? researchersApi.update(editing.id, {
            name: value.name.trim(),
            email: value.email.trim(),
            orcid: value.orcid.trim() || null,
            is_active: value.is_active,
            department_ids: value.department_ids,
          })
        : researchersApi.create({
            name: value.name.trim(),
            orcid: value.orcid.trim() || null,
            email: value.email.trim(),
            department_ids: value.department_ids,
          }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: key })
      setDraft(null)
      setEditing(null)
    },
    onError: (reason: Error) => setError(reason.message),
  })
  const remove = useMutation({
    mutationFn: (id: number) => researchersApi.remove(id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: key })
      setDeleting(null)
    },
    onError: (reason: Error) => setError(reason.message),
  })
  const startCreate = () => {
    setEditing(null)
    setDraft({ ...blank })
    setError(null)
  }
  const startEdit = (item: Researcher) => {
    setEditing(item)
    setDraft({
      name: item.name,
      orcid: item.orcid ?? '',
      email: item.email,
      is_active: item.is_active,
      department_ids: item.department_ids,
    })
    setError(null)
  }
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!draft) return
    const named = draft.name.trim() !== ''
    setError(named ? null : 'Enter a name.')
    if (named) save.mutate(draft)
  }
  return (
    <section className="space-y-6">
      <PageHeader
        title="Researchers"
        description="Manage researchers included in publication discovery."
        aside={
          <button type="button" className={primaryButton} onClick={startCreate}>
            <Plus size={17} className="mr-2" />
            Add researcher
          </button>
        }
      />
      <DepartmentsPanel />
      <div className="panel space-y-3 p-5">
        <h2 className="font-semibold text-slate-900">Import researchers from CSV</h2>
        <p className="text-sm text-slate-600">
          Columns: name, email, orcid. Email is required; ORCID is optional. New emails are added.
          For existing emails, a missing ORCID is filled in from the CSV; names, emails, active
          status, existing ORCIDs and department memberships are never changed.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <input
            aria-label="Researcher CSV file"
            type="file"
            accept=".csv,text/csv"
            className="text-sm"
            onChange={(e) => {
              setImportFile(e.target.files?.[0] ?? null)
              setImportMessage(null)
              setError(null)
            }}
          />
          <button
            type="button"
            className={secondaryButton}
            disabled={!importFile || bulkImport.isPending}
            onClick={() => {
              if (importFile) bulkImport.mutate(importFile)
            }}
          >
            <Upload size={15} className="mr-2 inline" />
            {bulkImport.isPending ? 'Importing…' : 'Import CSV'}
          </button>
        </div>
        {importMessage && (
          <p role="status" className="text-sm text-emerald-700">
            {importMessage}
          </p>
        )}
        <Feedback message={error} />
      </div>
      <div className="panel overflow-hidden">
        {query.isPending ? (
          <p className="p-6 text-sm text-slate-500">Loading researchers…</p>
        ) : query.isError ? (
          <div className="space-y-3 p-6">
            <Feedback message={query.error.message} />
            <button className={secondaryButton} onClick={() => void query.refetch()}>
              Retry
            </button>
          </div>
        ) : query.data.length === 0 ? (
          <p className="p-6 text-sm text-slate-500">No researchers yet. Add one to begin.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[800px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-4">Name</th>
                  <th className="px-5 py-4">ORCID</th>
                  <th className="px-5 py-4">Email</th>
                  <th className="px-5 py-4">Departments</th>
                  <th className="px-5 py-4">Status</th>
                  <th className="px-5 py-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {query.data.map((item) => (
                  <tr key={item.id}>
                    <td className="px-5 py-4 font-medium text-slate-900">{item.name}</td>
                    <td className="px-5 py-4 font-mono text-xs text-slate-600">
                      {item.orcid ?? 'Not provided'}
                    </td>
                    <td className="px-5 py-4 text-slate-600">{item.email}</td>
                    <td className="px-5 py-4">
                      {item.department_ids.length === 0 ? (
                        <span className="text-slate-400">None</span>
                      ) : (
                        <span className="flex flex-wrap gap-1">
                          {item.department_ids.map((id) => (
                            <span
                              key={id}
                              className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700"
                            >
                              {departmentName(id)}
                            </span>
                          ))}
                        </span>
                      )}
                    </td>
                    <td className="px-5 py-4">
                      <StatusBadge active={item.is_active} />
                    </td>
                    <td className="px-5 py-4 text-right">
                      <div className="flex justify-end gap-2">
                        <button
                          aria-label={`Edit ${item.name}`}
                          className={secondaryButton}
                          onClick={() => startEdit(item)}
                        >
                          <Pencil size={15} />
                        </button>
                        <button
                          aria-label={`Delete ${item.name}`}
                          className="rounded-lg border border-red-200 px-3 py-2 text-red-700 hover:bg-red-50"
                          onClick={() => {
                            setDeleting(item)
                            setError(null)
                          }}
                        >
                          <Trash2 size={15} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {draft && (
        <Dialog
          title={editing ? 'Edit researcher' : 'Add researcher'}
          onClose={() => {
            if (!save.isPending) setDraft(null)
          }}
        >
          <form className="space-y-4" onSubmit={submit}>
            <label className="block space-y-1 text-sm font-medium">
              Name
              <input
                required
                maxLength={255}
                className={inputClass}
                value={draft.name}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              />
            </label>
            <label className="block space-y-1 text-sm font-medium">
              ORCID
              <input
                placeholder="0000-0000-0000-0000"
                pattern="[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9X]{4}"
                className={inputClass}
                value={draft.orcid}
                onChange={(e) => setDraft({ ...draft, orcid: e.target.value })}
              />
              <span className="block text-xs font-normal text-slate-500">
                Optional. Without an ORCID, discovery searches PubMed by author name (lower
                confidence).
              </span>
            </label>
            <label className="block space-y-1 text-sm font-medium">
              Email
              <input
                required
                type="email"
                maxLength={320}
                autoComplete="email"
                className={inputClass}
                value={draft.email}
                onChange={(e) => setDraft({ ...draft, email: e.target.value })}
              />
            </label>
            <fieldset className="space-y-1.5">
              <legend className="text-sm font-medium">Departments</legend>
              {departments.data?.length ? (
                <div className="grid max-h-40 gap-1.5 overflow-y-auto sm:grid-cols-2">
                  {departments.data.map((d) => (
                    <label key={d.id} className="flex items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={draft.department_ids.includes(d.id)}
                        onChange={(e) =>
                          setDraft({
                            ...draft,
                            department_ids: e.target.checked
                              ? [...draft.department_ids, d.id]
                              : draft.department_ids.filter((id) => id !== d.id),
                          })
                        }
                      />
                      {d.name}
                    </label>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-500">
                  No departments yet. Add them in the Departments panel.
                </p>
              )}
            </fieldset>
            {editing && (
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={draft.is_active}
                  onChange={(e) => setDraft({ ...draft, is_active: e.target.checked })}
                />
                Active for discovery
              </label>
            )}
            <Feedback message={error} />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                className={secondaryButton}
                disabled={save.isPending}
                onClick={() => setDraft(null)}
              >
                Cancel
              </button>
              <button className={primaryButton} disabled={save.isPending}>
                {save.isPending ? 'Saving…' : 'Save'}
              </button>
            </div>
          </form>
        </Dialog>
      )}
      {deleting && (
        <Dialog
          title="Delete researcher?"
          onClose={() => {
            if (!remove.isPending) setDeleting(null)
          }}
        >
          <p className="mb-5 text-sm text-slate-600">
            Delete <strong>{deleting.name}</strong>? This action removes the researcher record.
            Consider marking inactive instead if they should be preserved.
          </p>
          <Feedback message={error} />
          <div className="mt-5 flex justify-end gap-2">
            <button
              className={secondaryButton}
              onClick={() => setDeleting(null)}
              disabled={remove.isPending}
            >
              Cancel
            </button>
            <button
              className="rounded-lg bg-red-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
              disabled={remove.isPending}
              onClick={() => {
                setError(null)
                remove.mutate(deleting.id)
              }}
            >
              {remove.isPending ? 'Deleting…' : 'Delete'}
            </button>
          </div>
        </Dialog>
      )}
    </section>
  )
}
