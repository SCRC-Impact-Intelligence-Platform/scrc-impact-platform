import { useQuery } from '@tanstack/react-query'
import {
  BadgeCheck,
  BookOpen,
  Clock,
  Coins,
  Database,
  FileText,
  History,
  Microscope,
  RefreshCw,
  Users,
  type LucideIcon,
} from 'lucide-react'
import { PageHeader } from '../components/common/PageHeader'
import { dashboardApi, dashboardKey, type DashboardTotals } from '../features/dashboard/api'
import { Feedback, secondaryButton } from '../features/directory/DirectoryUI'
import { RecentPublications, ResourceImpact } from '../features/dashboard/ImpactPanels'
import { PendingActions, Pipeline, ResponseRates } from '../features/dashboard/VerificationPanels'

const STATS: { key: keyof DashboardTotals; label: string; icon: LucideIcon; tone: string }[] = [
  {
    key: 'attributed_publications',
    label: 'Attributed publications',
    icon: FileText,
    tone: 'bg-blue-50 text-blue-700',
  },
  {
    key: 'grant_attributed_publications',
    label: 'Grant-attributed publications',
    icon: Coins,
    tone: 'bg-amber-50 text-amber-600',
  },
  {
    key: 'verified_publications',
    label: 'Verified publications',
    icon: BadgeCheck,
    tone: 'bg-emerald-50 text-emerald-700',
  },
  {
    key: 'discovered_publications',
    label: 'Discovered publications',
    icon: BookOpen,
    tone: 'bg-indigo-50 text-indigo-700',
  },
  {
    key: 'active_researchers',
    label: 'Active researchers',
    icon: Users,
    tone: 'bg-sky-50 text-sky-700',
  },
  {
    key: 'active_resources',
    label: 'Active resources',
    icon: Microscope,
    tone: 'bg-rose-50 text-rose-700',
  },
]

const timeFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export default function DashboardPage() {
  // Refetched on every visit (cached figures show meanwhile): other pages change these counts
  // without telling the dashboard, and the app-wide 60s staleTime would otherwise hide that.
  const dashboard = useQuery({ queryKey: dashboardKey, queryFn: dashboardApi.get, staleTime: 0 })
  return (
    <section className="space-y-6">
      <PageHeader
        eyebrow="Overview / Research Impact"
        title="Leadership Dashboard"
        description="Publications, resource attributions and verification progress across SCRC."
      />
      <div className="panel grid gap-4 p-5 sm:grid-cols-3">
        <InfoItem icon={Clock} label="Coverage" value="All time" />
        <InfoItem icon={Database} label="Data sources" value="PubMed · Verification forms" />
        <div className="flex items-start justify-between gap-3">
          <InfoItem
            icon={History}
            label="Last refreshed"
            value={dashboard.dataUpdatedAt ? timeFormat.format(dashboard.dataUpdatedAt) : '—'}
          />
          <button
            type="button"
            className={`${secondaryButton} px-3`}
            aria-label="Refresh dashboard"
            disabled={dashboard.isFetching}
            onClick={() => void dashboard.refetch()}
          >
            <RefreshCw size={15} className={dashboard.isFetching ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>
      {dashboard.isError && (
        <div className="space-y-3">
          <Feedback message={dashboard.error.message} />
          <button className={secondaryButton} onClick={() => void dashboard.refetch()}>
            Retry
          </button>
        </div>
      )}
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        {STATS.map(({ key, label, icon: Icon, tone }) => (
          <div key={key} className="panel p-5">
            <div className={`inline-flex rounded-xl p-2.5 ${tone}`}>
              <Icon size={20} />
            </div>
            <div className="mt-4 text-3xl font-bold tracking-tight text-[#102c49]">
              {dashboard.data ? (
                dashboard.data.totals[key].toLocaleString()
              ) : dashboard.isError ? (
                '—'
              ) : (
                <span className="inline-block h-8 w-12 animate-pulse rounded bg-slate-100" />
              )}
            </div>
            <div className="mt-1 text-sm text-slate-600">{label}</div>
          </div>
        ))}
      </div>
      {dashboard.data && (
        <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3">
          <ResponseRates responses={dashboard.data.responses} pipeline={dashboard.data.pipeline} />
          <Pipeline pipeline={dashboard.data.pipeline} />
          <PendingActions actions={dashboard.data.actions} />
        </div>
      )}
      <div className="grid gap-4 xl:grid-cols-[3fr_2fr]">
        <ResourceImpact />
        {dashboard.data && <RecentPublications publications={dashboard.data.recent_publications} />}
      </div>
    </section>
  )
}

function InfoItem({
  icon: Icon,
  label,
  value,
}: {
  icon: LucideIcon
  label: string
  value: string
}) {
  return (
    <div className="flex items-start gap-3">
      <Icon size={20} className="mt-0.5 shrink-0 text-blue-700" />
      <div>
        <div className="text-xs font-semibold text-slate-800">{label}</div>
        <div className="text-sm text-slate-500">{value}</div>
      </div>
    </div>
  )
}
