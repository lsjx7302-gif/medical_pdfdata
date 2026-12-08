import { http } from './client'
import type { PageResponse } from './types'

export interface AuditLog extends Record<string, unknown> {
  id: number
  actor_id?: number | null
  actor_name?: string | null
  action: string
  entity_type?: string | null
  entity_key?: string | null
  patient_id?: string | null
  visit_id?: string | null
  request_id?: string | null
  ip?: string | null
  created_at?: string | null
  before?: unknown
  after?: unknown
}

export interface AuditLogListParams {
  actorId?: number
  action?: string
  entityType?: string
  entityKey?: string
  patientId?: string
  visitId?: string
  limit: number
  offset: number
}

export function listAuditLogs(
  params: AuditLogListParams
): Promise<PageResponse<AuditLog>> {
  return http
    .get<PageResponse<AuditLog>>('/audit-logs', { params })
    .then((response) => response.data)
}
