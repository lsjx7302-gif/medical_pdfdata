import { http } from './client'
import type { TerminologyStats } from './types'

export function getTerminologyStats(): Promise<TerminologyStats> {
  return http
    .get<TerminologyStats>('/terminology/reviews/stats')
    .then((response) => response.data)
}
