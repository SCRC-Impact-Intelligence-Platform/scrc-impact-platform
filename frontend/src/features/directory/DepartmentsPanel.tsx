import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Pencil, Plus, Trash2, X } from 'lucide-react'
import { departmentsApi, departmentsKey, type Department } from './api'
import { Feedback, inputClass, primaryButton, secondaryButton } from './DirectoryUI'

const iconButton = 'rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800'

/** Add, rename and delete the departments researchers can belong to. */
export function DepartmentsPanel() {
  const queryClient = useQueryClient()
  const query = useQuery({ queryKey: departmentsKey, queryFn: departmentsApi.list })
  const [name, setName] = useState('')
  const [renaming, setRenaming] = useState<{ id: number; name: string } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const onSuccess = () => queryClient.invalidateQueries({ queryKey: departmentsKey })
  const onError = (reason: Error) => setError(reason.message)
  const create = useMutation({
    mutationFn: departmentsApi.create,
    onSuccess: async () => {
      await onSuccess()
      setName('')
    },
    onError,
  })
  const rename = useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) => departmentsApi.rename(id, name),
    onSuccess: async () => {
      await onSuccess()
      setRenaming(null)
    },
    onError,
  })
  const remove = useMutation({ mutationFn: departmentsApi.remove, onSuccess, onError })
  const busy = create.isPending || rename.isPending || remove.isPending

  const submitNew = (event: FormEvent) => {
    event.preventDefault()
    const value = name.trim()
    setError(value ? null : 'Enter a department name.')
    if (value) create.mutate(value)
  }
  const submitRename = (event: FormEvent) => {
    event.preventDefault()
    const value = renaming?.name.trim()
    setError(value ? null : 'Enter a department name.')
    if (renaming && value) rename.mutate({ ...renaming, name: value })
  }

  const row = (department: Department) => (
    <li key={department.id} className="py-2">
      {renaming?.id === department.id ? (
        <form className="flex items-center gap-2" onSubmit={submitRename}>
          <input
            required
            autoFocus
            maxLength={255}
            aria-label={`New name for ${department.name}`}
            className={inputClass}
            value={renaming.name}
            onChange={(e) => setRenaming({ ...renaming, name: e.target.value })}
          />
          <button aria-label="Save name" className={iconButton} disabled={busy}>
            <Check size={16} />
          </button>
          <button
            type="button"
            aria-label="Cancel rename"
            className={iconButton}
            onClick={() => setRenaming(null)}
          >
            <X size={16} />
          </button>
        </form>
      ) : (
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm text-slate-800">{department.name}</span>
          <span className="flex gap-1">
            <button
              aria-label={`Rename ${department.name}`}
              className={iconButton}
              onClick={() => {
                setError(null)
                setRenaming({ id: department.id, name: department.name })
              }}
            >
              <Pencil size={15} />
            </button>
            <button
              aria-label={`Delete ${department.name}`}
              className="rounded-md p-1.5 text-red-600 hover:bg-red-50 disabled:opacity-50"
              disabled={busy}
              onClick={() => {
                setError(null)
                remove.mutate(department.id)
              }}
            >
              <Trash2 size={15} />
            </button>
          </span>
        </div>
      )}
    </li>
  )

  return (
    <div className="panel space-y-3 p-5">
      <div>
        <h2 className="text-base font-semibold text-slate-900">Departments</h2>
        <p className="text-sm text-slate-500">
          Researchers can belong to several. Reports can be filtered by department.
        </p>
      </div>
      {query.isPending ? (
        <p className="text-sm text-slate-500">Loading departments…</p>
      ) : query.isError ? (
        <div className="space-y-2">
          <Feedback message={query.error.message} />
          <button className={secondaryButton} onClick={() => void query.refetch()}>
            Retry
          </button>
        </div>
      ) : query.data.length === 0 ? (
        <p className="text-sm text-slate-500">No departments yet.</p>
      ) : (
        <ul className="grid gap-x-8 divide-y divide-slate-100 sm:grid-cols-2 sm:divide-y-0">
          {query.data.map(row)}
        </ul>
      )}
      <Feedback message={error} />
      <form className="flex gap-2" onSubmit={submitNew}>
        <input
          required
          maxLength={255}
          placeholder="New department"
          aria-label="New department name"
          className={`${inputClass} max-w-xs`}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button className={`${primaryButton} shrink-0`} disabled={busy}>
          <Plus size={16} className="mr-1.5" />
          Add department
        </button>
      </form>
    </div>
  )
}
