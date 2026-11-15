<script setup>
// 首页：入住率卡片 + 按楼层的房态图。点房间可以直接办理对应的操作。
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { finishMaintenance, getOccupancy, listRooms, markRoomClean, startMaintenance } from '../api/rooms'
import { attempt, prompt } from '../utils/feedback'
import { today } from '../utils/date'
import { ROOM_STATUS_TYPE, yuan } from '../utils/format'
import OpenRoomDialog from '../components/OpenRoomDialog.vue'

const router = useRouter()
const rooms = ref([])
const occupancy = ref(null)
const loading = ref(false)

async function load() {
  loading.value = true
  const { ok, data } = await attempt(() => Promise.all([listRooms(), getOccupancy()]))
  loading.value = false
  if (ok) [rooms.value, occupancy.value] = data
}
onMounted(load)

const cards = computed(() => {
  const o = occupancy.value
  if (!o) return []
  return [
    { label: '入住率', value: `${o.occupancy_rate}%`, sub: `在住 ${o.occupied} / 共 ${o.total} 间`, cls: 'rate' },
    { label: '空闲', value: o.vacant, sub: '可以开房', cls: 's-空闲' },
    { label: '已入住', value: o.occupied, sub: '客人在住', cls: 's-已入住' },
    { label: '待清扫', value: o.dirty, sub: '退房后等待清扫', cls: 's-待清扫' },
    { label: '维修', value: o.maintenance, sub: '停用，不计入可售房', cls: 's-维修' },
  ]
})

const floors = computed(() => {
  const map = new Map()
  for (const r of rooms.value) {
    if (!map.has(r.floor_no)) map.set(r.floor_no, [])
    map.get(r.floor_no).push(r)
  }
  return [...map.entries()].sort((a, b) => a[0] - b[0]).map(([floor_no, list]) => ({ floor_no, rooms: list }))
})

// 点开的房间
const current = ref(null)
const showRoom = ref(false)
const showOpenRoom = ref(false)

function pick(room) {
  current.value = room
  showRoom.value = true
}

async function act(fn, message) {
  const { ok } = await attempt(fn, message)
  if (ok) {
    showRoom.value = false
    load()
  }
}
const clean = () => act(() => markRoomClean(current.value.room_no), `房间 ${current.value.room_no} 已清扫，恢复空闲`)
const repaired = () => act(() => finishMaintenance(current.value.room_no), `房间 ${current.value.room_no} 已修好，恢复空闲`)
async function repair() {
  const note = await prompt('报修原因（可不填）', `房间 ${current.value.room_no} 报修`, { inputPlaceholder: '例如：空调故障' })
  if (note === null) return
  act(() => startMaintenance(current.value.room_no, note), `房间 ${current.value.room_no} 已转入维修`)
}
function openRoom() {
  showRoom.value = false
  showOpenRoom.value = true
}
function viewStay() {
  router.push({ name: 'stay-detail', params: { id: current.value.stay_id } })
}
</script>

<template>
  <div v-loading="loading">
    <div class="page-head">
      <h2>首页<span class="sub">{{ today() }}</span></h2>
      <el-button @click="load">刷新</el-button>
    </div>

    <div class="cards">
      <div v-for="c in cards" :key="c.label" class="card" :class="c.cls">
        <div class="label">{{ c.label }}</div>
        <div class="value num">{{ c.value }}</div>
        <div class="sub">{{ c.sub }}</div>
      </div>
    </div>

    <div class="panel">
      <div class="board-head">
        <p class="panel-title">房态图</p>
        <div class="legend">
          <span v-for="s in Object.keys(ROOM_STATUS_TYPE)" :key="s"><i :class="`s-${s}`" />{{ s }}</span>
        </div>
      </div>
      <div v-for="f in floors" :key="f.floor_no" class="floor">
        <div class="floor-no">{{ f.floor_no }} 层</div>
        <div class="rooms">
          <div v-for="r in f.rooms" :key="r.room_no" class="room" :class="`s-${r.room_status}`" @click="pick(r)">
            <div class="room-no num">{{ r.room_no }}</div>
            <div class="room-type">{{ r.type_name }}</div>
            <div class="room-status">{{ r.room_status }}</div>
            <div class="room-extra">
              <template v-if="r.room_status === '已入住'">
                {{ r.guest_name }}
                <span v-if="r.expect_leave < today()" class="flag">超期</span>
                <span v-else-if="r.expect_leave === today()" class="flag">今日离店</span>
              </template>
              <template v-else>{{ r.note || '　' }}</template>
            </div>
          </div>
        </div>
      </div>
      <el-empty v-if="!loading && !floors.length" description="还没有客房" />
    </div>

    <el-dialog v-model="showRoom" :title="`房间 ${current?.room_no}`" width="420px">
      <el-descriptions v-if="current" :column="1" border size="small">
        <el-descriptions-item label="房型">{{ current.type_name }}（{{ yuan(current.price) }}/晚）</el-descriptions-item>
        <el-descriptions-item label="楼层">{{ current.floor_no }} 层</el-descriptions-item>
        <el-descriptions-item label="房态">
          <el-tag :type="ROOM_STATUS_TYPE[current.room_status]">{{ current.room_status }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item v-if="current.guest_name" label="在住客人">{{ current.guest_name }}</el-descriptions-item>
        <el-descriptions-item v-if="current.expect_leave" label="预计离店">{{ current.expect_leave }}</el-descriptions-item>
        <el-descriptions-item v-if="current.note" label="备注">{{ current.note }}</el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <template v-if="current?.room_status === '空闲'">
          <el-button @click="repair">报修</el-button>
          <el-button type="primary" @click="openRoom">散客开房</el-button>
        </template>
        <template v-else-if="current?.room_status === '已入住'">
          <el-button type="primary" @click="viewStay">查看入住单</el-button>
        </template>
        <template v-else-if="current?.room_status === '待清扫'">
          <el-button @click="repair">报修</el-button>
          <el-button type="primary" @click="clean">清扫完成</el-button>
        </template>
        <template v-else>
          <el-button type="primary" @click="repaired">已修好</el-button>
        </template>
      </template>
    </el-dialog>

    <OpenRoomDialog v-model="showOpenRoom" :room-no="current?.room_no" @done="load" />
  </div>
</template>

<style scoped>
/* 四种房态的颜色，卡片、图例、房态图共用 */
.s-空闲 { --c: #3a8f1f; --bg: #eef8e8; }
.s-已入住 { --c: #2f6fed; --bg: #e9f0fe; }
.s-待清扫 { --c: #c77a00; --bg: #fdf3e0; }
.s-维修 { --c: #73767a; --bg: #eeeff1; }
.rate { --c: #1d2b3a; --bg: #fff; }

.cards { display: grid; grid-template-columns: 1.4fr repeat(4, 1fr); gap: 16px; margin-bottom: 16px; }
.card { background: #fff; border-radius: 6px; padding: 16px 20px; border-left: 4px solid var(--c); box-shadow: 0 1px 2px rgba(0, 0, 0, .04); }
.card .label { font-size: 13px; color: #606266; }
.card .value { font-size: 30px; font-weight: 600; color: var(--c); margin: 4px 0; }
.card .sub { font-size: 12px; color: #909399; }

.board-head { display: flex; justify-content: space-between; align-items: center; }
.legend { display: flex; gap: 16px; font-size: 13px; color: #606266; }
.legend i { display: inline-block; width: 12px; height: 12px; border-radius: 3px; background: var(--c); margin-right: 6px; vertical-align: -1px; }

.floor { display: flex; gap: 16px; padding: 14px 0; border-top: 1px solid #f0f2f5; }
.floor-no { width: 48px; padding-top: 6px; font-weight: 600; color: #606266; }
.rooms { display: flex; flex-wrap: wrap; gap: 12px; }
.room { width: 128px; padding: 10px 12px; border-radius: 6px; background: var(--bg); border: 1px solid transparent; border-top: 3px solid var(--c); cursor: pointer; transition: box-shadow .15s; }
.room:hover { box-shadow: 0 2px 10px rgba(0, 0, 0, .12); border-color: var(--c); }
.room-no { font-size: 20px; font-weight: 600; }
.room-type { font-size: 12px; color: #606266; }
.room-status { font-size: 13px; font-weight: 600; color: var(--c); margin-top: 6px; }
.room-extra { font-size: 12px; color: #606266; height: 18px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.flag { margin-left: 4px; padding: 0 4px; border-radius: 3px; background: #d03050; color: #fff; font-size: 11px; }
</style>
