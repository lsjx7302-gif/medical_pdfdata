import { http } from './client'
import type { PageResponse } from './types'

export interface ManualChange extends Record<string, unknown> {
  id: number
  entity_type: string
  entity_key: string
  operation: string
  status: string
  patient_id?: string | null
  visit_id?: string | null
  file_name?: string | null
  comment_text?: string | null
  revision?: number
  orphan_since?: string | null
  last_applied_at?: string | null
  created_at?: string | null
  updated_at?: string | null
  payload?: unknown
  identity?: unknown
}

export interface ManualChangeListParams {
  status?: string
  entityType?: string
  patientId?: string
  visitId?: string
  limit: number
  offset: number
}

export function listManualChanges(
  params: ManualChangeListParams
): Promise<PageResponse<ManualChange>> {
  return http
    .get<PageResponse<ManualChange>>('/manual-changes', { params })
    .then((response) => response.data)
}

export function getManualChange(id: number): Promise<ManualChange> {
  return http
    .get<ManualChange>(`/manual-changes/${id}`)
    .then((response) => response.data)
}

export function retireManualChange(id: number): Promise<ManualChange> {
  return http
    .post<ManualChange>(`/manual-changes/${id}/retire`)
    .then((response) => response.data)
}

export function reapplyManualChange(id: number): Promise<ManualChange> {
  return http
    .post<ManualChange>(`/manual-changes/${id}/reapply`)
    .then((response) => response.data)
}
