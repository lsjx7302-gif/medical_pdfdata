import { http } from './client'
import type { PageResponse, Row } from './types'

export function listPatients(
  limit: number,
  offset: number
): Promise<PageResponse<Row>> {
  return http
    .get<PageResponse<Row>>('/patients', { params: { limit, offset } })
    .then((response) => response.data)
}

export function getPatient(patientId: string): Promise<Record<string, unknown>> {
  return http
    .get<Record<string, unknown>>(`/patients/${encodeURIComponent(patientId)}`)
    .then((response) => response.data)
}

export function listVisits(
  limit: number,
  offset: number,
  patientId?: string
): Promise<PageResponse<Row>> {
  return http
    .get<PageResponse<Row>>('/visits', {
      params: { limit, offset, patientId }
    })
    .then((response) => response.data)
}

export function getVisit(visitId: string): Promise<Record<string, unknown>> {
  return http
    .get<Record<string, unknown>>(`/visits/${encodeURIComponent(visitId)}`)
    .then((response) => response.data)
}
