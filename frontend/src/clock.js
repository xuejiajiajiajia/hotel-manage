// 时间与模式的全局状态。
//
// 时间的唯一来源是后端：每个接口响应都带 X-Now 响应头，接口层（api/http.js）读到后存到这里。
// 页面上凡是和业务有关的“现在”“今天”都从这里取，不使用浏览器时间。
// 它只用于显示和表单默认值；某个操作允不允许，永远由后端判断。

import { reactive } from 'vue'

const MODE_KEY = 'hotel_mode'

export const clock = reactive({
  now: '', // 后端最近一次给的时间，形如 '2026-11-16T14:20:00'（酒店当地时间）
  mode: sessionStorage.getItem(MODE_KEY) === 'sim' ? 'sim' : 'normal', // normal 正常 / sim 推演
  epoch: 0, // 模式切换、拨时间之后加一，让当前页面整个重新加载数据
})

let receivedAt = 0 // 收到 clock.now 的时刻，只用来让界面上的时钟走秒

export function setServerNow(value) {
  if (!value) return
  clock.now = value
  receivedAt = performance.now()
}

export function setMode(mode) {
  clock.mode = mode
  sessionStorage.setItem(MODE_KEY, mode)
}

export const isSim = () => clock.mode === 'sim'

export function bumpEpoch() {
  clock.epoch += 1
}

/** 后端的“今天”，'YYYY-MM-DD' */
export const serverToday = () => clock.now.slice(0, 10)

const pad = (n) => String(n).padStart(2, '0')

/**
 * 界面上显示的时钟：以最近一次后端时间为基准自己走秒。只是显示，不用于任何判断。
 * 字符串拆开后按年月日时分秒构造，不交给 new Date('...') 解析。
 */
export function displayNow() {
  if (!clock.now) return ''
  const [datePart, timePart] = clock.now.split('T')
  const [y, m, d] = datePart.split('-').map(Number)
  const [hh, mm, ss] = timePart.split(':').map(Number)
  const elapsed = Math.floor((performance.now() - receivedAt) / 1000)
  const t = new Date(y, m - 1, d, hh, mm, ss + elapsed)
  return (
    `${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())} ` +
    `${pad(t.getHours())}:${pad(t.getMinutes())}:${pad(t.getSeconds())}`
  )
}
