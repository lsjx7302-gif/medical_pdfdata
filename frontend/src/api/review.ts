import { http } from './client'
import type { PageResponse, ReviewStats, Row } from './types'

export interface ReviewListParams {
  status?: string
  taskType?: string
  patientId?: string
  visitId?: string
  limit: number
  offset: number
}

export interface ReviewContext {
  task: Row
  patient: Row
  visit: Row
  clinical_row: Row | null
  archive: Row | null
  diagnosis_infos?: Row[]
}

export interface ReviewCorrection {
  operation: string
  payload?: Record<string, string>
  identity?: Record<string, unknown>
  comment?: string
}

export interface ResolveReviewPayload {
  resolution: string
  comment?: string
  correction?: ReviewCorrection
}

export function listReviews(
  params: ReviewListParams
): Promise<PageResponse<Row>> {
  return http
    .get<PageResponse<Row>>('/reviews', { params })
    .then((response) => response.data)
}

export function getReviewStats(): Promise<ReviewStats> {
  return http
    .get<ReviewStats>('/reviews/stats')
    .then((response) => response.data)
}

export function getReviewContext(id: number): Promise<ReviewContext> {
  return http
    .get<ReviewContext>(`/reviews/${id}/context`)
    .then((response) => response.data)
}

export function claimReview(id: number): Promise<Row> {
  return http
    .post<Row>(`/reviews/${id}/claim`)
    .then((response) => response.data)
}

export function resolveReview(
  id: number,
  body: ResolveReviewPayload
): Promise<Row> {
  return http
    .post<Row>(`/reviews/${id}/resolve`, body)
    .then((response) => response.data)
}

export function dismissReview(id: number, comment: string): Promise<Row> {
  return http
    .post<Row>(`/reviews/${id}/dismiss`, { comment })
    .then((response) => response.data)
}

export function reopenReview(id: number, comment: string): Promise<Row> {
  return http
    .post<Row>(`/reviews/${id}/reopen`, { comment })
    .then((response) => response.data)
}

export function commentReview(id: number, comment: string): Promise<Row> {
  return http
    .post<Row>(`/reviews/${id}/comment`, { comment })
    .then((response) => response.data)
}

export interface ReviewSyncResult {
  tasksSeen?: number
  autoResolved?: number
  openTasks?: number
  [key: string]: unknown
}

export function syncReviews(): Promise<ReviewSyncResult> {
  return http
    .post<ReviewSyncResult>('/reviews/sync')
    .then((response) => response.data)
}
