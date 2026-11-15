<script setup>
// 操作员管理（仅管理员）：新增、改姓名和角色、重置密码、删除。账号创建后不能改。
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { createUser, deleteUser, listUsers, resetUserPassword, updateUser } from '../api/users'
import { useAuthStore } from '../stores/auth'
import { attempt, confirm } from '../utils/feedback'
import { ROLES } from '../utils/format'

const auth = useAuthStore()
const list = ref([])
const loading = ref(false)

async function load() {
  loading.value = true
  const { ok, data } = await attempt(() => listUsers())
  loading.value = false
  if (ok) list.value = data
}
onMounted(load)

const showForm = ref(false)
const editing = ref(null)
const form = reactive({ account: '', password: '', confirm: '', real_name: '', role: '前台' })

function open(row = null) {
  editing.value = row
  Object.assign(form, row
    ? { account: row.account, password: '', confirm: '', real_name: row.real_name, role: row.role }
    : { account: '', password: '', confirm: '', real_name: '', role: '前台' })
  showForm.value = true
}
async function save() {
  if (!editing.value && form.password !== form.confirm) return ElMessage.error('两次输入的密码不一致')
  const { confirm: _, ...data } = form
  const { ok } = editing.value
    ? await attempt(() => updateUser(editing.value.user_id, { real_name: form.real_name, role: form.role }), '操作员已保存')
    : await attempt(() => createUser(data), '操作员已添加')
  if (!ok) return
  showForm.value = false
  load()
}

const showPassword = ref(false)
const passwordFor = ref(null)
const newPassword = ref('')
const newPasswordConfirm = ref('')
function openPassword(row) {
  passwordFor.value = row
  newPassword.value = ''
  newPasswordConfirm.value = ''
  showPassword.value = true
}
async function savePassword() {
  if (newPassword.value !== newPasswordConfirm.value) return ElMessage.error('两次输入的密码不一致')
  const { ok } = await attempt(
    () => resetUserPassword(passwordFor.value.user_id, newPassword.value),
    `已重置 ${passwordFor.value.account} 的密码`,
  )
  if (ok) showPassword.value = false
}

async function remove(row) {
  if (!(await confirm(`删除操作员“${row.real_name}”（${row.account}）？`))) return
  const { ok } = await attempt(() => deleteUser(row.user_id), '操作员已删除')
  if (ok) load()
}
</script>

<template>
  <div>
    <div class="page-head">
      <h2>操作员管理</h2>
      <el-button type="primary" @click="open()">添加操作员</el-button>
    </div>

    <div class="panel">
      <el-table v-loading="loading" :data="list" border>
        <el-table-column prop="user_id" label="编号" width="70" />
        <el-table-column label="账号" min-width="140">
          <template #default="{ row }">
            {{ row.account }}
            <el-tag v-if="row.user_id === auth.user?.user_id" size="small" type="success" effect="plain">当前登录</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="real_name" label="姓名" min-width="140" />
        <el-table-column label="角色" width="110" align="center">
          <template #default="{ row }">
            <el-tag :type="row.role === '管理员' ? 'danger' : 'primary'" effect="plain">{{ row.role }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="250">
          <template #default="{ row }">
            <el-button size="small" @click="open(row)">编辑</el-button>
            <el-button size="small" @click="openPassword(row)">重置密码</el-button>
            <el-button size="small" type="danger" plain @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="showForm" :title="editing ? `编辑操作员 ${editing.account}` : '添加操作员'" width="440px">
      <el-form label-width="84px">
        <el-form-item label="账号" required>
          <el-input v-model="form.account" :disabled="!!editing" maxlength="20" placeholder="字母、数字、下划线，3 到 20 位" />
          <div v-if="editing" class="hint">账号创建后不能修改。</div>
        </el-form-item>
        <el-form-item v-if="!editing" label="密码" required>
          <el-input v-model="form.password" type="password" show-password placeholder="至少 6 位" />
        </el-form-item>
        <el-form-item v-if="!editing" label="确认密码" required>
          <el-input v-model="form.confirm" type="password" show-password placeholder="再输入一次" />
        </el-form-item>
        <el-form-item label="姓名" required>
          <el-input v-model="form.real_name" maxlength="20" />
        </el-form-item>
        <el-form-item label="角色" required>
          <el-radio-group v-model="form.role">
            <el-radio v-for="r in ROLES" :key="r" :value="r">{{ r }}</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showForm = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="showPassword" :title="`重置密码：${passwordFor?.account}`" width="400px">
      <el-form label-width="84px">
        <el-form-item label="新密码" required>
          <el-input v-model="newPassword" type="password" show-password placeholder="至少 6 位" />
        </el-form-item>
        <el-form-item label="确认密码" required>
          <el-input v-model="newPasswordConfirm" type="password" show-password placeholder="再输入一次" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showPassword = false">取消</el-button>
        <el-button type="primary" @click="savePassword">确认重置</el-button>
      </template>
    </el-dialog>
  </div>
</template>
