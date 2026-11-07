import { defineStore } from 'pinia'
import { http } from '../api'

export const useAuth = defineStore('auth', {
  state: () => ({ user: null, lookups: null }),
  getters: {
    role: (s) => s.user?.role,
    isEditor: (s) => ['EDITOR', 'ADMIN'].includes(s.user?.role),
    isReviewer: (s) => ['REVIEWER', 'ADMIN'].includes(s.user?.role),
    isAdmin: (s) => s.user?.role === 'ADMIN',
  },
  actions: {
    async login(username, password) {
      const { data } = await http.post('/auth/login/', { username, password })
      localStorage.setItem('token', data.token); this.user = data.user
    },
    async restore() {
      if (this.user || !localStorage.getItem('token')) return
      try { this.user = (await http.get('/auth/me/')).data } catch { localStorage.removeItem('token') }
    },
    async logout() {
      try { await http.post('/auth/logout/') } catch { /* bỏ qua */ }
      localStorage.removeItem('token'); this.user = null; location.href = '/dang-nhap'
    },
    async loadLookups() {
      if (!this.lookups) this.lookups = (await http.get('/danh-muc/')).data
      return this.lookups
    },
  },
})
