export type ReviewTagType =
  | ''
  | 'success'
  | 'info'
  | 'warning'
  | 'danger'

export const REVIEW_STATUS_LABELS: Record<string, string> = {
  ACTIVE: '待处理（未结）',
  OPEN: '待处理',
  CLAIMED: '已认领',
  RESOLVED: '已解决',
  DISMISSED: '已驳回',
  AUTO_RESOLVED: '自动解决'
}

export const REVIEW_TASK_TYPE_LABELS: Record<string, string> = {
  BP_REVIEW: '血压复核',
  DIAGNOSIS_REVIEW: '诊断复核',
  LAB_REVIEW: '检验复核',
  EVENT_REVIEW: '事件复核',
  DIAGNOSIS_ICD11: '诊断编码'
}

export const REVIEW_SEVERITY_LABELS: Record<string, string> = {
  HIGH: '高危',
  MEDIUM: '中危',
  LOW: '低危'
}

export const REVIEW_ENTITY_LABELS: Record<string, string> = {
  BP: '血压',
  DIAGNOSIS: '诊断',
  LAB: '检验',
  EVENT: '事件',
  PATIENT: '患者',
  DIAGNOSIS_ICD11: '诊断编码'
}

export const REVIEW_RULE_LABELS: Record<string, string> = {
  BP_REVIEW_STATUS: '复核状态未确认',
  BP_TIME_MISSING: '测量时间缺失',
  BP_LOW_CONFIDENCE: '血压置信度偏低',
  BP_DUPLICATE: '可能重复',
  DX_NOISE: '诊断为噪声',
  DX_STATUS: '诊断状态需确认',
  DX_LOW_CONFIDENCE: '诊断置信度偏低',
  DX_DUPLICATE: '可能重复',
  LAB_MISSING_TIME: '检测时间缺失',
  LAB_ESTIMATED_TIME: '检测时间为推定',
  LAB_MISSING_UNIT: '单位缺失',
  LAB_MISSING_CONCEPT: '标准概念缺失',
  LAB_MISSING_LOINC: 'LOINC 编码缺失',
  LAB_LOW_CONFIDENCE: '检验置信度偏低',
  EVENT_LOW_CONFIDENCE: '事件置信度偏低',
  DX_ICD11_UNMATCHED: 'ICD-11 未匹配'
}

function label(
  labels: Record<string, string>,
  value: unknown
): string {
  const key = String(value ?? '')
  return labels[key] ?? key
}

export function reviewStatusLabel(value: unknown): string {
  return label(REVIEW_STATUS_LABELS, value)
}

export function reviewTaskTypeLabel(value: unknown): string {
  return label(REVIEW_TASK_TYPE_LABELS, value)
}

export function reviewSeverityLabel(value: unknown): string {
  return label(REVIEW_SEVERITY_LABELS, value)
}

export function reviewEntityLabel(value: unknown): string {
  return label(REVIEW_ENTITY_LABELS, value)
}

export function reviewRuleLabel(value: unknown): string {
  return label(REVIEW_RULE_LABELS, value)
}

export function reviewStatusType(value: unknown): ReviewTagType {
  switch (String(value ?? '')) {
    case 'RESOLVED':
      return 'success'
    case 'CLAIMED':
      return 'warning'
    case 'DISMISSED':
      return 'info'
    case 'AUTO_RESOLVED':
      return 'info'
    default:
      return ''
  }
}

export function reviewSeverityType(value: unknown): ReviewTagType {
  switch (String(value ?? '')) {
    case 'HIGH':
      return 'danger'
    case 'MEDIUM':
      return 'warning'
    default:
      return 'info'
  }
}
