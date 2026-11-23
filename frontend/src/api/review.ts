import { http } from './client'
import type { ReviewStats } from './types'

export function getReviewStats(): Promise<ReviewStats> {
  return http
    .get<ReviewStats>('/reviews/stats')
    .then((response) => response.data)
}
