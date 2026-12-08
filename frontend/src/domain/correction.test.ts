import { describe, expect, it } from 'vitest'
import {
  buildCorrectionPayload,
  correctionFields,
  correctionOperationLabel,
  correctionOperations,
  parseJsonValue,
  ruleCodes
} from './correction'

describe('review correction helpers', () => {
  it('returns entity-specific fields', () => {
    expect(correctionFields('BP').some((field) => field.key === 'systolic'))
      .toBe(true)
    expect(correctionFields('DIAGNOSIS').some(
      (field) => field.key === 'normalized_diagnosis'
    )).toBe(true)
    expect(correctionFields('DIAGNOSIS_ICD11')).toEqual([])
  })

  it('uses the ICD-11 payload key understood by the manual overlay', () => {
    const diagnosisFields = correctionFields('DIAGNOSIS')
    expect(diagnosisFields.some((field) => field.key === 'icd11_code'))
      .toBe(true)
    expect(diagnosisFields.some((field) => field.key === 'diagnosis_code'))
      .toBe(false)
    expect(buildCorrectionPayload(
      'DIAGNOSIS',
      { normalized_diagnosis: '', icd11_code: ' BA00 ' },
      'UPSERT'
    )).toEqual({ icd11_code: 'BA00' })
  })

  it('drops blank values from the payload', () => {
    expect(buildCorrectionPayload(
      'BP',
      { systolic: ' 130 ', diastolic: ' ', measurement_time: '' },
      'UPSERT'
    )).toEqual({ systolic: '130' })
  })

  it('sends an empty payload for DELETE', () => {
    expect(buildCorrectionPayload(
      'BP', { systolic: '130' }, 'DELETE'
    )).toEqual({})
  })

  it('limits operations by entity type', () => {
    expect(correctionOperations('BP')).toEqual(['UPSERT', 'DELETE'])
    expect(correctionOperations('EVENT')).toEqual(['UPSERT', 'DELETE'])
    expect(correctionOperations('PATIENT')).toEqual(['UPSERT'])
  })

  it('labels operations in Chinese', () => {
    expect(correctionOperationLabel('UPSERT')).toBe('修改')
    expect(correctionOperationLabel('DELETE')).toBe('删除')
    expect(correctionOperationLabel('APPEND')).toBe('新增')
  })

  it('parses rule codes from JSON strings or arrays', () => {
    expect(ruleCodes('["BP_REVIEW_STATUS","BP_TIME_MISSING"]'))
      .toEqual(['BP_REVIEW_STATUS', 'BP_TIME_MISSING'])
    expect(ruleCodes(['DX_NOISE'])).toEqual(['DX_NOISE'])
    expect(ruleCodes('')).toEqual([])
  })

  it('leaves invalid JSON as text', () => {
    expect(parseJsonValue('not-json')).toBe('not-json')
  })
})
