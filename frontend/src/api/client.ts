import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'
import {
  clearSession,
  getAccessToken,
  getRefreshToken,
  setTokens
} from '@/auth/session'
import type { TokenResponse } from './types'

const baseURL = import.meta.env.VITE_API_BASE_URL || '/api/v1'

export const http = axios.create({
  baseURL,
  timeout: 30_000
})

http.interceptors.request.use((config) => {
  const token = getAccessToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

let refreshing: Promise<string | null> | null = null

async function refreshAccessToken(): Promise<string | null> {
  const refreshToken = getRefreshToken()
  if (!refreshToken) {
    return null
  }
  try {
    const { data } = await axios.post<TokenResponse>(
      `${baseURL}/auth/refresh`,
      { refreshToken }
    )
    setTokens(data.accessToken, data.refreshToken)
    return data.accessToken
  } catch {
    clearSession()
    return null
  }
}

http.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as
      | (InternalAxiosRequestConfig & { _retry?: boolean })
      | undefined
    const isAuthCall = config?.url?.includes('/auth/') ?? false
    if (
      !config ||
      error.response?.status !== 401 ||
      config._retry ||
      isAuthCall
    ) {
      return Promise.reject(error)
    }

    config._retry = true
    refreshing ??= refreshAccessToken().finally(() => {
      refreshing = null
    })
    const token = await refreshing
    if (!token) {
      if (window.location.pathname !== '/login') {
        window.location.assign('/login')
      }
      return Promise.reject(error)
    }
    config.headers.Authorization = `Bearer ${token}`
    return http(config)
  }
)

export function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as
      | { message?: string; error?: string; detail?: string }
      | undefined
    return (
      data?.message ||
      data?.error ||
      data?.detail ||
      error.message ||
      '请求失败'
    )
  }
  return error instanceof Error ? error.message : '请求失败'
}
