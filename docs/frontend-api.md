# 前端与接口清单

本文说明前端 `frontend/` 的结构，以及前端预期后端提供的全部接口。后端的 API 层尚未实现，写的时候按这份清单对照；两边有出入时，以讨论后的结果为准并同步修改本文和 `frontend/src/api/`。

整体分层见 [architecture.md](architecture.md)，业务规则见 [domain.md](domain.md)。

## 前端概况

技术栈：Vue 3、Vite、Element Plus、Vue Router、Pinia，营收图表用 ECharts。语言为 JavaScript。

```bat
cd frontend
npm install
npm run dev        开发服务器，http://localhost:5173
npm run build      构建到 frontend/dist/
```

目录结构：

```
frontend/src/
├── api/            接口层：每个后端操作一个函数，页面只调用这里
│   └── http.js     唯一发请求的地方
├── mock/           占位数据和占位的“后端”，接通真实后端后不再使用
├── stores/         当前登录的操作员
├── router/         路由和角色守卫
├── layouts/        侧栏加顶栏
├── views/          每个页面一个文件
├── components/     开房、预订入住、客人表单、账单等共用组件
└── utils/          日期、金额格式、统一的出错提示
```

页面与角色：

| 页面 | 路由 | 角色 |
|---|---|---|
| 登录 | `/login` | — |
| 首页（入住率、房态图） | `/` | 全部 |
| 房量查询 | `/availability` | 全部 |
| 预订管理 | `/reservations` | 全部 |
| 入住管理、入住单详情 | `/stays`、`/stays/:id` | 全部 |
| 客人管理 | `/guests` | 全部（删除仅管理员） |
| 客房管理（客房、房型） | `/rooms` | 管理员 |
| 营收报表 | `/revenue` | 管理员 |
| 操作员管理 | `/users` | 管理员 |

## 接口层目前是占位实现

后端接口写好之前，`frontend/src/api/http.js` 里的 `request()` 把请求交给 `frontend/src/mock/server.js`，在浏览器内存里处理并返回与真实后端相同形状的响应。占位数据在 `frontend/src/mock/db.js`，内容取自 `sql/default_data.sql` 和 `sql/demo_data.sql`，日期按当天前后偏移生成；刷新页面后恢复初始状态。

占位实现按 [domain.md](domain.md) 模拟了主要规则（房态流转、逐晚可用性、账单、唯一性、权限），用于在界面上演示被拒绝时的提示。规则的权威实现是后端领域层，占位实现不保证与之完全一致。

**接通后端的步骤**

1. 把 `http.js` 里的 `USE_MOCK` 改为 `false`，补上标了 `TODO` 的 `fetch` 调用。
2. 后端在 `http://127.0.0.1:5000` 启动。开发服务器已配置把 `/api` 转发到该地址（`vite.config.js`），浏览器看到的是同源请求，session cookie 可以正常工作。
3. 删除登录页上的演示账号提示（`views/LoginView.vue`）。
4. 页面和 `api/` 下的其他文件不需要修改。

## 通用约定

- 路径以 `/api` 开头，请求体和响应体都是 JSON。
- 成功：`{"data": ...}`。没有内容可返回时 `data` 为 `null`。新建成功返回 201，其余返回 200。
- 失败：`{"error": "中文提示"}`，提示可以直接显示给操作员。状态码与业务异常的对应关系见 [architecture.md](architecture.md#层与层之间的约定)：400 输入不合法，401 未登录，403 无权操作，404 不存在，409 状态不允许、没有房、唯一性冲突、被引用不能删。
- 登录状态用 session cookie。除登录、退出外，所有接口未登录时返回 401。
- 日期为 `YYYY-MM-DD`，时间为 `YYYY-MM-DD HH:mm:ss`。住店日期是抵店日（含）到离店日（不含）。
- 金额为数字，最多两位小数，如 `288` 或 `288.5`。
- 枚举直接用中文：房态 `空闲 / 已入住 / 待清扫 / 维修`，预订状态 `已预订 / 已入住 / 已取消 / 未到`，入住单状态 `在住 / 已退房`，角色 `管理员 / 前台`，会员等级 `普通 / 银卡 / 金卡`。
- 下表“权限”一栏空着的表示登录即可，“管理员”表示其他角色调用返回 403。

## 登录

| 方法 | 路径 | 请求体 | 返回的 data |
|---|---|---|---|
| POST | `/api/auth/login` | `account`, `password` | `user_id`, `account`, `real_name`, `role` |
| POST | `/api/auth/logout` | — | `null` |
| GET | `/api/auth/me` | — | 同登录；未登录返回 401 |
| POST | `/api/auth/password` | `old_password`, `new_password` | `null` |

登录失败返回 401 和“账号或密码错误”。前端刷新页面后调用 `/api/auth/me` 恢复登录状态。

`/api/auth/password` 修改当前登录操作员自己的密码，任何角色都能调用。原密码不正确、新密码不足 6 位时返回 400。“再输入一次新密码”的核对只在前端做，不传给后端。

## 房型

| 方法 | 路径 | 权限 | 请求体 | 返回的 data |
|---|---|---|---|---|
| GET | `/api/room-types` | | — | 数组：`type_id`, `type_name`, `bed_count`, `max_guests`, `price`, `description`, `room_count` |
| POST | `/api/room-types` | 管理员 | `type_name`, `bed_count`, `max_guests`, `price`, `description` | `type_id` |
| PUT | `/api/room-types/:type_id` | 管理员 | 同上 | `null` |
| DELETE | `/api/room-types/:type_id` | 管理员 | — | `null` |

`room_count` 是属于该房型的客房数。名称重复、仍被客房或预订引用时返回 409。

## 客房

| 方法 | 路径 | 权限 | 请求体 | 返回的 data |
|---|---|---|---|---|
| GET | `/api/rooms` | | — | 数组，见下 |
| GET | `/api/rooms/occupancy` | | — | `total`, `occupied`, `vacant`, `dirty`, `maintenance`, `occupancy_rate` |
| POST | `/api/rooms` | 管理员 | `room_no`, `floor_no`, `type_id`, `note` | `null` |
| PUT | `/api/rooms/:room_no` | 管理员 | `floor_no`, `type_id`, `note` | `null` |
| DELETE | `/api/rooms/:room_no` | 管理员 | — | `null` |
| POST | `/api/rooms/:room_no/clean` | | — | `null` |
| POST | `/api/rooms/:room_no/maintenance` | | `note` | `null` |
| POST | `/api/rooms/:room_no/maintenance/finish` | | — | `null` |

- `GET /api/rooms` 对应视图 `v_room_status`，按楼层、房号排序。每项：`room_no`, `floor_no`, `type_id`, `type_name`, `price`, `room_status`, `note`, `stay_id`, `guest_name`, `expect_leave`。后三项只有「已入住」的房间有值，其余为 `null`；首页房态图用它们显示在住客人并跳转到入住单。
- `GET /api/rooms/occupancy` 对应视图 `v_occupancy`。`occupancy_rate` 是百分数，如 `40` 表示 40%。
- `clean`：待清扫 → 空闲。`maintenance`：空闲或待清扫 → 维修。`maintenance/finish`：维修 → 空闲。状态不符返回 409。
- 房号不能修改。有客人在住时不能换房型、不能删除。

## 客人

| 方法 | 路径 | 权限 | 请求 | 返回的 data |
|---|---|---|---|---|
| GET | `/api/guests` | | 查询参数 `keyword`（可选） | 数组：`guest_id`, `guest_name`, `gender`, `phone`, `id_card`, `member_level` |
| POST | `/api/guests` | | `guest_name`, `gender`, `phone`, `id_card`, `member_level` | `guest_id` |
| PUT | `/api/guests/:guest_id` | | 同上 | `null` |
| DELETE | `/api/guests/:guest_id` | 管理员 | — | `null` |

`keyword` 按姓名、电话、证件号模糊查找。`id_card` 可以为 `null`。证件号重复、客人有预订或入住记录而不能删除时返回 409。

## 操作员

全部接口仅管理员可用。

| 方法 | 路径 | 请求体 | 返回的 data |
|---|---|---|---|
| GET | `/api/users` | — | 数组：`user_id`, `account`, `real_name`, `role` |
| POST | `/api/users` | `account`, `password`, `real_name`, `role` | `user_id` |
| PUT | `/api/users/:user_id` | `real_name`, `role` | `null` |
| POST | `/api/users/:user_id/password` | `password` | `null` |
| DELETE | `/api/users/:user_id` | — | `null` |

任何接口都不返回密码。账号创建后不能修改。添加操作员和重置密码时，界面要求把密码输入两次，核对一致后才提交。占位实现里另有三条限制，后端是否采用待定：不能删除当前登录的账号；至少保留一个管理员；办理过入住单的操作员不能删除。

## 可用性

| 方法 | 路径 | 查询参数 | 返回的 data |
|---|---|---|---|
| GET | `/api/availability` | `arrive_date`, `leave_date`, `exclude_res_id`（可选） | 数组：`type_id`, `type_name`, `price`, `remaining` |
| GET | `/api/availability/:type_id/nightly` | `arrive_date`, `leave_date` | 数组：`night`, `sellable`, `reserved`, `occupied`, `remaining` |

- 第一个接口对应 `Availability.remaining_by_type`：每个房型在这段日期里还能卖几间，取最紧张的一晚。`exclude_res_id` 用于修改预订时不把这张预订单自己算进“已订”。
- 第二个接口对应 `Availability.nightly`：某房型每一晚的可售、已订、在住、剩余。
- `remaining` 可能为负。

## 预订

| 方法 | 路径 | 请求 | 返回的 data |
|---|---|---|---|
| GET | `/api/reservations` | 查询参数 `status`（可选） | 数组，见下 |
| POST | `/api/reservations` | `guest_id`, `type_id`, `arrive_date`, `leave_date`, `room_count` | `res_id` |
| PUT | `/api/reservations/:res_id` | `arrive_date`, `leave_date`, `room_count` | `null` |
| POST | `/api/reservations/:res_id/cancel` | — | `null` |
| POST | `/api/reservations/:res_id/no-show` | — | `null` |
| POST | `/api/reservations/:res_id/check-in` | 见下 | `stay_ids`, `released` |

- 列表每项：`res_id`, `guest_id`, `guest_name`, `phone`, `type_id`, `type_name`, `price`, `arrive_date`, `leave_date`, `room_count`, `opened_count`, `status`。按抵店日排序。
- 新建和修改在房量不够时返回 409，提示指出是哪一晚，如“该房型 2026-11-21 当晚只剩 0 间，不够 1 间”。
- 取消、标记未到、修改、办理入住都只有「已预订」可以；抵店日当天起才能标记未到。

**办理入住** `POST /api/reservations/:res_id/check-in`，对应 `FrontDesk.check_in_reservation`：

```json
{
  "room_nos": ["502", "503"],
  "guest_ids": [7, 5],
  "expect_leave": "2026-11-18",
  "deposit": 300
}
```

- `room_nos`：这次要开的所有房间，一次提交。间数可以少于预订间数，没用上的当场释放，之后不能再凭这张预订单开房。
- `guest_ids`：可选，与 `room_nos` 一一对应，是每间房登记的客人；不传则都登记在订房人名下。
- `expect_leave`：可选，不传用预订的离店日。晚于预订离店日时，超出的那几晚要有空余。
- `deposit`：每间房的押金。
- 返回 `stay_ids`（每间房一张入住单的编号）和 `released`（被释放的间数）。
- 只要有一间房不满足条件，整次入住都不办理，返回 409 或 400。

## 入住单

| 方法 | 路径 | 请求 | 返回的 data |
|---|---|---|---|
| GET | `/api/stays` | 查询参数 `status`（可选） | 数组，见下 |
| GET | `/api/stays/:stay_id` | — | 单个入住单，含消费明细 |
| POST | `/api/stays` | `guest_id`, `room_no`, `expect_leave`, `deposit` | `stay_id` |
| POST | `/api/stays/:stay_id/charges` | `item_name`, `amount` | `charge_id` |
| DELETE | `/api/stays/:stay_id/charges/:charge_id` | — | `null` |
| PUT | `/api/stays/:stay_id/expect-leave` | `expect_leave` | `null` |
| POST | `/api/stays/:stay_id/deposit` | `amount` | `null` |
| GET | `/api/stays/:stay_id/bill` | — | 账单，见下 |
| POST | `/api/stays/:stay_id/check-out` | — | 账单，见下 |

- 列表每项：`stay_id`, `guest_id`, `guest_name`, `phone`, `room_no`, `type_name`, `room_price`, `res_id`, `operator_id`, `operator_name`, `checkin_time`, `expect_leave`, `actual_leave`, `deposit`, `charges_total`, `status`。按入住时间从新到旧排序。`res_id` 为 `null` 表示散客；`room_price` 是开房时记下的房价。
- 详情在列表字段之外多出 `member_level` 和 `charges` 数组（`charge_id`, `item_name`, `amount`, `charge_time`）。
- `POST /api/stays` 是散客开房，对应 `FrontDesk.open_room`。房间不是空闲、或住店期间该房型被预订订满时返回 409。经办人取当前登录的操作员。
- `expect-leave` 是续住或提前离店，对应 `FrontDesk.extend_stay`。续住只检查新增的那几晚。
- `deposit` 的 `amount` 是这次补交的金额，累加到已交押金上。
- 已退房的入住单不能再做任何修改，返回 409。

**账单**（`bill` 和 `check-out` 返回相同的字段，对应值对象 `Bill`）：

| 字段 | 含义 |
|---|---|
| `nights` | 晚数，按日期算，不足一晚按一晚 |
| `room_price` | 开房时的房价 |
| `room_fee` | 房费 = 房价 × 晚数 |
| `charges` | 各笔消费之和 |
| `total` | 合计 = 房费 + 消费 |
| `deposit` | 已交押金 |
| `refund` | 应退：押金大于合计时的差额，否则为 0 |
| `amount_due` | 应补：押金不够时的差额，否则为 0 |

`GET .../bill` 预览此刻退房的账单，不改任何数据；对已退房的入住单返回结算时的账单。`POST .../check-out` 完成退房：入住单变为「已退房」，房间变为「待清扫」。

## 营收报表

| 方法 | 路径 | 权限 | 查询参数 | 返回的 data |
|---|---|---|---|---|
| GET | `/api/reports/revenue` | 管理员 | `from`, `to` | 见下 |

对应视图 `v_revenue`，按退房日期统计已退房的入住单，`from` 和 `to` 都包含在内。

```json
{
  "summary": { "stay_count": 13, "nights": 27, "room_fee": 11026, "charges": 1830, "total": 12856 },
  "by_day":  [{ "date": "2026-11-03", "room_fee": 0, "charges": 0, "total": 0 }],
  "by_type": [{ "type_id": 1, "type_name": "标准间", "stay_count": 4, "nights": 8,
                "room_fee": 2304, "charges": 321, "total": 2625 }]
}
```

`by_day` 包含区间内的每一天，没有营收的日期各项为 0；`by_type` 包含所有房型。

## 待后端确认的地方

写 API 层时需要定下来的几处，前端目前按下面的假设实现：

- 入住单的编号字段叫 `stay_id`、状态字段叫 `status`（数据库里是 `checkin_id`、`ci_status`）；预订的状态字段同样叫 `status`（数据库里是 `res_status`）。
- 金额在 JSON 里是数字而不是字符串。
- 操作员删除的三条限制、客房有入住记录时不能删除，这些在领域文档里没有写明。
- 前台能否报修、标记清扫完成：前端对两种角色都开放。
