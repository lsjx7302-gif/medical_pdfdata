import { http } from './client'
import type { TokenResponse, User } from './types'

export function login(username: string, password: string): Promise<TokenResponse> {
  return http
    .post<TokenResponse>('/auth/login', { username, password })
    .then((response) => response.data)
}

export function refresh(refreshToken: string): Promise<TokenResponse> {
  return http
    .post<TokenResponse>('/auth/refresh', { refreshToken })
    .then((response) => response.data)
}

export async function logout(refreshToken: string): Promise<void> {
  await http.post('/auth/logout', { refreshToken })
}

export function me(): Promise<User> {
  return http.get<User>('/auth/me').then((response) => response.data)
}
