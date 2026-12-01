import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'

/** A titled dashboard panel, optionally with a "view more" link in its header. */
export function Panel({
  title,
  link,
  children,
}: {
  title: string
  link?: { to: string; label: string }
  children: ReactNode
}) {
  return (
    <div className="panel min-w-0 p-5 sm:p-6">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="font-semibold text-[#102c49]">{title}</h2>
        {link && (
          <Link
            to={link.to}
            className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-blue-700 hover:underline"
          >
            {link.label} <ArrowRight size={13} />
          </Link>
        )}
      </div>
      {children}
    </div>
  )
}
