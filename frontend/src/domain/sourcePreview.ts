import type { Row } from '@/api/types'
import { formatDateTime } from './display'

export interface SourceSnippet {
  key: string
  type: string
  name: string
  snippet: string
  time: string
}

function text(value: unknown): string {
  if (value === null || value === undefined) {
    return ''
  }
  return String(value).trim()
}

/**
 * Flatten report rows into source snippets for the PDF/text comparison view.
 * Report rows are the same data source used by CSV/JSON artifacts.
 */
export function sourceSnippets(
  reportRows: Record<string, Row[]>
): SourceSnippet[] {
  const snippets: SourceSnippet[] = []

  ;(reportRows.blood_pressure ?? []).forEach((row, index) => {
    const name =
      text(row.blood_pressure_value) || `血压记录 ${index + 1}`
    const snippet = text(row.source_text) || name
    snippets.push({
      key: `bp-${index}`,
      type: '血压',
      name,
      snippet,
      time: formatDateTime(row.detection_time, row.time_precision)
    })
  })

  ;(reportRows.diagnosis ?? []).forEach((row, index) => {
    const name = text(row.disease_name) || `诊断 ${index + 1}`
    const snippet = text(row.diagnosis_basis) || name
    snippets.push({
      key: `dx-${index}`,
      type: '诊断',
      name,
      snippet,
      time: formatDateTime(row.diagnosis_time, row.time_precision)
    })
  })

  ;(reportRows.lab_result ?? []).forEach((row, index) => {
    const name = text(row.item_name) || `检验 ${index + 1}`
    const value = [
      text(row.value),
      text(row.unit)
    ].filter(Boolean).join(' ')
    const snippet = text(row.source_text) || `${name}${value ? ` ${value}` : ''}`
    snippets.push({
      key: `lab-${index}`,
      type: '检验',
      name,
      snippet,
      time: formatDateTime(row.measurement_time, row.time_precision)
    })
  })

  return snippets
}
