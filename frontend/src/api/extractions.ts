import { http } from './client'
import type { PageResponse, Row } from './types'

export interface ExtractionListParams {
  status?: string
  patientId?: string
  visitId?: string
  q?: string
  limit: number
  offset: number
}

export interface UploadExtractionOptions {
  mode?: string
  bpLlm?: boolean
}

export function listExtractions(
  params: ExtractionListParams
): Promise<PageResponse<Row>> {
  return http
    .get<PageResponse<Row>>('/extractions', { params })
    .then((response) => response.data)
}

export function getExtraction(jobId: string): Promise<Row> {
  return http
    .get<Row>(`/extractions/${encodeURIComponent(jobId)}`)
    .then((response) => response.data)
}

export function uploadExtraction(
  file: File,
  options: UploadExtractionOptions = {}
): Promise<Row> {
  const form = new FormData()
  form.append('file', file)
  const params: Record<string, string | boolean> = {}
  if (options.mode) {
    params.mode = options.mode
  }
  if (options.bpLlm !== undefined) {
    params.bpLlm = options.bpLlm
  }
  return http
    .post<Row>('/extractions', form, { params })
    .then((response) => response.data)
}
