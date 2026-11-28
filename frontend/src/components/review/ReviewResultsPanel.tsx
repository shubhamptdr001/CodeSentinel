import { AlertCircle, CheckCircle2, Code2, Loader2 } from 'lucide-react'
import type { ReviewResponse } from '../../types/review'
import { FindingCard } from './FindingCard'
import { SeverityStatsBar } from './SeverityStatsBar'

interface ReviewResultsPanelProps {
  review: ReviewResponse | null
  isLoading: boolean
  error: string | null
  onSelectLine: (line: number) => void
}

export function ReviewResultsPanel({
  review,
  isLoading,
  error,
  onSelectLine,
}: ReviewResultsPanelProps) {
  if (isLoading) {
    return (
      <section className="flex flex-col items-center justify-center rounded-lg border border-gray-800 bg-gray-900 p-8 min-h-[440px] text-gray-300">
        <Loader2 className="animate-spin text-emerald-400 mb-3" size={28} />
        <p className="text-sm font-medium">Analyzing source code…</p>
        <p className="text-xs text-gray-500 mt-1">
          Running static analysis and AI review
        </p>
      </section>
    )
  }

  if (error) {
    return (
      <section className="rounded-lg border border-red-800/70 bg-red-950/30 p-6 min-h-[440px]">
        <div className="flex items-start gap-3 text-red-300">
          <AlertCircle size={20} className="shrink-0 mt-0.5" />
          <div>
            <h2 className="text-sm font-semibold text-red-200">
              Review failed
            </h2>
            <p className="text-xs text-red-300 mt-1">{error}</p>
          </div>
        </div>
      </section>
    )
  }

  if (!review) {
    return (
      <section className="flex flex-col items-center justify-center rounded-lg border border-gray-800 bg-gray-900 p-8 min-h-[440px] text-center">
        <Code2 className="text-gray-600 mb-3" size={32} />
        <h2 className="text-sm font-semibold text-gray-200">
          No review results yet
        </h2>
        <p className="text-xs text-gray-400 mt-1 max-w-sm">
          Paste Python, C++, Java, or JavaScript code in the editor and click{' '}
          <span className="text-emerald-400 font-medium">Review Code</span> to
          run static analysis and AI review.
        </p>
      </section>
    )
  }

  return (
    <section className="rounded-lg border border-gray-800 bg-gray-900 p-5 space-y-5 overflow-y-auto max-h-[calc(100vh-120px)]">
      {/* Metadata & Analyzer Status */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-gray-800 pb-3">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded border border-gray-700 bg-gray-950 px-2.5 py-1 font-mono text-gray-200">
            {review.language ?? 'unknown'}
          </span>
          <span className="rounded border border-gray-700 bg-gray-950 px-2.5 py-1 text-gray-300">
            {review.detection_status} (
            {Math.round(review.detection_confidence * 100)}%)
          </span>
          <span className="rounded border border-gray-700 bg-gray-950 px-2.5 py-1 text-gray-300">
            status: {review.status}
          </span>
        </div>

        <div className="flex items-center gap-2 text-[11px] text-gray-400">
          <span>
            Static:{' '}
            <strong className="text-gray-200">
              {review.analyzer_status.static}
            </strong>
          </span>
          <span>•</span>
          <span>
            AI:{' '}
            <strong className="text-gray-200">
              {review.analyzer_status.ai}
            </strong>
          </span>
        </div>
      </div>

      {/* Ambiguous Language Prompt */}
      {review.detection_status === 'ambiguous' && (
        <div className="rounded-md border border-amber-700/70 bg-amber-950/40 p-3 text-xs text-amber-200">
          {review.summary}
        </div>
      )}

      {/* Summary */}
      {review.detection_status !== 'ambiguous' && (
        <div className="rounded-md border border-gray-800 bg-gray-950 p-4">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-400 mb-1.5">
            Review Summary
          </h2>
          <p className="text-xs leading-relaxed text-gray-200">
            {review.summary}
          </p>
        </div>
      )}

      {/* Severity Statistics */}
      <SeverityStatsBar statistics={review.statistics} />

      {/* Findings List */}
      <div className="space-y-3">
        {review.findings.length === 0 ? (
          <div className="flex items-center gap-2 rounded-md border border-gray-800 bg-gray-950 p-4 text-xs text-gray-300">
            <CheckCircle2 size={16} className="text-emerald-400 shrink-0" />
            <span>No findings reported by the executed analyzers.</span>
          </div>
        ) : (
          review.findings.map((finding, idx) => (
            <FindingCard
              key={`${finding.source}-${finding.line ?? 'file'}-${idx}`}
              finding={finding}
              onSelectLine={onSelectLine}
            />
          ))
        )}
      </div>
    </section>
  )
}
