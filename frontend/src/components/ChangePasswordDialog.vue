<script setup>
// 修改自己的密码。管理员和前台都能用，入口在顶栏。
import { reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { changeMyPassword } from '../api/auth'
import { attempt } from '../utils/feedback'

const props = defineProps({ modelValue: Boolean })
const emit = defineEmits(['update:modelValue'])

const form = reactive({ old: '', next: '', confirm: '' })
const saving = ref(false)

watch(
  () => props.modelValue,
  (open) => open && Object.assign(form, { old: '', next: '', confirm: '' }),
)

async function save() {
  if (form.next !== form.confirm) return ElMessage.error('两次输入的新密码不一致')
  saving.value = true
  const { ok } = await attempt(() => changeMyPassword(form.old, form.next), '密码已修改，下次登录请使用新密码')
  saving.value = false
  if (ok) emit('update:modelValue', false)
}
</script>

<template>
  <el-dialog :model-value="modelValue" title="修改密码" width="420px" append-to-body @update:model-value="emit('update:modelValue', $event)">
    <el-form label-width="96px">
      <el-form-item label="原密码" required>
        <el-input v-model="form.old" type="password" show-password />
      </el-form-item>
      <el-form-item label="新密码" required>
        <el-input v-model="form.next" type="password" show-password placeholder="至少 6 位" />
      </el-form-item>
      <el-form-item label="确认新密码" required>
        <el-input v-model="form.confirm" type="password" show-password placeholder="再输入一次" />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :loading="saving" :disabled="!form.old || !form.next || !form.confirm" @click="save">
        确认修改
      </el-button>
    </template>
  </el-dialog>
</template>
