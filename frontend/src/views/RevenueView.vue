<script setup>
// 营收报表（仅管理员）：按退房日期统计房费和消费。
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts/core'
import { BarChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { getInHouseEstimate, getRevenue } from '../api/reports'
import { attempt } from '../utils/feedback'
import { addDays, today } from '../utils/date'
import { yuan } from '../utils/format'

echarts.use([BarChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer])

const range = ref([addDays(today(), -13), today()])
const report = ref(null)
const estimate = ref(null) // 在住客人的预计收入，与日期范围无关
const loading = ref(false)
const chartEl = ref(null)
let chart = null

async function load() {
  if (!range.value) return
  loading.value = true
  const { ok, data } = await attempt(() => Promise.all([getRevenue(range.value[0], range.value[1]), getInHouseEstimate()]))
  loading.value = false
  if (!ok) return
  ;[report.value, estimate.value] = data
  await nextTick()
  draw()
}

function draw() {
  if (!chartEl.value) return
  chart ??= echarts.init(chartEl.value)
  const days = report.value.by_day
  chart.setOption({
    color: ['#2f6fed', '#f0a020'],
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => yuan(v) },
    legend: { data: ['房费', '消费'], right: 0 },
    grid: { left: 56, right: 12, top: 40, bottom: 28 },
    xAxis: { type: 'category', data: days.map((d) => d.date.slice(5)), axisTick: { show: false } },
    yAxis: { type: 'value', axisLabel: { formatter: '¥{value}' }, splitLine: { lineStyle: { color: '#eef0f3' } } },
    series: [
      { name: '房费', type: 'bar', stack: 'total', barMaxWidth: 28, data: days.map((d) => d.room_fee) },
      { name: '消费', type: 'bar', stack: 'total', barMaxWidth: 28, data: days.map((d) => d.charges) },
    ],
  })
}

const resize = () => chart?.resize()
onMounted(() => {
  window.addEventListener('resize', resize)
  load()
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  chart?.dispose()
})

function quick(days) {
  range.value = [addDays(today(), -(days - 1)), today()]
  load()
}
</script>

<template>
  <div v-loading="loading">
    <div class="page-head"><h2>营收报表</h2></div>

    <div class="panel">
      <div class="toolbar">
        <span>退房日期</span>
        <el-date-picker
          v-model="range"
          type="daterange"
          value-format="YYYY-MM-DD"
          range-separator="至"
          :clearable="false"
          @change="load"
        />
        <el-button @click="quick(7)">近 7 天</el-button>
        <el-button @click="quick(14)">近 14 天</el-button>
        <el-button @click="quick(30)">近 30 天</el-button>
        <span class="hint">只统计已退房结算的入住单，在住的不计入。</span>
      </div>

      <div v-if="report" class="cards num">
        <div class="card"><div class="label">营收合计</div><div class="value">{{ yuan(report.summary.total) }}</div></div>
        <div class="card"><div class="label">房费</div><div class="value">{{ yuan(report.summary.room_fee) }}</div></div>
        <div class="card"><div class="label">消费</div><div class="value">{{ yuan(report.summary.charges) }}</div></div>
        <div class="card"><div class="label">退房单数 / 间夜</div><div class="value">{{ report.summary.stay_count }} 单 / {{ report.summary.nights }} 晚</div></div>
      </div>
    </div>

    <div v-if="estimate" class="panel estimate">
      <div>
        <p class="panel-title" style="margin-bottom: 4px">在住客人的预计收入</p>
        <div class="hint">{{ estimate.stay_count }} 张在住的入住单，按“如果现在退房”估算。还没结账，不计入上面的营收。</div>
      </div>
      <div class="estimate-nums num">
        <span>房费 {{ yuan(estimate.room_fee) }}</span>
        <span>消费 {{ yuan(estimate.charges) }}</span>
        <b>合计 {{ yuan(estimate.total) }}</b>
      </div>
    </div>

    <div class="panel">
      <p class="panel-title">每日营收</p>
      <div ref="chartEl" style="height: 300px" />
    </div>

    <div class="panel">
      <p class="panel-title">按房型</p>
      <el-table :data="report?.by_type || []" border show-summary :summary-method="() => report ? ['合计', report.summary.stay_count, report.summary.nights, yuan(report.summary.room_fee), yuan(report.summary.charges), yuan(report.summary.total)] : []">
        <el-table-column prop="type_name" label="房型" />
        <el-table-column prop="stay_count" label="退房单数" align="center" />
        <el-table-column prop="nights" label="间夜" align="center" />
        <el-table-column label="房费" align="right"><template #default="{ row }">{{ yuan(row.room_fee) }}</template></el-table-column>
        <el-table-column label="消费" align="right"><template #default="{ row }">{{ yuan(row.charges) }}</template></el-table-column>
        <el-table-column label="合计" align="right"><template #default="{ row }">{{ yuan(row.total) }}</template></el-table-column>
      </el-table>
    </div>
  </div>
</template>

<style scoped>
.cards { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; }
.card { background: #f7f9fc; border-radius: 6px; padding: 14px 18px; }
.card .label { font-size: 13px; color: #606266; }
.card .value { font-size: 22px; font-weight: 600; margin-top: 4px; }
.estimate { display: flex; align-items: center; justify-content: space-between; border-left: 4px solid #c0c4cc; }
.estimate-nums { display: flex; gap: 24px; color: #606266; }
.estimate-nums b { color: #303133; }
</style>
