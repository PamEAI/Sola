import type { Directive } from 'vue'
import { useAuthStore } from '@/stores/auth'

export const permission: Directive = {
  mounted(el, binding) {
    const authStore = useAuthStore()
    const requiredRoles = binding.value as string[]
    if (!requiredRoles || requiredRoles.length === 0) return

    const hasRole = requiredRoles.includes(authStore.userInfo?.role || '')
    if (!hasRole) {
      el.parentNode?.removeChild(el)
    }
  },
}
