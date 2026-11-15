<script setup>
// 新建或编辑客人档案。客人管理页、开房、新建预订都用它。
import { reactive, ref, watch } from 'vue'
import { createGuest, updateGuest } from '../api/guests'
import { attempt } from '../utils/feedback'
import { MEMBER_LEVELS } from '../utils/format'

const props = defineProps({
  modelValue: Boolean,
  guest: { type: Object, default: null }, // 传入则为编辑
})
const emit = defineEmits(['update:modelValue', 'saved'])

const blank = () => ({ guest_name: '', gender: '男', phone: '', id_card: '', member_level: '普通' })
const form = reactive(blank())
const saving = ref(false)

watch(
  () => props.modelValue,
  (open) => {
    if (open) Object.assign(form, blank(), props.guest ? { ...props.guest, id_card: props.guest.id_card || '' } : {})
  },
)

async function save() {
  saving.value = true
  // 没填证件号时传 null：空字符串会被后端当成一个证件号
  const data = { ...form, id_card: form.id_card.trim() || null }
  const { ok, data: result } = props.guest
    ? await attempt(() => updateGuest(props.guest.guest_id, data), '客人资料已保存')
    : await attempt(() => createGuest(data), '客人档案已建立')
  saving.value = false
  if (!ok) return
  emit('saved', props.guest ? props.guest.guest_id : result.guest_id)
  emit('update:modelValue', false)
}
</script>

<template>
  <el-dialog
    :model-value="modelValue"
    :title="guest ? '编辑客人' : '新建客人'"
    width="460px"
    append-to-body
    @update:model-value="emit('update:modelValue', $event)"
  >
    <el-form label-width="84px">
      <el-form-item label="姓名" required>
        <el-input v-model="form.guest_name" maxlength="20" />
      </el-form-item>
      <el-form-item label="性别" required>
        <el-radio-group v-model="form.gender">
          <el-radio value="男">男</el-radio>
          <el-radio value="女">女</el-radio>
        </el-radio-group>
      </el-form-item>
      <el-form-item label="联系电话" required>
        <el-input v-model="form.phone" maxlength="20" />
      </el-form-item>
      <el-form-item label="身份证号">
        <el-input v-model="form.id_card" maxlength="18" placeholder="外宾、儿童可不填" />
      </el-form-item>
      <el-form-item label="会员等级">
        <el-select v-model="form.member_level" style="width: 140px">
          <el-option v-for="m in MEMBER_LEVELS" :key="m" :value="m" :label="m" />
        </el-select>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :loading="saving" @click="save">保存</el-button>
    </template>
  </el-dialog>
</template>
