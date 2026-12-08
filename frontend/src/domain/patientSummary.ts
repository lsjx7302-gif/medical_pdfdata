import type { Row } from '@/api/types'
import { formatDateTime } from './display'

export interface BloodPressurePoint {
  time: string
  timeLabel: string
  systolic: number
  diastolic: number
  measurementType: string
  abnormalLevel: string
  reviewStatus: string
}

export interface DiagnosisProblem {
  name: string
  icd11Title: string
  time: string
  timeLabel: string
  certainty: string
  department: string
}

export interface VisitDiagnosisItem {
  name: string
  status: string
  time: string
  timeLabel: string
  department: string
}

export type LabTone = 'danger' | 'warning' | 'info'

const NORMAL_LAB_FLAGS = new Set([
  '',
  '正常',
  '阴性',
  '-',
  '—',
  'normal',
  'negative'
])

function text(value: unknown): string {
  if (value === null || value === undefined) {
    return ''
  }
  return String(value).trim()
}

/**
 * Report rows store blood pressure as `120/80mmHg`; ranges such as
 * `140-160/90` keep the upper systolic value.
 */
export function parseBloodPressureValue(
  value: unknown
): { systolic: number; diastolic: number } | null {
  const match = /(\d{2,3})\s*\/\s*(\d{2,3})/.exec(text(value))
  if (!match) {
    return null
  }
  const systolic = Number(match[1])
  const diastolic = Number(match[2])
  if (
    !Number.isFinite(systolic) ||
    !Number.isFinite(diastolic) ||
    systolic <= 0 ||
    diastolic <= 0
  ) {
    return null
  }
  return { systolic, diastolic }
}

export function bloodPressurePoints(rows: Row[]): BloodPressurePoint[] {
  return rows
    .map((row) => {
      const parsed = parseBloodPressureValue(row.blood_pressure_value)
      if (!parsed) {
        return null
      }
      const time = text(row.detection_time ?? row.trend_timestamp)
      const precision = text(row.time_precision)
      return {
        time,
        timeLabel: formatDateTime(time, precision),
        ...parsed,
        measurementType: text(row.measurement_type),
        abnormalLevel: text(row.abnormal_level),
        reviewStatus: text(row.review_status)
      }
    })
    .filter((point): point is BloodPressurePoint => point !== null)
    .sort((a, b) => a.time.localeCompare(b.time))
}

export function latestBloodPressure(
  points: BloodPressurePoint[]
): BloodPressurePoint | null {
  return points.length ? points[points.length - 1] : null
}

export function bloodPressureTypeShort(value: unknown): string {
  const label = text(value)
  if (label.includes('全天')) {
    return '全天'
  }
  if (label.includes('日间')) {
    return '日间'
  }
  if (label.includes('夜间')) {
    return '夜间'
  }
  if (label.includes('动态')) {
    return '动态'
  }
  return label || '未标注'
}

export function labAbnormalFlag(row: Row): string {
  return text(row.abnormal_flag)
}

export function isAbnormalLab(row: Row): boolean {
  return !NORMAL_LAB_FLAGS.has(labAbnormalFlag(row).toLowerCase())
}

export function abnormalLabs(rows: Row[]): Row[] {
  return rows
    .filter(isAbnormalLab)
    .slice()
    .sort((a, b) =>
      text(b.measurement_time).localeCompare(text(a.measurement_time))
    )
}

export function diagnosisProblems(rows: Row[]): DiagnosisProblem[] {
  return rows
    .map((row) => {
      const name = text(row.disease_name)
      if (!name) {
        return null
      }
      const time = text(row.diagnosis_time)
      return {
        name,
        icd11Title: text(row.icd11_title),
        time,
        timeLabel: formatDateTime(time, row.time_precision),
        certainty: text(row.certainty || row.diagnosis_type),
        department: text(row.department)
      }
    })
    .filter((item): item is DiagnosisProblem => item !== null)
    .sort((a, b) => b.time.localeCompare(a.time))
}

/**
 * Visit-scoped diagnosis facts (`diagnosis` table) hide noise rows by default.
 */
export function visitDiagnoses(rows: Row[]): VisitDiagnosisItem[] {
  return rows
    .filter((row) => !isTruthyFlag(row.is_noise))
    .map((row) => {
      const name = text(row.normalized_diagnosis || row.raw_diagnosis)
      if (!name) {
        return null
      }
      const time = text(row.diagnosis_time)
      return {
        name,
        status: text(row.diagnosis_status),
        time,
        timeLabel: formatDateTime(time, row.time_precision),
        department: text(row.department)
      }
    })
    .filter((item): item is VisitDiagnosisItem => item !== null)
    .sort((a, b) => b.time.localeCompare(a.time))
}

export function labDisplayName(row: Row): string {
  return text(row.standard_name || row.item_name) || '检验项目'
}

export function labDisplayValue(row: Row): string {
  const value = row.value ?? row.raw_value
  return value === null || value === undefined || value === ''
    ? '—'
    : String(value)
}

export function labFlagTone(flag: unknown): LabTone {
  const value = text(flag)
  if (value.includes('↓') || value.toLowerCase().includes('l')) {
    return 'warning'
  }
  if (
    value.includes('↑') ||
    value.includes('阳性') ||
    value.toLowerCase().includes('h')
  ) {
    return 'danger'
  }
  return 'info'
}

export function labValueClass(row: Row): string {
  const tone = labFlagTone(row.abnormal_flag)
  if (tone === 'danger') {
    return 'is-danger'
  }
  if (tone === 'warning') {
    return 'is-warning'
  }
  return ''
}

export function isAbnormalLevel(level: unknown): boolean {
  const value = text(level)
  return value !== '' && value !== '正常'
}

function isTruthyFlag(value: unknown): boolean {
  return value === true || Number(value) === 1 || String(value) === 'true'
}
