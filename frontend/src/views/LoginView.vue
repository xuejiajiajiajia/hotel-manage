<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { attempt } from '../utils/feedback'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const form = reactive({ account: '', password: '' })
const loading = ref(false)

async function submit() {
  if (!form.account || !form.password) return
  loading.value = true
  const { ok } = await attempt(() => auth.login(form.account, form.password))
  loading.value = false
  if (ok) router.push(route.query.redirect || '/')
}

// 演示账号的提示只在占位模式（npm run dev:mock）下显示，密码对应占位数据
const showDemo = import.meta.env.VITE_USE_MOCK === '1'
const demoAccounts = [
  { role: '管理员', account: 'admin', password: 'admin123' },
  { role: '前台', account: 'front01', password: '123456' },
]
function fill(a) {
  form.account = a.account
  form.password = a.password
}
</script>

<template>
  <div class="login">
    <div class="card">
      <h1>宾馆客房管理系统</h1>
      <p class="muted">请使用操作员账号登录</p>
      <el-form label-position="top" @submit.prevent="submit">
        <el-form-item label="账号">
          <el-input v-model="form.account" size="large" placeholder="请输入账号" autofocus />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="form.password" size="large" type="password" show-password placeholder="请输入密码" @keyup.enter="submit" />
        </el-form-item>
        <el-button type="primary" size="large" :loading="loading" style="width: 100%" @click="submit">登录</el-button>
      </el-form>

      <div v-if="showDemo" class="demo">
        <div class="hint">演示账号（点击填入）</div>
        <div v-for="a in demoAccounts" :key="a.account" class="demo-row" @click="fill(a)">
          <el-tag size="small" :type="a.role === '管理员' ? 'danger' : 'primary'" effect="plain">{{ a.role }}</el-tag>
          <span>{{ a.account }} / {{ a.password }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.login { height: 100%; display: flex; align-items: center; justify-content: center; background: linear-gradient(135deg, #1d2b3a 0%, #2f4a6b 100%); }
.card { width: 360px; background: #fff; border-radius: 8px; padding: 36px 36px 28px; box-shadow: 0 12px 32px rgba(0, 0, 0, .25); }
h1 { margin: 0 0 6px; font-size: 22px; }
.muted { margin: 0 0 24px; font-size: 13px; }
.demo { margin-top: 24px; padding-top: 16px; border-top: 1px dashed #dcdfe6; }
.demo-row { display: flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 13px; color: #606266; cursor: pointer; }
.demo-row:hover { color: #2f6fed; }
</style>
