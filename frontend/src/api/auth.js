import { get, post } from './http'

/** 登录。返回 { user_id, account, real_name, role } */
export const login = (account, password) => post('/api/auth/login', { account, password })

/** 修改自己的密码：要先验证旧密码。任何角色都能调用 */
export const changeMyPassword = (oldPassword, newPassword) =>
  post('/api/auth/password', { old_password: oldPassword, new_password: newPassword })

export const logout = () => post('/api/auth/logout')

/** 当前登录的操作员；未登录时抛出 401 */
export const getCurrentUser = () => get('/api/auth/me')
