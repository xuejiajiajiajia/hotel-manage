<script setup>
// 预订客人到店办理入住：一次选好这次要开的所有房间一起提交。
// 少于预订间数时，其余当场释放，之后不能再凭这张预订单开房。
import { computed, reactive, ref, watch } from 'vue'
import { listRooms } from '../api/rooms'
import { listGuests } from '../api/guests'
import { checkInReservation } from '../api/reservations'
import { attempt } from '../utils/feedback'
import { today } from '../utils/date'
import { yuan } from '../utils/format'

const props = defineProps({
  modelValue: Boolean,
  reservation: { type: Object, default: null },
})
const emit = defineEmits(['update:modelValue', 'done'])

const rooms = ref([]) // 该房型当前空闲的房间
const guests = ref([])
const selected = ref([]) // 勾选的房号
const guestOfRoom = reactive({}) // 房号 → 登记客人，不选则登记在订房人名下
const form = reactive({ expect_leave: '', deposit: 300 })
const loading = ref(false)
const saving = ref(false)

watch(
  () => props.modelValue,
  async (open) => {
    if (!open || !props.reservation) return
    const res = props.reservation
    selected.value = []
    Object.keys(guestOfRoom).forEach((k) => delete guestOfRoom[k])
    Object.assign(form, { expect_leave: res.leave_date, deposit: 300 })
    loading.value = true
    const { ok, data } = await attempt(() => Promise.all([listRooms(), listGuests()]))
    loading.value = false
    if (!ok) return
    rooms.value = data[0].filter((r) => r.type_id === res.type_id && r.room_status === '空闲')
    guests.value = data[1]
  },
)

const limit = computed(() => props.reservation?.room_count ?? 0)
const released = computed(() => limit.value - selected.value.length)
const overLimit = computed(() => selected.value.length > limit.value)
const afterToday = (date) => date < new Date(new Date().setHours(23, 59, 59, 0))

function toggle(roomNo, checked) {
  selected.value = checked ? [...selected.value, roomNo] : selected.value.filter((n) => n !== roomNo)
}
// 已经选满时，没勾的房间不能再勾
const canPick = (roomNo) => selected.value.includes(roomNo) || selected.value.length < limit.value

async function submit() {
  const res = props.reservation
  const roomNos = [...selected.value]
  saving.value = true
  const { ok, data } = await attempt(() =>
    checkInReservation(res.res_id, {
      room_nos: roomNos,
      guest_ids: roomNos.map((no) => guestOfRoom[no] || res.guest_id),
      expect_leave: form.expect_leave,
      deposit: form.deposit,
    }),
  )
  saving.value = false
  if (!ok) return
  emit('done', { roomNos, ...data })
  emit('update:modelValue', false)
}
</script>

<template>
  <el-dialog
    :model-value="modelValue"
    title="预订客人办理入住"
    width="680px"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <template v-if="reservation">
      <el-descriptions :column="3" size="small" border>
        <el-descriptions-item label="订房人">{{ reservation.guest_name }}</el-descriptions-item>
        <el-descriptions-item label="房型">{{ reservation.type_name }}</el-descriptions-item>
        <el-descriptions-item label="预订间数">{{ reservation.room_count }} 间</el-descriptions-item>
        <el-descriptions-item label="住店日期" :span="2">
          {{ reservation.arrive_date }} 至 {{ reservation.leave_date }}
        </el-descriptions-item>
        <el-descriptions-item label="房价">{{ yuan(reservation.price) }}/晚</el-descriptions-item>
      </el-descriptions>

      <p class="panel-title" style="margin-top: 18px">
        选择这次要开的房间
        <span class="muted" style="font-weight: normal; font-size: 13px">
          （已选 {{ selected.length }} / {{ limit }} 间）
        </span>
      </p>
      <el-table v-loading="loading" :data="rooms" size="small" border empty-text="这个房型现在没有空闲房">
        <el-table-column width="50" align="center">
          <template #default="{ row }">
            <el-checkbox
              :model-value="selected.includes(row.room_no)"
              :disabled="!canPick(row.room_no)"
              @change="(v) => toggle(row.room_no, v)"
            />
          </template>
        </el-table-column>
        <el-table-column prop="room_no" label="房号" width="80" />
        <el-table-column prop="floor_no" label="楼层" width="70" />
        <el-table-column label="登记客人">
          <template #default="{ row }">
            <el-select
              v-model="guestOfRoom[row.room_no]"
              :disabled="!selected.includes(row.room_no)"
              clearable
              filterable
              size="small"
              :placeholder="`${reservation.guest_name}（订房人）`"
              style="width: 100%"
            >
              <el-option v-for="g in guests" :key="g.guest_id" :value="g.guest_id" :label="`${g.guest_name}　${g.phone}`" />
            </el-select>
          </template>
        </el-table-column>
      </el-table>
      <div class="hint" style="margin-top: 6px">登记客人不选时，该房间登记在订房人名下。</div>

      <el-form inline label-width="96px" style="margin-top: 16px">
        <el-form-item label="预计离店日">
          <el-date-picker
            v-model="form.expect_leave"
            value-format="YYYY-MM-DD"
            :disabled-date="afterToday"
            :clearable="false"
            style="width: 160px"
          />
        </el-form-item>
        <el-form-item label="每间押金">
          <el-input-number v-model="form.deposit" :min="0" :step="100" :precision="2" controls-position="right" />
        </el-form-item>
      </el-form>
      <div v-if="form.expect_leave > reservation.leave_date" class="hint" style="margin: -8px 0 12px">
        离店日晚于预订的 {{ reservation.leave_date }}：超出的那几晚没有预留，需要该房型还有空余才能办理。
      </div>

      <el-alert v-if="selected.length && released > 0" type="warning" :closable="false" show-icon>
        只开 {{ selected.length }} 间，其余 {{ released }} 间将当场释放，之后不能再凭这张预订单开房（客人想加房按散客办理）。
      </el-alert>
      <el-alert v-else-if="selected.length" type="success" :closable="false" show-icon>
        将一次开出预订的全部 {{ limit }} 间房。
      </el-alert>
      <el-alert v-if="today() !== reservation.arrive_date" type="info" :closable="false" show-icon style="margin-top: 8px">
        今天不是抵店日（{{ reservation.arrive_date }}）。只有在预订的住店日期内才能办理入住。
      </el-alert>
    </template>

    <template #footer>
      <el-button @click="emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :loading="saving" :disabled="!selected.length || overLimit" @click="submit">
        办理入住（{{ selected.length }} 间）
      </el-button>
    </template>
  </el-dialog>
</template>
