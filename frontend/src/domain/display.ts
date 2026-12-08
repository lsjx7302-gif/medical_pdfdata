const EVENT_TYPE_LABELS: Record<string, string> = {
  admission_record: '入院记录',
  discharge_record: '出院记录',
  progress_note: '病程记录',
  consultation: '会诊记录',
  consultation_complete: '会诊意见',
  consultation_request: '会诊申请',
  consultation_completion: '会诊完成',
  consultation_response: '会诊回复',
  consultation_note: '会诊记录',
  surgery: '手术记录',
  operation: '手术记录',
  lab: '检验报告',
  imaging: '检查报告'
}

const TIME_PRECISION_LABELS: Record<string, string> = {
  unknown: '未知',
  year: '年',
  month: '月',
  day: '日',
  hour: '小时',
  minute: '分钟',
  second: '秒',
  exact: '精确',
  approximate: '推定'
}

const DIAGNOSIS_STATUS_LABELS: Record<string, string> = {
  confirmed: '确诊',
  suspected: '疑似',
  negated: '否定',
  ruled_out: '排除',
  history: '既往'
}

const DIAGNOSIS_TYPE_LABELS: Record<string, string> = {
  admission_diagnosis: '入院诊断',
  discharge_diagnosis: '出院诊断',
  progress_note_diagnosis: '病程诊断',
  consultation_diagnosis: '会诊诊断',
  outpatient_diagnosis: '门诊诊断',
  confirmed: '确诊',
  suspected: '疑似'
}

const BOOLEAN_FIELDS = new Set([
  'is_noise',
  'is_duplicate',
  'is_manually_corrected',
  'is_suppressed'
])

const DATE_FIELDS = new Set([
  'created_at',
  'updated_at',
  'detection_time',
  'measurement_time',
  'measurement_time_text',
  'record_time',
  'record_time_text',
  'diagnosis_time',
  'diagnosis_time_text',
  'event_start_time',
  'event_end_time',
  'started_at',
  'finished_at'
])

const VALUE_LABELS: Record<string, Record<string, string>> = {
  event_type: EVENT_TYPE_LABELS,
  time_precision: TIME_PRECISION_LABELS,
  diagnosis_status: DIAGNOSIS_STATUS_LABELS,
  diagnosis_type: DIAGNOSIS_TYPE_LABELS,
  certainty: DIAGNOSIS_STATUS_LABELS
}

const DATE_ONLY_PRECISIONS = new Set([
  'year',
  'month',
  'day',
  'unknown',
  'approximate',
  '年',
  '月',
  '日',
  '推定'
])

/**
 * Format a clinical timestamp for display.
 *
 * Inferred/date-only values are stored as midnight (e.g. 2026-05-01 00:00:00).
 * When precision says the time part is unknown, show only the date. If the
 * backend has no precision, a 00:00 value is treated as date-only as well;
 * real hour/minute values keep HH:mm and seconds are always dropped.
 */
export function formatDateTime(
  value: unknown,
  precision?: unknown
): string {
  if (value === null || value === undefined || value === '') {
    return '—'
  }
  const text = String(value)
  if (/^\d{4}-\d{2}-\d{2}$/.test(text)) {
    return text
  }
  const match = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/.exec(text)
  if (!match) {
    return text
  }
  const precisionText = String(precision ?? '').trim().toLowerCase()
  if (DATE_ONLY_PRECISIONS.has(precisionText)) {
    return match[1]
  }
  if (!precisionText && match[2] === '00:00') {
    return match[1]
  }
  return `${match[1]} ${match[2]}`
}

export function formatCell(
  key: string,
  value: unknown,
  precision?: unknown
): string {
  if (value === null || value === undefined || value === '') {
    return '—'
  }
  if (typeof value === 'boolean') {
    return value ? '是' : '否'
  }
  if (typeof value === 'object') {
    return JSON.stringify(value)
  }
  if (BOOLEAN_FIELDS.has(key)) {
    return Number(value) === 1 || String(value) === 'true' ? '是' : '否'
  }
  if (DATE_FIELDS.has(key)) {
    return formatDateTime(value, precision)
  }
  const label = VALUE_LABELS[key]?.[String(value)]
  return label ?? String(value)
}

export function isTechnicalField(key: string): boolean {
  return (
    key.endsWith('_id') ||
    key === 'id' ||
    key === 'source_start' ||
    key === 'source_end' ||
    key === 'source_fact_id' ||
    key === 'source_fact_ids_json' ||
    key === 'source_key' ||
    key === 'source_document' ||
    key === 'source_document_id' ||
    key === 'manual_change_id' ||
    key === 'duplicate_group_id' ||
    key === 'confidence' ||
    key === 'time_confidence' ||
    key.startsWith('original_')
  )
}
