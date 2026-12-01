import { describe, expect, it } from 'vitest'
import { fileNameFromDisposition } from './download'

describe('fileNameFromDisposition', () => {
  it('reads the ASCII filename', () => {
    expect(
      fileNameFromDisposition(
        'attachment; filename="visit-1-json.json"',
        'fallback.json'
      )
    ).toBe('visit-1-json.json')
  })

  it('prefers the RFC 5987 UTF-8 filename', () => {
    expect(
      fileNameFromDisposition(
        "attachment; filename=\"visit.zip\"; filename*=UTF-8''%E4%BD%8F%E9%99%A2-csv.zip",
        'fallback.zip'
      )
    ).toBe('住院-csv.zip')
  })

  it('falls back when the header is missing', () => {
    expect(fileNameFromDisposition(undefined, 'fallback.zip')).toBe(
      'fallback.zip'
    )
  })

  it('falls back when the header has no filename', () => {
    expect(fileNameFromDisposition('attachment', 'fallback.json')).toBe(
      'fallback.json'
    )
  })

  it('uses the ASCII filename when the UTF-8 value is malformed', () => {
    expect(
      fileNameFromDisposition(
        "attachment; filename=\"raw.json\"; filename*=UTF-8''%E0%A4%A",
        'fallback.json'
      )
    ).toBe('raw.json')
  })
})
