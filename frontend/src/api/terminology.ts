import { http } from './client'
import type { PageResponse, Row, TerminologyStats } from './types'

export interface TerminologyReview extends Record<string, unknown> {
  review_id: number
  mapping_id?: number
  review_status: string
  raw_term?: string | null
  normalized_term?: string | null
  term_type?: string | null
  current_concept_id?: string | null
  confidence?: number | null
  patient_id?: string | null
  source_field?: string | null
  mapping_decision?: string | null
  terminology_version?: string | null
  created_at?: string | null
  evidence?: unknown
  candidates?: unknown
  icd11_selected?: unknown
}

export interface TerminologyConcept {
  concept_id: string
  term_type: string
  preferred_name: string
  terminology_version: string
}

export interface TerminologyReviewListParams {
  status?: string
  limit: number
  offset: number
}

export type TerminologyResolveStatus = 'approved' | 'corrected' | 'rejected'

export interface TerminologyResolvePayload {
  status: TerminologyResolveStatus
  conceptId?: string
  comment?: string
}

export function getTerminologyStats(): Promise<TerminologyStats> {
  return http
    .get<TerminologyStats>('/terminology/reviews/stats')
    .then((response) => response.data)
}

export function listTerminologyReviews(
  params: TerminologyReviewListParams
): Promise<PageResponse<TerminologyReview>> {
  return http
    .get<PageResponse<TerminologyReview>>('/terminology/reviews', { params })
    .then((response) => response.data)
}

export function getTerminologyReview(
  id: number
): Promise<TerminologyReview> {
  return http
    .get<TerminologyReview>(`/terminology/reviews/${id}`)
    .then((response) => response.data)
}

export function resolveTerminologyReview(
  id: number,
  payload: TerminologyResolvePayload
): Promise<TerminologyReview> {
  return http
    .post<TerminologyReview>(
      `/terminology/reviews/${id}/resolve`,
      payload
    )
    .then((response) => response.data)
}

export function enqueueAutoApproved(): Promise<Row> {
  return http
    .post<Row>('/terminology/reviews/enqueue-auto-approved')
    .then((response) => response.data)
}

export function searchTerminologyConcepts(
  keyword: string,
  limit = 20
): Promise<TerminologyConcept[]> {
  return http
    .get<TerminologyConcept[]>('/terminology/concepts', {
      params: { keyword, limit }
    })
    .then((response) => response.data)
}

export function importTerminologyCatalog(): Promise<Row> {
  return http
    .post<Row>('/terminology/catalog/import', undefined, {
      timeout: 300_000
    })
    .then((response) => response.data)
}
