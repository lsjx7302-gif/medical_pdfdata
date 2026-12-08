import { http } from './client'
import { fileNameFromDisposition } from '@/utils/download'
import type { PageResponse, Row } from './types'

export function listPatients(
  limit: number,
  offset: number,
  q?: string
): Promise<PageResponse<Row>> {
  return http
    .get<PageResponse<Row>>('/patients', {
      params: { limit, offset, q: q?.trim() || undefined }
    })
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

export function getVisitLabs(visitId: string): Promise<Row[]> {
  return http
    .get<Row[]>(`/visits/${encodeURIComponent(visitId)}/labs`)
    .then((response) => response.data)
}

export interface VisitArchiveStatus {
  visit_id: string
  available: boolean
  created_at: string | null
  retention_days: number
}

export interface VisitSourceText {
  visit_id: string
  available: boolean
  created_at: string | null
  retention_days: number
  raw_text: string
}

export function getVisitSourceText(
  visitId: string
): Promise<VisitSourceText> {
  return http
    .get<VisitSourceText>(
      `/visits/${encodeURIComponent(visitId)}/source-text`
    )
    .then((response) => response.data)
}

export function fetchVisitSourcePdf(visitId: string): Promise<Blob> {
  return http
    .get<Blob>(
      `/visits/${encodeURIComponent(visitId)}/source-pdf`,
      { responseType: 'blob' }
    )
    .then((response) => response.data)
}

export function getVisitArchiveStatus(
  visitId: string
): Promise<VisitArchiveStatus> {
  return http
    .get<VisitArchiveStatus>(
      `/visits/${encodeURIComponent(visitId)}/archive-status`
    )
    .then((response) => response.data)
}

export type ArtifactName = 'json' | 'raw' | 'raw_original' | 'report_rows'

export interface DownloadedFile {
  blob: Blob
  fileName: string
}

export function downloadVisitArtifact(
  visitId: string,
  name: ArtifactName
): Promise<DownloadedFile> {
  return http
    .get<Blob>(`/visits/${encodeURIComponent(visitId)}/artifacts/${name}`, {
      responseType: 'blob'
    })
    .then((response) => ({
      blob: response.data,
      fileName: fileNameFromDisposition(
        String(response.headers['content-disposition'] ?? ''),
        `${visitId}-${name}.json`
      )
    }))
}

export function downloadVisitCsv(visitId: string): Promise<DownloadedFile> {
  return http
    .get<Blob>(`/visits/${encodeURIComponent(visitId)}/artifacts/csv`, {
      responseType: 'blob'
    })
    .then((response) => ({
      blob: response.data,
      fileName: fileNameFromDisposition(
        String(response.headers['content-disposition'] ?? ''),
        `${visitId}-csv.zip`
      )
    }))
}
