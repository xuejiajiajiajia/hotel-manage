# 接口协议

本文是前端和后端之间唯一的接口依据。后端的 API 层（`app/api/`）和前端的接口层（`frontend/src/api/`）都按它实现；两边有出入时先改本文，再改代码。

分层与时间、推演的设计见 [architecture.md](architecture.md)，业务规则见 [domain.md](domain.md)。

## 通用约定

### 请求与响应

- 路径以 `/api` 开头。请求体和响应体都是 JSON（UTF-8）；带请求体的请求用 `Content-Type: application/json`，请求体必须是一个 JSON 对象。
- 成功：`{"data": ...}`。没有内容可返回时 `data` 为 `null`。
- 失败：`{"error": "中文提示"}`，提示可以直接显示给操作员。只有推演库不存在这一种错误另带 `code`，见[两种模式](#两种模式)。
- 路径不存在（404）、方法不对（405）、服务器内部错误（500）也是同样的 `{"error": ...}`。

### 状态码

| 状态码 | 含义 |
|---|---|
| 200 | 成功 |
| 201 | 新建成功。下文各表里标了 201 的接口返回它，其余成功都是 200 |
| 400 | 输入不合法：缺字段、格式不对、数值越界；修改密码时原密码不正确 |
| 401 | 未登录；登录时账号或密码不正确；登录的账号已被删除 |
| 403 | 已登录但不是管理员 |
| 404 | 对象不存在 |
| 409 | 唯一性冲突；被引用不能删；当前状态不允许；房间不能开房；房量不够；推演库不存在 |

### 登录状态与权限

- 登录状态用 session cookie，里面只有操作员编号。前端同源访问（开发时由 Vite 转发），不需要额外处理。
- 除 `POST /api/auth/login`、`POST /api/auth/logout`、`GET /api/clock` 外，所有接口未登录时返回 401 和 `{"error": "请先登录"}`。
- 下文“权限”一栏空着的表示登录即可；“管理员”表示其他角色调用返回 403。
- 每个请求都按 session 里的编号重新查一次操作员，所以角色被修改后立即生效；账号被删除后下一个请求返回 401。

### 数据格式

| 类型 | 格式 | 例子 |
|---|---|---|
| 日期 | `YYYY-MM-DD` 字符串 | `"2026-11-16"` |
| 业务记录里的时间（入住、退房、消费时间） | `YYYY-MM-DD HH:mm:ss` 字符串 | `"2026-11-16 14:20:00"` |
| 时钟类的值（`X-Now`、`/api/clock`、`/api/sandbox` 里的时间） | `YYYY-MM-DDTHH:mm:ss` 字符串 | `"2026-11-16T14:20:00"` |
| 金额 | JSON 数字，最多两位小数 | `288`、`288.5` |
| 枚举 | 中文字符串 | 见下 |
| 房号 | 字符串 | `"302"` |
| 各种编号 | 整数 | `7` |

- 时间都是酒店当地时间，不带时区。住店日期是抵店日（含）到离店日（不含）。
- 金额：响应里不会出现浮点误差（`288.10` 输出为 `288.1`，不会是 `288.09999`）。请求里的金额可以是数字或数字字符串，超过两位小数的四舍五入到分。
- 枚举：房态 `空闲 / 已入住 / 待清扫 / 维修`；预订状态 `已预订 / 已入住 / 已取消 / 未到`；入住单状态 `在住 / 已退房`；角色 `管理员 / 前台`；性别 `男 / 女`；会员等级 `普通 / 银卡 / 金卡`。
- 请求里可选的字段可以不传或传 `null`。响应里没有值的字段是 `null`，不会缺失。

## 时间与推演

### 唯一的时间来源是后端

- **每个**响应（成功和失败）都带响应头 `X-Now`，是后端的当前时间。同一个响应里的数据就是按这个时间算出来的。
- 请求里不带“现在”。前端只提交用户选的日期。
- 前端用后端时间做显示和默认值，不据此决定某个操作是否允许。

| 方法 | 路径 | 权限 | 返回的 data |
|---|---|---|---|
| GET | `/api/clock` | 不需要登录 | `now`, `today`, `mode` |

```json
{"data": {"now": "2026-11-16T14:20:00", "today": "2026-11-16", "mode": "normal"}}
```

`mode` 为 `normal` 或 `sim`，与请求带不带 `X-Mode: sim` 一致。

### 两种模式

- 推演模式下每个请求带请求头 `X-Mode: sim`；不带（或值不是 `sim`）就是正常模式。后端不保存“谁在什么模式”。
- 推演模式的请求连推演库，时间是推演时间；`X-Now` 是该模式下的时间。
- 推演库全局只有一个，所有进入推演的人共享它和它的时间。
- 请求带了 `X-Mode: sim` 而推演库不存在时返回 409：

```json
{"error": "推演尚未开始", "code": "SANDBOX_NOT_FOUND"}
```

这个响应的 `X-Now` 是真实时间。`GET /api/clock` 也遵守这条。不受这条限制的只有 `/api/sandbox` 的四个接口和 `POST /api/auth/logout`。

**登录状态在两种模式下共用。** 推演模式的请求在推演库里按 session 中的同一个操作员编号查人：

- 在推演里把自己的角色改了，推演模式下的权限随之改变，正常模式不受影响。
- 在推演里新建的操作员无法在正常模式下登录。
- 带 `X-Mode: sim` 调用登录接口时，账号和密码按推演库里的数据校验。

### 对推演库本身的操作

| 方法 | 路径 | 权限 | 请求体 | 成功 | 返回的 data |
|---|---|---|---|---|---|
| GET | `/api/sandbox` | | — | 200 | `exists`, `created_at`, `now`, `offset_seconds` |
| POST | `/api/sandbox` | 管理员 | — | 201 | 同上 |
| POST | `/api/sandbox/advance` | 管理员 | `seconds` | 200 | 同上 |
| DELETE | `/api/sandbox` | 管理员 | — | 200 | `null` |

```json
{"data": {"exists": true, "created_at": "2026-11-16T14:20:00", "now": "2026-11-18T14:25:10", "offset_seconds": 172800}}
```

- 推演库不存在时 `GET` 返回 `exists: false`，其余三项为 `null`。
- `POST /api/sandbox`：把真实库此刻的结构和数据复制成推演库，偏移量为零；已有则先丢弃再建。
- `advance`：`seconds` 是正整数。不是正整数返回 400；推演库不存在返回 409 和 `SANDBOX_NOT_FOUND`。
- `DELETE`：推演库原本就不存在时也返回 200。
- 没有“往回拨”和“复位”；推演结果不会合并回真实库。

这四个接口与其他接口不同的地方：

- **带不带 `X-Mode: sim` 都能调用**，推演库不存在也不会因此被拒绝（`advance` 除外，它本来就需要推演库）。
- **登录和管理员身份一律按真实库判断**，与 `X-Mode` 无关。推演库是从真实库派生出来的，谁能创建和丢弃它由真实库里的角色决定。
- **`X-Now` 取操作完成之后的时间**：请求带 `X-Mode: sim` 且操作之后推演库存在，是推演时间（拨完时间立刻是新的时间）；否则是真实时间（丢弃之后、或请求没带 `X-Mode`）。

## 登录

| 方法 | 路径 | 权限 | 请求体 | 返回的 data |
|---|---|---|---|---|
| POST | `/api/auth/login` | 不需要登录 | `account`, `password` | `user_id`, `account`, `real_name`, `role` |
| POST | `/api/auth/logout` | 不需要登录 | — | `null` |
| GET | `/api/auth/me` | | — | 同登录 |
| POST | `/api/auth/password` | | `old_password`, `new_password` | `null` |

- 登录失败返回 401 和“账号或密码不正确”，不区分账号不存在和密码不对。
- `logout` 在未登录时调用也返回 200。
- `password` 修改当前登录操作员自己的密码。原密码不正确、新密码不足 6 位或超过 128 位返回 400。

## 房型

| 方法 | 路径 | 权限 | 请求体 | 成功 | 返回的 data |
|---|---|---|---|---|---|
| GET | `/api/room-types` | | — | 200 | 数组：`type_id`, `type_name`, `bed_count`, `max_guests`, `price`, `description`, `room_count` |
| POST | `/api/room-types` | 管理员 | `type_name`, `bed_count`, `max_guests`, `price`, `description`（可选） | 201 | `type_id` |
| PUT | `/api/room-types/:type_id` | 管理员 | 同上 | 200 | `null` |
| DELETE | `/api/room-types/:type_id` | 管理员 | — | 200 | `null` |

- 按房型编号排序。`room_count` 是属于该房型的客房数。
- 名称重复、仍被客房或预订引用时返回 409。
- 调价不影响已经开出的入住单。

## 客房

| 方法 | 路径 | 权限 | 请求体 | 成功 | 返回的 data |
|---|---|---|---|---|---|
| GET | `/api/rooms` | | — | 200 | 数组，见下 |
| GET | `/api/rooms/occupancy` | | — | 200 | `total`, `occupied`, `vacant`, `dirty`, `maintenance`, `occupancy_rate` |
| POST | `/api/rooms` | 管理员 | `room_no`, `floor_no`, `type_id`, `note`（可选） | 201 | `null` |
| PUT | `/api/rooms/:room_no` | 管理员 | `floor_no`, `type_id`, `note`（可选） | 200 | `null` |
| DELETE | `/api/rooms/:room_no` | 管理员 | — | 200 | `null` |
| POST | `/api/rooms/:room_no/clean` | | — | 200 | `null` |
| POST | `/api/rooms/:room_no/maintenance` | | `note`（可选） | 200 | `null` |
| POST | `/api/rooms/:room_no/maintenance/finish` | | — | 200 | `null` |

- `GET /api/rooms` 按楼层、房号排序。每项：`room_no`, `floor_no`, `type_id`, `type_name`, `price`, `room_status`, `note`, `stay_id`, `guest_name`, `expect_leave`。`price` 是房型的当前价格。后三项只有「已入住」的房间有值。
- `occupancy_rate` 是百分数，如 `40` 表示 40%。
- `clean`：待清扫 → 空闲。`maintenance`：空闲或待清扫 → 维修。`maintenance/finish`：维修 → 空闲。状态不符返回 409。前台和管理员都能做。
- 房号不能修改。有客人在住时不能换房型、不能删除；有过入住记录的客房不能删除。这些都返回 409。

## 客人

| 方法 | 路径 | 权限 | 请求 | 成功 | 返回的 data |
|---|---|---|---|---|---|
| GET | `/api/guests` | | 查询参数 `keyword`（可选） | 200 | 数组：`guest_id`, `guest_name`, `gender`, `phone`, `id_card`, `member_level` |
| POST | `/api/guests` | | `guest_name`, `gender`, `phone`, `id_card`（可选）, `member_level`（可选，默认 `普通`） | 201 | `guest_id` |
| PUT | `/api/guests/:guest_id` | | 同上 | 200 | `null` |
| DELETE | `/api/guests/:guest_id` | 管理员 | — | 200 | `null` |

- 按客人编号排序。`keyword` 在姓名、电话、证件号里模糊查找。
- 证件号重复、客人有预订或入住记录而不能删除时返回 409。

## 操作员

全部接口仅管理员可用。

| 方法 | 路径 | 请求体 | 成功 | 返回的 data |
|---|---|---|---|---|
| GET | `/api/users` | — | 200 | 数组：`user_id`, `account`, `real_name`, `role` |
| POST | `/api/users` | `account`, `password`, `real_name`, `role` | 201 | `user_id` |
| PUT | `/api/users/:user_id` | `real_name`, `role` | 200 | `null` |
| POST | `/api/users/:user_id/password` | `password` | 200 | `null` |
| DELETE | `/api/users/:user_id` | — | 200 | `null` |

- 任何接口都不返回密码。账号创建后不能修改。账号重复返回 409。
- 以下情况返回 409：删除当前登录的账号；删除最后一个管理员，或把最后一个管理员改成前台；删除办理过入住单的操作员。

## 可用性

| 方法 | 路径 | 查询参数 | 返回的 data |
|---|---|---|---|
| GET | `/api/availability` | `arrive_date`, `leave_date`, `exclude_res_id`（可选） | 数组：`type_id`, `type_name`, `price`, `remaining` |
| GET | `/api/availability/:type_id/nightly` | `arrive_date`, `leave_date` | 数组：`night`, `sellable`, `reserved`, `occupied`, `remaining` |

- 第一个接口：每个房型在这段日期里还能卖几间，取最紧张的一晚。`exclude_res_id` 用于修改预订时不把这张预订自己算进“已订”。
- 第二个接口：某房型每一晚的可售、已订、在住、剩余。`night` 是日期。
- `remaining` 可能为负。

## 预订

| 方法 | 路径 | 请求 | 成功 | 返回的 data |
|---|---|---|---|---|
| GET | `/api/reservations` | 查询参数 `status`（可选） | 200 | 数组，见下 |
| POST | `/api/reservations` | `guest_id`, `type_id`, `arrive_date`, `leave_date`, `room_count`（可选，默认 1） | 201 | `res_id` |
| PUT | `/api/reservations/:res_id` | `arrive_date`, `leave_date`, `room_count` | 200 | `null` |
| POST | `/api/reservations/:res_id/cancel` | — | 200 | `null` |
| POST | `/api/reservations/:res_id/no-show` | — | 200 | `null` |
| POST | `/api/reservations/:res_id/check-in` | 见下 | 201 | `stay_ids`, `released` |

- 列表每项：`res_id`, `guest_id`, `guest_name`, `phone`, `type_id`, `type_name`, `price`, `arrive_date`, `leave_date`, `room_count`, `opened_count`, `status`。按抵店日从早到晚排序。`price` 是房型的当前价格。
- 新建和修改在房量不够时返回 409，提示指出是哪一晚。
- 取消、标记未到、修改、办理入住都只有「已预订」可以；抵店日当天起才能标记未到。状态不符返回 409。

**办理入住** `POST /api/reservations/:res_id/check-in`：

```json
{
  "room_nos": ["502", "503"],
  "guest_ids": [7, 5],
  "expect_leave": "2026-11-18",
  "deposit": 300
}
```

- `room_nos`：这次要开的所有房间，一次提交，至少一间。间数可以少于预订间数，没用上的当场释放，之后不能再凭这张预订开房。
- `guest_ids`：可选，与 `room_nos` 一一对应，是每间房登记的客人；不传则都登记在订房人名下。
- `expect_leave`：可选，不传用预订的离店日。
- `deposit`：可选，每间房的押金，默认 0。
- 经办人取当前登录的操作员。
- 返回 `stay_ids`（每间房一张入住单，顺序与 `room_nos` 一致）和 `released`（被释放的间数）。
- 只要有一间房不满足条件，整次入住都不办理。

## 入住单

| 方法 | 路径 | 请求 | 成功 | 返回的 data |
|---|---|---|---|---|
| GET | `/api/stays` | 查询参数 `status`（可选） | 200 | 数组，见下 |
| GET | `/api/stays/:stay_id` | — | 200 | 单个入住单，含消费明细 |
| POST | `/api/stays` | `guest_id`, `room_no`, `expect_leave`, `deposit`（可选，默认 0） | 201 | `stay_id` |
| POST | `/api/stays/:stay_id/charges` | `item_name`, `amount` | 201 | `charge_id` |
| DELETE | `/api/stays/:stay_id/charges/:charge_id` | — | 200 | `null` |
| PUT | `/api/stays/:stay_id/expect-leave` | `expect_leave` | 200 | `null` |
| POST | `/api/stays/:stay_id/deposit` | `amount` | 200 | `null` |
| GET | `/api/stays/:stay_id/bill` | — | 200 | 账单，见下 |
| POST | `/api/stays/:stay_id/check-out` | — | 200 | 账单，见下 |

- 列表每项：`stay_id`, `guest_id`, `guest_name`, `phone`, `member_level`, `room_no`, `type_id`, `type_name`, `room_price`, `res_id`, `operator_id`, `operator_name`, `checkin_time`, `expect_leave`, `actual_leave`, `deposit`, `charges_total`, `status`。按入住时间从新到旧排序。
  - `res_id` 为 `null` 表示散客；`room_price` 是开房时记下的房价；`actual_leave` 是退房时间，在住时为 `null`；`expect_leave` 是日期。
- 详情在列表字段之外多出 `charges` 数组，每项 `charge_id`, `item_name`, `amount`, `charge_time`，按发生时间排序。
- `POST /api/stays` 是散客开房。房间不是空闲、或住店期间该房型被预订订满时返回 409。经办人取当前登录的操作员。
- `expect-leave` 是续住或提前离店。续住只检查新增的那几晚。
- `deposit` 的 `amount` 是这次补交的金额，累加到已交押金上。
- 已退房的入住单不能再做任何修改，返回 409。

**账单**（`bill` 和 `check-out` 返回相同的字段）：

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

## 报表

| 方法 | 路径 | 权限 | 查询参数 | 返回的 data |
|---|---|---|---|---|
| GET | `/api/reports/revenue` | 管理员 | `from`, `to` | 见下 |
| GET | `/api/reports/in-house-estimate` | 管理员 | — | `stay_count`, `room_fee`, `charges`, `total` |

**营收报表**按退房日期统计已退房的入住单，`from` 和 `to` 都包含在内，一次最多 366 天，`to` 早于 `from` 或超过上限返回 400。

```json
{
  "from": "2026-11-01",
  "to": "2026-11-16",
  "summary": { "stay_count": 13, "nights": 27, "room_fee": 11026, "charges": 1830, "total": 12856 },
  "by_day":  [{ "date": "2026-11-03", "room_fee": 0, "charges": 0, "total": 0 }],
  "by_type": [{ "type_id": 1, "type_name": "标准间", "stay_count": 4, "nights": 8,
                "room_fee": 2304, "charges": 321, "total": 2625 }],
  "items":   [{ "stay_id": 3, "room_no": "302", "guest_name": "张伟", "type_id": 1, "type_name": "标准间",
                "checkin_time": "2026-11-01 15:02:00", "checkout_time": "2026-11-03 11:30:00",
                "room_price": 288, "nights": 2, "room_fee": 576, "charges": 45, "total": 621 }]
}
```

- `by_day` 包含区间内的每一天，没有营收的日期各项为 0；`by_type` 包含所有房型；`items` 是明细，按退房时间排序。
- 营收只统计已退房结算的入住单，不包含在住客人。

**在住客人的预计收入**：每张在住的入住单如果现在退房的账单之和。不计入营收。
