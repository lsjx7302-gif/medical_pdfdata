import type { Role } from '@/api/types'

/**
 * Single source of truth for UI permissions.
 *
 * Pages and components must use `can('action')` (or the `v-can` directive)
 * instead of comparing roles. When permissions become granular, only this
 * file's `roleCan` implementation needs to change.
 */
export type Action =
  | 'dashboard.read'
  | 'patient.read'
  | 'patient.edit'
  | 'visit.read'
  | 'artifact.download'
  | 'extraction.read'
  | 'extraction.write'
  | 'review.read'
  | 'review.write'
  | 'review.sync'
  | 'clinical.write'
  | 'manualchange.read'
  | 'manualchange.write'
  | 'rebuild.read'
  | 'rebuild.write'
  | 'terminology.read'
  | 'terminology.write'
  | 'terminology.enqueue'
  | 'catalog.import'
  | 'user.manage'
  | 'audit.read'
  | 'system.read'

export interface FeatureFlags {
  artifactViewer: boolean
  patientEditReviewer: boolean
  extractionUpload: boolean
  systemStatus: boolean
}

const BASE_ACTIONS: Record<Role, Action[]> = {
  VIEWER: [
    'dashboard.read',
    'patient.read',
    'visit.read',
    'extraction.read',
    'review.read',
    'manualchange.read',
    'rebuild.read',
    'terminology.read'
  ],
  REVIEWER: [
    'dashboard.read',
    'patient.read',
    'patient.edit',
    'visit.read',
    'artifact.download',
    'extraction.read',
    'extraction.write',
    'review.read',
    'review.write',
    'clinical.write',
    'manualchange.read',
    'manualchange.write',
    'rebuild.read',
    'rebuild.write',
    'terminology.read',
    'terminology.write'
  ],
  ADMIN: [
    'dashboard.read',
    'patient.read',
    'patient.edit',
    'visit.read',
    'artifact.download',
    'extraction.read',
    'extraction.write',
    'review.read',
    'review.write',
    'review.sync',
    'clinical.write',
    'manualchange.read',
    'manualchange.write',
    'rebuild.read',
    'rebuild.write',
    'terminology.read',
    'terminology.write',
    'terminology.enqueue',
    'catalog.import',
    'user.manage',
    'audit.read',
    'system.read'
  ]
}

export function featureFlags(): FeatureFlags {
  return {
    artifactViewer:
      import.meta.env.VITE_FEATURE_ARTIFACT_VIEWER === 'true',
    patientEditReviewer:
      import.meta.env.VITE_FEATURE_PATIENT_EDIT_REVIEWER !== 'false',
    extractionUpload:
      import.meta.env.VITE_FEATURE_EXTRACTION_UPLOAD !== 'false',
    systemStatus:
      import.meta.env.VITE_FEATURE_SYSTEM_STATUS === 'true'
  }
}

export function roleCan(
  action: Action,
  role: Role | null | undefined,
  flags: FeatureFlags = featureFlags()
): boolean {
  if (!role) {
    return false
  }
  const actions = new Set<Action>(BASE_ACTIONS[role] ?? [])
  if (role === 'VIEWER' && flags.artifactViewer) {
    actions.add('artifact.download')
  }
  if (role === 'REVIEWER' && !flags.patientEditReviewer) {
    actions.delete('patient.edit')
  }
  if (role === 'REVIEWER' && !flags.extractionUpload) {
    actions.delete('extraction.write')
  }
  if (role === 'ADMIN' && !flags.systemStatus) {
    actions.delete('system.read')
  }
  return actions.has(action)
}

export const ROLE_LABELS: Record<Role, string> = {
  VIEWER: '只读',
  REVIEWER: '审核员',
  ADMIN: '管理员'
}
