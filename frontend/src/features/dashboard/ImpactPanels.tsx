import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ExternalLink } from 'lucide-react'
import { attributionsApi, type ResourceImpactSummary } from '../attributions/api'
import { Feedback } from '../directory/DirectoryUI'
import { pubmedUrl, type Publication } from '../publications/api'
import { Panel } from './Panel'

const TYPE_LABELS: Record<ResourceImpactSummary['resource_type'], string> = {
  EQUIPMENT: 'Equipment',
  FUNDING: 'Funding',
  SERVICE: 'Service',
}

// Criticality is ordered, so one hue from dark (critical) to light (minor).
const LEVELS = [
  { key: 'critical_count', label: 'Critical', color: 'bg-blue-800' },
  { key: 'significant_count', label: 'Significant', color: 'bg-blue-500' },
  { key: 'minor_count', label: 'Minor', color: 'bg-blue-300' },
] as const

const MAX_RESOURCES = 8

const breakdown = (r: ResourceImpactSummary) =>
  LEVELS.map(({ key, label }) => `${r[key]} ${label.toLowerCase()}`).join(', ')

export function ResourceImpact() {
  // Same key as the Attributions page, so the two share a cache; refetched on every visit like
  // the rest of the dashboard.
  const summary = useQuery({
    queryKey: ['attributions', 'summary'],
    queryFn: attributionsApi.summary,
    staleTime: 0,
  })
  const [hovered, setHovered] = useState<number | null>(null)
  // Retired resources only while they still have attributions; most-attributed first.
  const shown = (summary.data ?? [])
    .filter((r) => r.is_active || r.publication_count > 0)
    .sort((a, b) => b.publication_count - a.publication_count)
  const rows = shown.slice(0, MAX_RESOURCES)
  const max = Math.max(1, ...rows.map((r) => r.publication_count))
  return (
    <Panel title="Resource impact" link={{ to: '/attributions', label: 'All attributions' }}>
      <p className="mt-1 text-xs text-slate-500">
        Verified publications attributed to each resource, by how critical it was
        {shown.length > MAX_RESOURCES ? ` (top ${MAX_RESOURCES})` : ''}.
      </p>
      <ul
        className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600"
        aria-label="Legend"
      >
        {LEVELS.map(({ label, color }) => (
          <li key={label} className="flex items-center gap-1.5">
            <span className={`size-2.5 rounded-sm ${color}`} />
            {label}
          </li>
        ))}
      </ul>
      {summary.isError ? (
        <div className="mt-4">
          <Feedback message={summary.error.message} />
        </div>
      ) : summary.isPending ? (
        <p className="mt-4 text-sm text-slate-500">Loading resources…</p>
      ) : rows.length === 0 ? (
        <p className="mt-4 text-sm text-slate-500">No resources yet.</p>
      ) : (
        <ul className="mt-4 space-y-1">
          {rows.map((r) => (
            <li
              key={r.resource_id}
              tabIndex={0}
              aria-label={`${r.resource_name}: ${r.publication_count} publication${r.publication_count === 1 ? '' : 's'} (${breakdown(r)})`}
              className="relative grid grid-cols-[minmax(0,9rem)_1fr] items-center gap-3 rounded-lg px-1 py-1.5 outline-none hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-blue-200 sm:grid-cols-[minmax(0,12rem)_1fr]"
              onMouseEnter={() => setHovered(r.resource_id)}
              onMouseLeave={() => setHovered(null)}
              onFocus={() => setHovered(r.resource_id)}
              onBlur={() => setHovered(null)}
            >
              <div className="min-w-0">
                <div className="truncate text-sm text-slate-800" title={r.resource_name}>
                  {r.resource_name}
                </div>
                <div className="text-xs text-slate-500">
                  {TYPE_LABELS[r.resource_type]}
                  {!r.is_active && ' · inactive'}
                </div>
              </div>
              <div className="flex items-center gap-2">
                {r.publication_count > 0 && (
                  // Up to 85% of the track, leaving room for the total at the tip.
                  <div
                    className="flex h-4 gap-[2px]"
                    style={{ width: `${(r.publication_count / max) * 85}%` }}
                  >
                    {LEVELS.filter(({ key }) => r[key] > 0).map(({ key, color }, i, shown) => (
                      <div
                        key={key}
                        className={`h-full ${color} ${i === shown.length - 1 ? 'rounded-r' : ''}`}
                        style={{ flexGrow: r[key], flexBasis: 0 }}
                      />
                    ))}
                  </div>
                )}
                <span className="text-sm font-semibold text-[#102c49]">{r.publication_count}</span>
              </div>
              {hovered === r.resource_id && (
                <div
                  role="tooltip"
                  className="pointer-events-none absolute right-2 top-full z-10 mt-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700 shadow-lg"
                >
                  <div className="font-semibold text-slate-900">{r.resource_name}</div>
                  {LEVELS.map(({ key, label, color }) => (
                    <div key={key} className="mt-1 flex items-center gap-2">
                      <span className={`size-2.5 rounded-sm ${color}`} />
                      <span className="flex-1">{label}</span>
                      <span className="font-semibold">{r[key]}</span>
                    </div>
                  ))}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}

export function RecentPublications({ publications }: { publications: Publication[] }) {
  return (
    <Panel
      title="Recently published"
      link={{ to: '/publications?status=CONFIRMED', label: 'All verified' }}
    >
      {publications.length === 0 ? (
        <p className="mt-4 text-sm text-slate-500">No verified publications yet.</p>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-slate-500">
              <tr className="border-b border-slate-200">
                <th className="py-2 pr-3 font-medium">Title</th>
                <th className="py-2 pr-3 font-medium">Journal</th>
                <th className="py-2 font-medium">Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {publications.map((p) => (
                <tr key={p.id} className="align-top">
                  <td className="py-2.5 pr-3">
                    <a
                      href={pubmedUrl(p.pmid)}
                      target="_blank"
                      rel="noreferrer"
                      className="line-clamp-2 text-slate-800 hover:text-blue-700 hover:underline"
                    >
                      {p.title}
                      <ExternalLink size={12} className="ml-1 inline text-slate-400" />
                    </a>
                  </td>
                  <td className="py-2.5 pr-3 text-slate-600">{p.journal ?? '—'}</td>
                  <td className="whitespace-nowrap py-2.5 text-slate-600">
                    {p.publication_date ?? '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}
