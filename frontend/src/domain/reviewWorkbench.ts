import type { Row } from '@/api/types'
import { formatCell, formatDateTime } from './display'

export interface CompareRow {
  key: string
  label: string
  current: string
  suggested: string
  attention?: boolean
}

export interface EvidenceSegment {
  text: string
  match: boolean
}

type Detail = Record<string, unknown>

function text(value: unknown): string {
  if (value === null || value === undefined) {
    return ''
  }
  return String(value).trim()
}

function pick(...values: unknown[]): string {
  for (const value of values) {
    const result = text(value)
    if (result) {
      return result
    }
  }
  return ''
}

function isTruthy(value: unknown): boolean {
  return (
    value === true ||
    Number(value) === 1 ||
    String(value).toLowerCase() === 'true'
  )
}

function display(value: unknown): string {
  const result = text(value)
  return result || '—'
}

export function asRecord(value: unknown): Detail {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? (value as Detail)
    : {}
}

export function parseReviewDetail(value: unknown): Detail {
  if (value && typeof value === 'object' && !Array.isArray(value)) {
    return value as Detail
  }
  if (typeof value === 'string' && value.trim()) {
    try {
      return asRecord(JSON.parse(value))
    } catch {
      return {}
    }
  }
  return {}
}

export function splitDiagnosisNames(value: unknown): string[] {
  const parts = Array.isArray(value)
    ? value.map((item) => text(item))
    : text(value)
        .split(/[、,，;；\n\r]+/)
        .map((part) => part.trim())
  return [...new Set(parts.filter(Boolean))]
}

export function formatConfidence(value: unknown): string {
  if (value === null || value === undefined || value === '') {
    return '—'
  }
  const number = Number(value)
  if (!Number.isFinite(number)) {
    return text(value)
  }
  const percent = number <= 1 ? number * 100 : number
  return `${Math.round(percent)}%`
}

export function isLowConfidence(
  value: unknown,
  threshold = 0.75
): boolean {
  const number = Number(value)
  return Number.isFinite(number) && number < threshold
}

/**
 * The source snippet that should sit on the left of the review workbench.
 */
export function reviewEvidenceText(
  taskType: string,
  detail: Detail,
  clinicalRow: Row
): string {
  if (taskType === 'DIAGNOSIS_ICD11') {
    return splitDiagnosisNames(detail.names).join('、')
  }
  return pick(
    detail.source_text,
    clinicalRow.source_text,
    detail.evidence_text,
    clinicalRow.evidence_text,
    clinicalRow.raw_text
  )
}

export function reviewHighlightTerms(
  taskType: string,
  detail: Detail,
  clinicalRow: Row
): string[] {
  if (taskType === 'BP_REVIEW') {
    const systolic = pick(detail.systolic, clinicalRow.systolic)
    const diastolic = pick(detail.diastolic, clinicalRow.diastolic)
    return [
      systolic && diastolic ? `${systolic}/${diastolic}` : '',
      systolic,
      diastolic,
      pick(detail.measurement_time_text, clinicalRow.measurement_time_text)
    ]
  }
  if (taskType === 'DIAGNOSIS_REVIEW') {
    return [
      pick(detail.normalized_diagnosis, clinicalRow.normalized_diagnosis),
      pick(clinicalRow.raw_diagnosis)
    ]
  }
  if (taskType === 'LAB_REVIEW') {
    return [
      pick(detail.item_name, clinicalRow.item_name),
      pick(clinicalRow.standard_name),
      pick(detail.value, clinicalRow.value)
    ]
  }
  if (taskType === 'EVENT_REVIEW') {
    return [pick(detail.event_title, clinicalRow.event_title)]
  }
  if (taskType === 'DIAGNOSIS_ICD11') {
    return splitDiagnosisNames(detail.names)
  }
  return []
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

/**
 * Split evidence text into plain and highlighted segments. The caller renders
 * each segment with text interpolation, so source text is never treated as HTML.
 */
export function buildEvidenceSegments(
  value: string,
  terms: string[]
): EvidenceSegment[] {
  const source = value ?? ''
  if (!source) {
    return []
  }
  const unique = [
    ...new Set(
      terms
        .map((term) => text(term))
        .filter((term) => term.length > 0)
    )
  ]
  if (!unique.length) {
    return [{ text: source, match: false }]
  }
  unique.sort((left, right) => right.length - left.length)
  const lowerTerms = new Set(unique.map((term) => term.toLowerCase()))
  const pattern = new RegExp(
    `(${unique.map(escapeRegExp).join('|')})`,
    'gi'
  )
  return source
    .split(pattern)
    .filter((part) => part !== '')
    .map((part) => ({
      text: part,
      match: lowerTerms.has(part.toLowerCase())
    }))
}

export function buildCompareRows(
  taskType: string,
  detail: Detail,
  clinicalRow: Row
): CompareRow[] {
  switch (taskType) {
    case 'BP_REVIEW': {
      const systolic = pick(detail.systolic, clinicalRow.systolic)
      const diastolic = pick(detail.diastolic, clinicalRow.diastolic)
      const time = pick(
        detail.measurement_time,
        clinicalRow.measurement_time
      )
      const precision = pick(
        detail.time_precision,
        clinicalRow.time_precision
      )
      const reviewStatus = pick(
        detail.review_status,
        clinicalRow.review_status
      )
      return [
        {
          key: 'value',
          label: '血压值',
          current:
            systolic && diastolic
              ? `${systolic}/${diastolic} mmHg`
              : '缺失',
          suggested: '与原文核对；确认无误后通过',
          attention: !systolic || !diastolic
        },
        {
          key: 'time',
          label: '测量时间',
          current: time ? formatDateTime(time, precision) : '缺失',
          suggested: !time
            ? '补充测量时间'
            : precision === 'day'
              ? '确认日期精度'
              : '保持',
          attention: !time || precision === 'day'
        },
        {
          key: 'type',
          label: '测量类型',
          current: display(
            pick(detail.measurement_type, clinicalRow.measurement_type)
          ),
          suggested: '保持'
        },
        {
          key: 'review',
          label: '复核状态',
          current: display(reviewStatus),
          suggested:
            reviewStatus === '已确认' || reviewStatus === '人工确认'
              ? '保持'
              : '确认后标记为已确认',
          attention:
            reviewStatus !== '已确认' && reviewStatus !== '人工确认'
        }
      ]
    }
    case 'DIAGNOSIS_REVIEW': {
      const name = pick(
        detail.normalized_diagnosis,
        clinicalRow.normalized_diagnosis,
        clinicalRow.raw_diagnosis
      )
      const status = pick(
        detail.diagnosis_status,
        clinicalRow.diagnosis_status
      )
      const type = pick(detail.diagnosis_type, clinicalRow.diagnosis_type)
      const confidence = pick(detail.confidence, clinicalRow.confidence)
      const noise = isTruthy(
        detail.is_noise ?? clinicalRow.is_noise
      )
      return [
        {
          key: 'name',
          label: '诊断名称',
          current: display(name),
          suggested: noise
            ? '建议驳回或删除'
            : '核对诊断名称后通过',
          attention: noise
        },
        {
          key: 'status',
          label: '诊断状态',
          current: display(formatCell('diagnosis_status', status)),
          suggested: ['suspected', 'negated', 'ruled_out', 'history'].includes(
            status
          )
            ? '确认确诊 / 疑似 / 排除'
            : '保持',
          attention: ['suspected', 'negated', 'ruled_out', 'history'].includes(
            status
          )
        },
        {
          key: 'type',
          label: '诊断类型',
          current: display(formatCell('diagnosis_type', type)),
          suggested: '保持'
        },
        {
          key: 'confidence',
          label: '置信度',
          current: formatConfidence(confidence),
          suggested: isLowConfidence(confidence) ? '人工确认' : '—',
          attention: isLowConfidence(confidence)
        }
      ]
    }
    case 'LAB_REVIEW': {
      const itemName = pick(detail.item_name, clinicalRow.item_name)
      const value = pick(detail.value, clinicalRow.value, clinicalRow.raw_value)
      const unit = pick(detail.unit, clinicalRow.unit)
      const time = pick(detail.measurement_time, clinicalRow.measurement_time)
      const precision = pick(
        detail.time_precision,
        clinicalRow.time_precision
      )
      const timeSource = pick(detail.time_source, clinicalRow.time_source)
      const reference = pick(
        detail.reference_range,
        clinicalRow.reference_range
      )
      const concept = pick(
        clinicalRow.standard_name,
        clinicalRow.standard_concept_id
      )
      const loincCode = pick(clinicalRow.loinc_code)
      const loincTitle = pick(clinicalRow.loinc_title)
      const estimated = timeSource.includes('推定')
      return [
        {
          key: 'item',
          label: '检验项目',
          current: display(itemName),
          suggested: '核对标准名称与标本',
          attention: false
        },
        {
          key: 'result',
          label: '结果',
          current: value
            ? `${value}${unit ? ` ${unit}` : ''}`
            : '缺失',
          suggested: unit ? '核对数值与单位' : '补充单位',
          attention: !unit
        },
        {
          key: 'time',
          label: '检测时间',
          current: time ? formatDateTime(time, precision) : '缺失',
          suggested: !time
            ? '补充检测时间'
            : estimated
              ? '确认推定时间'
              : '保持',
          attention: !time || estimated
        },
        {
          key: 'reference',
          label: '参考范围',
          current: display(reference),
          suggested: '保持'
        },
        {
          key: 'concept',
          label: '标准概念',
          current: display(concept),
          suggested: concept ? '保持' : '补充标准概念',
          attention: !concept
        },
        {
          key: 'loinc',
          label: 'LOINC',
          current: loincCode
            ? `${loincCode}${loincTitle ? ` ${loincTitle}` : ''}`
            : '缺失',
          suggested: loincCode ? '保持' : '补充 LOINC 编码',
          attention: !loincCode
        }
      ]
    }
    case 'EVENT_REVIEW': {
      const type = pick(detail.event_type, clinicalRow.event_type)
      const title = pick(detail.event_title, clinicalRow.event_title)
      const department = pick(
        detail.department,
        clinicalRow.department
      )
      const doctor = pick(detail.doctor, clinicalRow.doctor)
      const confidence = pick(detail.confidence, clinicalRow.confidence)
      return [
        {
          key: 'type',
          label: '事件类型',
          current: display(formatCell('event_type', type)),
          suggested: '确认类型'
        },
        {
          key: 'title',
          label: '事件标题',
          current: display(title),
          suggested: '确认标题'
        },
        {
          key: 'department',
          label: '科室 / 医生',
          current: `${display(department)} / ${display(doctor)}`,
          suggested: '确认归属'
        },
        {
          key: 'confidence',
          label: '置信度',
          current: formatConfidence(confidence),
          suggested: isLowConfidence(confidence) ? '人工确认' : '—',
          attention: isLowConfidence(confidence)
        }
      ]
    }
    case 'DIAGNOSIS_ICD11': {
      const names = splitDiagnosisNames(detail.names)
      const missing = detail.missing_count
      return [
        {
          key: 'names',
          label: '待匹配诊断',
          current: names.length ? `${names.length} 个病名` : '—',
          suggested: '在左侧核对病名并选择 ICD-11 编码',
          attention: true
        },
        {
          key: 'missing',
          label: '未匹配数量',
          current: display(missing),
          suggested: '处理后可重新同步',
          attention: true
        }
      ]
    }
    default:
      return []
  }
}
