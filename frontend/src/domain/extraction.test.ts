import { describe, expect, it } from 'vitest'
import {
  extractionCounts,
  extractionDuration,
  extractionStatusLabel,
  extractionStatusType,
  formatFileSize
} from './extraction'

describe('extraction history helpers', () => {
  it('translates status labels and tag types', () => {
    expect(extractionStatusLabel('RUNNING')).toBe('运行中')
    expect(extractionStatusLabel('SUCCEEDED')).toBe('成功')
    expect(extractionStatusLabel('FAILED')).toBe('失败')
    expect(extractionStatusType('SUCCEEDED')).toBe('success')
    expect(extractionStatusType('RUNNING')).toBe('warning')
    expect(extractionStatusType('FAILED')).toBe('danger')
  })

  it('reads report row counts from a summary', () => {
    expect(
      extractionCounts({
        report_row_counts: {
          blood_pressure: 19,
          diagnosis: 47,
          lab_result: 406,
          summary: 1
        }
      })
    ).toEqual({
      blood_pressure: 19,
      diagnosis: 47,
      lab_result: 406,
      summary: 1
    })
    expect(extractionCounts(null)).toEqual({
      blood_pressure: 0,
      diagnosis: 0,
      lab_result: 0,
      summary: 0
    })
  })

  it('formats file sizes', () => {
    expect(formatFileSize(512)).toBe('512 B')
    expect(formatFileSize(2048)).toBe('2.0 KB')
    expect(formatFileSize(3 * 1024 * 1024)).toBe('3.00 MB')
    expect(formatFileSize(null)).toBe('—')
  })

  it('computes duration from started and finished timestamps', () => {
    expect(
      extractionDuration({
        status: 'SUCCEEDED',
        started_at: '2026-12-02T10:00:00',
        finished_at: '2026-12-02T10:00:03'
      })
    ).toBe('3.0 s')
    expect(
      extractionDuration({
        status: 'RUNNING',
        started_at: '2026-12-02T10:00:00',
        finished_at: null
      })
    ).toBe('进行中')
    expect(extractionDuration({ status: 'FAILED' })).toBe('—')
  })
})
