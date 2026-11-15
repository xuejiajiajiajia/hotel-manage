import { get, post, put } from './http'

/**
 * status 可选：已预订 / 已入住 / 已取消 / 未到。
 * 返回 [{ res_id, guest_id, guest_name, phone, type_id, type_name, price,
 *         arrive_date, leave_date, room_count, opened_count, status }]
 */
export const listReservations = (status) => get('/api/reservations', { status })

/** data: { guest_id, type_id, arrive_date, leave_date, room_count }。返回 { res_id } */
export const createReservation = (data) => post('/api/reservations', data)

/** 改日期或间数。data: { arrive_date, leave_date, room_count } */
export const rescheduleReservation = (resId, data) => put(`/api/reservations/${resId}`, data)

export const cancelReservation = (resId) => post(`/api/reservations/${resId}/cancel`)

export const markNoShow = (resId) => post(`/api/reservations/${resId}/no-show`)

/**
 * 预订客人到店，一次开出所有房间。
 * data: { room_nos: ['502','503'], guest_ids?: [5, 7], expect_leave?, deposit }
 *   guest_ids 与 room_nos 一一对应，不传则都登记在订房人名下；deposit 是每间房的押金。
 * 返回 { stay_ids: [...], released: 没用上而被释放的间数 }
 */
export const checkInReservation = (resId, data) => post(`/api/reservations/${resId}/check-in`, data)
