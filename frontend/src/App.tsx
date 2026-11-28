/**
 * App shell for Phase 1.
 *
 * This component verifies frontend/backend communication by calling the
 * health endpoint on mount and displaying the result.
 *
 * Future phases will replace this with the full code review interface.
 * No review results are mocked or hardcoded here.
 */
import { useEffect, useState } from 'react'
import { ShieldCheck, AlertCircle, Loader2 } from 'lucide-react'
import { fetchHealth, type HealthResponse } from './services/api'

type LoadState =
  | { status: 'loading' }
  | { status: 'ok'; data: HealthResponse }
  | { status: 'error'; message: string }

function App() {
  const [state, setState] = useState<LoadState>({ status: 'loading' })

  useEffect(() => {
    fetchHealth()
      .then((data) => setState({ status: 'ok', data }))
      .catch((err) => {
        const message =
          err?.response?.data?.detail ?? err?.message ?? 'Unknown error'
        setState({ status: 'error', message })
      })
  }, [])

  return (
    <div className="min-h-screen bg-gray-950 text-gray-100 font-mono">
      {/* Header */}
      <header className="border-b border-gray-800 px-6 py-4 flex items-center gap-3">
        <ShieldCheck className="text-emerald-400" size={28} />
        <div>
          <h1 className="text-xl font-bold tracking-tight text-white">
            CodeSentinel
          </h1>
          <p className="text-xs text-gray-400">
            Multi-Language Autonomous Code Review Agent
          </p>
        </div>
      </header>

      {/* Main */}
      <main className="max-w-3xl mx-auto px-6 py-16">
        <div className="rounded-xl border border-gray-800 bg-gray-900 p-8">
          <h2 className="text-lg font-semibold text-gray-200 mb-6">
            Phase 1 — Backend Health Check
          </h2>

          {state.status === 'loading' && (
            <div className="flex items-center gap-3 text-gray-400">
              <Loader2 className="animate-spin" size={20} />
              <span>Connecting to backend…</span>
            </div>
          )}

          {state.status === 'error' && (
            <div className="flex items-start gap-3 text-red-400">
              <AlertCircle size={20} className="mt-0.5 shrink-0" />
              <div>
                <p className="font-semibold">Backend unreachable</p>
                <p className="text-sm text-red-300 mt-1">{state.message}</p>
                <p className="text-xs text-gray-500 mt-2">
                  Start the backend: <code className="text-gray-400">uvicorn app.main:app --reload</code>
                </p>
              </div>
            </div>
          )}

          {state.status === 'ok' && (
            <div className="space-y-3">
              <div className="flex items-center gap-2 text-emerald-400 font-semibold">
                <ShieldCheck size={18} />
                <span>Backend connected</span>
              </div>
              <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-2 text-sm">
                {Object.entries(state.data).map(([key, value]) => (
                  <div key={key} className="contents">
                    <dt className="text-gray-500">{key}</dt>
                    <dd className="text-gray-200 truncate">{String(value)}</dd>
                  </div>
                ))}
              </dl>
            </div>
          )}
        </div>

        <p className="mt-6 text-center text-xs text-gray-600">
          Phase 1 complete — full review interface arrives in Phase 6
        </p>
      </main>
    </div>
  )
}

export default App
