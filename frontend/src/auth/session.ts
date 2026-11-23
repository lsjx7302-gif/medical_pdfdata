import type { User } from '@/api/types'

const REFRESH_TOKEN_KEY = 'medical.refreshToken'

let accessToken: string | null = null
let currentUser: User | null = null

export function getAccessToken(): string | null {
  return accessToken
}

export function getRefreshToken(): string | null {
  try {
    return sessionStorage.getItem(REFRESH_TOKEN_KEY)
  } catch {
    return null
  }
}

export function getUser(): User | null {
  return currentUser
}

export function setTokens(access: string, refresh: string): void {
  accessToken = access
  try {
    sessionStorage.setItem(REFRESH_TOKEN_KEY, refresh)
  } catch {
    // Private mode / blocked storage: keep the in-memory token only.
  }
}

export function setSession(
  tokens: { accessToken: string; refreshToken: string },
  user?: User
): void {
  setTokens(tokens.accessToken, tokens.refreshToken)
  if (user) {
    currentUser = user
  }
}

export function clearSession(): void {
  accessToken = null
  currentUser = null
  try {
    sessionStorage.removeItem(REFRESH_TOKEN_KEY)
  } catch {
    // ignore
  }
}
