import { describe, expect, it } from 'vitest'
import {
  buildCompareRows,
  buildEvidenceSegments,
  formatConfidence,
  isLowConfidence,
  parseReviewDetail,
  reviewEvidenceText,
  reviewHighlightTerms,
  splitDiagnosisNames
} from './reviewWorkbench'

describe('review workbench helpers', () => {
  it('parses detail JSON from object or string', () => {
    expect(parseReviewDetail('{"systolic":"115"}')).toEqual({
      systolic: '115'
    })
    expect(parseReviewDetail({ value: 1 })).toEqual({ value: 1 })
    expect(parseReviewDetail('not-json')).toEqual({})
  })

  it('splits diagnosis name lists', () => {
    expect(splitDiagnosisNames('心肌损害、肝功能异常；颅内感染')).toEqual([
      '心肌损害',
      '肝功能异常',
      '颅内感染'
    ])
    expect(splitDiagnosisNames('高血压、高血压、脂肪肝')).toEqual([
      '高血压',
      '脂肪肝'
    ])
    expect(splitDiagnosisNames(['A', 'B'])).toEqual(['A', 'B'])
  })

  it('formats confidence values', () => {
    expect(formatConfidence(0.75)).toBe('75%')
    expect(formatConfidence('0.9')).toBe('90%')
    expect(formatConfidence(null)).toBe('—')
    expect(isLowConfidence(0.74)).toBe(true)
    expect(isLowConfidence(0.75)).toBe(false)
  })

  it('highlights the longest matching evidence terms', () => {
    const segments = buildEvidenceSegments('血压 115/64mmHg，收缩压 115', [
      '115',
      '115/64'
    ])
    expect(segments.map((segment) => [segment.text, segment.match])).toEqual([
      ['血压 ', false],
      ['115/64', true],
      ['mmHg，收缩压 ', false],
      ['115', true]
    ])
  })

  it('uses source text before evidence text and falls back to raw text', () => {
    expect(
      reviewEvidenceText(
        'BP_REVIEW',
        { source_text: '115/64mmHg' },
        { source_text: 'fallback' }
      )
    ).toBe('115/64mmHg')
    expect(
      reviewEvidenceText('EVENT_REVIEW', {}, { raw_text: '入院记录正文' })
    ).toBe('入院记录正文')
    expect(
      reviewEvidenceText('DIAGNOSIS_ICD11', { names: 'A、B' }, {})
    ).toBe('A、B')
  })

  it('builds blood pressure comparison rows with time attention', () => {
    const rows = buildCompareRows(
      'BP_REVIEW',
      {
        systolic: '115',
        diastolic: '64',
        measurement_time: null,
        time_precision: 'day',
        review_status: '推定时间'
      },
      {}
    )
    expect(rows.find((row) => row.key === 'value')?.current).toBe(
      '115/64 mmHg'
    )
    expect(rows.find((row) => row.key === 'time')?.attention).toBe(true)
    expect(rows.find((row) => row.key === 'time')?.suggested).toBe(
      '补充测量时间'
    )
    expect(rows.find((row) => row.key === 'review')?.attention).toBe(true)
  })

  it('marks noise diagnoses for rejection', () => {
    const rows = buildCompareRows(
      'DIAGNOSIS_REVIEW',
      {
        normalized_diagnosis: '签名',
        is_noise: true,
        diagnosis_status: 'confirmed'
      },
      {}
    )
    expect(rows[0].suggested).toBe('建议驳回或删除')
    expect(rows[0].attention).toBe(true)
  })

  it('flags missing lab unit and LOINC', () => {
    const rows = buildCompareRows(
      'LAB_REVIEW',
      {
        item_name: '肌酐',
        value: '186',
        unit: '',
        measurement_time: '2026-05-08T07:30:00',
        time_source: '',
        reference_range: '57-111'
      },
      { loinc_code: '' }
    )
    expect(rows.find((row) => row.key === 'result')?.attention).toBe(true)
    expect(rows.find((row) => row.key === 'result')?.suggested).toBe(
      '补充单位'
    )
    expect(rows.find((row) => row.key === 'loinc')?.attention).toBe(true)
  })

  it('builds ICD-11 comparison rows from missing names', () => {
    const rows = buildCompareRows(
      'DIAGNOSIS_ICD11',
      { names: '心肌损害、肝功能异常', missing_count: 2 },
      {}
    )
    expect(rows[0].current).toBe('2 个病名')
    expect(rows[0].attention).toBe(true)
    expect(rows[1].current).toBe('2')
  })

  it('uses event title as the evidence highlight term', () => {
    expect(
      reviewHighlightTerms(
        'EVENT_REVIEW',
        { event_title: '心脏彩超' },
        {}
      )
    ).toEqual(['心脏彩超'])
  })
})
