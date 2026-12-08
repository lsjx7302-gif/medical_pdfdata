import type { Row } from '@/api/types'

export type ExtractionTagType = '' | 'success' | 'info' | 'warning' | 'danger'

export const EXTRACTION_STATUS_LABELS: Record<string, string> = {
  RUNNING: '运行中',
  SUCCEEDED: '成功',
  FAILED: '失败'
}

export interface ExtractionCounts {
  blood_pressure: number
  diagnosis: number
  lab_result: number
  summary: number
}

export function extractionStatusLabel(value: unknown): string {
  const key = String(value ?? '')
  return EXTRACTION_STATUS_LABELS[key] ?? key
}

export function extractionStatusType(value: unknown): ExtractionTagType {
  switch (String(value ?? '')) {
    case 'SUCCEEDED':
      return 'success'
    case 'RUNNING':
      return 'warning'
    case 'FAILED':
      return 'danger'
    default:
      return 'info'
  }
}

function numberValue(value: unknown): number {
  const number = Number(value)
  return Number.isFinite(number) ? number : 0
}

export function extractionCounts(summary: unknown): ExtractionCounts {
  const record =
    summary && typeof summary === 'object' && !Array.isArray(summary)
      ? (summary as Record<string, unknown>)
      : {}
  const counts =
    record.report_row_counts &&
    typeof record.report_row_counts === 'object' &&
    !Array.isArray(record.report_row_counts)
      ? (record.report_row_counts as Record<string, unknown>)
      : {}
  return {
    blood_pressure: numberValue(counts.blood_pressure),
    diagnosis: numberValue(counts.diagnosis),
    lab_result: numberValue(counts.lab_result),
    summary: numberValue(counts.summary)
  }
}

export function formatFileSize(value: unknown): string {
  if (value === null || value === undefined || value === '') {
    return '—'
  }
  const bytes = Number(value)
  if (!Number.isFinite(bytes) || bytes < 0) {
    return '—'
  }
  if (bytes < 1024) {
    return `${Math.round(bytes)} B`
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`
  }
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export function extractionDuration(row: Row): string {
  const status = String(row.status ?? '')
  const started = row.started_at
  const finished = row.finished_at
  if (!started || !finished) {
    return status === 'RUNNING' ? '进行中' : '—'
  }
  const start = new Date(String(started)).getTime()
  const end = new Date(String(finished)).getTime()
  if (!Number.isFinite(start) || !Number.isFinite(end) || end < start) {
    return '—'
  }
  const milliseconds = end - start
  if (milliseconds < 1000) {
    return `${milliseconds} ms`
  }
  return `${(milliseconds / 1000).toFixed(1)} s`
}
