import type { Finding, Severity } from '../../types/review'

interface FindingCardProps {
  finding: Finding
  onSelectLine?: (line: number) => void
}

const SEVERITY_BADGE: Record<Severity, string> = {
  CRITICAL: 'border-red-700 bg-red-950 text-red-200',
  HIGH: 'border-orange-700 bg-orange-950 text-orange-200',
  MEDIUM: 'border-amber-700 bg-amber-950 text-amber-200',
  LOW: 'border-sky-700 bg-sky-950 text-sky-200',
  INFO: 'border-gray-600 bg-gray-800 text-gray-200',
}

export function FindingCard({ finding, onSelectLine }: FindingCardProps) {
  return (
    <article className="rounded-lg border border-gray-800 bg-gray-950 p-4 space-y-2.5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="text-sm font-semibold text-white">{finding.title}</h3>
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span
            className={`rounded border px-2 py-0.5 font-semibold ${SEVERITY_BADGE[finding.severity]}`}
          >
            {finding.severity}
          </span>
          <span className="rounded border border-gray-700 bg-gray-900 px-2 py-0.5 text-gray-300">
            {finding.category}
          </span>
          <span className="rounded border border-gray-700 bg-gray-900 px-2 py-0.5 text-gray-400">
            {finding.source}
          </span>
          {finding.line !== null && (
            <button
              type="button"
              onClick={() => onSelectLine?.(finding.line!)}
              className="rounded border border-emerald-800 bg-emerald-950/60 px-2 py-0.5 font-mono text-emerald-300 hover:bg-emerald-900/70"
            >
              Line {finding.line}
            </button>
          )}
        </div>
      </div>

      <p className="text-xs leading-relaxed text-gray-300 whitespace-pre-line">
        {finding.description}
      </p>

      <div className="rounded-md border border-gray-800 bg-gray-900/70 px-3 py-2">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-emerald-400 mb-1">
          Suggestion
        </div>
        <p className="text-xs text-gray-200">{finding.suggestion}</p>
      </div>

      {finding.suggested_code && (
        <pre className="overflow-x-auto rounded-md border border-gray-800 bg-black/60 p-3 text-xs font-mono text-emerald-200">
          <code>{finding.suggested_code}</code>
        </pre>
      )}
    </article>
  )
}
