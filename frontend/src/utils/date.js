// 日期一律用 'YYYY-MM-DD' 字符串传递，时间用 'YYYY-MM-DD HH:mm:ss'，与接口约定一致。

const pad = (n) => String(n).padStart(2, '0')

export const fmtDate = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`

export const today = () => fmtDate(new Date())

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

export function nowString() {
  const d = new Date()
  return `${fmtDate(d)} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

/** 从 arrive（含）到 leave（不含）的每一晚 */
export function eachNight(arrive, leave) {
  const out = []
  for (let d = arrive; d < leave; d = addDays(d, 1)) out.push(d)
  return out
}

export const isDate = (s) =>
  typeof s === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(s) && fmtDate(parseDate(s)) === s
