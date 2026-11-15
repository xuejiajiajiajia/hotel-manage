import { get, post, put, del } from './http'

/** 返回 [{ user_id, account, real_name, role }]，不含密码 */
export const listUsers = () => get('/api/users')

/** data: { account, password, real_name, role }。返回 { user_id } */
export const createUser = (data) => post('/api/users', data)

/** data: { real_name, role }。账号不能改 */
export const updateUser = (userId, data) => put(`/api/users/${userId}`, data)

export const resetUserPassword = (userId, password) => post(`/api/users/${userId}/password`, { password })

export const deleteUser = (userId) => del(`/api/users/${userId}`)
