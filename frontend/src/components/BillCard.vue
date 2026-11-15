<script setup>
// 账单：晚数、房费、消费、合计、押金、应退或应补。预览和退房结算都用它。
import { yuan } from '../utils/format'

defineProps({ bill: { type: Object, default: null } })
</script>

<template>
  <div v-if="bill" class="bill num">
    <div class="row">
      <span>房费 <em>{{ yuan(bill.room_price) }} × {{ bill.nights }} 晚</em></span>
      <span>{{ yuan(bill.room_fee) }}</span>
    </div>
    <div class="row"><span>消费</span><span>{{ yuan(bill.charges) }}</span></div>
    <div class="row total"><span>合计</span><span>{{ yuan(bill.total) }}</span></div>
    <div class="row"><span>已交押金</span><span>{{ yuan(bill.deposit) }}</span></div>
    <div v-if="bill.amount_due > 0" class="row result due">
      <span>客人应补</span><span>{{ yuan(bill.amount_due) }}</span>
    </div>
    <div v-else class="row result refund">
      <span>应退客人</span><span>{{ yuan(bill.refund) }}</span>
    </div>
  </div>
</template>

<style scoped>
.bill { font-size: 14px; }
.row { display: flex; justify-content: space-between; padding: 7px 0; }
.row em { font-style: normal; color: #909399; font-size: 12px; margin-left: 6px; }
.total { border-top: 1px solid #ebeef5; margin-top: 4px; padding-top: 11px; font-weight: 600; }
.result { margin-top: 6px; padding: 10px 12px; border-radius: 6px; font-size: 16px; font-weight: 600; }
.due { background: #fef0f0; color: #d03050; }
.refund { background: #f0f9eb; color: #3a8f1f; }
</style>
