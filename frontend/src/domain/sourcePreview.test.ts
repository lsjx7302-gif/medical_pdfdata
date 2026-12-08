import { describe, expect, it } from 'vitest'
import { sourceSnippets } from './sourcePreview'

describe('source preview helpers', () => {
  it('flattens blood pressure, diagnosis and lab snippets', () => {
    const snippets = sourceSnippets({
      blood_pressure: [
        {
          blood_pressure_value: '115/64mmHg',
          detection_time: '2026-05-01T08:00:00',
          source_text: '血压 115/64mmHg'
        }
      ],
      diagnosis: [
        {
          disease_name: '高血压',
          diagnosis_time: '2026-05-02T09:00:00',
          diagnosis_basis: '既往高血压病史'
        }
      ],
      lab_result: [
        {
          item_name: '肌酐',
          value: '186',
          unit: 'μmol/L',
          measurement_time: '2026-05-03T07:30:00',
          source_text: '肌酐 186μmol/L'
        }
      ]
    })

    expect(snippets.map((item) => item.type)).toEqual([
      '血压',
      '诊断',
      '检验'
    ])
    expect(snippets[0].snippet).toBe('血压 115/64mmHg')
    expect(snippets[1].snippet).toBe('既往高血压病史')
    expect(snippets[2].snippet).toBe('肌酐 186μmol/L')
  })

  it('falls back to names when source snippets are missing', () => {
    const snippets = sourceSnippets({
      blood_pressure: [{ blood_pressure_value: '120/80mmHg' }],
      diagnosis: [{ disease_name: '糖尿病' }],
      lab_result: [{ item_name: '血糖', value: '5.6', unit: 'mmol/L' }]
    })

    expect(snippets[0].snippet).toBe('120/80mmHg')
    expect(snippets[1].snippet).toBe('糖尿病')
    expect(snippets[2].snippet).toBe('血糖 5.6 mmol/L')
  })

  it('returns an empty list when there are no report rows', () => {
    expect(sourceSnippets({})).toEqual([])
  })
})
