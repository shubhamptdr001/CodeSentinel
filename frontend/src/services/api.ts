/**
 * Axios client for CodeSentinel backend API.
 * Base URL '/api' is proxied to http://127.0.0.1:8000 in development.
 */
import axios from 'axios'
import type {
  Finding,
  ReviewFileContent,
  ReviewFileItem,
  ReviewStatusResponse,
} from '../types/review'

export const apiClient = axios.create({
  baseURL: '/api',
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

export async function createReview(
  repositoryUrl: string,
): Promise<{ review_id: string; status: string }> {
  const response = await apiClient.post<{ review_id: string; status: string }>(
    '/reviews',
    { repository_url: repositoryUrl },
  )
  return response.data
}

export async function fetchReviewStatus(
  reviewId: string,
): Promise<ReviewStatusResponse> {
  const response = await apiClient.get<ReviewStatusResponse>(
    `/reviews/${reviewId}`,
  )
  return response.data
}

export async function fetchReviewFindings(
  reviewId: string,
): Promise<{ review_id: string; findings: Finding[] }> {
  const response = await apiClient.get<{ review_id: string; findings: Finding[] }>(
    `/reviews/${reviewId}/findings`,
  )
  return response.data
}

export async function fetchReviewFiles(
  reviewId: string,
): Promise<{ review_id: string; files: ReviewFileItem[] }> {
  const response = await apiClient.get<{
    review_id: string
    files: ReviewFileItem[]
  }>(`/reviews/${reviewId}/files`)
  return response.data
}

export async function fetchReviewFileContent(
  reviewId: string,
  path: string,
): Promise<ReviewFileContent> {
  const response = await apiClient.get<ReviewFileContent>(
    `/reviews/${reviewId}/files/content`,
    { params: { path } },
  )
  return response.data
}

export async function cancelReview(
  reviewId: string,
): Promise<{ review_id: string; status: string }> {
  const response = await apiClient.post<{ review_id: string; status: string }>(
    `/reviews/${reviewId}/cancel`,
  )
  return response.data
}
