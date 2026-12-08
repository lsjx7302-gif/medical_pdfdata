import { http } from './client'
import type { DashboardSummary } from './types'

export function getDashboardSummary(): Promise<DashboardSummary> {
  return http
    .get<DashboardSummary>('/dashboard/summary')
    .then((response) => response.data)
}
