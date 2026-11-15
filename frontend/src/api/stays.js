import { get, post, put, del } from './http'

/**
 * status 可选：在住 / 已退房。
 * 返回 [{ stay_id, guest_id, guest_name, phone, room_no, type_name, room_price, res_id,
 *         operator_name, checkin_time, expect_leave, actual_leave, deposit, charges_total, status }]
 */
export const listStays = (status) => get('/api/stays', { status })

/** 在列表字段之外多出 member_level 和 charges: [{ charge_id, item_name, amount, charge_time }] */
export const getStay = (stayId) => get(`/api/stays/${stayId}`)

/** 散客开房。data: { guest_id, room_no, expect_leave, deposit }。返回 { stay_id } */
export const openRoom = (data) => post('/api/stays', data)

/** 记一笔消费。返回 { charge_id } */
export const addCharge = (stayId, itemName, amount) =>
  post(`/api/stays/${stayId}/charges`, { item_name: itemName, amount })

export const removeCharge = (stayId, chargeId) => del(`/api/stays/${stayId}/charges/${chargeId}`)

/** 续住或提前离店 */
export const changeExpectLeave = (stayId, expectLeave) =>
  put(`/api/stays/${stayId}/expect-leave`, { expect_leave: expectLeave })

/** 补交押金 */
export const addDeposit = (stayId, amount) => post(`/api/stays/${stayId}/deposit`, { amount })

/**
 * 预览此刻退房的账单，不改任何数据。
 * 返回 { nights, room_price, room_fee, charges, total, deposit, refund, amount_due }
 */
export const previewBill = (stayId) => get(`/api/stays/${stayId}/bill`)

/** 退房结算。返回最终账单，字段同 previewBill */
export const checkOut = (stayId) => post(`/api/stays/${stayId}/check-out`)
