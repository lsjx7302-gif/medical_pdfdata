import { useAuthStore } from '@/stores/auth'
import { roleCan, type Action } from '@/auth/permissions'

export function usePermission() {
  const auth = useAuthStore()
  return {
    can: (action: Action): boolean => roleCan(action, auth.user?.role)
  }
}
