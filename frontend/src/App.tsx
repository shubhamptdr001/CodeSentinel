import { useEffect, useState } from 'react'
import {
  CodeEditorPanel,
  type LanguageOption,
} from './components/editor/CodeEditorPanel'
import { Header } from './components/layout/Header'
import { HistoryDrawer } from './components/review/HistoryDrawer'
import { ReviewResultsPanel } from './components/review/ReviewResultsPanel'
import {
  fetchHealth,
  getReview,
  listReviews,
  submitReview,
} from './services/api'
import type { ReviewResponse, ReviewSummary } from './types/review'

function extractErrorMessage(err: unknown): string {
  if (typeof err === 'object' && err !== null) {
    const maybeAxios = err as {
      response?: { data?: { detail?: string } }
      message?: string
    }
    if (maybeAxios.response?.data?.detail) {
      return maybeAxios.response.data.detail
    }
    if (maybeAxios.message) {
      return maybeAxios.message
    }
  }
  return 'An unexpected error occurred.'
}

function App() {
  const [backendOk, setBackendOk] = useState<boolean | null>(null)
  const [sourceCode, setSourceCode] = useState('')
  const [language, setLanguage] = useState<LanguageOption>('auto')
  const [filename, setFilename] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [review, setReview] = useState<ReviewResponse | null>(null)
  const [focusLine, setFocusLine] = useState<number | null>(null)

  const [historyOpen, setHistoryOpen] = useState(false)
  const [historyItems, setHistoryItems] = useState<ReviewSummary[]>([])
  const [historyLoading, setHistoryLoading] = useState(false)

  useEffect(() => {
    fetchHealth()
      .then(() => setBackendOk(true))
      .catch(() => setBackendOk(false))
  }, [])

  const handleReview = async () => {
    if (!sourceCode.trim()) return
    setIsLoading(true)
    setError(null)
    setFocusLine(null)

    try {
      const result = await submitReview({
        source_code: sourceCode,
        language: language === 'auto' ? null : language,
        filename: filename.trim() || null,
      })
      setReview(result)
    } catch (err) {
      setError(extractErrorMessage(err))
      setReview(null)
    } finally {
      setIsLoading(false)
    }
  }

  const handleClear = () => {
    setSourceCode('')
    setFilename('')
    setReview(null)
    setError(null)
    setFocusLine(null)
  }

  const handleToggleHistory = async () => {
    const nextOpen = !historyOpen
    setHistoryOpen(nextOpen)
    if (nextOpen) {
      setHistoryLoading(true)
      try {
        const items = await listReviews()
        setHistoryItems(items)
      } catch {
        setHistoryItems([])
      } finally {
        setHistoryLoading(false)
      }
    }
  }

  const handleSelectHistory = async (reviewId: string) => {
    setIsLoading(true)
    setError(null)
    try {
      const detail = await getReview(reviewId)
      setReview(detail)
      setHistoryOpen(false)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-gray-950 text-gray-100 flex flex-col">
      <Header
        backendOk={backendOk}
        onToggleHistory={handleToggleHistory}
        historyOpen={historyOpen}
      />

      <main className="flex-1 max-w-[1600px] w-full mx-auto px-4 sm:px-6 py-5 space-y-4">
        <HistoryDrawer
          open={historyOpen}
          items={historyItems}
          loading={historyLoading}
          onSelect={handleSelectHistory}
          onClose={() => setHistoryOpen(false)}
        />

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 items-stretch">
          <CodeEditorPanel
            sourceCode={sourceCode}
            onSourceChange={setSourceCode}
            language={language}
            onLanguageChange={setLanguage}
            filename={filename}
            onFilenameChange={setFilename}
            onReview={handleReview}
            onClear={handleClear}
            isLoading={isLoading}
            focusLine={focusLine}
          />

          <ReviewResultsPanel
            review={review}
            isLoading={isLoading}
            error={error}
            onSelectLine={(line) => setFocusLine(line)}
          />
        </div>
      </main>
    </div>
  )
}

export default App
