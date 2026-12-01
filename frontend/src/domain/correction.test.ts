import { describe, expect, it } from 'vitest'
import {
  buildCorrectionPayload,
  correctionFields,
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
    expect(correctionOperations('BP')).toEqual(['UPSERT', 'DELETE', 'APPEND'])
    expect(correctionOperations('EVENT')).toEqual(['UPSERT', 'DELETE'])
    expect(correctionOperations('PATIENT')).toEqual(['UPSERT'])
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
