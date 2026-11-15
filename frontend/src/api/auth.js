import { get, post } from './http'

/** 登录。返回 { user_id, account, real_name, role } */
export const login = (account, password) => post('/api/auth/login', { account, password })

export const logout = () => post('/api/auth/logout')

/** 当前登录的操作员；未登录时抛出 401 */
export const getCurrentUser = () => get('/api/auth/me')
