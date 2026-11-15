import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'

import App from './App.vue'
import router from './router'
import { ElMessage } from 'element-plus'
import { setSandboxMissingHandler, setUnauthorizedHandler } from './api/http'
import { setMode } from './clock'
import { reloadAfterModeChange } from './sim'
import { useAuthStore } from './stores/auth'
import './style.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(ElementPlus, { locale: zhCn })

// 任何接口返回 401（登录过期）时回到登录页
setUnauthorizedHandler(() => {
  useAuthStore().user = null
  setMode('normal')
  if (router.currentRoute.value.name !== 'login') router.push({ name: 'login' })
})

// 请求带了 X-Mode: sim 但副本不存在（还没创建，或被管理员丢弃了）：提示并切回正常模式
setSandboxMissingHandler(() => {
  setMode('normal')
  ElMessage.warning({ message: '推演尚未开始或已被丢弃，已切回正常模式', duration: 5000, showClose: true })
  reloadAfterModeChange()
})

app.mount('#app')
