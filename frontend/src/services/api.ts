/**
 * Axios client for CodeSentinel backend API.
 *
 * Base URL is intentionally left as relative '/api/v1' so that:
 * - In development, Vite's proxy forwards requests to http://127.0.0.1:8000
 * - In production, the reverse proxy routes them to the backend
 */
import axios from 'axios'
import type {
  ReviewRequest,
  ReviewResponse,
  ReviewSummary,
} from '../types/review'

export const apiClient = axios.create({
  baseURL: '/api/v1',
  timeout: 15_000,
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

export async function submitReview(
  payload: ReviewRequest,
): Promise<ReviewResponse> {
  const response = await apiClient.post<ReviewResponse>('/review', payload, {
    timeout: 95_000,
  })
  return response.data
}

export async function listReviews(
  limit = 20,
  offset = 0,
): Promise<ReviewSummary[]> {
  const response = await apiClient.get<ReviewSummary[]>('/reviews', {
    params: { limit, offset },
  })
  return response.data
}

export async function getReview(reviewId: string): Promise<ReviewResponse> {
  const response = await apiClient.get<ReviewResponse>(`/reviews/${reviewId}`)
  return response.data
}
