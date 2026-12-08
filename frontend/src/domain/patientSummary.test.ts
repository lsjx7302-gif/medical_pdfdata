import { describe, expect, it } from 'vitest'
import {
  abnormalLabs,
  bloodPressurePoints,
  bloodPressureTypeShort,
  diagnosisProblems,
  isAbnormalLab,
  isAbnormalLevel,
  labDisplayName,
  labDisplayValue,
  labFlagTone,
  labValueClass,
  latestBloodPressure,
  parseBloodPressureValue,
  visitDiagnoses
} from './patientSummary'

describe('patient clinical summary helpers', () => {
  it('parses blood pressure values and ignores invalid text', () => {
    expect(parseBloodPressureValue('160/82mmHg')).toEqual({
      systolic: 160,
      diastolic: 82
    })
    expect(parseBloodPressureValue('120 / 80')).toEqual({
      systolic: 120,
      diastolic: 80
    })
    expect(parseBloodPressureValue('')).toBeNull()
    expect(parseBloodPressureValue('未记录')).toBeNull()
  })

  it('builds sorted blood pressure points and drops unparsable rows', () => {
    const points = bloodPressurePoints([
      {
        blood_pressure_value: '130/80mmHg',
        detection_time: '2026-05-02 08:00:00',
        time_precision: 'minute',
        measurement_type: '全天血压平均值',
        abnormal_level: '偏高'
      },
      {
        blood_pressure_value: '120/70mmHg',
        detection_time: '2026-05-01 08:00:00',
        time_precision: 'minute',
        measurement_type: '日间血压平均值',
        abnormal_level: '正常'
      },
      {
        blood_pressure_value: '未记录',
        detection_time: '2026-05-03 08:00:00'
      }
    ])
    expect(points).toHaveLength(2)
    expect(points[0].systolic).toBe(120)
    expect(points[1].systolic).toBe(130)
    expect(points[0].timeLabel).toBe('2026-05-01 08:00')
    expect(points[0].measurementType).toBe('日间血压平均值')
    expect(latestBloodPressure(points)?.systolic).toBe(130)
  })

  it('keeps day-precision BP as date only and distinguishes measurement types', () => {
    const points = bloodPressurePoints([
      {
        blood_pressure_value: '141/77mmHg',
        detection_time: '2026-05-04 00:00:00',
        time_precision: 'day',
        measurement_type: '全天血压平均值'
      },
      {
        blood_pressure_value: '145/80mmHg',
        detection_time: '2026-05-04 00:00:00',
        time_precision: 'day',
        measurement_type: '日间血压平均值'
      },
      {
        blood_pressure_value: '127/65mmHg',
        detection_time: '2026-05-04 00:00:00',
        time_precision: 'day',
        measurement_type: '夜间血压平均值'
      }
    ])

    expect(points.map((point) => point.timeLabel)).toEqual([
      '2026-05-04',
      '2026-05-04',
      '2026-05-04'
    ])
    expect(
      points.map((point) => bloodPressureTypeShort(point.measurementType))
    ).toEqual(['全天', '日间', '夜间'])
  })

  it('classifies lab abnormal flags', () => {
    expect(isAbnormalLab({ abnormal_flag: '↑' })).toBe(true)
    expect(isAbnormalLab({ abnormal_flag: '阳性' })).toBe(true)
    expect(isAbnormalLab({ abnormal_flag: '弱阳性' })).toBe(true)
    expect(isAbnormalLab({ abnormal_flag: '正常' })).toBe(false)
    expect(isAbnormalLab({ abnormal_flag: '阴性' })).toBe(false)
    expect(isAbnormalLab({})).toBe(false)
  })

  it('returns abnormal labs newest first', () => {
    const rows = abnormalLabs([
      {
        item_name: 'A',
        abnormal_flag: '↑',
        measurement_time: '2026-05-01 08:00:00'
      },
      {
        item_name: 'B',
        abnormal_flag: '正常',
        measurement_time: '2026-05-03 08:00:00'
      },
      {
        item_name: 'C',
        abnormal_flag: '↓',
        measurement_time: '2026-05-02 08:00:00'
      }
    ])
    expect(rows.map((row) => row.item_name)).toEqual(['C', 'A'])
  })

  it('builds diagnosis problems and drops blank names', () => {
    const rows = diagnosisProblems([
      {
        disease_name: '高血压',
        diagnosis_time: '2026-05-01',
        certainty: '确诊'
      },
      { disease_name: '', diagnosis_time: '2026-05-02' },
      {
        disease_name: '糖尿病',
        diagnosis_time: '2026-05-03',
        icd11_title: '2型糖尿病'
      }
    ])
    expect(rows.map((row) => row.name)).toEqual(['糖尿病', '高血压'])
    expect(rows[0].icd11Title).toBe('2型糖尿病')
  })

  it('treats only explicit normal levels as non-abnormal', () => {
    expect(isAbnormalLevel('偏高')).toBe(true)
    expect(isAbnormalLevel('危急')).toBe(true)
    expect(isAbnormalLevel('正常')).toBe(false)
    expect(isAbnormalLevel('')).toBe(false)
  })

  it('builds visit diagnosis items without noise rows', () => {
    const rows = visitDiagnoses([
      {
        normalized_diagnosis: '高血压',
        diagnosis_time: '2026-05-01',
        diagnosis_status: 'confirmed',
        department: '心内科',
        is_noise: 0
      },
      {
        normalized_diagnosis: '签名',
        diagnosis_time: '2026-05-02',
        is_noise: 1
      },
      {
        normalized_diagnosis: '糖尿病',
        diagnosis_time: '2026-05-03',
        diagnosis_status: 'suspected',
        is_noise: 0
      }
    ])
    expect(rows.map((row) => row.name)).toEqual(['糖尿病', '高血压'])
    expect(rows[0].status).toBe('suspected')
    expect(rows[1].department).toBe('心内科')
  })

  it('formats lab labels and abnormal tones', () => {
    expect(labDisplayName({ standard_name: '肌酐', item_name: 'Cr' })).toBe(
      '肌酐'
    )
    expect(labDisplayName({ item_name: 'Cr' })).toBe('Cr')
    expect(labDisplayName({})).toBe('检验项目')
    expect(labDisplayValue({ value: '5.6', unit: 'mmol/L' })).toBe('5.6')
    expect(labDisplayValue({})).toBe('—')
    expect(labFlagTone('↑')).toBe('danger')
    expect(labFlagTone('阳性')).toBe('danger')
    expect(labFlagTone('↓')).toBe('warning')
    expect(labFlagTone('正常')).toBe('info')
    expect(labValueClass({ abnormal_flag: '↑' })).toBe('is-danger')
    expect(labValueClass({ abnormal_flag: '↓' })).toBe('is-warning')
    expect(labValueClass({ abnormal_flag: '正常' })).toBe('')
  })
})
