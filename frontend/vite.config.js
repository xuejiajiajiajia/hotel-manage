import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    // 接通后端后，浏览器发往 /api 的请求由开发服务器转发给 Flask，避免跨域
    proxy: {
      '/api': 'http://127.0.0.1:5000',
    },
  },
})
