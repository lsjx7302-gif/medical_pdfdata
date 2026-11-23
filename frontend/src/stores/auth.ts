import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import * as authApi from '@/api/auth'
import type { User } from '@/api/types'
import {
  clearSession,
  getAccessToken,
  getRefreshToken,
  getUser,
  setSession
} from '@/auth/session'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(getUser())
  const initialized = ref(false)
  const isAuthenticated = computed(
    () => Boolean(user.value && getAccessToken())
  )

  async function login(username: string, password: string): Promise<void> {
    const tokens = await authApi.login(username, password)
    setSession(
      {
        accessToken: tokens.accessToken,
        refreshToken: tokens.refreshToken
      },
      tokens.user
    )
    user.value = tokens.user
  }

  /**
   * Restore an access token from the session refresh token after a page
   * reload. Access tokens intentionally stay in memory only.
   */
  async function bootstrap(): Promise<void> {
    if (initialized.value) {
      return
    }
    initialized.value = true
    const refreshToken = getRefreshToken()
    if (!refreshToken) {
      return
    }
    try {
      const tokens = await authApi.refresh(refreshToken)
      setSession(
        {
          accessToken: tokens.accessToken,
          refreshToken: tokens.refreshToken
        },
        tokens.user
      )
      user.value = tokens.user
    } catch {
      clearSession()
      user.value = null
    }
  }

  async function logout(): Promise<void> {
    const refreshToken = getRefreshToken()
    try {
      if (refreshToken) {
        await authApi.logout(refreshToken)
      }
    } finally {
      clearSession()
      user.value = null
    }
  }

  async function reloadUser(): Promise<void> {
    user.value = await authApi.me()
  }

  return {
    user,
    initialized,
    isAuthenticated,
    login,
    bootstrap,
    logout,
    reloadUser
  }
})
