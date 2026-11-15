// 接口层的唯一出口：所有接口函数都经过这里的 request()。
// 现在后端还没有接口，请求交给 src/mock/ 里的占位实现。
// 后端写好后，把 USE_MOCK 改成 false 并补上下面标了 TODO 的 fetch，页面和其他接口文件都不用改。
//
// 这里还统一处理两件与页面无关的事：
//   1. 推演模式下给每个请求加请求头 X-Mode: sim（正常模式不加）；
//   2. 从每个响应的 X-Now 响应头读出后端时间，存进全局时钟（src/clock.js）。

import { mockRequest } from '../mock/server'
import { isSim, setServerNow } from '../clock'

const USE_MOCK = true // TODO: 后端接口可用后改为 false

/**
 * 接口失败时抛出。
 * message 是后端 {"error": "..."} 里的中文提示，status 是 HTTP 状态码，
 * code 是个别错误附带的代号（目前只有 SANDBOX_NOT_FOUND）。
 */
export class ApiError extends Error {
  constructor(message, status, code) {
    super(message)
    this.status = status
    this.code = code
  }
}

let onUnauthorized = () => {}
let onSandboxMissing = () => {}
/** 登记“收到 401 时做什么”（跳回登录页），由 main.js 调用。 */
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn
}
/** 登记“推演副本不存在时做什么”（提示并切回正常模式），由 main.js 调用。 */
export function setSandboxMissingHandler(fn) {
  onSandboxMissing = fn
}

/**
 * @param {'GET'|'POST'|'PUT'|'DELETE'} method
 * @param {string} path  以 /api 开头
 * @param {{query?: object, body?: object}} [options]
 * @returns {Promise<any>} 成功时返回响应里 data 字段的内容
 */
export async function request(method, path, { query, body } = {}) {
  const headers = {}
  if (isSim()) headers['X-Mode'] = 'sim'

  let status, payload, serverNow

  if (USE_MOCK) {
    const res = await mockRequest(method, path, query, body, headers)
    status = res.status
    payload = res.payload
    serverNow = res.headers['X-Now']
  } else {
    // TODO: 接通后端。大致如下（登录状态靠 session cookie，同源请求会自动带上）：
    //
    // const qs = query ? '?' + new URLSearchParams(dropEmpty(query)) : ''
    // if (body) headers['Content-Type'] = 'application/json'
    // const res = await fetch(path + qs, { method, headers, body: body ? JSON.stringify(body) : undefined })
    // status = res.status
    // serverNow = res.headers.get('X-Now')
    // payload = await res.json().catch(() => ({ error: '服务器返回的不是 JSON' }))
    throw new ApiError('后端接口尚未接通', 0)
  }

  setServerNow(serverNow)

  if (status >= 200 && status < 300) return payload.data
  // 没登录时访问登录接口以外的地址才需要跳转；登录失败的 401 只提示
  if (status === 401 && !path.startsWith('/api/auth/')) onUnauthorized()
  if (payload?.code === 'SANDBOX_NOT_FOUND') onSandboxMissing()
  throw new ApiError(payload?.error || '请求失败', status, payload?.code)
}

export const get = (path, query) => request('GET', path, { query })
export const post = (path, body) => request('POST', path, { body })
export const put = (path, body) => request('PUT', path, { body })
export const del = (path) => request('DELETE', path)
