import { http } from './client'
import type { PageResponse } from './types'

export interface RebuildJob extends Record<string, unknown> {
  id: string
  visit_id: string
  status: string
  source?: string
  requested_by?: number | null
  overlay_revision?: number | null
  applied_count?: number | null
  orphan_count?: number | null
  error_code?: string | null
  error_message?: string | null
  started_at?: string | null
  finished_at?: string | null
  created_at?: string | null
  result?: unknown
}

export interface RebuildJobListParams {
  visitId?: string
  status?: string
  limit: number
  offset: number
}

export function listRebuildJobs(
  params: RebuildJobListParams
): Promise<PageResponse<RebuildJob>> {
  return http
    .get<PageResponse<RebuildJob>>('/rebuild-jobs', { params })
    .then((response) => response.data)
}

export function getRebuildJob(jobId: string): Promise<RebuildJob> {
  return http
    .get<RebuildJob>(`/rebuild-jobs/${encodeURIComponent(jobId)}`)
    .then((response) => response.data)
}

export function rebuildVisit(
  visitId: string,
  comment?: string
): Promise<RebuildJob> {
  return http
    .post<RebuildJob>(
      `/visits/${encodeURIComponent(visitId)}/rebuild`,
      { comment: comment || undefined },
      { timeout: 300_000 }
    )
    .then((response) => response.data)
}
