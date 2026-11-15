<script setup>
// 入住单详情：消费、续住、补押金、账单预览、退房结算。
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  addCharge, addDeposit, changeExpectLeave, checkOut, getStay, previewBill, removeCharge,
} from '../api/stays'
import { attempt, confirm } from '../utils/feedback'
import { today } from '../utils/date'
import { MEMBER_TYPE, STAY_STATUS_TYPE, yuan } from '../utils/format'
import BillCard from '../components/BillCard.vue'

const route = useRoute()
const router = useRouter()
const stayId = Number(route.params.id)

const stay = ref(null)
const bill = ref(null)
const loading = ref(false)
const inHouse = computed(() => stay.value?.status === '在住')

// 每次改动之后都重新取入住单和账单，右边的账单预览始终是最新的
async function load() {
  loading.value = true
  const { ok, data } = await attempt(() => Promise.all([getStay(stayId), previewBill(stayId)]))
  loading.value = false
  if (ok) [stay.value, bill.value] = data
}
onMounted(load)

// ----- 消费 -----
const COMMON_ITEMS = ['餐厅午餐', '餐厅晚餐', '洗衣服务', '迷你吧-矿泉水', '迷你吧-红酒', '温泉门票']
const charge = reactive({ item_name: '', amount: undefined })
const suggest = (q, cb) => cb(COMMON_ITEMS.filter((i) => !q || i.includes(q)).map((value) => ({ value })))

async function submitCharge() {
  const { ok } = await attempt(() => addCharge(stayId, charge.item_name, charge.amount), '已记一笔消费')
  if (!ok) return
  Object.assign(charge, { item_name: '', amount: undefined })
  load()
}
async function undoCharge(row) {
  if (!(await confirm(`撤销消费“${row.item_name}”${yuan(row.amount)}？`))) return
  const { ok } = await attempt(() => removeCharge(stayId, row.charge_id), '消费已撤销')
  if (ok) load()
}

// ----- 续住 / 提前离店 -----
const showLeave = ref(false)
const newLeave = ref('')
const savingLeave = ref(false)
const beforeToday = (date) => date < new Date(new Date().setHours(0, 0, 0, 0))
function openLeave() {
  newLeave.value = stay.value.expect_leave
  showLeave.value = true
}
async function submitLeave() {
  savingLeave.value = true
  const { ok } = await attempt(() => changeExpectLeave(stayId, newLeave.value), `预计离店日已改为 ${newLeave.value}`)
  savingLeave.value = false
  if (!ok) return
  showLeave.value = false
  load()
}

// ----- 补押金 -----
const showDeposit = ref(false)
const depositAmount = ref(200)
async function submitDeposit() {
  const { ok } = await attempt(() => addDeposit(stayId, depositAmount.value), `已补交押金 ${yuan(depositAmount.value)}`)
  if (!ok) return
  showDeposit.value = false
  load()
}

// ----- 退房结算：先看账单，确认后再结算 -----
const showCheckout = ref(false)
const checkoutBill = ref(null)
const finalBill = ref(null) // 结算完成后的最终账单
const checkingOut = ref(false)

async function openCheckout() {
  const { ok, data } = await attempt(() => previewBill(stayId))
  if (!ok) return
  checkoutBill.value = data
  finalBill.value = null
  showCheckout.value = true
}
async function submitCheckout() {
  checkingOut.value = true
  const { ok, data } = await attempt(() => checkOut(stayId), `房间 ${stay.value.room_no} 已退房，转为待清扫`)
  checkingOut.value = false
  if (!ok) return
  finalBill.value = data
  load()
}
</script>

<template>
  <div v-loading="loading">
    <div class="page-head">
      <h2>
        <el-button link @click="router.push({ name: 'stays' })">← 入住管理</el-button>
        入住单 #{{ stayId }}
        <el-tag v-if="stay" :type="STAY_STATUS_TYPE[stay.status]" style="margin-left: 8px">{{ stay.status }}</el-tag>
      </h2>
      <div v-if="inHouse">
        <el-button @click="openLeave">续住 / 改离店日</el-button>
        <el-button @click="showDeposit = true">补押金</el-button>
        <el-button type="danger" @click="openCheckout">退房结算</el-button>
      </div>
    </div>

    <el-row v-if="stay" :gutter="16">
      <el-col :span="16">
        <div class="panel">
          <p class="panel-title">入住信息</p>
          <el-descriptions :column="2" border>
            <el-descriptions-item label="房间">
              <b>{{ stay.room_no }}</b>　{{ stay.type_name }}
            </el-descriptions-item>
            <el-descriptions-item label="房价">
              {{ yuan(stay.room_price) }}/晚 <span class="muted">（开房时的价格）</span>
            </el-descriptions-item>
            <el-descriptions-item label="客人">
              {{ stay.guest_name }}
              <el-tag size="small" :type="MEMBER_TYPE[stay.member_level]" effect="plain">{{ stay.member_level }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="联系电话">{{ stay.phone }}</el-descriptions-item>
            <el-descriptions-item label="入住时间">{{ stay.checkin_time }}</el-descriptions-item>
            <el-descriptions-item :label="inHouse ? '预计离店' : '退房时间'">
              <template v-if="inHouse">
                {{ stay.expect_leave }}
                <el-tag v-if="stay.expect_leave < today()" size="small" type="danger">超期未退</el-tag>
                <el-tag v-else-if="stay.expect_leave === today()" size="small" type="warning">今日离店</el-tag>
              </template>
              <template v-else>{{ stay.actual_leave }}</template>
            </el-descriptions-item>
            <el-descriptions-item label="来源">{{ stay.res_id ? `预订单 #${stay.res_id}` : '散客' }}</el-descriptions-item>
            <el-descriptions-item label="经办人">{{ stay.operator_name }}</el-descriptions-item>
          </el-descriptions>
        </div>

        <div class="panel">
          <p class="panel-title">消费明细</p>
          <div v-if="inHouse" class="toolbar">
            <el-autocomplete v-model="charge.item_name" :fetch-suggestions="suggest" placeholder="消费项目" maxlength="30" style="width: 220px" />
            <el-input-number v-model="charge.amount" :min="0" :precision="2" :controls="false" placeholder="金额" style="width: 120px" />
            <el-button type="primary" :disabled="!charge.item_name || !charge.amount" @click="submitCharge">记一笔</el-button>
          </div>
          <el-table :data="stay.charges" border empty-text="还没有消费">
            <el-table-column prop="charge_time" label="时间" width="180" />
            <el-table-column prop="item_name" label="项目" />
            <el-table-column label="金额" width="120" align="right">
              <template #default="{ row }">{{ yuan(row.amount) }}</template>
            </el-table-column>
            <el-table-column v-if="inHouse" label="操作" width="90" align="center">
              <template #default="{ row }">
                <el-button link type="danger" @click="undoCharge(row)">撤销</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-col>

      <el-col :span="8">
        <div class="panel">
          <p class="panel-title">{{ inHouse ? '账单预览（如果现在退房）' : '结算账单' }}</p>
          <BillCard :bill="bill" />
          <div class="hint" style="margin-top: 10px">晚数按日期算：当天入住当天退房算 1 晚。</div>
        </div>
      </el-col>
    </el-row>

    <el-dialog v-model="showLeave" title="续住 / 改离店日" width="420px">
      <el-form label-width="96px">
        <el-form-item label="原离店日">{{ stay?.expect_leave }}</el-form-item>
        <el-form-item label="新离店日">
          <el-date-picker v-model="newLeave" value-format="YYYY-MM-DD" :disabled-date="beforeToday" :clearable="false" />
        </el-form-item>
      </el-form>
      <div class="hint">续住只检查新增的那几晚：如果这个房型已被预订订满，会被拒绝并提示是哪一晚不够。提前离店不受限制。</div>
      <template #footer>
        <el-button @click="showLeave = false">取消</el-button>
        <el-button type="primary" :loading="savingLeave" @click="submitLeave">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="showDeposit" title="补交押金" width="380px">
      <el-form label-width="96px">
        <el-form-item label="已交押金">{{ yuan(stay?.deposit) }}</el-form-item>
        <el-form-item label="本次补交">
          <el-input-number v-model="depositAmount" :min="0" :step="100" :precision="2" controls-position="right" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showDeposit = false">取消</el-button>
        <el-button type="primary" @click="submitDeposit">确认补交</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="showCheckout" :title="finalBill ? '退房完成' : '退房结算'" width="440px">
      <p v-if="stay" style="margin-top: 0">
        房间 <b>{{ stay.room_no }}</b>　{{ stay.guest_name }}　{{ stay.checkin_time.slice(0, 10) }} 入住
      </p>
      <BillCard :bill="finalBill || checkoutBill" />
      <el-alert v-if="finalBill" type="success" :closable="false" show-icon style="margin-top: 12px">
        已退房，房间转为“待清扫”。入住单不能再修改。
      </el-alert>
      <div v-else class="hint" style="margin-top: 12px">确认后入住单不能再修改，房间转为“待清扫”。</div>
      <template #footer>
        <template v-if="finalBill">
          <el-button type="primary" @click="showCheckout = false">完成</el-button>
        </template>
        <template v-else>
          <el-button @click="showCheckout = false">再看看</el-button>
          <el-button type="danger" :loading="checkingOut" @click="submitCheckout">确认退房</el-button>
        </template>
      </template>
    </el-dialog>
  </div>
</template>
