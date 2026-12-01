import { http } from './client'
import type { Role } from './types'

export interface UserSummary {
  id: number
  username: string
  displayName: string | null
  role: Role
  enabled: boolean
  lastLoginAt: string | null
  createdAt: string | null
}

export interface CreateUserPayload {
  username: string
  password: string
  displayName?: string
  role: Role
}

export interface UpdateUserPayload {
  displayName?: string
  role?: Role
  enabled?: boolean
}

export function listUsers(): Promise<UserSummary[]> {
  return http
    .get<UserSummary[]>('/users')
    .then((response) => response.data)
}

export function createUser(payload: CreateUserPayload): Promise<UserSummary> {
  return http
    .post<UserSummary>('/users', payload)
    .then((response) => response.data)
}

export function updateUser(
  id: number,
  payload: UpdateUserPayload
): Promise<UserSummary> {
  return http
    .patch<UserSummary>(`/users/${id}`, payload)
    .then((response) => response.data)
}

export function resetUserPassword(
  id: number,
  newPassword: string
): Promise<void> {
  return http
    .post<void>(`/users/${id}/reset-password`, { newPassword })
    .then(() => undefined)
}
