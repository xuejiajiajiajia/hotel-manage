// 接口层的唯一出口：所有接口函数都经过这里的 request()。接口协议见 docs/api.md。
//
// 这里统一处理三件与页面无关的事：
//   1. 推演模式下给每个请求加请求头 X-Mode: sim（正常模式不加）；
//   2. 从每个响应的 X-Now 响应头读出后端时间，存进全局时钟（src/clock.js）；
//   3. 把 {"error": "..."} 转成 ApiError 抛出，401 和推演库不存在交给登记的处理函数。
//
// 默认向后端发真实请求（开发时由 Vite 把 /api 转发到 Flask）。
// 没有后端时可以用 `npm run dev:mock` 启动，请求改由 src/mock/ 的占位实现在浏览器里处理。

import { isSim, setServerNow } from '../clock'

const USE_MOCK = import.meta.env.VITE_USE_MOCK === '1'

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
/** 登记“推演库不存在时做什么”（提示并切回正常模式），由 main.js 调用。 */
export function setSandboxMissingHandler(fn) {
  onSandboxMissing = fn
}

/** 拼查询字符串：没有值的参数不传 */
function queryString(query) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query || {})) {
    if (value !== undefined && value !== null && value !== '') params.set(key, value)
  }
  const text = params.toString()
  return text ? `?${text}` : ''
}

async function send(method, path, query, body, headers) {
  if (USE_MOCK) {
    const { mockRequest } = await import('../mock/server')
    const res = await mockRequest(method, path, query, body, headers)
    return { status: res.status, payload: res.payload, serverNow: res.headers['X-Now'] }
  }

  let res
  try {
    // 登录状态靠 session cookie，同源请求会自动带上
    res = await fetch(path + queryString(query), {
      method,
      headers: body === undefined ? headers : { ...headers, 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError('连接不上服务器，请确认后端已启动', 0)
  }
  // 后端的响应一定是 JSON；不是的话多半是后端没启动，开发服务器转发失败
  const payload = await res.json().catch(() => null)
  if (payload === null) throw new ApiError(`服务器没有正常响应（${res.status}），请确认后端已启动`, res.status)
  return { status: res.status, payload, serverNow: res.headers.get('X-Now') }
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

  const { status, payload, serverNow } = await send(method, path, query, body, headers)
  setServerNow(serverNow)

  if (status >= 200 && status < 300) return payload.data
  // 没登录时访问登录接口以外的地址才需要跳转；登录失败的 401 只提示
  if (status === 401 && !path.startsWith('/api/auth/')) onUnauthorized()
  if (payload.code === 'SANDBOX_NOT_FOUND') onSandboxMissing()
  throw new ApiError(payload.error || '请求失败', status, payload.code)
}

export const get = (path, query) => request('GET', path, { query })
export const post = (path, body) => request('POST', path, { body })
export const put = (path, body) => request('PUT', path, { body })
export const del = (path) => request('DELETE', path)
