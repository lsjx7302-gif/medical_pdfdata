import { http } from './client'

export interface SystemStatus {
  status: string
  checked_at: string
  java: Record<string, unknown>
  database: Record<string, unknown>
  python: Record<string, unknown>
  icd11: Record<string, unknown>
  config: Record<string, unknown>
}

export function getSystemStatus(): Promise<SystemStatus> {
  return http
    .get<SystemStatus>('/system/status')
    .then((response) => response.data)
}
