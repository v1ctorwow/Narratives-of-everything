import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { authApi } from '@/api'
import { clearToken, getToken, setToken } from '@/api/http'

export const useAuthStore = defineStore('auth', () => {
  const token = ref(getToken())
  const username = ref(localStorage.getItem('narratives_user') || '')
  const isLoggedIn = computed(() => Boolean(token.value))

  function apply(accessToken: string, name?: string) {
    token.value = accessToken
    setToken(accessToken)
    if (name) {
      username.value = name
      localStorage.setItem('narratives_user', name)
    }
  }

  async function login(name: string, password: string) {
    const data = await authApi.login({ username: name, password })
    apply(data.access_token, name)
  }

  async function register(name: string, password: string, email?: string) {
    const data = await authApi.register({ username: name, password, email })
    apply(data.access_token, name)
  }

  function logout() {
    clearToken()
    token.value = ''
    username.value = ''
    localStorage.removeItem('narratives_user')
  }

  return { token, username, isLoggedIn, login, register, logout }
})
