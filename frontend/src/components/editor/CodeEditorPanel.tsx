import { useRef } from 'react'
import Editor, { type OnMount } from '@monaco-editor/react'
import { Play, Trash2, Loader2 } from 'lucide-react'
import type { SupportedLanguage } from '../../types/review'

export type LanguageOption = 'auto' | SupportedLanguage

interface CodeEditorPanelProps {
  sourceCode: string
  onSourceChange: (value: string) => void
  language: LanguageOption
  onLanguageChange: (lang: LanguageOption) => void
  filename: string
  onFilenameChange: (name: string) => void
  onReview: () => void
  onClear: () => void
  isLoading: boolean
  focusLine: number | null
}

const MONACO_LANGUAGE_MAP: Record<LanguageOption, string> = {
  auto: 'plaintext',
  python: 'python',
  cpp: 'cpp',
  java: 'java',
  javascript: 'javascript',
}

export function CodeEditorPanel({
  sourceCode,
  onSourceChange,
  language,
  onLanguageChange,
  filename,
  onFilenameChange,
  onReview,
  onClear,
  isLoading,
  focusLine,
}: CodeEditorPanelProps) {
  const editorRef = useRef<Parameters<OnMount>[0] | null>(null)

  const handleMount: OnMount = (editor) => {
    editorRef.current = editor
  }

  // Reveal line when focusLine updates
  if (focusLine !== null && editorRef.current) {
    editorRef.current.revealLineInCenter(focusLine)
    editorRef.current.setPosition({ lineNumber: focusLine, column: 1 })
  }

  const canReview = sourceCode.trim().length > 0 && !isLoading

  return (
    <section className="flex flex-col rounded-lg border border-gray-800 bg-gray-900 overflow-hidden h-full">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-gray-800 bg-gray-900/90 px-4 py-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <label htmlFor="language-select" className="text-xs text-gray-400">
            Language
          </label>
          <select
            id="language-select"
            aria-label="Programming language"
            value={language}
            onChange={(e) => onLanguageChange(e.target.value as LanguageOption)}
            className="rounded-md border border-gray-700 bg-gray-950 px-2.5 py-1.5 text-xs text-gray-100 focus:border-emerald-500 focus:outline-none"
          >
            <option value="auto">Auto-detect</option>
            <option value="python">Python</option>
            <option value="cpp">C++</option>
            <option value="java">Java</option>
            <option value="javascript">JavaScript</option>
          </select>

          <input
            type="text"
            aria-label="Filename hint"
            placeholder="Optional filename (e.g. app.py)"
            value={filename}
            onChange={(e) => onFilenameChange(e.target.value)}
            className="w-52 rounded-md border border-gray-700 bg-gray-950 px-2.5 py-1.5 text-xs text-gray-100 placeholder-gray-500 focus:border-emerald-500 focus:outline-none"
          />
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onClear}
            disabled={isLoading || (!sourceCode && !filename)}
            className="inline-flex items-center gap-1.5 rounded-md border border-gray-700 bg-gray-950 px-3 py-1.5 text-xs font-medium text-gray-300 hover:bg-gray-800 disabled:opacity-40 disabled:cursor-not-allowed"
          >
            <Trash2 size={14} />
            Clear Code
          </button>

          <button
            type="button"
            onClick={onReview}
            disabled={!canReview}
            className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-40 disabled:cursor-not-allowed"
          >
            {isLoading ? (
              <>
                <Loader2 size={14} className="animate-spin" />
                Reviewing…
              </>
            ) : (
              <>
                <Play size={14} />
                Review Code
              </>
            )}
          </button>
        </div>
      </div>

      {/* Monaco Editor */}
      <div className="flex-1 min-h-[440px]">
        <Editor
          height="100%"
          language={MONACO_LANGUAGE_MAP[language]}
          theme="vs-dark"
          value={sourceCode}
          onChange={(val) => onSourceChange(val ?? '')}
          onMount={handleMount}
          options={{
            minimap: { enabled: false },
            fontSize: 13,
            lineNumbers: 'on',
            scrollBeyondLastLine: false,
            automaticLayout: true,
            tabSize: 4,
            wordWrap: 'on',
          }}
        />
      </div>
    </section>
  )
}
