<script setup>
// 散客开房。首页点空闲房、入住管理页的按钮共用这一个对话框。
import { computed, reactive, ref, watch } from 'vue'
import { listRooms } from '../api/rooms'
import { openRoom } from '../api/stays'
import { attempt } from '../utils/feedback'
import { addDays, diffDays, today } from '../utils/date'
import { yuan } from '../utils/format'
import GuestPicker from './GuestPicker.vue'

const props = defineProps({
  modelValue: Boolean,
  roomNo: { type: String, default: '' }, // 从房态图点进来时预先选好
})
const emit = defineEmits(['update:modelValue', 'done'])

const vacantRooms = ref([])
const form = reactive({ guest_id: null, room_no: '', expect_leave: '', deposit: 300 })
const saving = ref(false)

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) return
    Object.assign(form, { guest_id: null, room_no: props.roomNo, expect_leave: addDays(today(), 1), deposit: 300 })
    const { ok, data } = await attempt(() => listRooms())
    if (ok) vacantRooms.value = data.filter((r) => r.room_status === '空闲')
  },
)

const room = computed(() => vacantRooms.value.find((r) => r.room_no === form.room_no))
const nights = computed(() => (form.expect_leave ? Math.max(diffDays(today(), form.expect_leave), 0) : 0))
const notPast = (date) => date < new Date(new Date().setHours(23, 59, 59, 0))

async function submit() {
  saving.value = true
  const { ok, data } = await attempt(() => openRoom({ ...form }), `房间 ${form.room_no} 开房成功`)
  saving.value = false
  if (!ok) return
  emit('done', data.stay_id)
  emit('update:modelValue', false)
}
</script>

<template>
  <el-dialog
    :model-value="modelValue"
    title="散客开房"
    width="520px"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <el-form label-width="96px">
      <el-form-item label="客人" required>
        <GuestPicker v-if="modelValue" v-model="form.guest_id" />
      </el-form-item>
      <el-form-item label="房间" required>
        <el-select v-model="form.room_no" placeholder="选择一间空闲房" style="width: 100%" no-data-text="现在没有空闲房">
          <el-option
            v-for="r in vacantRooms"
            :key="r.room_no"
            :value="r.room_no"
            :label="`${r.room_no}　${r.type_name}　${yuan(r.price)}/晚`"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="预计离店日" required>
        <el-date-picker v-model="form.expect_leave" value-format="YYYY-MM-DD" :disabled-date="notPast" :clearable="false" />
        <span class="muted" style="margin-left: 12px">共 {{ nights }} 晚</span>
      </el-form-item>
      <el-form-item label="押金" required>
        <el-input-number v-model="form.deposit" :min="0" :step="100" :precision="2" controls-position="right" />
        <span class="muted" style="margin-left: 8px">元</span>
      </el-form-item>
    </el-form>
    <el-alert v-if="room" type="info" :closable="false" show-icon>
      房价按开房时的 {{ yuan(room.price) }}/晚记入入住单，预计房费 {{ yuan(room.price * nights) }}。
      如果这个房型在住店期间已被预订订满，开房会被拒绝并提示是哪一晚不够。
    </el-alert>
    <template #footer>
      <el-button @click="emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :loading="saving" :disabled="!form.guest_id || !form.room_no" @click="submit">
        确认开房
      </el-button>
    </template>
  </el-dialog>
</template>
