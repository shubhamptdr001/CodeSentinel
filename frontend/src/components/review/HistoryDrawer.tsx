import { X, Clock } from 'lucide-react'
import type { ReviewSummary } from '../../types/review'

interface HistoryDrawerProps {
  open: boolean
  items: ReviewSummary[]
  loading: boolean
  onSelect: (reviewId: string) => void
  onClose: () => void
}

export function HistoryDrawer({
  open,
  items,
  loading,
  onSelect,
  onClose,
}: HistoryDrawerProps) {
  if (!open) return null

  return (
    <aside className="rounded-lg border border-gray-800 bg-gray-900 p-4 space-y-3">
      <div className="flex items-center justify-between border-b border-gray-800 pb-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Clock size={15} className="text-emerald-400" />
          Recent Reviews
        </div>
        <button
          type="button"
          aria-label="Close history"
          onClick={onClose}
          className="text-gray-400 hover:text-white"
        >
          <X size={16} />
        </button>
      </div>

      {loading ? (
        <p className="text-xs text-gray-400">Loading history…</p>
      ) : items.length === 0 ? (
        <p className="text-xs text-gray-400">No saved reviews yet.</p>
      ) : (
        <ul className="space-y-2 max-h-64 overflow-y-auto">
          {items.map((item) => (
            <li key={item.review_id}>
              <button
                type="button"
                onClick={() => onSelect(item.review_id)}
                className="w-full text-left rounded-md border border-gray-800 bg-gray-950 px-3 py-2 hover:border-emerald-700 transition-colors"
              >
                <div className="flex items-center justify-between text-xs">
                  <span className="font-mono text-gray-200">
                    {item.language ?? 'ambiguous'}
                  </span>
                  <span className="text-gray-400">
                    {item.total_findings} finding(s)
                  </span>
                </div>
                <div className="flex items-center justify-between text-[11px] text-gray-500 mt-1">
                  <span>{item.status}</span>
                  <span>{new Date(item.created_at).toLocaleString()}</span>
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </aside>
  )
}
