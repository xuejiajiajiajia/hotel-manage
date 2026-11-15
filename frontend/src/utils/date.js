// 日期一律用 'YYYY-MM-DD' 字符串传递，时间用 'YYYY-MM-DD HH:mm:ss'，与接口约定一致。
// 不要把日期字符串交给 new Date('2026-11-16') 解析：那会按 UTC 解析，有差一天的风险。
// 这里的 parseDate 把字符串拆成年月日再构造，只用于日期加减。

import { serverToday } from '../clock'

const pad = (n) => String(n).padStart(2, '0')

export const fmtDate = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`

/** 后端的“今天”。来自接口响应的 X-Now，不是浏览器时间。 */
export const today = () => serverToday()

export function parseDate(s) {
  const [y, m, d] = s.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function addDays(s, n) {
  const d = parseDate(s)
  d.setDate(d.getDate() + n)
  return fmtDate(d)
}

/** b 比 a 晚几天 */
export const diffDays = (a, b) => Math.round((parseDate(b) - parseDate(a)) / 86400000)

/** 从 arrive（含）到 leave（不含）的每一晚 */
export function eachNight(arrive, leave) {
  const out = []
  for (let d = arrive; d < leave; d = addDays(d, 1)) out.push(d)
  return out
}

export const isDate = (s) =>
  typeof s === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(s) && fmtDate(parseDate(s)) === s

// 日期选择器置灰用：参数是选择器面板上某一格对应的 Date 对象，与后端的“今天”比较
export const isBeforeToday = (cell) => fmtDate(cell) < today()
export const isTodayOrBefore = (cell) => fmtDate(cell) <= today()
