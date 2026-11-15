// 占位的“后端”：按 docs/api.md 的接口协议，在浏览器内存里处理请求。
// 这里把 docs/domain.md 的主要规则照着模拟了一遍（房态流转、逐晚可用性、账单、
// 唯一性、权限），目的是让界面能演示被拒绝时的中文提示。
// 真正的规则以后端领域层为准。只有用 `npm run dev:mock` 启动时才会用到这个目录。

import { createDb } from './db'
import { addDays, diffDays, eachNight, fmtDate, isDate } from '../utils/date'

const DELAY_MS = 300

class HttpError extends Error {
  constructor(status, message, code) {
    super(message)
    this.status = status
    this.code = code
  }
}

// ---------- 两份数据与时间 ----------
// 这里是“后端”，所以可以读系统时间；页面那边只认这里通过 X-Now 给出的时间。

const pad = (n) => String(n).padStart(2, '0')
const hms = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
const iso = (d) => `${fmtDate(d)}T${hms(d)}` // 接口里的时间：2026-11-16T14:20:00

const realDb = createDb(fmtDate(new Date())) // 正常模式的“真实数据”
let sandbox = null // 推演副本：{ db, created_at, offset_seconds }；全局只有一个，所有人共享

const timeFor = (sim) => new Date(Date.now() + (sim && sandbox ? sandbox.offset_seconds * 1000 : 0))

// 当前这次请求用的数据和时间，由 mockRequest 在调用处理函数前设好
let db = realDb
let NOW = new Date()
const today = () => fmtDate(NOW)
const nowString = () => `${fmtDate(NOW)} ${hms(NOW)}` // 存进“数据库”的时间
const nextId = (name) => ++db.seq[name]

const sandboxView = () =>
  sandbox
    ? { exists: true, created_at: sandbox.created_at, now: iso(timeFor(true)), offset_seconds: sandbox.offset_seconds }
    : { exists: false, created_at: null, now: null, offset_seconds: null }
const sandboxMissing = () => new HttpError(409, '推演尚未开始', 'SANDBOX_NOT_FOUND')
const invalid = (m) => new HttpError(400, m) // ValidationError
const notFound = (m) => new HttpError(404, m) // NotFound
const conflict = (m) => new HttpError(409, m) // InvalidState / NoAvailability / AlreadyExists / InUse

// ---------- 小工具 ----------

const r2 = (n) => Math.round(n * 100) / 100
const sum = (list, f) => r2(list.reduce((s, x) => s + f(x), 0))
const str = (v) => (v == null ? '' : String(v).trim())
const maxDate = (a, b) => (a > b ? a : b)

function money(v, name = '金额') {
  const n = Number(v)
  if (v === '' || v == null || !Number.isFinite(n)) throw invalid(`${name}不是有效数字`)
  return r2(n)
}
function int(v, name) {
  const n = Number(v)
  if (v === '' || v == null || !Number.isInteger(n)) throw invalid(`${name}必须是整数`)
  return n
}
function period(arrive, leave) {
  if (!isDate(arrive) || !isDate(leave)) throw invalid('请填写抵店和离店日期')
  if (leave <= arrive) throw invalid('离店日期必须晚于抵店日期')
  if (diffDays(arrive, leave) > 180) throw invalid('日期跨度不能超过 180 晚')
}

const typeOf = (id) => db.roomTypes.find((t) => t.type_id === Number(id))
const roomOf = (no) => db.rooms.find((r) => r.room_no === no)
const guestOf = (id) => db.guests.find((g) => g.guest_id === Number(id))
const userOf = (id) => db.users.find((u) => u.user_id === Number(id))

function mustType(id) {
  const t = typeOf(id)
  if (!t) throw notFound('房型不存在')
  return t
}
function mustRoom(no) {
  const r = roomOf(no)
  if (!r) throw notFound(`房间 ${no} 不存在`)
  return r
}
function mustGuest(id) {
  const g = guestOf(id)
  if (!g) throw notFound('客人不存在，请先选择或新建客人')
  return g
}
function mustRes(id) {
  const r = db.reservations.find((x) => x.res_id === Number(id))
  if (!r) throw notFound('预订单不存在')
  return r
}
function mustStay(id) {
  const s = db.stays.find((x) => x.stay_id === Number(id))
  if (!s) throw notFound('入住单不存在')
  return s
}
function mustInHouse(id) {
  const s = mustStay(id)
  if (s.status !== '在住') throw conflict('入住单已退房，不能再修改')
  return s
}

// ---------- 可用性（对应领域服务 Availability） ----------

function nightly(typeId, arrive, leave, excludeResId) {
  const tomorrow = addDays(today(), 1)
  const typeRooms = db.rooms.filter((r) => r.type_id === typeId)
  const roomNos = new Set(typeRooms.map((r) => r.room_no))
  const sellable = typeRooms.filter((r) => r.room_status !== '维修').length
  const holding = db.reservations.filter(
    (r) => r.type_id === typeId && r.status === '已预订' && r.res_id !== excludeResId,
  )
  const inHouse = db.stays.filter((s) => s.status === '在住' && roomNos.has(s.room_no))
  return eachNight(arrive, leave).map((night) => {
    const reserved = holding
      .filter((r) => r.arrive_date <= night && night < r.leave_date)
      .reduce((n, r) => n + r.room_count, 0)
    // 过了预计离店日还没退房的，按至少占到今晚计算
    const occupied = inHouse.filter(
      (s) => s.checkin_time.slice(0, 10) <= night && night < maxDate(s.expect_leave, tomorrow),
    ).length
    return { night, sellable, reserved, occupied, remaining: sellable - reserved - occupied }
  })
}

function remaining(typeId, arrive, leave, excludeResId) {
  return Math.min(...nightly(typeId, arrive, leave, excludeResId).map((n) => n.remaining))
}

/** 不够时指出是哪一晚。skip 是不需要检查的日期段（预订客人自己订下的那几晚）。 */
function ensureAvailable(typeId, arrive, leave, count, { excludeResId, skip } = {}) {
  for (const n of nightly(typeId, arrive, leave, excludeResId)) {
    if (skip && skip.arrive <= n.night && n.night < skip.leave) continue
    if (n.remaining < count) {
      throw conflict(`该房型 ${n.night} 当晚只剩 ${Math.max(n.remaining, 0)} 间，不够 ${count} 间`)
    }
  }
}

// ---------- 返回给前端的数据形状 ----------

function roomView(r) {
  const t = typeOf(r.type_id)
  const stay = db.stays.find((s) => s.status === '在住' && s.room_no === r.room_no)
  return {
    ...r,
    type_name: t?.type_name,
    price: t?.price,
    stay_id: stay?.stay_id ?? null,
    guest_name: stay ? guestOf(stay.guest_id)?.guest_name : null,
    expect_leave: stay?.expect_leave ?? null,
  }
}

function resView(r) {
  const g = guestOf(r.guest_id)
  const t = typeOf(r.type_id)
  return { ...r, guest_name: g?.guest_name, phone: g?.phone, type_name: t?.type_name, price: t?.price }
}

function stayView(s, withCharges = false) {
  const g = guestOf(s.guest_id)
  const room = roomOf(s.room_no)
  const { charges, ...rest } = s
  const view = {
    ...rest,
    guest_name: g?.guest_name,
    phone: g?.phone,
    member_level: g?.member_level,
    type_id: room?.type_id ?? null,
    type_name: room ? typeOf(room.type_id)?.type_name : null,
    operator_name: userOf(s.operator_id)?.real_name,
    charges_total: sum(charges, (c) => c.amount),
  }
  if (withCharges) {
    view.charges = charges.map((c) => ({ ...c }))
  }
  return view
}

const userView = ({ password, ...rest }) => rest

/** 账单（对应值对象 Bill）。晚数按日期算，不足一晚按一晚。 */
function billOf(s, leaveDate) {
  const nights = Math.max(1, diffDays(s.checkin_time.slice(0, 10), leaveDate))
  const room_fee = r2(s.room_price * nights)
  const charges = sum(s.charges, (c) => c.amount)
  const total = r2(room_fee + charges)
  return {
    nights,
    room_price: s.room_price,
    room_fee,
    charges,
    total,
    deposit: s.deposit,
    refund: Math.max(0, r2(s.deposit - total)),
    amount_due: Math.max(0, r2(total - s.deposit)),
  }
}

// ---------- 字段校验（对应各对象的校验规则） ----------

function guestFields(b) {
  const g = {
    guest_name: str(b.guest_name),
    gender: b.gender,
    phone: str(b.phone),
    id_card: str(b.id_card) || null,
    member_level: b.member_level || '普通',
  }
  if (!g.guest_name || g.guest_name.length > 20) throw invalid('姓名不能为空，且不超过 20 字')
  if (!['男', '女'].includes(g.gender)) throw invalid('性别只能是男或女')
  if (!/^[\d+\- ]{5,20}$/.test(g.phone)) throw invalid('联系电话须为 5 到 20 位，可含数字、加号、短横线、空格')
  if (g.id_card && !/^\d{17}[\dXx]$/.test(g.id_card)) throw invalid('身份证号须为 18 位')
  if (!['普通', '银卡', '金卡'].includes(g.member_level)) throw invalid('会员等级只能是普通、银卡、金卡')
  return g
}

function roomTypeFields(b) {
  const t = {
    type_name: str(b.type_name),
    bed_count: int(b.bed_count, '床位数'),
    max_guests: int(b.max_guests, '最多可住人数'),
    price: money(b.price, '房价'),
    description: str(b.description) || null,
  }
  if (!t.type_name || t.type_name.length > 20) throw invalid('房型名称不能为空，且不超过 20 字')
  if (t.bed_count < 1) throw invalid('床位数至少为 1')
  if (t.max_guests < t.bed_count) throw invalid('最多可住人数不能少于床位数')
  if (t.price <= 0) throw invalid('房价必须大于 0')
  return t
}

function roomFields(b) {
  const r = { floor_no: int(b.floor_no, '楼层'), type_id: Number(b.type_id), note: str(b.note) || null }
  if (r.floor_no < -3 || r.floor_no > 100) throw invalid('楼层须在 -3 到 100 之间')
  if (!typeOf(r.type_id)) throw invalid('请选择房型')
  return r
}

function checkPassword(p) {
  if (typeof p !== 'string' || p.length < 6) throw invalid('密码至少 6 位')
}
function checkRole(role) {
  if (!['管理员', '前台'].includes(role)) throw invalid('角色只能是管理员或前台')
}

// ---------- 路由表 ----------

const routes = []
/** options.public：不需要登录；options.admin：只有管理员能调用 */
function route(method, pattern, handler, options = {}) {
  routes.push({ method, parts: pattern.split('/'), handler, ...options })
}

// 登录状态：真实后端用 session cookie，这里用 sessionStorage 记住是谁
let currentUserId = Number(sessionStorage.getItem('mock_user_id')) || null

route('POST', '/api/auth/login', ({ body }) => {
  const u = db.users.find((x) => x.account === str(body.account))
  if (!u || u.password !== body.password) throw new HttpError(401, '账号或密码不正确')
  currentUserId = u.user_id
  sessionStorage.setItem('mock_user_id', String(u.user_id))
  return userView(u)
}, { public: true })

route('POST', '/api/auth/logout', () => {
  currentUserId = null
  sessionStorage.removeItem('mock_user_id')
  return null
}, { public: true })

route('GET', '/api/auth/me', ({ user }) => userView(user))

// ----- 时钟与推演副本 -----

route('GET', '/api/clock', ({ sim }) => ({ now: iso(NOW), today: today(), mode: sim ? 'sim' : 'normal' }), { public: true })

route('GET', '/api/sandbox', () => sandboxView())

// 创建：把真实数据此刻的状态复制一份，偏移量为零；已有副本则先丢弃再建
route('POST', '/api/sandbox', () => {
  sandbox = { db: JSON.parse(JSON.stringify(realDb)), created_at: iso(new Date()), offset_seconds: 0 }
  return sandboxView()
}, { admin: true })

route('POST', '/api/sandbox/advance', ({ body }) => {
  if (!sandbox) throw sandboxMissing()
  const seconds = Number(body.seconds)
  if (!Number.isInteger(seconds) || seconds <= 0) throw invalid('往前拨的时间必须是正数')
  sandbox.offset_seconds += seconds
  return sandboxView()
}, { admin: true })

route('DELETE', '/api/sandbox', () => {
  sandbox = null // 原本就不存在也算成功
  return null
}, { admin: true })

// 修改自己的密码：任何角色都可以，但要先验证旧密码
route('POST', '/api/auth/password', ({ body, user }) => {
  if (user.password !== body.old_password) throw invalid('原密码不正确')
  checkPassword(body.new_password)
  if (body.new_password === body.old_password) throw invalid('新密码不能和原密码相同')
  user.password = body.new_password
  return null
})

// ----- 房型 -----

route('GET', '/api/room-types', () =>
  db.roomTypes.map((t) => ({ ...t, room_count: db.rooms.filter((r) => r.type_id === t.type_id).length })),
)

route('POST', '/api/room-types', ({ body }) => {
  const t = roomTypeFields(body)
  if (db.roomTypes.some((x) => x.type_name === t.type_name)) throw conflict(`房型「${t.type_name}」已存在`)
  t.type_id = nextId('type_id')
  db.roomTypes.push(t)
  return { type_id: t.type_id }
}, { admin: true })

route('PUT', '/api/room-types/:type_id', ({ params, body }) => {
  const t = mustType(params.type_id)
  const fields = roomTypeFields(body)
  if (db.roomTypes.some((x) => x !== t && x.type_name === fields.type_name)) {
    throw conflict(`房型「${fields.type_name}」已存在`)
  }
  Object.assign(t, fields)
  return null
}, { admin: true })

route('DELETE', '/api/room-types/:type_id', ({ params }) => {
  const t = mustType(params.type_id)
  if (db.rooms.some((r) => r.type_id === t.type_id)) throw conflict(`还有客房属于「${t.type_name}」，不能删除`)
  if (db.reservations.some((r) => r.type_id === t.type_id)) throw conflict(`还有预订单订的是「${t.type_name}」，不能删除`)
  db.roomTypes.splice(db.roomTypes.indexOf(t), 1)
  return null
}, { admin: true })

// ----- 客房 -----

route('GET', '/api/rooms', () =>
  db.rooms.map(roomView).sort((a, b) => a.floor_no - b.floor_no || a.room_no.localeCompare(b.room_no)),
)

route('GET', '/api/rooms/occupancy', () => {
  const count = (s) => db.rooms.filter((r) => r.room_status === s).length
  const total = db.rooms.length
  const occupied = count('已入住')
  return {
    total,
    occupied,
    vacant: count('空闲'),
    dirty: count('待清扫'),
    maintenance: count('维修'),
    occupancy_rate: total ? r2((occupied / total) * 100) : 0,
  }
})

route('POST', '/api/rooms', ({ body }) => {
  const room_no = str(body.room_no)
  if (!/^[A-Za-z0-9-]{1,10}$/.test(room_no)) throw invalid('房号由字母、数字、短横线组成，最长 10 位')
  if (roomOf(room_no)) throw conflict(`房号 ${room_no} 已存在`)
  db.rooms.push({ room_no, ...roomFields(body), room_status: '空闲' })
  return null
}, { admin: true })

route('PUT', '/api/rooms/:room_no', ({ params, body }) => {
  const r = mustRoom(params.room_no)
  const fields = roomFields(body)
  if (r.room_status === '已入住' && fields.type_id !== r.type_id) {
    throw conflict(`房间 ${r.room_no} 有客人在住，不能更换房型`)
  }
  Object.assign(r, fields)
  return null
}, { admin: true })

route('DELETE', '/api/rooms/:room_no', ({ params }) => {
  const r = mustRoom(params.room_no)
  if (r.room_status === '已入住') throw conflict(`房间 ${r.room_no} 有客人在住，不能删除`)
  if (db.stays.some((s) => s.room_no === r.room_no)) throw conflict(`房间 ${r.room_no} 有入住记录，不能删除`)
  db.rooms.splice(db.rooms.indexOf(r), 1)
  return null
}, { admin: true })

route('POST', '/api/rooms/:room_no/clean', ({ params }) => {
  const r = mustRoom(params.room_no)
  if (r.room_status !== '待清扫') throw conflict(`房间 ${r.room_no} 当前为「${r.room_status}」，不需要清扫`)
  r.room_status = '空闲'
  r.note = null
  return null
})

route('POST', '/api/rooms/:room_no/maintenance', ({ params, body }) => {
  const r = mustRoom(params.room_no)
  if (r.room_status === '已入住') throw conflict(`房间 ${r.room_no} 有客人在住，不能停用维修`)
  if (r.room_status === '维修') throw conflict(`房间 ${r.room_no} 已经在维修中`)
  r.room_status = '维修'
  r.note = str(body.note) || null
  return null
})

route('POST', '/api/rooms/:room_no/maintenance/finish', ({ params }) => {
  const r = mustRoom(params.room_no)
  if (r.room_status !== '维修') throw conflict(`房间 ${r.room_no} 当前为「${r.room_status}」，不在维修中`)
  r.room_status = '空闲'
  r.note = null
  return null
})

// ----- 客人 -----

route('GET', '/api/guests', ({ query }) => {
  const k = str(query.keyword).toLowerCase()
  return db.guests
    .filter((g) => !k || [g.guest_name, g.phone, g.id_card].some((v) => v && v.toLowerCase().includes(k)))
    .map((g) => ({ ...g }))
})

function checkIdCardUnique(g, self) {
  if (g.id_card && db.guests.some((x) => x !== self && x.id_card === g.id_card)) {
    throw conflict('该身份证号已登记过客人档案')
  }
}

route('POST', '/api/guests', ({ body }) => {
  const g = guestFields(body)
  checkIdCardUnique(g)
  g.guest_id = nextId('guest_id')
  db.guests.push(g)
  return { guest_id: g.guest_id }
})

route('PUT', '/api/guests/:guest_id', ({ params, body }) => {
  const g = mustGuest(params.guest_id)
  const fields = guestFields(body)
  checkIdCardUnique(fields, g)
  Object.assign(g, fields)
  return null
})

route('DELETE', '/api/guests/:guest_id', ({ params }) => {
  const g = mustGuest(params.guest_id)
  if (db.stays.some((s) => s.guest_id === g.guest_id) || db.reservations.some((r) => r.guest_id === g.guest_id)) {
    throw conflict(`客人「${g.guest_name}」有预订或入住记录，不能删除`)
  }
  db.guests.splice(db.guests.indexOf(g), 1)
  return null
}, { admin: true })

// ----- 操作员 -----

route('GET', '/api/users', () => db.users.map(userView), { admin: true })

route('POST', '/api/users', ({ body }) => {
  const account = str(body.account)
  const real_name = str(body.real_name)
  if (!/^\w{3,20}$/.test(account)) throw invalid('账号由字母、数字、下划线组成，长度 3 到 20')
  if (!real_name) throw invalid('姓名不能为空')
  checkRole(body.role)
  checkPassword(body.password)
  if (db.users.some((u) => u.account === account)) throw conflict(`账号 ${account} 已存在`)
  const u = { user_id: nextId('user_id'), account, password: body.password, real_name, role: body.role }
  db.users.push(u)
  return { user_id: u.user_id }
}, { admin: true })

const adminCount = () => db.users.filter((u) => u.role === '管理员').length

route('PUT', '/api/users/:user_id', ({ params, body }) => {
  const u = userOf(params.user_id)
  if (!u) throw notFound('操作员不存在')
  const real_name = str(body.real_name)
  if (!real_name) throw invalid('姓名不能为空')
  checkRole(body.role)
  if (u.role === '管理员' && body.role !== '管理员' && adminCount() <= 1) throw conflict('至少要保留一个管理员')
  u.real_name = real_name
  u.role = body.role
  return null
}, { admin: true })

route('POST', '/api/users/:user_id/password', ({ params, body }) => {
  const u = userOf(params.user_id)
  if (!u) throw notFound('操作员不存在')
  checkPassword(body.password)
  u.password = body.password
  return null
}, { admin: true })

route('DELETE', '/api/users/:user_id', ({ params, user }) => {
  const u = userOf(params.user_id)
  if (!u) throw notFound('操作员不存在')
  if (u.user_id === user.user_id) throw conflict('不能删除当前登录的账号')
  if (u.role === '管理员' && adminCount() <= 1) throw conflict('至少要保留一个管理员')
  if (db.stays.some((s) => s.operator_id === u.user_id)) throw conflict(`「${u.real_name}」办理过入住单，不能删除`)
  db.users.splice(db.users.indexOf(u), 1)
  return null
}, { admin: true })

// ----- 可用性 -----

route('GET', '/api/availability', ({ query }) => {
  period(query.arrive_date, query.leave_date)
  const exclude = query.exclude_res_id ? Number(query.exclude_res_id) : undefined
  return db.roomTypes.map((t) => ({
    type_id: t.type_id,
    type_name: t.type_name,
    price: t.price,
    remaining: remaining(t.type_id, query.arrive_date, query.leave_date, exclude),
  }))
})

route('GET', '/api/availability/:type_id/nightly', ({ params, query }) => {
  const t = mustType(params.type_id)
  period(query.arrive_date, query.leave_date)
  return nightly(t.type_id, query.arrive_date, query.leave_date)
})

// ----- 预订 -----

route('GET', '/api/reservations', ({ query }) =>
  db.reservations
    .filter((r) => !query.status || r.status === query.status)
    .map(resView)
    .sort((a, b) => a.arrive_date.localeCompare(b.arrive_date) || a.res_id - b.res_id),
)

function roomCount(v) {
  const n = int(v, '间数')
  if (n < 1) throw invalid('间数至少为 1')
  return n
}

route('POST', '/api/reservations', ({ body }) => {
  mustGuest(body.guest_id)
  const t = mustType(body.type_id)
  period(body.arrive_date, body.leave_date)
  if (body.arrive_date < today()) throw invalid('抵店日期不能早于今天')
  const count = roomCount(body.room_count)
  ensureAvailable(t.type_id, body.arrive_date, body.leave_date, count)
  const r = {
    res_id: nextId('res_id'),
    guest_id: Number(body.guest_id),
    type_id: t.type_id,
    arrive_date: body.arrive_date,
    leave_date: body.leave_date,
    room_count: count,
    opened_count: 0,
    status: '已预订',
  }
  db.reservations.push(r)
  return { res_id: r.res_id }
})

function mustBooked(r, action) {
  if (r.status !== '已预订') throw conflict(`预订单当前为「${r.status}」，不能${action}`)
}

route('PUT', '/api/reservations/:res_id', ({ params, body }) => {
  const r = mustRes(params.res_id)
  mustBooked(r, '修改')
  period(body.arrive_date, body.leave_date)
  if (body.arrive_date < today() && body.arrive_date !== r.arrive_date) throw invalid('抵店日期不能早于今天')
  const count = roomCount(body.room_count)
  ensureAvailable(r.type_id, body.arrive_date, body.leave_date, count, { excludeResId: r.res_id })
  Object.assign(r, { arrive_date: body.arrive_date, leave_date: body.leave_date, room_count: count })
  return null
})

route('POST', '/api/reservations/:res_id/cancel', ({ params }) => {
  const r = mustRes(params.res_id)
  mustBooked(r, '取消')
  r.status = '已取消'
  return null
})

route('POST', '/api/reservations/:res_id/no-show', ({ params }) => {
  const r = mustRes(params.res_id)
  mustBooked(r, '标记未到')
  if (today() < r.arrive_date) throw conflict(`抵店日 ${r.arrive_date} 还没到，不能标记未到`)
  r.status = '未到'
  return null
})

// 预订客人到店：一次开出所有房间，没用上的当场释放（对应 FrontDesk.check_in_reservation）
route('POST', '/api/reservations/:res_id/check-in', ({ params, body, user }) => {
  const r = mustRes(params.res_id)
  const T = today()
  mustBooked(r, '办理入住')
  if (T < r.arrive_date || T >= r.leave_date) {
    throw conflict(`今天不在预订的住店日期内（${r.arrive_date} 至 ${r.leave_date}），不能办理入住`)
  }
  const roomNos = Array.isArray(body.room_nos) ? body.room_nos : []
  if (roomNos.length < 1) throw invalid('请至少选择一间房')
  if (roomNos.length > r.room_count) throw invalid(`这张预订单只订了 ${r.room_count} 间，不能开 ${roomNos.length} 间`)
  if (new Set(roomNos).size !== roomNos.length) throw invalid('不能重复选择同一间房')

  const t = mustType(r.type_id)
  const rooms = roomNos.map(mustRoom)
  for (const room of rooms) {
    if (room.type_id !== r.type_id) throw invalid(`房间 ${room.room_no} 不是预订的房型「${t.type_name}」`)
    if (room.room_status !== '空闲') throw conflict(`房间 ${room.room_no} 当前为「${room.room_status}」，不能开房`)
  }
  const guestIds = Array.isArray(body.guest_ids) && body.guest_ids.length ? body.guest_ids : null
  if (guestIds && guestIds.length !== rooms.length) throw invalid('登记客人的数量要和房间数一致')
  const guests = rooms.map((_, i) => mustGuest(guestIds?.[i] ?? r.guest_id))

  const expectLeave = body.expect_leave || r.leave_date
  if (!isDate(expectLeave) || expectLeave <= T) throw invalid('预计离店日必须晚于今天')
  const deposit = money(body.deposit ?? 0, '押金')
  if (deposit < 0) throw invalid('押金不能为负')
  // 预订日期之内是客人自己订下的房，不用查；超出的那几晚要有空余
  ensureAvailable(r.type_id, T, expectLeave, rooms.length, {
    excludeResId: r.res_id,
    skip: { arrive: r.arrive_date, leave: r.leave_date },
  })

  // 所有检查都通过后才开始改数据
  const now = nowString()
  const stayIds = rooms.map((room, i) => {
    room.room_status = '已入住'
    const s = {
      stay_id: nextId('stay_id'), guest_id: guests[i].guest_id, room_no: room.room_no, operator_id: user.user_id,
      res_id: r.res_id, room_price: t.price, checkin_time: now, expect_leave: expectLeave, actual_leave: null,
      deposit, status: '在住', charges: [],
    }
    db.stays.push(s)
    return s.stay_id
  })
  r.status = '已入住'
  r.opened_count = rooms.length
  return { stay_ids: stayIds, released: r.room_count - rooms.length }
})

// ----- 入住单 -----

route('GET', '/api/stays', ({ query }) =>
  db.stays
    .filter((s) => !query.status || s.status === query.status)
    .map((s) => stayView(s))
    .sort((a, b) => b.checkin_time.localeCompare(a.checkin_time)),
)

route('GET', '/api/stays/:stay_id', ({ params }) => stayView(mustStay(params.stay_id), true))

// 散客开房（对应 FrontDesk.open_room）
route('POST', '/api/stays', ({ body, user }) => {
  const g = mustGuest(body.guest_id)
  if (!str(body.room_no)) throw invalid('请选择房间')
  const room = mustRoom(body.room_no)
  const T = today()
  if (!isDate(body.expect_leave) || body.expect_leave <= T) throw invalid('预计离店日必须晚于今天')
  const deposit = money(body.deposit ?? 0, '押金')
  if (deposit < 0) throw invalid('押金不能为负')
  if (room.room_status !== '空闲') throw conflict(`房间 ${room.room_no} 当前为「${room.room_status}」，不能开房`)
  // 房间空着不等于能开：住店的每一晚，该房型都要至少还剩 1 间没被订走
  ensureAvailable(room.type_id, T, body.expect_leave, 1)

  room.room_status = '已入住'
  const s = {
    stay_id: nextId('stay_id'), guest_id: g.guest_id, room_no: room.room_no, operator_id: user.user_id,
    res_id: null, room_price: mustType(room.type_id).price, checkin_time: nowString(),
    expect_leave: body.expect_leave, actual_leave: null, deposit, status: '在住', charges: [],
  }
  db.stays.push(s)
  return { stay_id: s.stay_id }
})

route('POST', '/api/stays/:stay_id/charges', ({ params, body }) => {
  const s = mustInHouse(params.stay_id)
  const item_name = str(body.item_name)
  if (!item_name || item_name.length > 30) throw invalid('消费项目不能为空，且不超过 30 字')
  const amount = money(body.amount, '消费金额')
  if (amount <= 0) throw invalid('消费金额必须大于 0')
  const c = { charge_id: nextId('charge_id'), item_name, amount, charge_time: nowString() }
  s.charges.push(c)
  return { charge_id: c.charge_id }
})

route('DELETE', '/api/stays/:stay_id/charges/:charge_id', ({ params }) => {
  const s = mustInHouse(params.stay_id)
  const i = s.charges.findIndex((c) => c.charge_id === Number(params.charge_id))
  if (i < 0) throw notFound('这笔消费不存在')
  s.charges.splice(i, 1)
  return null
})

// 续住或提前离店（对应 FrontDesk.extend_stay）
route('PUT', '/api/stays/:stay_id/expect-leave', ({ params, body }) => {
  const s = mustInHouse(params.stay_id)
  const T = today()
  const d = body.expect_leave
  if (!isDate(d)) throw invalid('请选择预计离店日')
  if (d < T) throw invalid('预计离店日不能早于今天')
  if (d <= s.checkin_time.slice(0, 10)) throw invalid('预计离店日必须晚于入住当天')
  // 只检查新增的那几晚，之前的晚上这位客人本来就占着
  const from = maxDate(s.expect_leave, addDays(T, 1))
  if (d > from) ensureAvailable(mustRoom(s.room_no).type_id, from, d, 1)
  s.expect_leave = d
  return null
})

route('POST', '/api/stays/:stay_id/deposit', ({ params, body }) => {
  const s = mustInHouse(params.stay_id)
  const amount = money(body.amount, '押金')
  if (amount <= 0) throw invalid('补交的押金必须大于 0')
  s.deposit = r2(s.deposit + amount)
  return null
})

route('GET', '/api/stays/:stay_id/bill', ({ params }) => {
  const s = mustStay(params.stay_id)
  return billOf(s, s.status === '在住' ? today() : s.actual_leave.slice(0, 10))
})

route('POST', '/api/stays/:stay_id/check-out', ({ params }) => {
  const s = mustInHouse(params.stay_id)
  s.status = '已退房'
  s.actual_leave = nowString()
  const room = roomOf(s.room_no)
  if (room) {
    room.room_status = '待清扫'
    room.note = null
  }
  return billOf(s, today())
})

// ----- 营收报表：按退房日期统计已退房的入住单 -----

route('GET', '/api/reports/revenue', ({ query }) => {
  if (!isDate(query.from) || !isDate(query.to)) throw invalid('请选择统计日期')
  if (query.to < query.from) throw invalid('结束日期不能早于开始日期')
  if (diffDays(query.from, query.to) > 366) throw invalid('统计跨度不能超过一年')
  const rows = db.stays
    .filter((s) => s.status === '已退房')
    .map((s) => {
      const date = s.actual_leave.slice(0, 10)
      const room = roomOf(s.room_no)
      return { date, type_id: room?.type_id, ...billOf(s, date) }
    })
    .filter((x) => query.from <= x.date && x.date <= query.to)

  const total = (list) => ({
    stay_count: list.length,
    nights: list.reduce((n, x) => n + x.nights, 0),
    room_fee: sum(list, (x) => x.room_fee),
    charges: sum(list, (x) => x.charges),
    total: sum(list, (x) => x.total),
  })
  return {
    summary: total(rows),
    by_day: eachNight(query.from, addDays(query.to, 1)).map((date) => {
      const { room_fee, charges, total: t } = total(rows.filter((x) => x.date === date))
      return { date, room_fee, charges, total: t }
    }),
    by_type: db.roomTypes.map((t) => ({
      type_id: t.type_id,
      type_name: t.type_name,
      ...total(rows.filter((x) => x.type_id === t.type_id)),
    })),
  }
}, { admin: true })

// 在住客人的预计收入：按“如果现在退房”的账单估算，还没结账，不计入上面的营收
route('GET', '/api/reports/in-house-estimate', () => {
  const bills = db.stays.filter((s) => s.status === '在住').map((s) => billOf(s, today()))
  return {
    stay_count: bills.length,
    room_fee: sum(bills, (b) => b.room_fee),
    charges: sum(bills, (b) => b.charges),
    total: sum(bills, (b) => b.total),
  }
}, { admin: true })

// ---------- 入口 ----------

function match(method, path) {
  const parts = path.split('/')
  for (const r of routes) {
    if (r.method !== method || r.parts.length !== parts.length) continue
    const params = {}
    const ok = r.parts.every((p, i) => {
      if (p.startsWith(':')) {
        params[p.slice(1)] = decodeURIComponent(parts[i])
        return true
      }
      return p === parts[i]
    })
    if (ok) return { route: r, params }
  }
  return null
}

/**
 * 返回 { status, headers, payload }，与真实后端的响应一致：
 * payload 是 {data: ...} 或 {error: '中文提示'}，headers 里带 X-Now。
 * 请求头带 X-Mode: sim 时用推演副本和推演时间，否则用真实数据和真实时间。
 */
export async function mockRequest(method, path, query = {}, body = {}, headers = {}) {
  await new Promise((resolve) => setTimeout(resolve, DELAY_MS))
  const sim = headers['X-Mode'] === 'sim'
  let status, payload
  try {
    const m = match(method, path)
    if (!m) throw notFound(`接口不存在：${method} ${path}`)
    // 带了 X-Mode: sim 但副本不存在：除了查询、创建副本的接口，一律拒绝
    if (sim && !sandbox && !path.startsWith('/api/sandbox')) throw sandboxMissing()
    db = sim && sandbox ? sandbox.db : realDb
    NOW = timeFor(sim)
    const user = userOf(currentUserId)
    if (!m.route.public && !user) throw new HttpError(401, '请先登录')
    if (m.route.admin && user.role !== '管理员') throw new HttpError(403, '只有管理员可以进行此操作')
    const data = m.route.handler({ params: m.params, query: query || {}, body: body || {}, user, sim })
    status = method === 'POST' && data && !path.startsWith('/api/auth/') ? 201 : 200
    // 复制一份，避免页面拿到的对象和“数据库”里的是同一个
    payload = { data: data == null ? null : JSON.parse(JSON.stringify(data)) }
  } catch (e) {
    if (e instanceof HttpError) {
      status = e.status
      payload = e.code ? { error: e.message, code: e.code } : { error: e.message }
    } else {
      console.error('[mock] 占位实现出错', e)
      status = 500
      payload = { error: '服务器内部错误' }
    }
  }
  // 每个响应都带上该模式下的当前时间（处理完再算，拨时间、丢弃副本之后立刻生效）
  return { status, headers: { 'X-Now': iso(timeFor(sim)) }, payload }
}
