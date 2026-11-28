import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import * as api from './services/api'

vi.mock('@monaco-editor/react', () => ({
  default: ({
    value,
    onMount,
  }: {
    value: string
    onMount?: (editor: unknown) => void
  }) => {
    if (onMount) {
      onMount({
        revealLineInCenter: vi.fn(),
        setPosition: vi.fn(),
        deltaDecorations: vi.fn(() => []),
      })
    }
    return <pre data-testid="monaco-mock">{value}</pre>
  },
}))

class MockEventSource {
  static instances: MockEventSource[] = []
  private listeners: Record<string, Array<(ev: MessageEvent) => void>> = {}
  url: string

  constructor(url: string) {
    this.url = url
    MockEventSource.instances.push(this)
  }

  addEventListener(type: string, cb: (ev: MessageEvent) => void) {
    if (!this.listeners[type]) this.listeners[type] = []
    this.listeners[type].push(cb)
  }

  emit(type: string, data: unknown) {
    const ev = { data: JSON.stringify(data) } as MessageEvent
    for (const cb of this.listeners[type] ?? []) {
      cb(ev)
    }
  }

  close() {
    // noop
  }
}

describe('CodeSentinel Phase 6 UI', () => {
  beforeEach(() => {
    MockEventSource.instances = []
    vi.stubGlobal('EventSource', MockEventSource)
    vi.spyOn(api, 'fetchHealth').mockResolvedValue({
      status: 'ok',
      service: 'codesentinel',
      version: '0.2.0',
      timestamp: '2026-11-28T00:00:00Z',
      python_version: '3.13.0',
    })
  })

  it('submits URL, streams SSE events, filters findings, and navigates Monaco viewer', async () => {
    vi.spyOn(api, 'createReview').mockResolvedValue({
      review_id: 'rev-123',
      status: 'queued',
    })
    vi.spyOn(api, 'fetchReviewFiles').mockResolvedValue({
      review_id: 'rev-123',
      files: [
        {
          relative_path: 'src/app.py',
          language: 'python',
          coverage_tier: 'deep',
          size_bytes: 42,
          line_count: 2,
        },
      ],
    })
    vi.spyOn(api, 'fetchReviewFileContent').mockResolvedValue({
      review_id: 'rev-123',
      file_path: 'src/app.py',
      language: 'python',
      line_count: 2,
      content: 'def run_expr(expr):\n    return eval(expr)',
    })

    render(<App />)

    const input = await screen.findByPlaceholderText(
      'https://github.com/owner/repo',
    )
    fireEvent.change(input, {
      target: { value: 'https://github.com/octocat/Hello-World' },
    })
    fireEvent.click(screen.getByRole('button', { name: /Start Review/i }))

    await waitFor(() => expect(MockEventSource.instances).toHaveLength(1))
    const es = MockEventSource.instances[0]

    es.emit('review.stage', {
      data: { stage: 'analyzing', message: 'Running static analyzers', progress: 70 },
    })
    es.emit('review.metadata', {
      data: {
        owner: 'octocat',
        repo: 'Hello-World',
        default_branch: 'main',
        commit_sha: 'deadbeef123456',
      },
    })
    es.emit('review.coverage', {
      data: {
        indexed_files: 1,
        skipped_files: 0,
        languages: { python: 1 },
        analyzers_run: ['python_ast_rules'],
        analyzers_skipped: [],
        limitations: [],
      },
    })
    es.emit('review.finding', {
      data: {
        finding_id: 'f-1',
        title: 'Arbitrary code execution via eval()',
        severity: 'HIGH',
        category: 'SECURITY',
        confidence: 0.9,
        file_path: 'src/app.py',
        start_line: 2,
        end_line: 2,
        source: 'STATIC_ANALYSIS',
        root_cause: 'eval() executes untrusted strings.',
        impact: 'RCE',
        suggestion: 'Use ast.literal_eval()',
        related_files: [],
        evidence: [
          {
            evidence_id: 'ev-1',
            file_path: 'src/app.py',
            start_line: 2,
            end_line: 2,
            excerpt: 'return eval(expr)',
            source: 'STATIC_ANALYSIS',
          },
        ],
        verification_status: 'verified',
        patch_status: 'not_provided',
      },
    })
    es.emit('review.completed', { data: { status: 'completed', finding_count: 1 } })

    expect(
      await screen.findByText('Arbitrary code execution via eval()'),
    ).toBeInTheDocument()

    // Click finding to load detail pane and Monaco viewer
    fireEvent.click(screen.getByText('Arbitrary code execution via eval()'))
    await waitFor(() =>
      expect(screen.getByTestId('monaco-mock')).toHaveTextContent(
        'return eval(expr)',
      ),
    )

    // Filter out HIGH findings
    fireEvent.change(screen.getByLabelText('Filter by severity'), {
      target: { value: 'CRITICAL' },
    })
    expect(
      screen.getByText('No findings match the current filters.'),
    ).toBeInTheDocument()
  })
})
