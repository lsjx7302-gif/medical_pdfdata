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

/**
 * Blob downloads turn error responses into Blobs, so the normal
 * `errorMessage` cannot read the backend `{code,message,details}` body.
 */
export async function blobErrorMessage(error: unknown): Promise<string> {
  if (axios.isAxiosError(error) && error.response?.data instanceof Blob) {
    const status = error.response.status
    try {
      const text = await error.response.data.text()
      const data = JSON.parse(text) as {
        message?: string
        error?: string
        detail?: string
      }
      return (
        data.message ||
        data.error ||
        data.detail ||
        `下载失败（HTTP ${status}）`
      )
    } catch {
      return `下载失败（HTTP ${status}）`
    }
  }
  return errorMessage(error)
}
