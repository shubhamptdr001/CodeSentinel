import { History, ShieldCheck, AlertCircle } from 'lucide-react'

interface HeaderProps {
  backendOk: boolean | null
  onToggleHistory: () => void
  historyOpen: boolean
}

export function Header({
  backendOk,
  onToggleHistory,
  historyOpen,
}: HeaderProps) {
  return (
    <header className="border-b border-gray-800 bg-gray-950 px-6 py-3 flex items-center justify-between">
      <div className="flex items-center gap-3">
        <ShieldCheck className="text-emerald-400 shrink-0" size={26} />
        <div>
          <h1 className="text-lg font-bold tracking-tight text-white leading-tight">
            CodeSentinel
          </h1>
          <p className="text-xs text-gray-400">
            Multi-Language Autonomous Code Review Agent
          </p>
        </div>
      </div>

      <div className="flex items-center gap-3">
        {backendOk === true && (
          <span className="inline-flex items-center gap-1.5 rounded-md border border-emerald-800/60 bg-emerald-950/50 px-2.5 py-1 text-xs text-emerald-300">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            API Ready
          </span>
        )}
        {backendOk === false && (
          <span className="inline-flex items-center gap-1.5 rounded-md border border-red-800/60 bg-red-950/50 px-2.5 py-1 text-xs text-red-300">
            <AlertCircle size={12} />
            API Offline
          </span>
        )}

        <button
          type="button"
          onClick={onToggleHistory}
          className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
            historyOpen
              ? 'border-emerald-600 bg-emerald-950/60 text-emerald-200'
              : 'border-gray-700 bg-gray-900 text-gray-200 hover:bg-gray-800'
          }`}
        >
          <History size={14} />
          History
        </button>
      </div>
    </header>
  )
}
