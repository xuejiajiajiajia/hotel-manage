<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import * as icons from '@element-plus/icons-vue'
import { pages } from '../router'
import { useAuthStore } from '../stores/auth'
import ChangePasswordDialog from '../components/ChangePasswordDialog.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

// 管理员专属的菜单，前台看不到
const menu = computed(() => pages.filter((p) => p.meta.menu && (!p.meta.admin || auth.isAdmin)))
const showPassword = ref(false)
const active = computed(() => route.meta.active || route.name)

async function logout() {
  await auth.logout()
  router.push({ name: 'login' })
}
</script>

<template>
  <el-container class="layout">
    <el-aside width="200px" class="aside">
      <div class="brand">
        <el-icon :size="20"><icons.School /></el-icon>
        <span>宾馆客房管理</span>
      </div>
      <el-menu :default-active="active" class="menu" @select="(name) => router.push({ name })">
        <el-menu-item v-for="p in menu" :key="p.name" :index="p.name">
          <el-icon><component :is="icons[p.meta.icon]" /></el-icon>
          <span>{{ p.meta.title }}</span>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="header">
        <span class="crumb">{{ route.meta.title }}</span>
        <div class="who">
          <el-icon><icons.Avatar /></el-icon>
          <span>{{ auth.user?.real_name }}</span>
          <el-tag size="small" :type="auth.isAdmin ? 'danger' : 'primary'" effect="plain">{{ auth.user?.role }}</el-tag>
          <el-button link type="primary" @click="showPassword = true">修改密码</el-button>
          <el-button link type="primary" style="margin-left: 0" @click="logout">退出登录</el-button>
        </div>
      </el-header>
      <el-main class="main">
        <router-view :key="route.fullPath" />
      </el-main>
    </el-container>
    <ChangePasswordDialog v-model="showPassword" />
  </el-container>
</template>

<style scoped>
.layout { height: 100%; }
.aside { background: #1d2b3a; display: flex; flex-direction: column; }
.brand { height: 56px; display: flex; align-items: center; gap: 8px; padding: 0 20px; color: #fff; font-size: 16px; font-weight: 600; letter-spacing: 1px; }
.menu { border-right: none; background: transparent; flex: 1;
  --el-menu-bg-color: transparent; --el-menu-text-color: #b8c4d2; --el-menu-hover-bg-color: #263749; --el-menu-active-color: #fff; }
.menu :deep(.el-menu-item.is-active) { background: #2f6fed; }
.header { height: 56px; background: #fff; display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid #ebeef5; }
.crumb { font-size: 15px; color: #606266; }
.who { display: flex; align-items: center; gap: 8px; font-size: 14px; }
.main { padding: 20px; }
</style>
