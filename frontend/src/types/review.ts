export type SupportedLanguage = 'python' | 'cpp' | 'java' | 'javascript'

export type DetectionStatus = 'explicit' | 'detected' | 'ambiguous'

export type ReviewStatus = 'complete' | 'partial' | 'failed'

export type AnalyzerAvailability =
  | 'ok'
  | 'unavailable'
  | 'timeout'
  | 'error'
  | 'skipped'

export type Severity = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW' | 'INFO'

export type Category =
  | 'BUG'
  | 'SECURITY'
  | 'PERFORMANCE'
  | 'QUALITY'
  | 'MAINTAINABILITY'

export type FindingSource = 'STATIC_ANALYSIS' | 'AI_ANALYSIS'

export interface Finding {
  title: string
  severity: Severity
  category: Category
  line: number | null
  source: FindingSource
  description: string
  suggestion: string
  suggested_code: string | null
}

export interface SeverityStatistics {
  total: number
  critical: number
  high: number
  medium: number
  low: number
  info: number
}

export interface AnalyzerStatus {
  static: AnalyzerAvailability
  ai: AnalyzerAvailability
}

export interface ReviewRequest {
  source_code: string
  language?: SupportedLanguage | null
  filename?: string | null
}

export interface ReviewResponse {
  review_id: string
  language: string | null
  detection_status: DetectionStatus
  detection_confidence: number
  status: ReviewStatus
  summary: string
  statistics: SeverityStatistics
  findings: Finding[]
  analyzer_status: AnalyzerStatus
  created_at: string
}

export interface ReviewSummary {
  review_id: string
  language: string | null
  status: ReviewStatus
  total_findings: number
  created_at: string
}
