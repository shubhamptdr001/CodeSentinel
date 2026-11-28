/**
 * Phase 1 smoke tests for the App shell.
 *
 * These tests verify the component structure and correct rendering of states.
 * The API module is mocked so no real network calls are made.
 */
import { render, screen, waitFor } from '@testing-library/react'
import { vi, describe, it, expect, beforeEach } from 'vitest'
import App from '../App'

// Mock the API service module
vi.mock('../services/api', () => ({
  fetchHealth: vi.fn(),
}))

import { fetchHealth } from '../services/api'
const mockFetchHealth = vi.mocked(fetchHealth)

describe('App — Phase 1', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders the CodeSentinel header', async () => {
    // Keep promise pending so we test loading state
    mockFetchHealth.mockReturnValue(new Promise(() => {}))
    render(<App />)
    expect(screen.getByText('CodeSentinel')).toBeInTheDocument()
  })

  it('shows loading indicator while fetching', async () => {
    mockFetchHealth.mockReturnValue(new Promise(() => {}))
    render(<App />)
    expect(screen.getByText(/connecting to backend/i)).toBeInTheDocument()
  })

  it('displays backend data on successful health response', async () => {
    const mockData = {
      status: 'ok',
      service: 'CodeSentinel',
      version: '0.1.0',
      timestamp: '2024-01-01T00:00:00+00:00',
      python_version: '3.13.0',
    }
    mockFetchHealth.mockResolvedValue(mockData)
    render(<App />)
    await waitFor(() => {
      expect(screen.getByText('Backend connected')).toBeInTheDocument()
    })
    expect(screen.getByText('3.13.0')).toBeInTheDocument()
  })

  it('shows error message when backend is unreachable', async () => {
    mockFetchHealth.mockRejectedValue(new Error('Network Error'))
    render(<App />)
    await waitFor(() => {
      expect(screen.getByText(/backend unreachable/i)).toBeInTheDocument()
    })
    expect(screen.getByText('Network Error')).toBeInTheDocument()
  })
})
