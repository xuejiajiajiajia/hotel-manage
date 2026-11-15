import { get, post, put, del } from './http'

/** keyword 按姓名、电话、证件号模糊查找。返回 [{ guest_id, id_card, guest_name, gender, phone, member_level }] */
export const listGuests = (keyword) => get('/api/guests', { keyword })

/** data: { guest_name, gender, phone, id_card, member_level }。返回 { guest_id } */
export const createGuest = (data) => post('/api/guests', data)

export const updateGuest = (guestId, data) => put(`/api/guests/${guestId}`, data)

export const deleteGuest = (guestId) => del(`/api/guests/${guestId}`)
