import { describe, expect, it } from 'vitest'
import { formatCell, formatDateTime } from './display'

describe('clinical time display', () => {
  it('shows only the date when precision is day-level', () => {
    expect(formatDateTime('2026-05-01 00:00:00', 'day'))
      .toBe('2026-05-01')
    expect(formatDateTime('2026-05-01 00:00:00', 'unknown'))
      .toBe('2026-05-01')
    expect(formatDateTime('2026-05-01 08:30:00', 'approximate'))
      .toBe('2026-05-01')
  })

  it('treats an unlabelled midnight value as date-only', () => {
    expect(formatDateTime('2026-05-01 00:00:00')).toBe('2026-05-01')
  })

  it('keeps hour/minute when the precision has a time part', () => {
    expect(formatDateTime('2026-05-01 08:30:00', 'minute'))
      .toBe('2026-05-01 08:30')
    expect(formatDateTime('2026-05-01T08:30:00', 'hour'))
      .toBe('2026-05-01 08:30')
    expect(formatDateTime('2026-05-01 08:30:45', 'second'))
      .toBe('2026-05-01 08:30')
  })

  it('passes precision through the generic cell formatter', () => {
    expect(formatCell('measurement_time', '2026-05-01 00:00:00', 'day'))
      .toBe('2026-05-01')
    expect(formatCell('measurement_time', '2026-05-01 08:30:00'))
      .toBe('2026-05-01 08:30')
  })
})
