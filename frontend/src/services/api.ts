/**
 * Axios client for CodeSentinel backend API.
 *
 * Base URL is intentionally left as relative '/api' so that:
 * - In development, Vite's proxy forwards requests to http://127.0.0.1:8000
 * - In production, the reverse proxy routes them to the backend
 *
 * This means API keys and backend URLs are NEVER exposed to the frontend bundle.
 */
import axios from 'axios'

export const apiClient = axios.create({
  baseURL: '/api/v1',
  timeout: 10_000,
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
})

export interface HealthResponse {
  status: string
  service: string
  version: string
  timestamp: string
  python_version: string
}

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await apiClient.get<HealthResponse>('/health')
  return response.data
}
