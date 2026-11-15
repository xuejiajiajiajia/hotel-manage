<script setup>
// 选择客人的下拉框，旁边带“新建客人”：客人不在档案里时不用离开当前对话框。
import { onMounted, ref } from 'vue'
import { listGuests } from '../api/guests'
import { attempt } from '../utils/feedback'
import GuestFormDialog from './GuestFormDialog.vue'

defineProps({ modelValue: { type: Number, default: null } })
const emit = defineEmits(['update:modelValue'])

const guests = ref([])
const creating = ref(false)

async function load() {
  const { ok, data } = await attempt(() => listGuests())
  if (ok) guests.value = data
}
onMounted(load)

async function onCreated(guestId) {
  await load()
  emit('update:modelValue', guestId)
}
</script>

<template>
  <div class="picker">
    <el-select
      :model-value="modelValue"
      filterable
      placeholder="输入姓名或电话查找"
      style="flex: 1"
      @update:model-value="emit('update:modelValue', $event)"
    >
      <el-option
        v-for="g in guests"
        :key="g.guest_id"
        :value="g.guest_id"
        :label="`${g.guest_name}　${g.phone}`"
      >
        <span>{{ g.guest_name }}</span>
        <span class="muted" style="float: right; font-size: 12px">{{ g.phone }} · {{ g.member_level }}</span>
      </el-option>
    </el-select>
    <el-button @click="creating = true">新建客人</el-button>
    <GuestFormDialog v-model="creating" @saved="onCreated" />
  </div>
</template>

<style scoped>
.picker { display: flex; gap: 8px; width: 100%; }
</style>
