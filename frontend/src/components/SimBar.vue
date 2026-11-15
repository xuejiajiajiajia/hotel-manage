<script setup>
// 推演模式下的顶部通栏：醒目地告诉操作员“这不是真实数据”，并提供拨时间、重建、丢弃、退出。
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { getSandbox } from '../api/clock'
import { clock } from '../clock'
import { advanceSim, discardSim, exitSim, recreateSim } from '../sim'
import { useAuthStore } from '../stores/auth'

defineProps({ time: { type: String, default: '' } }) // 顶栏走秒的时钟，由布局传入

const auth = useAuthStore()
const sandbox = ref(null) // { exists, created_at, now, offset_seconds }
const amount = ref(1)
const unit = ref(86400) // 界面上按“小时 / 天”输入，换算成秒提交
const busy = ref(false)

async function loadSandbox() {
  sandbox.value = await getSandbox().catch(() => null)
}
onMounted(loadSandbox)
watch(() => clock.epoch, loadSandbox)
// 推演库是共享的，别人可能拨了时间：每次换页面时顺便刷新一次“已拨快多久”
const route = useRoute()
watch(() => route.fullPath, loadSandbox)

async function advance(seconds, label) {
  busy.value = true
  const data = await advanceSim(seconds, label)
  busy.value = false
  if (data) sandbox.value = data
}
const advanceCustom = () => advance(amount.value * unit.value, `${amount.value} ${unit.value === 3600 ? '小时' : '天'}`)

async function recreate() {
  const data = await recreateSim()
  if (data) sandbox.value = data
}

// 已经拨快了多久
function offsetText(seconds) {
  if (!seconds) return '尚未拨动时间'
  const days = Math.floor(seconds / 86400)
  const hours = Math.floor((seconds % 86400) / 3600)
  return '已拨快 ' + [days ? `${days} 天` : '', hours ? `${hours} 小时` : ''].filter(Boolean).join(' ')
}
</script>

<template>
  <div class="simbar">
    <span class="badge">推演中</span>
    <span class="time num">推演时间 {{ time }}</span>
    <span v-if="sandbox?.exists" class="meta">
      {{ offsetText(sandbox.offset_seconds) }} · 副本创建于 {{ sandbox.created_at.replace('T', ' ') }}
    </span>
    <span class="note">这里的操作只改推演副本，不影响真实数据</span>
    <span class="spacer" />

    <template v-if="auth.isAdmin">
      <el-button size="small" :loading="busy" @click="advance(86400, '1 天')">+1 天</el-button>
      <el-input-number v-model="amount" size="small" :min="1" :max="365" :precision="0" controls-position="right" style="width: 86px" />
      <el-select v-model="unit" size="small" style="width: 76px">
        <el-option :value="3600" label="小时" />
        <el-option :value="86400" label="天" />
      </el-select>
      <el-button size="small" type="primary" :loading="busy" @click="advanceCustom">往前拨</el-button>
      <span class="sep" />
      <el-button size="small" @click="recreate">重新创建</el-button>
      <el-button size="small" type="danger" plain @click="discardSim">丢弃</el-button>
    </template>
    <span v-else class="note">拨时间、重建、丢弃由管理员操作</span>
    <el-button size="small" @click="exitSim">退出推演</el-button>
  </div>
</template>

<style scoped>
.simbar {
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  padding: 8px 16px; color: #3d2a00; font-size: 13px;
  background: repeating-linear-gradient(-45deg, #ffd666, #ffd666 14px, #ffc53d 14px, #ffc53d 28px);
  border-bottom: 2px solid #d48806;
}
.badge { background: #ad4e00; color: #fff; font-weight: 600; padding: 2px 10px; border-radius: 4px; letter-spacing: 2px; }
.time { font-size: 15px; font-weight: 600; }
.meta, .note { background: rgba(255, 255, 255, .55); padding: 1px 8px; border-radius: 4px; }
.spacer { flex: 1; }
.sep { width: 1px; height: 18px; background: #ad6800; opacity: .5; margin: 0 2px; }
.simbar .el-button + .el-button { margin-left: 0; }
</style>
