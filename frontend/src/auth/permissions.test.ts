import { describe, expect, it } from 'vitest'
import { roleCan, type FeatureFlags } from './permissions'

const DEFAULT_FLAGS: FeatureFlags = {
  artifactViewer: false,
  patientEditReviewer: true,
  extractionUpload: true,
  systemStatus: false
}

describe('roleCan', () => {
  it('keeps VIEWER read-only', () => {
    expect(roleCan('patient.read', 'VIEWER', DEFAULT_FLAGS)).toBe(true)
    expect(roleCan('review.read', 'VIEWER', DEFAULT_FLAGS)).toBe(true)
    expect(roleCan('review.write', 'VIEWER', DEFAULT_FLAGS)).toBe(false)
    expect(roleCan('clinical.write', 'VIEWER', DEFAULT_FLAGS)).toBe(false)
    expect(roleCan('user.manage', 'VIEWER', DEFAULT_FLAGS)).toBe(false)
  })

  it('allows REVIEWER to write clinical data and audit tasks', () => {
    expect(roleCan('review.write', 'REVIEWER', DEFAULT_FLAGS)).toBe(true)
    expect(roleCan('clinical.write', 'REVIEWER', DEFAULT_FLAGS)).toBe(true)
    expect(roleCan('artifact.download', 'REVIEWER', DEFAULT_FLAGS)).toBe(true)
    expect(roleCan('patient.edit', 'REVIEWER', DEFAULT_FLAGS)).toBe(true)
    expect(roleCan('user.manage', 'REVIEWER', DEFAULT_FLAGS)).toBe(false)
    expect(roleCan('audit.read', 'REVIEWER', DEFAULT_FLAGS)).toBe(false)
    expect(roleCan('review.sync', 'REVIEWER', DEFAULT_FLAGS)).toBe(false)
  })

  it('allows ADMIN to manage users and audit', () => {
    expect(roleCan('user.manage', 'ADMIN', DEFAULT_FLAGS)).toBe(true)
    expect(roleCan('audit.read', 'ADMIN', DEFAULT_FLAGS)).toBe(true)
    expect(roleCan('review.sync', 'ADMIN', DEFAULT_FLAGS)).toBe(true)
  })

  it('honours feature flags without changing pages', () => {
    expect(
      roleCan('artifact.download', 'VIEWER', {
        ...DEFAULT_FLAGS,
        artifactViewer: true
      })
    ).toBe(true)
    expect(
      roleCan('patient.edit', 'REVIEWER', {
        ...DEFAULT_FLAGS,
        patientEditReviewer: false
      })
    ).toBe(false)
    expect(
      roleCan('extraction.write', 'REVIEWER', {
        ...DEFAULT_FLAGS,
        extractionUpload: false
      })
    ).toBe(false)
    expect(roleCan('system.read', 'ADMIN', DEFAULT_FLAGS)).toBe(false)
    expect(
      roleCan('system.read', 'ADMIN', {
        ...DEFAULT_FLAGS,
        systemStatus: true
      })
    ).toBe(true)
  })

  it('denies everything without a role', () => {
    expect(roleCan('dashboard.read', null, DEFAULT_FLAGS)).toBe(false)
    expect(roleCan('dashboard.read', undefined, DEFAULT_FLAGS)).toBe(false)
  })
})
