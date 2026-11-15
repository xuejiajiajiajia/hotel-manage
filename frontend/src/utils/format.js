export const yuan = (n) => (n == null ? '—' : `¥${Number(n).toFixed(2)}`)

// 各状态在界面上用的标签颜色（Element Plus 的 tag type）
export const ROOM_STATUS_TYPE = { 空闲: 'success', 已入住: 'primary', 待清扫: 'warning', 维修: 'info' }
export const RES_STATUS_TYPE = { 已预订: 'primary', 已入住: 'success', 已取消: 'info', 未到: 'warning' }
export const STAY_STATUS_TYPE = { 在住: 'primary', 已退房: 'info' }
export const MEMBER_TYPE = { 普通: 'info', 银卡: 'primary', 金卡: 'warning' }

export const ROLES = ['管理员', '前台']
export const MEMBER_LEVELS = ['普通', '银卡', '金卡']
