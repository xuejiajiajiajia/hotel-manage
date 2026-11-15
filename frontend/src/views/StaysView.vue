<script setup>
// 入住管理：在住 / 已退房列表，散客开房。具体操作在入住单详情页里做。
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { listStays } from '../api/stays'
import { attempt } from '../utils/feedback'
import { today } from '../utils/date'
import { STAY_STATUS_TYPE, yuan } from '../utils/format'
import OpenRoomDialog from '../components/OpenRoomDialog.vue'

const router = useRouter()
const status = ref('在住')
const list = ref([])
const loading = ref(false)
const showOpenRoom = ref(false)

async function load() {
  loading.value = true
  const { ok, data } = await attempt(() => listStays(status.value || undefined))
  loading.value = false
  if (ok) list.value = data
}
onMounted(load)

const open = (row) => router.push({ name: 'stay-detail', params: { id: row.stay_id } })
</script>

<template>
  <div>
    <div class="page-head">
      <h2>入住管理</h2>
      <el-button type="primary" @click="showOpenRoom = true">散客开房</el-button>
    </div>

    <div class="panel">
      <div class="toolbar">
        <el-radio-group v-model="status" @change="load">
          <el-radio-button value="在住">在住</el-radio-button>
          <el-radio-button value="已退房">已退房</el-radio-button>
          <el-radio-button value="">全部</el-radio-button>
        </el-radio-group>
        <span class="hint">预订客人的入住在“预订管理”里办理。点击一行进入入住单，办理消费、续住、补押金和退房。</span>
      </div>

      <el-table v-loading="loading" :data="list" border class="clickable" @row-click="open">
        <el-table-column prop="stay_id" label="单号" width="70" />
        <el-table-column label="房间" width="130">
          <template #default="{ row }"><b>{{ row.room_no }}</b> <span class="muted">{{ row.type_name }}</span></template>
        </el-table-column>
        <el-table-column label="客人" min-width="120">
          <template #default="{ row }">{{ row.guest_name }}<div class="muted" style="font-size: 12px">{{ row.phone }}</div></template>
        </el-table-column>
        <el-table-column label="来源" width="100">
          <template #default="{ row }">{{ row.res_id ? `预订 #${row.res_id}` : '散客' }}</template>
        </el-table-column>
        <el-table-column prop="checkin_time" label="入住时间" width="170" />
        <el-table-column label="离店" min-width="190">
          <template #default="{ row }">
            <template v-if="row.status === '在住'">
              预计 {{ row.expect_leave }}
              <el-tag v-if="row.expect_leave < today()" size="small" type="danger">超期未退</el-tag>
              <el-tag v-else-if="row.expect_leave === today()" size="small" type="warning">今日离店</el-tag>
            </template>
            <template v-else>{{ row.actual_leave }}</template>
          </template>
        </el-table-column>
        <el-table-column label="房价/晚" width="100" align="right">
          <template #default="{ row }">{{ yuan(row.room_price) }}</template>
        </el-table-column>
        <el-table-column label="消费" width="100" align="right">
          <template #default="{ row }">{{ yuan(row.charges_total) }}</template>
        </el-table-column>
        <el-table-column label="押金" width="100" align="right">
          <template #default="{ row }">{{ yuan(row.deposit) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90" align="center">
          <template #default="{ row }"><el-tag :type="STAY_STATUS_TYPE[row.status]">{{ row.status }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="operator_name" label="经办" width="100" />
      </el-table>
    </div>

    <OpenRoomDialog v-model="showOpenRoom" @done="(id) => router.push({ name: 'stay-detail', params: { id } })" />
  </div>
</template>

<style scoped>
.clickable :deep(.el-table__row) { cursor: pointer; }
</style>
