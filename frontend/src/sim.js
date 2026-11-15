// 推演模式的进入、退出，以及对副本的操作。
//
// “进入 / 退出推演”不是接口：只是切换全局的 mode，之后接口层给每个请求带不带 X-Mode: sim。
// 创建、拨时间、丢弃是对副本本身的操作，影响所有在推演里的人，只有管理员能做。

import { ElMessage } from 'element-plus'
import router from './router'
import { advanceSandbox, createSandbox, discardSandbox, getClock, getSandbox } from './api/clock'
import { bumpEpoch, setMode } from './clock'
import { attempt, confirm } from './utils/feedback'

/** 模式或推演时间变了之后：重新取一次后端时间，回到首页，并让页面整个重新加载数据 */
export async function reloadAfterModeChange() {
  await getClock().catch(() => {})
  // 正在看的入住单在另一份数据里可能不存在，统一回首页
  const name = router.currentRoute.value.name // 页面还没打开完时为空，不用跳
  if (name && name !== 'dashboard' && name !== 'login') {
    await router.push({ name: 'dashboard' })
  }
  bumpEpoch()
}

/** 只重新加载当前页面的数据（拨时间之后用，不离开当前页面） */
async function reloadCurrentPage() {
  await getClock().catch(() => {})
  bumpEpoch()
}

export async function enterSim(isAdmin) {
  const { ok, data } = await attempt(() => getSandbox())
  if (!ok) return
  if (!data.exists) {
    if (!isAdmin) {
      ElMessage.warning({ message: '推演尚未开始，需要管理员先创建', duration: 5000, showClose: true })
      return
    }
    const yes = await confirm(
      '推演尚未开始。创建后会把真实数据此刻的状态复制一份，之后在推演里做的操作、拨的时间都只影响这份副本，真实数据不变。现在创建并进入？',
      '开始推演',
    )
    if (!yes) return
    if (!(await attempt(() => createSandbox(), '推演已创建')).ok) return
  }
  setMode('sim')
  await reloadAfterModeChange()
}

export async function exitSim() {
  setMode('normal')
  await reloadAfterModeChange()
}

/** 往前拨时间。返回最新的副本状态，失败返回 null */
export async function advanceSim(seconds, label) {
  const { ok, data } = await attempt(() => advanceSandbox(seconds), `推演时间已往前拨 ${label}`)
  if (!ok) return null
  await reloadCurrentPage()
  return data
}

/** 丢弃后重新创建：回到真实数据此刻的状态，偏移量归零 */
export async function recreateSim() {
  const yes = await confirm(
    '重新创建会丢弃推演里做过的所有操作，重新复制真实数据此刻的状态，推演时间也回到现在。所有正在推演的人都会受影响。继续？',
    '重新创建推演',
  )
  if (!yes) return null
  const { ok, data } = await attempt(() => createSandbox(), '推演已重新创建')
  if (!ok) return null
  await reloadAfterModeChange()
  return data
}

/** 丢弃副本并回到正常模式 */
export async function discardSim() {
  const yes = await confirm(
    '丢弃后推演里做过的所有操作都会消失，不能合并回真实数据。所有正在推演的人都会被切回正常模式。继续？',
    '丢弃推演',
  )
  if (!yes) return
  if (!(await attempt(() => discardSandbox(), '推演已丢弃，回到正常模式')).ok) return
  setMode('normal')
  await reloadAfterModeChange()
}
