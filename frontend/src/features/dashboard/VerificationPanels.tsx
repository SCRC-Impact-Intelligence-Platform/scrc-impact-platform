import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  CalendarClock,
  CircleHelp,
  ClipboardList,
  Hourglass,
  Inbox,
  PencilLine,
  type LucideIcon,
} from 'lucide-react'
import type { DashboardActions, DashboardPipeline, DashboardResponses } from './api'

/** Whole-number percentage, or null when there is nothing to divide by. */
const percent = (part: number, whole: number) => (whole ? Math.round((part / whole) * 100) : null)

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="panel p-5 sm:p-6">
      <h2 className="font-semibold text-[#102c49]">{title}</h2>
      {children}
    </div>
  )
}

function Ring({ value, label, detail }: { value: number | null; label: string; detail: string }) {
  const radius = 42
  const circumference = 2 * Math.PI * radius
  return (
    <figure className="flex flex-col items-center text-center">
      <svg
        viewBox="0 0 100 100"
        className="size-28"
        role="img"
        aria-label={`${label}: ${value === null ? 'no data' : `${value}%`}`}
      >
        <circle
          cx="50"
          cy="50"
          r={radius}
          fill="none"
          strokeWidth="9"
          className="stroke-blue-100"
        />
        {/* Not drawn at 0%: a round cap on a zero-length arc would still show a dot. */}
        {!!value && (
          <circle
            cx="50"
            cy="50"
            r={radius}
            fill="none"
            strokeWidth="9"
            strokeLinecap="round"
            className="stroke-blue-700"
            transform="rotate(-90 50 50)"
            strokeDasharray={`${(circumference * value) / 100} ${circumference}`}
          />
        )}
        <text
          x="50"
          y="50"
          dy="0.35em"
          textAnchor="middle"
          className="fill-[#102c49] text-[20px] font-bold"
        >
          {value === null ? '—' : `${value}%`}
        </text>
      </svg>
      <figcaption className="mt-2 text-sm font-medium text-slate-700">{label}</figcaption>
      <div className="text-xs text-slate-500">{detail}</div>
    </figure>
  )
}

export function ResponseRates({
  responses,
  pipeline,
}: {
  responses: DashboardResponses
  pipeline: DashboardPipeline
}) {
  const days = responses.average_response_days
  return (
    <Panel title="Attribution response rates">
      <div className="mt-5 grid grid-cols-2 gap-4">
        <Ring
          value={percent(pipeline.answered, pipeline.sent)}
          label="Publications"
          detail={`${pipeline.answered} of ${pipeline.sent} answered`}
        />
        <Ring
          value={percent(responses.invitations_answered, responses.invitations_sent)}
          label="Forms"
          detail={`${responses.invitations_answered} of ${responses.invitations_sent} answered`}
        />
      </div>
      <div className="mt-5 flex items-center gap-3 rounded-xl bg-slate-50 px-4 py-3">
        <CalendarClock size={22} className="shrink-0 text-blue-700" />
        <div className="flex-1">
          <div className="text-sm font-medium text-slate-700">Average response time</div>
          <div className="text-xs text-slate-500">From invitation email to the answer syncing</div>
        </div>
        <div className="text-right text-2xl font-bold text-[#102c49]">
          {days === null ? '—' : days}
          {days !== null && (
            <span className="ml-1 text-sm font-medium text-slate-600">
              {days === 1 ? 'day' : 'days'}
            </span>
          )}
        </div>
      </div>
    </Panel>
  )
}

const STAGES: { key: keyof DashboardPipeline; label: string }[] = [
  { key: 'discovered', label: 'Discovered' },
  { key: 'sent', label: 'Sent' },
  { key: 'answered', label: 'Answered' },
  { key: 'confirmed', label: 'Confirmed' },
  { key: 'attributed', label: 'Attributed' },
]

export function Pipeline({ pipeline }: { pipeline: DashboardPipeline }) {
  return (
    <Panel title="Publication pipeline">
      <ol className="mt-5 space-y-3">
        {STAGES.map(({ key, label }) => (
          <li key={key}>
            <div className="flex justify-between text-sm">
              <span className="text-slate-700">{label}</span>
              <span className="font-semibold text-[#102c49]">{pipeline[key].toLocaleString()}</span>
            </div>
            {/* Bars are relative to discovered, since each stage is a subset of the one before. */}
            <div className="mt-1 h-2 rounded-full bg-blue-50">
              <div
                className="h-2 rounded-full bg-blue-700"
                style={{ width: `${percent(pipeline[key], pipeline.discovered) ?? 0}%` }}
              />
            </div>
          </li>
        ))}
      </ol>
    </Panel>
  )
}

const ACTIONS: { key: keyof DashboardActions; label: string; to: string; icon: LucideIcon }[] = [
  {
    key: 'needs_review',
    label: 'Answers naming an unlisted resource',
    to: '/publications?status=NEEDS_REVIEW',
    icon: PencilLine,
  },
  {
    key: 'unsure',
    label: 'Publications answered “Unsure”',
    to: '/publications?status=UNSURE',
    icon: CircleHelp,
  },
  {
    key: 'awaiting_reply',
    label: 'Publications awaiting a reply',
    to: '/publications?status=SENT',
    icon: Hourglass,
  },
  {
    key: 'not_sent',
    label: 'Publications not yet sent',
    to: '/publications?status=PENDING',
    icon: Inbox,
  },
  { key: 'forms_ready', label: 'Forms ready to send', to: '/forms', icon: ClipboardList },
  {
    key: 'forms_failed',
    label: 'Forms that failed to create',
    to: '/forms',
    icon: AlertTriangle,
  },
]

export function PendingActions({ actions }: { actions: DashboardActions }) {
  return (
    <Panel title="Pending actions">
      <ul className="mt-3 divide-y divide-slate-100">
        {ACTIONS.map(({ key, label, to, icon: Icon }) => (
          <li key={key}>
            <Link
              to={to}
              className="flex items-center gap-3 rounded-lg px-1 py-2.5 text-sm text-slate-700 hover:bg-slate-50"
            >
              <Icon size={17} className="shrink-0 text-blue-700" />
              <span className="flex-1">{label}</span>
              <span className={`font-semibold ${actions[key] ? 'text-red-600' : 'text-slate-400'}`}>
                {actions[key].toLocaleString()}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Panel>
  )
}
