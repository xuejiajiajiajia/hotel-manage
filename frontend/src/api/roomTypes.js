import { get, post, put, del } from './http'

/** 返回 [{ type_id, type_name, bed_count, max_guests, price, description, room_count }] */
export const listRoomTypes = () => get('/api/room-types')

/** data: { type_name, bed_count, max_guests, price, description }。返回 { type_id } */
export const createRoomType = (data) => post('/api/room-types', data)

export const updateRoomType = (typeId, data) => put(`/api/room-types/${typeId}`, data)

export const deleteRoomType = (typeId) => del(`/api/room-types/${typeId}`)
