<script setup>
// 客人管理：前台和管理员都能新增、编辑；删除只有管理员能做。
import { onMounted, ref } from 'vue'
import { deleteGuest, listGuests } from '../api/guests'
import { useAuthStore } from '../stores/auth'
import { attempt, confirm } from '../utils/feedback'
import { MEMBER_TYPE } from '../utils/format'
import GuestFormDialog from '../components/GuestFormDialog.vue'

const auth = useAuthStore()
const keyword = ref('')
const list = ref([])
const loading = ref(false)

async function load() {
  loading.value = true
  const { ok, data } = await attempt(() => listGuests(keyword.value.trim() || undefined))
  loading.value = false
  if (ok) list.value = data
}
onMounted(load)

const showForm = ref(false)
const editing = ref(null)
function open(guest = null) {
  editing.value = guest
  showForm.value = true
}

async function remove(row) {
  if (!(await confirm(`删除客人“${row.guest_name}”的档案？`))) return
  const { ok } = await attempt(() => deleteGuest(row.guest_id), '客人档案已删除')
  if (ok) load()
}
</script>

<template>
  <div>
    <div class="page-head">
      <h2>客人管理</h2>
      <el-button type="primary" @click="open()">新建客人</el-button>
    </div>

    <div class="panel">
      <div class="toolbar">
        <el-input v-model="keyword" placeholder="姓名 / 电话 / 身份证号" clearable style="width: 260px" @keyup.enter="load" @clear="load" />
        <el-button @click="load">查找</el-button>
      </div>

      <el-table v-loading="loading" :data="list" border>
        <el-table-column prop="guest_id" label="编号" width="70" />
        <el-table-column prop="guest_name" label="姓名" min-width="120" />
        <el-table-column prop="gender" label="性别" width="70" align="center" />
        <el-table-column prop="phone" label="联系电话" min-width="140" />
        <el-table-column label="身份证号" min-width="190">
          <template #default="{ row }">{{ row.id_card || '—' }}</template>
        </el-table-column>
        <el-table-column label="会员等级" width="100" align="center">
          <template #default="{ row }"><el-tag :type="MEMBER_TYPE[row.member_level]" effect="plain">{{ row.member_level }}</el-tag></template>
        </el-table-column>
        <el-table-column label="操作" width="150">
          <template #default="{ row }">
            <el-button size="small" @click="open(row)">编辑</el-button>
            <el-button v-if="auth.isAdmin" size="small" type="danger" plain @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <GuestFormDialog v-model="showForm" :guest="editing" @saved="load" />
  </div>
</template>
