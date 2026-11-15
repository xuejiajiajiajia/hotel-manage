import { get, post, del } from './http'

/**
 * 后端当前时间。页面刚打开、切换模式之后各取一次；平时靠每个响应的 X-Now 更新。
 * 返回 { now: '2026-11-16T14:20:00', today: '2026-11-16', mode: 'normal' | 'sim' }
 */
export const getClock = () => get('/api/clock')

// ----- 推演副本本身的操作：影响所有在推演里的人 -----
// “进入 / 退出推演”不是接口，只是之后的请求带不带 X-Mode 头，见 src/sim.js。

/**
 * 副本的状态，登录即可查看。
 * 返回 { exists, created_at, now, offset_seconds }；不存在时 exists 为 false，其余为 null。
 */
export const getSandbox = () => get('/api/sandbox')

/** 创建副本（仅管理员）：复制真实数据此刻的状态，偏移量为零；已有副本则先丢弃再建 */
export const createSandbox = () => post('/api/sandbox')

/** 把推演时间往前拨（仅管理员）。seconds 只能为正数 */
export const advanceSandbox = (seconds) => post('/api/sandbox/advance', { seconds })

/** 丢弃副本（仅管理员） */
export const discardSandbox = () => del('/api/sandbox')
