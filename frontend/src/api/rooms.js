import { get, post, put, del } from './http'

/**
 * 房态列表（对应视图 v_room_status）。
 * 返回 [{ room_no, floor_no, type_id, type_name, price, room_status, note,
 *         stay_id, guest_name, expect_leave }]，后三项只有「已入住」的房间有值。
 */
export const listRooms = () => get('/api/rooms')

/** 入住率（对应视图 v_occupancy）。返回 { total, occupied, vacant, dirty, maintenance, occupancy_rate } */
export const getOccupancy = () => get('/api/rooms/occupancy')

/** data: { room_no, floor_no, type_id, note } */
export const createRoom = (data) => post('/api/rooms', data)

/** data: { floor_no, type_id, note }。房号不能改 */
export const updateRoom = (roomNo, data) => put(`/api/rooms/${encodeURIComponent(roomNo)}`, data)

export const deleteRoom = (roomNo) => del(`/api/rooms/${encodeURIComponent(roomNo)}`)

/** 清扫完成：待清扫 → 空闲 */
export const markRoomClean = (roomNo) => post(`/api/rooms/${encodeURIComponent(roomNo)}/clean`)

/** 报修：空闲/待清扫 → 维修 */
export const startMaintenance = (roomNo, note) =>
  post(`/api/rooms/${encodeURIComponent(roomNo)}/maintenance`, { note })

/** 修好：维修 → 空闲 */
export const finishMaintenance = (roomNo) =>
  post(`/api/rooms/${encodeURIComponent(roomNo)}/maintenance/finish`)
