import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  FileCode2,
  GitBranch,
  GitCommit,
  Loader2,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import { CodeViewer } from './components/CodeViewer'
import {
  cancelReview,
  createReview,
  fetchHealth,
  fetchReviewFileContent,
  fetchReviewFiles,
} from './services/api'
import type {
  Finding,
  ReviewCoverage,
  ReviewFileContent,
  ReviewFileItem,
  ReviewMetadata,
  Severity,
  StageUpdate,
} from './types/review'

const SEVERITY_BADGE: Record<Severity, string> = {
  CRITICAL: 'bg-red-950 text-red-300 border-red-700',
  HIGH: 'bg-orange-950 text-orange-300 border-orange-700',
  MEDIUM: 'bg-amber-950 text-amber-300 border-amber-700',
  LOW: 'bg-sky-950 text-sky-300 border-sky-700',
  INFO: 'bg-gray-800 text-gray-300 border-gray-700',
}

export function App() {
  const [backendReady, setBackendReady] = useState<boolean | null>(null)
  const [repoUrl, setRepoUrl] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const [reviewId, setReviewId] = useState<string | null>(null)
  const [status, setStatus] = useState<string>('idle')
  const [stages, setStages] = useState<StageUpdate[]>([])
  const [metadata, setMetadata] = useState<ReviewMetadata | null>(null)
  const [coverage, setCoverage] = useState<ReviewCoverage | null>(null)
  const [warnings, setWarnings] = useState<string[]>([])
  const [findings, setFindings] = useState<Finding[]>([])
  const [files, setFiles] = useState<ReviewFileItem[]>([])

  const [severityFilter, setSeverityFilter] = useState<string>('ALL')
  const [languageFilter, setLanguageFilter] = useState<string>('ALL')
  const [selectedFinding, setSelectedFinding] = useState<Finding | null>(null)

  const [viewerTarget, setViewerTarget] = useState<{
    filePath: string
    line: number
    endLine?: number
  } | null>(null)
  const [viewerContent, setViewerContent] = useState<ReviewFileContent | null>(null)
  const [viewerError, setViewerError] = useState<string | null>(null)

  const eventSourceRef = useRef<EventSource | null>(null)

  useEffect(() => {
    fetchHealth()
      .then(() => setBackendReady(true))
      .catch(() => setBackendReady(false))
    return () => {
      eventSourceRef.current?.close()
    }
  }, [])

  const fileLanguageMap = useMemo(() => {
    const map = new Map<string, string>()
    for (const f of files) {
      map.set(f.relative_path, f.language)
    }
    return map
  }, [files])

  const availableLanguages = useMemo(() => {
    if (coverage?.languages) {
      return Object.keys(coverage.languages).sort()
    }
    const langs = new Set<string>()
    for (const f of files) {
      if (f.language) langs.add(f.language)
    }
    return Array.from(langs).sort()
  }, [coverage, files])

  const filteredFindings = useMemo(() => {
    return findings.filter((f) => {
      if (severityFilter !== 'ALL' && f.severity !== severityFilter) return false
      if (languageFilter !== 'ALL') {
        const lang = fileLanguageMap.get(f.file_path)
        if (lang !== languageFilter) return false
      }
      return true
    })
  }, [findings, severityFilter, languageFilter, fileLanguageMap])

  const navigateToSource = async (
    filePath: string,
    line: number,
    endLine?: number,
    activeReviewId?: string,
  ) => {
    const rid = activeReviewId ?? reviewId
    if (!rid) return
    setViewerTarget({ filePath, line, endLine })
    setViewerError(null)
    try {
      const content = await fetchReviewFileContent(rid, filePath)
      setViewerContent(content)
    } catch (err: unknown) {
      const message =
        (err as { response?: { data?: { error?: { message?: string } } } })
          ?.response?.data?.error?.message ?? 'Failed to load file content'
      setViewerError(message)
      setViewerContent(null)
    }
  }

  const handleSelectFinding = (finding: Finding) => {
    setSelectedFinding(finding)
    void navigateToSource(finding.file_path, finding.start_line, finding.end_line)
  }

  const startEventStream = (id: string) => {
    eventSourceRef.current?.close()
    const es = new EventSource(`/api/reviews/${id}/events`)
    eventSourceRef.current = es

    es.addEventListener('review.stage', (ev) => {
      const parsed = JSON.parse((ev as MessageEvent).data)
      const data = parsed.data as StageUpdate
      setStatus('running')
      setStages((prev) => [...prev, data])
    })

    es.addEventListener('review.metadata', (ev) => {
      const parsed = JSON.parse((ev as MessageEvent).data)
      setMetadata(parsed.data as ReviewMetadata)
    })

    es.addEventListener('review.coverage', (ev) => {
      const parsed = JSON.parse((ev as MessageEvent).data)
      setCoverage(parsed.data as ReviewCoverage)
      void fetchReviewFiles(id)
        .then((res) => setFiles(res.files))
        .catch(() => undefined)
    })

    es.addEventListener('review.warning', (ev) => {
      const parsed = JSON.parse((ev as MessageEvent).data)
      const msg = String(parsed.data?.message ?? '')
      if (msg) setWarnings((prev) => [...prev, msg])
    })

    es.addEventListener('review.finding', (ev) => {
      const parsed = JSON.parse((ev as MessageEvent).data)
      const finding = parsed.data as Finding
      setFindings((prev) => {
        if (prev.some((f) => f.finding_id === finding.finding_id)) return prev
        return [...prev, finding]
      })
    })

    es.addEventListener('review.completed', (ev) => {
      const parsed = JSON.parse((ev as MessageEvent).data)
      setStatus(String(parsed.data?.status ?? 'completed'))
      es.close()
    })

    es.addEventListener('review.cancelled', () => {
      setStatus('cancelled')
      es.close()
    })

    es.addEventListener('review.failed', (ev) => {
      const parsed = JSON.parse((ev as MessageEvent).data)
      setStatus('failed')
      setErrorMsg(String(parsed.data?.error?.message ?? 'Review failed'))
      es.close()
    })
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    const trimmed = repoUrl.trim()
    if (!trimmed) return

    setSubmitting(true)
    setErrorMsg(null)
    setStages([])
    setMetadata(null)
    setCoverage(null)
    setWarnings([])
    setFindings([])
    setFiles([])
    setSelectedFinding(null)
    setViewerTarget(null)
    setViewerContent(null)
    setViewerError(null)

    try {
      const res = await createReview(trimmed)
      setReviewId(res.review_id)
      setStatus(res.status)
      startEventStream(res.review_id)
    } catch (err: unknown) {
      const message =
        (err as { response?: { data?: { error?: { message?: string } } } })
          ?.response?.data?.error?.message ??
        (err as { message?: string })?.message ??
        'Failed to start review'
      setErrorMsg(message)
      setStatus('failed')
    } finally {
      setSubmitting(false)
    }
  }

  const handleCancel = async () => {
    if (!reviewId) return
    try {
      await cancelReview(reviewId)
    } catch {
      // SSE terminal state or next poll handles status
    }
  }

  const isRunning = status === 'queued' || status === 'running'
  const latestStage = stages[stages.length - 1]

  return (
    <div className="min-h-screen bg-gray-950 text-gray-100 font-sans flex flex-col">
      <header className="border-b border-gray-800 px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <ShieldCheck className="text-emerald-400" size={24} />
          <div>
            <h1 className="text-base font-bold tracking-tight text-white">
              CodeSentinel
            </h1>
            <p className="text-xs text-gray-400">
              Autonomous Public GitHub Repository Code Review Agent
            </p>
          </div>
        </div>
        <div className="text-xs">
          {backendReady === true && (
            <span className="inline-flex items-center gap-1.5 text-emerald-400">
              <CheckCircle2 size={14} /> API Connected
            </span>
          )}
          {backendReady === false && (
            <span className="inline-flex items-center gap-1.5 text-red-400">
              <XCircle size={14} /> API Unreachable
            </span>
          )}
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-6 py-6 space-y-5">
        {/* Repository URL Submission Form */}
        <form
          onSubmit={handleSubmit}
          className="rounded-lg border border-gray-800 bg-gray-900 p-4 flex flex-col sm:flex-row gap-3"
        >
          <input
            type="url"
            aria-label="Public GitHub Repository URL"
            placeholder="https://github.com/owner/repo"
            value={repoUrl}
            onChange={(e) => setRepoUrl(e.target.value)}
            required
            className="flex-1 rounded-md bg-gray-950 border border-gray-700 px-3 py-2 text-sm text-gray-100 placeholder-gray-500 focus:outline-none focus:border-emerald-500"
          />
          <button
            type="submit"
            disabled={submitting || isRunning}
            className="px-4 py-2 rounded-md bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-sm font-semibold text-white inline-flex items-center justify-center gap-2"
          >
            {(submitting || isRunning) && (
              <Loader2 className="animate-spin" size={16} />
            )}
            <span>{isRunning ? 'Reviewing…' : 'Start Review'}</span>
          </button>
          {isRunning && reviewId && (
            <button
              type="button"
              onClick={handleCancel}
              className="px-4 py-2 rounded-md bg-red-900/60 hover:bg-red-800 border border-red-700 text-sm font-medium text-red-200"
            >
              Cancel
            </button>
          )}
        </form>

        {errorMsg && (
          <div
            role="alert"
            className="rounded-lg border border-red-800 bg-red-950/50 px-4 py-3 text-sm text-red-200 flex items-center gap-2"
          >
            <XCircle size={16} className="shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {/* Progress Timeline & Metadata / Coverage */}
        {(stages.length > 0 || metadata || coverage) && (
          <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="rounded-lg border border-gray-800 bg-gray-900 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-400">
                  Progress Timeline
                </h2>
                <span className="text-xs font-mono text-emerald-400">
                  {status.toUpperCase()} ({latestStage?.progress ?? 0}%)
                </span>
              </div>
              <div className="w-full h-1.5 bg-gray-800 rounded-full overflow-hidden">
                <div
                  className="h-full bg-emerald-500 transition-all"
                  style={{ width: `${latestStage?.progress ?? 0}%` }}
                />
              </div>
              <ul className="space-y-1.5 max-h-40 overflow-y-auto text-xs">
                {stages.map((s, idx) => (
                  <li key={`${s.stage}-${idx}`} className="flex justify-between text-gray-300">
                    <span>
                      <span className="font-mono text-gray-500 mr-2">[{s.stage}]</span>
                      {s.message}
                    </span>
                    <span className="font-mono text-gray-500">{s.progress}%</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-lg border border-gray-800 bg-gray-900 p-4 space-y-2.5 text-xs">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-400">
                Snapshot & Coverage
              </h2>
              {metadata && (
                <div className="flex flex-wrap gap-4 text-gray-300">
                  <span className="inline-flex items-center gap-1 font-mono">
                    <GitBranch size={13} className="text-emerald-400" />
                    {metadata.owner}/{metadata.repo} ({metadata.default_branch})
                  </span>
                  <span className="inline-flex items-center gap-1 font-mono">
                    <GitCommit size={13} className="text-emerald-400" />
                    {metadata.commit_sha.slice(0, 12)}
                  </span>
                </div>
              )}
              {coverage && (
                <div className="space-y-1.5 text-gray-300">
                  <div>
                    <span className="text-gray-500">Indexed files:</span>{' '}
                    <span className="font-mono">{coverage.indexed_files}</span> ·{' '}
                    <span className="text-gray-500">Skipped:</span>{' '}
                    <span className="font-mono">{coverage.skipped_files}</span>
                  </div>
                  <div>
                    <span className="text-gray-500">Languages:</span>{' '}
                    <span className="font-mono">
                      {Object.entries(coverage.languages)
                        .map(([k, v]) => `${k}(${v})`)
                        .join(', ') || 'none'}
                    </span>
                  </div>
                  <div>
                    <span className="text-gray-500">Analyzers run:</span>{' '}
                    <span className="font-mono">
                      {coverage.analyzers_run.join(', ') || 'none'}
                    </span>
                    {coverage.analyzers_skipped.length > 0 && (
                      <>
                        {' · '}
                        <span className="text-gray-500">Skipped:</span>{' '}
                        <span className="font-mono">
                          {coverage.analyzers_skipped.join(', ')}
                        </span>
                      </>
                    )}
                  </div>
                  {coverage.limitations.length > 0 && (
                    <div className="text-amber-300 flex items-start gap-1.5 pt-1">
                      <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                      <span>{coverage.limitations.join(' ')}</span>
                    </div>
                  )}
                </div>
              )}
              {warnings.length > 0 && (
                <div className="text-amber-400 text-[11px] max-h-16 overflow-y-auto">
                  {warnings.map((w, i) => (
                    <div key={i}>• {w}</div>
                  ))}
                </div>
              )}
            </div>
          </section>
        )}

        {/* Findings List + Detail Pane + Monaco Source Viewer */}
        {reviewId && (
          <section className="grid grid-cols-1 lg:grid-cols-12 gap-4 min-h-[460px]">
            {/* Findings Column */}
            <div className="lg:col-span-4 rounded-lg border border-gray-800 bg-gray-900 p-4 flex flex-col gap-3">
              <div className="flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-400 flex items-center gap-1.5">
                  <ShieldAlert size={14} /> Findings ({filteredFindings.length})
                </h2>
              </div>

              <div className="flex gap-2">
                <select
                  aria-label="Filter by severity"
                  value={severityFilter}
                  onChange={(e) => setSeverityFilter(e.target.value)}
                  className="flex-1 rounded bg-gray-950 border border-gray-700 px-2 py-1 text-xs text-gray-200"
                >
                  <option value="ALL">All Severities</option>
                  <option value="CRITICAL">CRITICAL</option>
                  <option value="HIGH">HIGH</option>
                  <option value="MEDIUM">MEDIUM</option>
                  <option value="LOW">LOW</option>
                  <option value="INFO">INFO</option>
                </select>
                <select
                  aria-label="Filter by language"
                  value={languageFilter}
                  onChange={(e) => setLanguageFilter(e.target.value)}
                  className="flex-1 rounded bg-gray-950 border border-gray-700 px-2 py-1 text-xs text-gray-200"
                >
                  <option value="ALL">All Languages</option>
                  {availableLanguages.map((lang) => (
                    <option key={lang} value={lang}>
                      {lang}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex-1 overflow-y-auto space-y-2 max-h-[420px]">
                {filteredFindings.length === 0 ? (
                  <p className="text-xs text-gray-500 py-4 text-center">
                    {isRunning
                      ? 'Waiting for validated findings…'
                      : 'No findings match the current filters.'}
                  </p>
                ) : (
                  filteredFindings.map((f) => (
                    <button
                      key={f.finding_id}
                      type="button"
                      onClick={() => handleSelectFinding(f)}
                      className={`w-full text-left rounded-md border p-2.5 transition ${
                        selectedFinding?.finding_id === f.finding_id
                          ? 'border-emerald-500 bg-gray-800/80'
                          : 'border-gray-800 bg-gray-950/60 hover:border-gray-700'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <span
                          className={`px-1.5 py-0.5 rounded border text-[10px] font-semibold ${SEVERITY_BADGE[f.severity]}`}
                        >
                          {f.severity}
                        </span>
                        <span className="text-[10px] font-mono text-gray-400">
                          {f.source}
                        </span>
                      </div>
                      <p className="text-xs font-medium text-gray-100 line-clamp-2">
                        {f.title}
                      </p>
                      <p className="text-[11px] font-mono text-gray-400 mt-1 truncate">
                        {f.file_path}:{f.start_line}
                      </p>
                    </button>
                  ))
                )}
              </div>
            </div>

            {/* Detail + Monaco Viewer Column */}
            <div className="lg:col-span-8 flex flex-col gap-4">
              {selectedFinding ? (
                <div className="rounded-lg border border-gray-800 bg-gray-900 p-4 space-y-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-white">
                      {selectedFinding.title}
                    </h3>
                    <div className="flex items-center gap-2 font-mono text-[11px]">
                      <span className="px-2 py-0.5 rounded bg-gray-800 text-gray-300">
                        {selectedFinding.verification_status}
                      </span>
                      {selectedFinding.patch_status && (
                        <span className="px-2 py-0.5 rounded bg-gray-800 text-gray-300">
                          patch: {selectedFinding.patch_status}
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="space-y-1.5 text-gray-300">
                    <p>
                      <span className="text-gray-500 font-semibold">Root cause: </span>
                      {selectedFinding.root_cause}
                    </p>
                    <p>
                      <span className="text-gray-500 font-semibold">Impact: </span>
                      {selectedFinding.impact}
                    </p>
                    <p>
                      <span className="text-gray-500 font-semibold">Suggestion: </span>
                      {selectedFinding.suggestion}
                    </p>
                  </div>
                  {selectedFinding.evidence.length > 0 && (
                    <div className="space-y-1">
                      <span className="text-gray-500 font-semibold">Evidence:</span>
                      <div className="flex flex-wrap gap-2">
                        {selectedFinding.evidence.map((ev) => (
                          <button
                            key={ev.evidence_id}
                            type="button"
                            onClick={() =>
                              void navigateToSource(
                                ev.file_path,
                                ev.start_line,
                                ev.end_line,
                              )
                            }
                            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-gray-950 border border-gray-700 hover:border-emerald-500 font-mono text-[11px] text-emerald-300"
                          >
                            <FileCode2 size={12} />
                            {ev.file_path}:{ev.start_line}
                            {ev.end_line > ev.start_line ? `-${ev.end_line}` : ''}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                  {selectedFinding.suggested_diff && (
                    <pre className="p-2.5 rounded bg-gray-950 border border-gray-800 font-mono text-[11px] text-emerald-200 overflow-x-auto">
                      {selectedFinding.suggested_diff}
                    </pre>
                  )}
                </div>
              ) : (
                <div className="rounded-lg border border-gray-800 bg-gray-900 p-4 text-xs text-gray-500">
                  Select a finding to inspect root cause, evidence, and jump to source lines.
                </div>
              )}

              <div className="flex-1 min-h-[340px]">
                {viewerError && (
                  <div className="p-3 rounded border border-red-800 bg-red-950/40 text-xs text-red-300">
                    {viewerError}
                  </div>
                )}
                {viewerContent && viewerTarget ? (
                  <CodeViewer
                    filePath={viewerContent.file_path}
                    language={viewerContent.language}
                    content={viewerContent.content}
                    targetLine={viewerTarget.line}
                    targetEndLine={viewerTarget.endLine}
                  />
                ) : (
                  !viewerError && (
                    <div className="h-full min-h-[320px] rounded-lg border border-gray-800 bg-gray-900/60 flex items-center justify-center text-xs text-gray-500">
                      Source viewer ready — click any finding or evidence link.
                    </div>
                  )
                )}
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  )
}

export default App
