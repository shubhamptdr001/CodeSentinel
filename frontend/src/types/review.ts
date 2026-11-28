export type Severity = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW' | 'INFO'

export type Category =
  | 'BUG'
  | 'SECURITY'
  | 'PERFORMANCE'
  | 'ARCHITECTURE'
  | 'MAINTAINABILITY'
  | 'QUALITY'

export type FindingSource = 'STATIC_ANALYSIS' | 'AI_INVESTIGATION' | 'HYBRID'

export interface Evidence {
  evidence_id: string
  file_path: string
  start_line: number
  end_line: number
  excerpt: string
  source: FindingSource
}

export interface Finding {
  finding_id: string
  title: string
  severity: Severity
  category: Category
  confidence: number
  file_path: string
  start_line: number
  end_line: number
  source: FindingSource
  root_cause: string
  impact: string
  suggestion: string
  suggested_diff?: string | null
  suggested_code?: string | null
  related_files: string[]
  evidence: Evidence[]
  verification_status: 'verified' | 'unverified' | 'rejected'
  patch_status?: string | null
}

export interface ReviewMetadata {
  owner: string
  repo: string
  default_branch: string
  commit_sha: string
}

export interface ReviewCoverage {
  indexed_files: number
  skipped_files: number
  skipped_reasons?: Array<{ path?: string; reason?: string }>
  languages: Record<string, number>
  analyzers_run: string[]
  analyzers_skipped: string[]
  limitations: string[]
}

export interface StageUpdate {
  stage: string
  message: string
  progress: number
}

export interface ReviewFileItem {
  relative_path: string
  language: string
  coverage_tier: string
  size_bytes: number
  line_count: number
}

export interface ReviewFileContent {
  review_id: string
  file_path: string
  language: string
  line_count: number
  content: string
}

export interface ReviewStatusResponse {
  review_id: string
  repository_url: string
  owner: string
  repo: string
  default_branch: string
  commit_sha: string
  status: string
  current_stage: string
  progress: number
  coverage: ReviewCoverage | Record<string, never>
  warnings: string[]
  error: { code: string; message: string } | null
}
