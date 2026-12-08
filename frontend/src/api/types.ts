export type Role = 'VIEWER' | 'REVIEWER' | 'ADMIN'

export interface User {
  id: number
  username: string
  displayName: string
  role: Role
}

export interface TokenResponse {
  accessToken: string
  tokenType: string
  expiresIn: number
  refreshToken: string
  refreshExpiresIn: number
  user: User
}

export interface PageResponse<T> {
  total: number
  limit: number
  offset: number
  items: T[]
}

export type Row = Record<string, unknown>

export interface ReviewStats {
  total?: number
  active?: number
  closed?: number
  by_status?: Record<string, number>
  by_type?: Record<string, number>
  by_severity?: Record<string, number>
  active_by_type?: Record<string, number>
  active_by_severity?: Record<string, number>
}

export interface DashboardSummary {
  patients: number
  visits: number
  open_review_tasks: number
  pending_terminology_reviews: number
  pending_confirmation_terminology: number
  failed_rebuild_jobs: number
  running_rebuild_jobs: number
  recent_rebuilds: Row[]
  running_extraction_jobs: number
  failed_extraction_jobs: number
  recent_extractions: Row[]
  extraction_history_ready: boolean
}

export interface TerminologyStats {
  by_status?: Record<string, number>
  pending?: number
  pending_confirmation?: number
  pending_distinct_terms?: number
  auto_approved_distinct_terms?: number
  learned?: number
}
