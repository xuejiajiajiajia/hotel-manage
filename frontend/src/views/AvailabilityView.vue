<script setup>
// 房量查询：各房型在一段日期内还剩几间；点某个房型看每一晚的可售、已订、在住、剩余。
import { onMounted, ref } from 'vue'
import { getNightly, getRemainingByType } from '../api/availability'
import { attempt } from '../utils/feedback'
import { addDays, parseDate, today } from '../utils/date'
import { yuan } from '../utils/format'

const range = ref([today(), addDays(today(), 7)])
const types = ref([])
const loading = ref(false)

const selected = ref(null)
const nights = ref([])
const loadingNights = ref(false)

async function query() {
  if (!range.value) return
  loading.value = true
  const { ok, data } = await attempt(() => getRemainingByType(range.value[0], range.value[1]))
  loading.value = false
  if (!ok) return
  types.value = data
  const keep = data.find((t) => t.type_id === selected.value?.type_id) || data[0]
  if (keep) showNights(keep)
}

async function showNights(type) {
  if (!type) return
  selected.value = type
  loadingNights.value = true
  const { ok, data } = await attempt(() => getNightly(type.type_id, range.value[0], range.value[1]))
  loadingNights.value = false
  if (ok) nights.value = data
}

const weekday = (d) => '日一二三四五六'[parseDate(d).getDay()]
const remainType = (n) => (n <= 0 ? 'danger' : n === 1 ? 'warning' : 'success')

onMounted(query)
</script>

<template>
  <div>
    <div class="page-head"><h2>房量查询</h2></div>

    <div class="panel">
      <div class="toolbar">
        <span>住店日期</span>
        <el-date-picker
          v-model="range"
          type="daterange"
          value-format="YYYY-MM-DD"
          range-separator="至"
          start-placeholder="抵店日"
          end-placeholder="离店日"
          :clearable="false"
          @change="query"
        />
        <el-button type="primary" @click="query">查询</el-button>
        <span class="hint">离店日当晚不住，不计入。一段日期的剩余间数 = 其中最紧张那一晚的剩余。</span>
      </div>

      <el-row :gutter="20">
        <el-col :span="9">
          <p class="panel-title">各房型剩余间数</p>
          <el-table
            v-loading="loading"
            :data="types"
            border
            highlight-current-row
            :current-row-key="selected?.type_id"
            row-key="type_id"
            @row-click="showNights"
          >
            <el-table-column prop="type_name" label="房型" />
            <el-table-column label="房价/晚" align="right">
              <template #default="{ row }">{{ yuan(row.price) }}</template>
            </el-table-column>
            <el-table-column label="剩余" align="center" width="90">
              <template #default="{ row }">
                <el-tag :type="remainType(row.remaining)" effect="dark">{{ row.remaining }} 间</el-tag>
              </template>
            </el-table-column>
          </el-table>
          <div class="hint" style="margin-top: 8px">点击某个房型，在右边看每一晚的明细。</div>
        </el-col>

        <el-col :span="15">
          <p class="panel-title">{{ selected ? `${selected.type_name} · 每晚房量` : '每晚房量' }}</p>
          <el-table v-loading="loadingNights" :data="nights" border max-height="520">
            <el-table-column label="日期" min-width="130">
              <template #default="{ row }">{{ row.night }} <span class="muted">周{{ weekday(row.night) }}</span></template>
            </el-table-column>
            <el-table-column prop="sellable" label="可售" align="center" />
            <el-table-column prop="reserved" label="已订" align="center" />
            <el-table-column prop="occupied" label="在住" align="center" />
            <el-table-column label="剩余" align="center">
              <template #default="{ row }">
                <el-tag :type="remainType(row.remaining)">{{ row.remaining }}</el-tag>
              </template>
            </el-table-column>
          </el-table>
          <div class="hint" style="margin-top: 8px">
            剩余 = 可售（不含维修中的房间）− 已订（预订留着的间数）− 在住。房间转入维修后剩余可能为负。
          </div>
        </el-col>
      </el-row>
    </div>
  </div>
</template>
