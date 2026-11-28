import { render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import * as api from '../services/api'

describe('App — Health Status & Submission Shell', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('shows API Connected when backend health succeeds', async () => {
    vi.spyOn(api, 'fetchHealth').mockResolvedValue({
      status: 'ok',
      service: 'codesentinel',
      version: '0.2.0',
      timestamp: '2026-11-28T00:00:00Z',
      python_version: '3.13.0',
    })
    render(<App />)
    await waitFor(() => {
      expect(screen.getByText('API Connected')).toBeInTheDocument()
    })
    expect(
      screen.getByPlaceholderText('https://github.com/owner/repo'),
    ).toBeInTheDocument()
  })

  it('shows API Unreachable when backend health fails', async () => {
    vi.spyOn(api, 'fetchHealth').mockRejectedValue(new Error('Network Error'))
    render(<App />)
    await waitFor(() => {
      expect(screen.getByText('API Unreachable')).toBeInTheDocument()
    })
  })
})
