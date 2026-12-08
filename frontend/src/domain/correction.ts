export interface CorrectionField {
  key: string
  label: string
  type?: 'text' | 'textarea' | 'select'
  options?: string[]
  placeholder?: string
}

const BP_FIELDS: CorrectionField[] = [
  { key: 'systolic', label: '收缩压' },
  { key: 'diastolic', label: '舒张压' },
  {
    key: 'measurement_time',
    label: '测量时间',
    placeholder: 'YYYY-MM-DD 或 YYYY-MM-DD HH:mm'
  },
  { key: 'measurement_type', label: '测量类型' },
  { key: 'review_status', label: '复核状态' },
  { key: 'department', label: '科室' },
  { key: 'event_type', label: '事件类型' }
]

const DIAGNOSIS_FIELDS: CorrectionField[] = [
  { key: 'normalized_diagnosis', label: '诊断内容' },
  { key: 'icd11_code', label: 'ICD-11 编码' },
  {
    key: 'diagnosis_status',
    label: '诊断状态',
    type: 'select',
    options: ['confirmed', 'suspected', 'negated', 'ruled_out', 'history']
  },
  { key: 'diagnosis_type', label: '诊断类型' },
  { key: 'department', label: '诊断科室' },
  {
    key: 'diagnosis_time',
    label: '诊断时间',
    placeholder: 'YYYY-MM-DD 或 YYYY-MM-DD HH:mm'
  },
  {
    key: 'evidence_text',
    label: '诊断依据',
    type: 'textarea'
  }
]

const LAB_FIELDS: CorrectionField[] = [
  { key: 'item_name', label: '指标名称' },
  { key: 'value', label: '数值' },
  { key: 'unit', label: '单位' },
  {
    key: 'measurement_time',
    label: '检测时间',
    placeholder: 'YYYY-MM-DD 或 YYYY-MM-DD HH:mm'
  },
  { key: 'reference_range', label: '参考范围' },
  { key: 'standard_concept_id', label: '标准概念 ID' },
  { key: 'loinc_code', label: 'LOINC 编码' }
]

const EVENT_FIELDS: CorrectionField[] = [
  { key: 'event_type', label: '事件类型' },
  { key: 'event_title', label: '事件标题' },
  {
    key: 'event_start_time',
    label: '开始时间',
    placeholder: 'YYYY-MM-DD 或 YYYY-MM-DD HH:mm'
  },
  {
    key: 'event_end_time',
    label: '结束时间',
    placeholder: 'YYYY-MM-DD 或 YYYY-MM-DD HH:mm'
  },
  { key: 'department', label: '科室' },
  { key: 'doctor', label: '医生' },
  { key: 'raw_text', label: '原文', type: 'textarea' }
]

const PATIENT_FIELDS: CorrectionField[] = [
  { key: 'masked_name', label: '脱敏姓名' },
  { key: 'masked_identifier', label: '脱敏住院号' },
  { key: 'gender', label: '性别' },
  { key: 'age', label: '年龄' }
]

export function correctionFields(entityType: string): CorrectionField[] {
  switch (entityType) {
    case 'BP':
      return BP_FIELDS
    case 'DIAGNOSIS':
      return DIAGNOSIS_FIELDS
    case 'LAB':
      return LAB_FIELDS
    case 'EVENT':
      return EVENT_FIELDS
    case 'PATIENT':
      return PATIENT_FIELDS
    default:
      return []
  }
}

export const CORRECTION_OPERATION_LABELS: Record<string, string> = {
  UPSERT: '修改',
  DELETE: '删除',
  APPEND: '新增'
}

export function correctionOperationLabel(value: unknown): string {
  return CORRECTION_OPERATION_LABELS[String(value ?? '')]
    ?? String(value ?? '')
}

export function correctionOperations(entityType: string): string[] {
  if (entityType === 'PATIENT') {
    return ['UPSERT']
  }
  if (entityType === 'EVENT') {
    return ['UPSERT', 'DELETE']
  }
  if (entityType === 'BP' || entityType === 'DIAGNOSIS' || entityType === 'LAB') {
    return ['UPSERT', 'DELETE']
  }
  return ['UPSERT']
}

export function buildCorrectionPayload(
  entityType: string,
  values: Record<string, string>,
  operation: string
): Record<string, string> {
  if (operation === 'DELETE') {
    return {}
  }
  const payload: Record<string, string> = {}
  for (const field of correctionFields(entityType)) {
    const value = values[field.key]?.trim()
    if (value) {
      payload[field.key] = value
    }
  }
  return payload
}

export function parseJsonValue(value: unknown): unknown {
  if (typeof value !== 'string') {
    return value
  }
  try {
    return JSON.parse(value)
  } catch {
    return value
  }
}

export function ruleCodes(value: unknown): string[] {
  const parsed = parseJsonValue(value)
  if (Array.isArray(parsed)) {
    return parsed.map(String)
  }
  if (typeof parsed === 'string' && parsed.trim()) {
    return [parsed]
  }
  return []
}
