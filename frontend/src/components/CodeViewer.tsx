import { useEffect, useRef } from 'react'
import Editor, { type OnMount } from '@monaco-editor/react'

type MonacoStandaloneEditor = Parameters<OnMount>[0]

interface CodeViewerProps {
  filePath: string
  language: string
  content: string
  targetLine: number
  targetEndLine?: number
}

export function CodeViewer({
  filePath,
  language,
  content,
  targetLine,
  targetEndLine,
}: CodeViewerProps) {
  const editorRef = useRef<MonacoStandaloneEditor | null>(null)
  const decorationsRef = useRef<string[]>([])

  const applyLineFocus = (
    editor: MonacoStandaloneEditor,
    line: number,
    endLine?: number,
  ) => {
    const safeLine = Math.max(1, line)
    const safeEnd = Math.max(safeLine, endLine ?? safeLine)
    editor.revealLineInCenter(safeLine)
    editor.setPosition({ lineNumber: safeLine, column: 1 })
    decorationsRef.current = editor.deltaDecorations(decorationsRef.current, [
      {
        range: {
          startLineNumber: safeLine,
          startColumn: 1,
          endLineNumber: safeEnd,
          endColumn: 1,
        },
        options: {
          isWholeLine: true,
          className: 'bg-amber-500/20 border-l-2 border-amber-400',
        },
      },
    ])
  }

  const handleMount: OnMount = (editor) => {
    editorRef.current = editor
    applyLineFocus(editor, targetLine, targetEndLine)
  }

  useEffect(() => {
    if (editorRef.current) {
      applyLineFocus(editorRef.current, targetLine, targetEndLine)
    }
  }, [filePath, targetLine, targetEndLine, content])

  return (
    <div className="flex flex-col h-full border border-gray-800 rounded-lg overflow-hidden bg-gray-950">
      <div className="px-3 py-2 bg-gray-900 border-b border-gray-800 flex items-center justify-between text-xs">
        <span className="font-mono text-gray-200 truncate">{filePath}</span>
        <span className="text-gray-400 font-mono">
          L{targetLine}
          {targetEndLine && targetEndLine > targetLine ? `-${targetEndLine}` : ''} · {language}
        </span>
      </div>
      <div className="flex-1 min-h-[320px]">
        <Editor
          height="100%"
          language={language === 'cpp' ? 'cpp' : language}
          value={content}
          theme="vs-dark"
          onMount={handleMount}
          options={{
            readOnly: true,
            minimap: { enabled: false },
            scrollBeyondLastLine: false,
            fontSize: 12,
            lineNumbers: 'on',
            automaticLayout: true,
          }}
        />
      </div>
    </div>
  )
}
