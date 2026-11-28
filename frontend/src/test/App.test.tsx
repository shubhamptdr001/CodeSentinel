import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import type { ReviewResponse, ReviewSummary } from '../types/review'

// Mock Monaco Editor with a simple accessible textarea for jsdom tests
vi.mock('@monaco-editor/react', () => ({
  default: ({
    value,
    onChange,
  }: {
    value?: string
    onChange?: (val: string) => void
  }) => (
    <textarea
      aria-label="Code editor"
      value={value ?? ''}
      onChange={(e) => onChange?.(e.target.value)}
    />
  ),
}))

vi.mock('../services/api', () => ({
  fetchHealth: vi.fn(),
  submitReview: vi.fn(),
  listReviews: vi.fn(),
  getReview: vi.fn(),
}))

import {
  fetchHealth,
  getReview,
  listReviews,
  submitReview,
} from '../services/api'

const mockFetchHealth = vi.mocked(fetchHealth)
const mockSubmitReview = vi.mocked(submitReview)
const mockListReviews = vi.mocked(listReviews)
const mockGetReview = vi.mocked(getReview)

const SAMPLE_RESPONSE: ReviewResponse = {
  review_id: 'rev-123',
  language: 'python',
  detection_status: 'explicit',
  detection_confidence: 1.0,
  status: 'complete',
  summary: 'Found one unused import and one division by zero risk.',
  statistics: {
    total: 2,
    critical: 0,
    high: 1,
    medium: 1,
    low: 0,
    info: 0,
  },
  findings: [
    {
      title: 'Division by zero risk',
      severity: 'HIGH',
      category: 'BUG',
      line: 3,
      source: 'AI_ANALYSIS',
      description: 'Denominator b may be zero.',
      suggestion: 'Check b != 0 before dividing.',
      suggested_code: 'if b == 0:\n    raise ValueError("zero")',
    },
    {
      title: '[F401] Unused import os',
      severity: 'MEDIUM',
      category: 'QUALITY',
      line: 1,
      source: 'STATIC_ANALYSIS',
      description: 'os is imported but unused.',
      suggestion: 'Remove unused import.',
      suggested_code: null,
    },
  ],
  analyzer_status: {
    static: 'ok',
    ai: 'ok',
  },
  created_at: '2026-11-28T10:00:00Z',
}

describe('App — Phase 6 Code Review Dashboard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockFetchHealth.mockResolvedValue({
      status: 'ok',
      service: 'CodeSentinel',
      version: '0.1.0',
      timestamp: '2026-11-28T10:00:00Z',
      python_version: '3.13.0',
    })
  })

  it('renders header, language options, and empty state', async () => {
    render(<App />)

    expect(screen.getByText('CodeSentinel')).toBeInTheDocument()
    expect(screen.getByText('No review results yet')).toBeInTheDocument()

    const select = screen.getByLabelText('Programming language')
    expect(select).toHaveValue('auto')
    expect(screen.getByRole('option', { name: 'Python' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'C++' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'Java' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'JavaScript' })).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByText('API Ready')).toBeInTheDocument()
    })
  })

  it('submits code and displays backend review results', async () => {
    mockSubmitReview.mockResolvedValue(SAMPLE_RESPONSE)
    render(<App />)

    fireEvent.change(screen.getByLabelText('Programming language'), {
      target: { value: 'python' },
    })
    fireEvent.change(screen.getByLabelText('Code editor'), {
      target: { value: 'import os\ndef div(a, b):\n    return a / b\n' },
    })
    fireEvent.click(screen.getByRole('button', { name: /review code/i }))

    await waitFor(() => {
      expect(
        screen.getByText('Found one unused import and one division by zero risk.'),
      ).toBeInTheDocument()
    })

    expect(mockSubmitReview).toHaveBeenCalledWith({
      source_code: 'import os\ndef div(a, b):\n    return a / b\n',
      language: 'python',
      filename: null,
    })
    expect(screen.getByText('Division by zero risk')).toBeInTheDocument()
    expect(screen.getByText('[F401] Unused import os')).toBeInTheDocument()
    expect(screen.getByText('Line 3')).toBeInTheDocument()
  })

  it('displays error message when backend request fails', async () => {
    mockSubmitReview.mockRejectedValue(new Error('Service unavailable'))
    render(<App />)

    fireEvent.change(screen.getByLabelText('Code editor'), {
      target: { value: 'print(1)' },
    })
    fireEvent.click(screen.getByRole('button', { name: /review code/i }))

    await waitFor(() => {
      expect(screen.getByText('Review failed')).toBeInTheDocument()
    })
    expect(screen.getByText('Service unavailable')).toBeInTheDocument()
  })

  it('clears editor and resets results to empty state', async () => {
    mockSubmitReview.mockResolvedValue(SAMPLE_RESPONSE)
    render(<App />)

    fireEvent.change(screen.getByLabelText('Code editor'), {
      target: { value: 'x = 1' },
    })
    fireEvent.click(screen.getByRole('button', { name: /review code/i }))

    await waitFor(() => {
      expect(screen.getByText('Division by zero risk')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /clear code/i }))
    expect(screen.getByLabelText('Code editor')).toHaveValue('')
    expect(screen.getByText('No review results yet')).toBeInTheDocument()
  })

  it('opens history and loads a selected review', async () => {
    const summaryItem: ReviewSummary = {
      review_id: 'rev-123',
      language: 'python',
      status: 'complete',
      total_findings: 2,
      created_at: '2026-11-28T10:00:00Z',
    }
    mockListReviews.mockResolvedValue([summaryItem])
    mockGetReview.mockResolvedValue(SAMPLE_RESPONSE)

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: /history/i }))

    await waitFor(() => {
      expect(screen.getByText('2 finding(s)')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByText('2 finding(s)'))
    await waitFor(() => {
      expect(screen.getByText('Division by zero risk')).toBeInTheDocument()
    })
    expect(mockGetReview).toHaveBeenCalledWith('rev-123')
  })
})
