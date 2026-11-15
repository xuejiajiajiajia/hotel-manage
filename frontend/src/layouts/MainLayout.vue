<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import * as icons from '@element-plus/icons-vue'
import { pages } from '../router'
import { useAuthStore } from '../stores/auth'
import { clock, displayNow } from '../clock'
import { enterSim } from '../sim'
import ChangePasswordDialog from '../components/ChangePasswordDialog.vue'
import SimBar from '../components/SimBar.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

// 管理员专属的菜单，前台看不到
const menu = computed(() => pages.filter((p) => p.meta.menu && (!p.meta.admin || auth.isAdmin)))
const showPassword = ref(false)
const active = computed(() => route.meta.active || route.name)
const sim = computed(() => clock.mode === 'sim')

// 顶栏的时钟：以后端最近一次给的时间为基准，每秒刷新一次显示
const tick = ref(0)
const timeText = computed(() => (tick.value, clock.now, displayNow()))
let timer
onMounted(() => (timer = setInterval(() => tick.value++, 1000)))
onBeforeUnmount(() => clearInterval(timer))

const entering = ref(false)
async function enter() {
  entering.value = true
  await enterSim(auth.isAdmin)
  entering.value = false
}

async function logout() {
  await auth.logout()
  router.push({ name: 'login' })
}
</script>

<template>
  <div class="shell" :class="{ sim }">
    <SimBar v-if="sim" :time="timeText" />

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
            <span class="clock num" :title="sim ? '推演时间，来自后端' : '当前时间，来自后端'">
              <el-icon><icons.Clock /></el-icon>{{ timeText }}
            </span>
            <el-button v-if="!sim" size="small" :loading="entering" @click="enter">进入推演</el-button>
            <span class="divider" />
            <el-icon><icons.Avatar /></el-icon>
            <span>{{ auth.user?.real_name }}</span>
            <el-tag size="small" :type="auth.isAdmin ? 'danger' : 'primary'" effect="plain">{{ auth.user?.role }}</el-tag>
            <el-button link type="primary" @click="showPassword = true">修改密码</el-button>
            <el-button link type="primary" style="margin-left: 0" @click="logout">退出登录</el-button>
          </div>
        </el-header>
        <el-main class="main">
          <!-- epoch 变化（切换模式、拨时间）时整个页面重新创建，重新向后端取数据 -->
          <router-view :key="`${route.fullPath}#${clock.epoch}`" />
        </el-main>
      </el-container>
    </el-container>

    <ChangePasswordDialog v-model="showPassword" />
  </div>
</template>

<style scoped>
.shell { height: 100%; display: flex; flex-direction: column; }
.layout { flex: 1; min-height: 0; }
.aside { background: #1d2b3a; display: flex; flex-direction: column; }
.shell.sim .aside { background: #3b2a12; }
.brand { height: 56px; display: flex; align-items: center; gap: 8px; padding: 0 20px; color: #fff; font-size: 16px; font-weight: 600; letter-spacing: 1px; }
.menu { border-right: none; background: transparent; flex: 1;
  --el-menu-bg-color: transparent; --el-menu-text-color: #b8c4d2; --el-menu-hover-bg-color: rgba(255, 255, 255, .08); --el-menu-active-color: #fff; }
.menu :deep(.el-menu-item.is-active) { background: #2f6fed; }
.shell.sim .menu :deep(.el-menu-item.is-active) { background: #ad6800; }
.header { height: 56px; background: #fff; display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid #ebeef5; }
.crumb { font-size: 15px; color: #606266; }
.who { display: flex; align-items: center; gap: 8px; font-size: 14px; }
.clock { display: inline-flex; align-items: center; gap: 6px; color: #606266; }
.shell.sim .clock { color: #ad4e00; font-weight: 600; }
.divider { width: 1px; height: 18px; background: #dcdfe6; margin: 0 6px; }
.main { padding: 20px; }
</style>
