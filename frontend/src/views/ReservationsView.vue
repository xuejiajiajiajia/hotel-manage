<script setup>
// 预订管理：新建（按日期显示各房型剩余间数）、改期、取消、标记未到、办理入住。
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  cancelReservation, createReservation, listReservations, markNoShow, rescheduleReservation,
} from '../api/reservations'
import { getRemainingByType } from '../api/availability'
import { attempt, confirm } from '../utils/feedback'
import { addDays, diffDays, today } from '../utils/date'
import { RES_STATUS_TYPE, yuan } from '../utils/format'
import GuestPicker from '../components/GuestPicker.vue'
import ReservationCheckInDialog from '../components/ReservationCheckInDialog.vue'

const STATUSES = ['已预订', '已入住', '已取消', '未到']
const status = ref('已预订')
const list = ref([])
const loading = ref(false)

async function load() {
  loading.value = true
  const { ok, data } = await attempt(() => listReservations(status.value || undefined))
  loading.value = false
  if (ok) list.value = data
}
onMounted(load)

const beforeToday = (date) => date < new Date(new Date().setHours(0, 0, 0, 0))

// ----- 新建 / 修改：两者共用一个对话框，修改时客人和房型不能改 -----
const showForm = ref(false)
const editing = ref(null) // 正在修改的预订单；新建时为 null
const form = reactive({ guest_id: null, range: null, type_id: null, room_count: 1 })
const remaining = ref([]) // 所选日期内各房型的剩余间数
const loadingRemaining = ref(false)
const saving = ref(false)

function openCreate() {
  editing.value = null
  Object.assign(form, { guest_id: null, range: [addDays(today(), 1), addDays(today(), 2)], type_id: null, room_count: 1 })
  showForm.value = true
}
function openEdit(row) {
  editing.value = row
  Object.assign(form, {
    guest_id: row.guest_id, range: [row.arrive_date, row.leave_date], type_id: row.type_id, room_count: row.room_count,
  })
  showForm.value = true
}

// 日期一变就重新查各房型的剩余间数
watch(
  () => [showForm.value, form.range?.[0], form.range?.[1]],
  async ([open, arrive, leave]) => {
    if (!open || !arrive || !leave) return
    loadingRemaining.value = true
    const { ok, data } = await attempt(() => getRemainingByType(arrive, leave, editing.value?.res_id))
    loadingRemaining.value = false
    if (ok) remaining.value = data
  },
)

const nights = computed(() => (form.range ? diffDays(form.range[0], form.range[1]) : 0))
const chosen = computed(() => remaining.value.find((t) => t.type_id === form.type_id))
const shownTypes = computed(() =>
  editing.value ? remaining.value.filter((t) => t.type_id === editing.value.type_id) : remaining.value,
)

async function save() {
  const data = { arrive_date: form.range[0], leave_date: form.range[1], room_count: form.room_count }
  saving.value = true
  const { ok } = editing.value
    ? await attempt(() => rescheduleReservation(editing.value.res_id, data), '预订已修改')
    : await attempt(() => createReservation({ ...data, guest_id: form.guest_id, type_id: form.type_id }), '预订成功')
  saving.value = false
  if (!ok) return
  showForm.value = false
  status.value = '已预订'
  load()
}

// ----- 取消 / 未到 -----
async function cancel(row) {
  if (!(await confirm(`取消 ${row.guest_name} 的预订（${row.type_name} ${row.room_count} 间）？留着的房间会放出来重新可售。`))) return
  const { ok } = await attempt(() => cancelReservation(row.res_id), '预订已取消')
  if (ok) load()
}
async function noShow(row) {
  if (!(await confirm(`把 ${row.guest_name} 的预订标记为“未到”？留着的房间会放出来重新可售。`))) return
  const { ok } = await attempt(() => markNoShow(row.res_id), '已标记为未到')
  if (ok) load()
}

// ----- 办理入住 -----
const showCheckIn = ref(false)
const checkingIn = ref(null)
function checkIn(row) {
  checkingIn.value = row
  showCheckIn.value = true
}
function onCheckedIn({ roomNos, released }) {
  ElMessage.success({
    message: `已开出 ${roomNos.join('、')} 共 ${roomNos.length} 间` + (released ? `，释放 ${released} 间` : ''),
    duration: 5000,
  })
  load()
}

// 今天在住店日期内才能办入住；抵店日当天起才能标记未到
const canCheckIn = (r) => r.arrive_date <= today() && today() < r.leave_date
const canNoShow = (r) => r.arrive_date <= today()
</script>

<template>
  <div>
    <div class="page-head">
      <h2>预订管理</h2>
      <el-button type="primary" @click="openCreate">新建预订</el-button>
    </div>

    <div class="panel">
      <div class="toolbar">
        <el-radio-group v-model="status" @change="load">
          <el-radio-button v-for="s in STATUSES" :key="s" :value="s">{{ s }}</el-radio-button>
          <el-radio-button value="">全部</el-radio-button>
        </el-radio-group>
        <span class="hint">预订订的是房型和间数，不指定房间；具体开哪几间在客人到店办入住时选。</span>
      </div>

      <el-table v-loading="loading" :data="list" border>
        <el-table-column prop="res_id" label="单号" width="70" />
        <el-table-column label="订房人" min-width="130">
          <template #default="{ row }">{{ row.guest_name }}<div class="muted" style="font-size: 12px">{{ row.phone }}</div></template>
        </el-table-column>
        <el-table-column prop="type_name" label="房型" width="100" />
        <el-table-column label="间数" width="110" align="center">
          <template #default="{ row }">
            {{ row.room_count }} 间
            <div v-if="row.status === '已入住'" class="muted" style="font-size: 12px">
              实开 {{ row.opened_count }}<template v-if="row.opened_count < row.room_count">，释放 {{ row.room_count - row.opened_count }}</template>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="住店日期" min-width="210">
          <template #default="{ row }">
            {{ row.arrive_date }} 至 {{ row.leave_date }}
            <span class="muted">（{{ diffDays(row.arrive_date, row.leave_date) }} 晚）</span>
            <el-tag v-if="row.status === '已预订' && row.arrive_date === today()" size="small" type="danger" effect="plain">今日抵店</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90" align="center">
          <template #default="{ row }"><el-tag :type="RES_STATUS_TYPE[row.status]">{{ row.status }}</el-tag></template>
        </el-table-column>
        <el-table-column label="操作" width="300">
          <template #default="{ row }">
            <template v-if="row.status === '已预订'">
              <el-button size="small" type="primary" :disabled="!canCheckIn(row)" @click="checkIn(row)">办理入住</el-button>
              <el-button size="small" @click="openEdit(row)">修改</el-button>
              <el-button size="small" @click="cancel(row)">取消</el-button>
              <el-button size="small" :disabled="!canNoShow(row)" @click="noShow(row)">未到</el-button>
            </template>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="showForm" :title="editing ? `修改预订 #${editing.res_id}` : '新建预订'" width="620px">
      <el-form label-width="84px">
        <el-form-item label="订房人" required>
          <span v-if="editing">{{ editing.guest_name }}　{{ editing.phone }}</span>
          <GuestPicker v-else-if="showForm" v-model="form.guest_id" />
        </el-form-item>
        <el-form-item label="住店日期" required>
          <el-date-picker
            v-model="form.range"
            type="daterange"
            value-format="YYYY-MM-DD"
            range-separator="至"
            start-placeholder="抵店日"
            end-placeholder="离店日"
            :disabled-date="beforeToday"
            :clearable="false"
          />
          <span class="muted" style="margin-left: 12px">共 {{ nights }} 晚</span>
        </el-form-item>
        <el-form-item label="房型" required>
          <el-table
            v-loading="loadingRemaining"
            :data="shownTypes"
            size="small"
            border
            style="width: 100%"
            :row-class-name="({ row }) => (row.remaining <= 0 ? 'sold-out' : '')"
          >
            <el-table-column width="46" align="center">
              <template #default="{ row }">
                <el-radio v-model="form.type_id" :value="row.type_id" :disabled="!!editing || row.remaining <= 0">&nbsp;</el-radio>
              </template>
            </el-table-column>
            <el-table-column prop="type_name" label="房型" />
            <el-table-column label="房价/晚" align="right">
              <template #default="{ row }">{{ yuan(row.price) }}</template>
            </el-table-column>
            <el-table-column label="所选日期剩余" align="center" width="120">
              <template #default="{ row }">
                <el-tag :type="row.remaining <= 0 ? 'danger' : 'success'">{{ row.remaining <= 0 ? '已满' : `${row.remaining} 间` }}</el-tag>
              </template>
            </el-table-column>
          </el-table>
          <div v-if="editing" class="hint">修改时房型不能换；剩余间数里没有算这张预订单自己占的。</div>
        </el-form-item>
        <el-form-item label="间数" required>
          <el-input-number v-model="form.room_count" :min="1" :max="20" controls-position="right" />
          <span v-if="chosen" class="muted" style="margin-left: 12px">
            预计房费 {{ yuan(chosen.price * nights * form.room_count) }}
          </span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showForm = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!form.guest_id || !form.type_id || !form.range" @click="save">
          {{ editing ? '保存修改' : '确认预订' }}
        </el-button>
      </template>
    </el-dialog>

    <ReservationCheckInDialog v-model="showCheckIn" :reservation="checkingIn" @done="onCheckedIn" />
  </div>
</template>

<style scoped>
:deep(.sold-out) { color: #a8abb2; }
</style>
