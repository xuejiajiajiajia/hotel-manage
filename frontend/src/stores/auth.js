import { defineStore } from 'pinia'
import * as authApi from '../api/auth'
import { setMode } from '../clock'

/** 当前登录的操作员。菜单和路由守卫都看这里的 role。 */
export const useAuthStore = defineStore('auth', {
  state: () => ({
    user: null, // { user_id, account, real_name, role }
    loaded: false, // 是否已经向后端问过“我是谁”
  }),
  getters: {
    isAdmin: (state) => state.user?.role === '管理员',
  },
  actions: {
    /** 刷新页面后恢复登录状态；没登录时保持 user 为 null */
    async restore() {
      try {
        this.user = await authApi.getCurrentUser()
      } catch {
        this.user = null
      }
      this.loaded = true
    },
    async login(account, password) {
      this.user = await authApi.login(account, password)
      this.loaded = true
    },
    async logout() {
      await authApi.logout().catch(() => {})
      this.user = null
      setMode('normal') // 退出登录同时退出推演，下次登录从正常模式开始
    },
  },
})
