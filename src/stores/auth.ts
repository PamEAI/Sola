import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { authApi } from '@/api/auth'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string>(localStorage.getItem('sola_token') || '')
  const userInfo = ref<{
    id: string
    username: string
    email: string | null
    role: string
  } | null>(null)

  const isLoggedIn = computed(() => !!token.value && !!userInfo.value)
  const isAdmin = computed(() => userInfo.value?.role === 'admin')
  const username = computed(() => userInfo.value?.username || '')

  function setToken(newToken: string) {
    token.value = newToken
    localStorage.setItem('sola_token', newToken)
  }

  function clearToken() {
    token.value = ''
    userInfo.value = null
    localStorage.removeItem('sola_token')
  }

  async function login(username: string, password: string) {
    const res = await authApi.login({ username, password })
    setToken(res.access_token)
    userInfo.value = res.user
    return res
  }

  async function register(username: string, password: string, email?: string) {
    const res = await authApi.register({ username, password, email })
    setToken(res.access_token)
    userInfo.value = res.user
    return res
  }

  async function fetchUser() {
    if (!token.value) return
    try {
      const user = await authApi.getMe()
      userInfo.value = user
    } catch {
      clearToken()
    }
  }

  function logout() {
    clearToken()
  }

  return {
    token,
    userInfo,
    isLoggedIn,
    isAdmin,
    username,
    setToken,
    clearToken,
    login,
    register,
    fetchUser,
    logout,
  }
})
