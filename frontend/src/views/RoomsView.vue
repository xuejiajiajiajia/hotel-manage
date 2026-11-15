<script setup>
// 客房管理（仅管理员）：客房和房型的增删改。房态的流转在首页房态图上操作。
import { onMounted, reactive, ref } from 'vue'
import { createRoom, deleteRoom, listRooms, updateRoom } from '../api/rooms'
import { createRoomType, deleteRoomType, listRoomTypes, updateRoomType } from '../api/roomTypes'
import { attempt, confirm } from '../utils/feedback'
import { ROOM_STATUS_TYPE, yuan } from '../utils/format'

const tab = ref('rooms')
const rooms = ref([])
const types = ref([])
const loading = ref(false)

async function load() {
  loading.value = true
  const { ok, data } = await attempt(() => Promise.all([listRooms(), listRoomTypes()]))
  loading.value = false
  if (ok) [rooms.value, types.value] = data
}
onMounted(load)

// ----- 客房 -----
const showRoom = ref(false)
const editingRoom = ref(null)
const roomForm = reactive({ room_no: '', floor_no: 1, type_id: null, note: '' })

function openRoom(row = null) {
  editingRoom.value = row
  Object.assign(roomForm, row
    ? { room_no: row.room_no, floor_no: row.floor_no, type_id: row.type_id, note: row.note || '' }
    : { room_no: '', floor_no: 1, type_id: types.value[0]?.type_id ?? null, note: '' })
  showRoom.value = true
}
async function saveRoom() {
  const { room_no, ...rest } = { ...roomForm, note: roomForm.note.trim() || null } // 可选字段没填时传 null
  const { ok } = editingRoom.value
    ? await attempt(() => updateRoom(room_no, rest), `房间 ${room_no} 已保存`)
    : await attempt(() => createRoom({ room_no, ...rest }), `房间 ${room_no} 已添加`)
  if (!ok) return
  showRoom.value = false
  load()
}
async function removeRoom(row) {
  if (!(await confirm(`删除房间 ${row.room_no}？`))) return
  const { ok } = await attempt(() => deleteRoom(row.room_no), `房间 ${row.room_no} 已删除`)
  if (ok) load()
}

// ----- 房型 -----
const showType = ref(false)
const editingType = ref(null)
const typeForm = reactive({ type_name: '', bed_count: 1, max_guests: 2, price: 200, description: '' })

function openType(row = null) {
  editingType.value = row
  Object.assign(typeForm, row
    ? { type_name: row.type_name, bed_count: row.bed_count, max_guests: row.max_guests, price: row.price, description: row.description || '' }
    : { type_name: '', bed_count: 1, max_guests: 2, price: 200, description: '' })
  showType.value = true
}
async function saveType() {
  const data = { ...typeForm, description: typeForm.description.trim() || null }
  const { ok } = editingType.value
    ? await attempt(() => updateRoomType(editingType.value.type_id, data), '房型已保存')
    : await attempt(() => createRoomType(data), '房型已添加')
  if (!ok) return
  showType.value = false
  load()
}
async function removeType(row) {
  if (!(await confirm(`删除房型“${row.type_name}”？`))) return
  const { ok } = await attempt(() => deleteRoomType(row.type_id), '房型已删除')
  if (ok) load()
}
</script>

<template>
  <div>
    <div class="page-head">
      <h2>客房管理</h2>
      <el-button v-if="tab === 'rooms'" type="primary" @click="openRoom()">添加客房</el-button>
      <el-button v-else type="primary" @click="openType()">添加房型</el-button>
    </div>

    <div class="panel">
      <el-tabs v-model="tab">
        <el-tab-pane :label="`客房（${rooms.length}）`" name="rooms">
          <el-table v-loading="loading" :data="rooms" border>
            <el-table-column prop="room_no" label="房号" width="100" sortable />
            <el-table-column label="楼层" width="100" sortable prop="floor_no">
              <template #default="{ row }">{{ row.floor_no }} 层</template>
            </el-table-column>
            <el-table-column prop="type_name" label="房型" width="130" />
            <el-table-column label="房价/晚" width="120" align="right">
              <template #default="{ row }">{{ yuan(row.price) }}</template>
            </el-table-column>
            <el-table-column label="房态" width="100" align="center">
              <template #default="{ row }"><el-tag :type="ROOM_STATUS_TYPE[row.room_status]">{{ row.room_status }}</el-tag></template>
            </el-table-column>
            <el-table-column label="备注" min-width="160">
              <template #default="{ row }">{{ row.note || '—' }}</template>
            </el-table-column>
            <el-table-column label="操作" width="150">
              <template #default="{ row }">
                <el-button size="small" @click="openRoom(row)">编辑</el-button>
                <el-button size="small" type="danger" plain @click="removeRoom(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
          <div class="hint" style="margin-top: 8px">房态不在这里改：开房、退房、清扫、报修在首页房态图和入住单里办理。</div>
        </el-tab-pane>

        <el-tab-pane :label="`房型（${types.length}）`" name="types">
          <el-table v-loading="loading" :data="types" border>
            <el-table-column prop="type_id" label="编号" width="70" />
            <el-table-column prop="type_name" label="名称" width="130" />
            <el-table-column prop="bed_count" label="床位数" width="90" align="center" />
            <el-table-column prop="max_guests" label="最多可住" width="100" align="center" />
            <el-table-column label="房价/晚" width="120" align="right">
              <template #default="{ row }">{{ yuan(row.price) }}</template>
            </el-table-column>
            <el-table-column prop="room_count" label="客房数" width="90" align="center" />
            <el-table-column label="说明" min-width="180">
              <template #default="{ row }">{{ row.description || '—' }}</template>
            </el-table-column>
            <el-table-column label="操作" width="150">
              <template #default="{ row }">
                <el-button size="small" @click="openType(row)">编辑</el-button>
                <el-button size="small" type="danger" plain @click="removeType(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
          <div class="hint" style="margin-top: 8px">调价只影响之后开的房：在住客人的房费按开房时记下的价格计算。</div>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog v-model="showRoom" :title="editingRoom ? `编辑房间 ${editingRoom.room_no}` : '添加客房'" width="440px">
      <el-form label-width="72px">
        <el-form-item label="房号" required>
          <el-input v-model="roomForm.room_no" :disabled="!!editingRoom" maxlength="10" placeholder="字母、数字、短横线" />
          <div v-if="editingRoom" class="hint">房号不能修改。</div>
        </el-form-item>
        <el-form-item label="楼层" required>
          <el-input-number v-model="roomForm.floor_no" :min="-3" :max="100" controls-position="right" />
        </el-form-item>
        <el-form-item label="房型" required>
          <el-select v-model="roomForm.type_id" style="width: 100%">
            <el-option v-for="t in types" :key="t.type_id" :value="t.type_id" :label="`${t.type_name}　${yuan(t.price)}/晚`" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="roomForm.note" maxlength="50" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showRoom = false">取消</el-button>
        <el-button type="primary" @click="saveRoom">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="showType" :title="editingType ? `编辑房型“${editingType.type_name}”` : '添加房型'" width="460px">
      <el-form label-width="96px">
        <el-form-item label="名称" required>
          <el-input v-model="typeForm.type_name" maxlength="20" />
        </el-form-item>
        <el-form-item label="床位数" required>
          <el-input-number v-model="typeForm.bed_count" :min="1" :max="10" controls-position="right" />
        </el-form-item>
        <el-form-item label="最多可住人数" required>
          <el-input-number v-model="typeForm.max_guests" :min="1" :max="20" controls-position="right" />
        </el-form-item>
        <el-form-item label="房价/晚" required>
          <el-input-number v-model="typeForm.price" :min="0" :step="10" :precision="2" controls-position="right" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="typeForm.description" maxlength="50" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showType = false">取消</el-button>
        <el-button type="primary" @click="saveType">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>
