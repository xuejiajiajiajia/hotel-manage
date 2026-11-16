# 代码导览

这份文档回答两个问题：**某个功能的代码在哪**，以及**某个文件是干什么的**。

为什么这样分层见 [architecture.md](architecture.md)；工具的用法见 [tools.md](tools.md)。源文件开头大都有一段说明，讲这个文件负责什么、不负责什么，读代码时先看它。

## 仓库一览

```
sql/        数据库的定义和初始数据
app/        后端：四层，外加入口和配置
frontend/   前端界面
tools/      把系统跑起来的命令行工具
tests/      测试，目录和 app/ 的四层一一对应
docs/       文档
```

## 按功能找代码

每一行是一个功能从界面到数据库依次经过的地方。后端的路径省略了开头的 `app/`，前端的省略了 `frontend/src/`。

- “前端”一列只写页面和组件。每个功能在前端都先经过 `frontend/src/api/` 下对应的一个文件发请求（`auth.js`、`rooms.js`、`roomTypes.js`、`guests.js`、`users.js`、`availability.js`、`reservations.js`、`stays.js`、`reports.js`、`clock.js`），不逐行重复。
- 前后端都有 `api/` 目录，文件名只差扩展名：`.js` 的在前端，`.py` 的在后端。

| 功能 | 前端 | 接口 | 用例 | 领域规则 | 数据访问与数据库对象 |
|---|---|---|---|---|---|
| 登录、改密码 | `views/LoginView.vue`、`stores/auth.js`、`components/ChangePasswordDialog.vue`；`router/index.js` 拦截未登录的访问；“修改密码”“退出登录”的入口在 `layouts/MainLayout.vue` | `api/auth.py` | `application/auth.py` | `domain/user.py` | `mysql/user_repo.py`、`infrastructure/security.py`；表 `sys_user` |
| 首页房态，清扫完成、报修、修好 | `views/DashboardView.vue`（房态操作也在这里，不在客房管理页） | `api/rooms.py` | `application/rooms.py` | 无，只读查询 | `mysql/queries.py`；视图 `v_room_status`、`v_occupancy` |
| 房量查询 | `views/AvailabilityView.vue` | `api/availability.py` | `application/availability.py` | `domain/availability.py` | `mysql/room_repo.py`、`reservation_repo.py`、`stay_repo.py` |
| 新建、修改、取消预订，标记未到 | `views/ReservationsView.vue`、`components/GuestPicker.vue`（选订房人，可现场新建客人） | `api/reservations.py` | `application/reservations.py` | `domain/reservation.py`、`availability.py` | `mysql/reservation_repo.py`；表 `reservation` |
| 预订客人入住 | `components/ReservationCheckInDialog.vue` | `api/reservations.py` | `application/reservations.py` 的 `check_in` | `domain/front_desk.py`、`reservation.py`、`room.py`、`stay.py` | `mysql/room_repo.py`、`reservation_repo.py`、`stay_repo.py`；触发器 `trg_checkin_no_double` |
| 散客开房 | `components/OpenRoomDialog.vue`，由 `views/DashboardView.vue` 和 `views/StaysView.vue` 打开；用到 `components/GuestPicker.vue` | `api/stays.py` | `application/stays.py` 的 `open_room` | `domain/front_desk.py`、`room.py`、`stay.py` | `mysql/room_repo.py`、`stay_repo.py`；表 `check_in` |
| 记消费、续住、补押金 | `views/StayDetailView.vue`；入住单列表在 `views/StaysView.vue` | `api/stays.py` | `application/stays.py` | `domain/stay.py`、`front_desk.py` | `mysql/stay_repo.py`；表 `check_in`、`charge` |
| 账单、退房 | `views/StayDetailView.vue`、`components/BillCard.vue` | `api/stays.py` | `application/stays.py` 的 `bill`、`check_out` | `domain/stay.py`、`values.py` 里的 `Bill`、`room.py` | `mysql/stay_repo.py`、`room_repo.py` |
| 营收报表 | `views/RevenueView.vue` | `api/reports.py` | `application/reports.py` | 在住预计收入用 `domain/stay.py` 的账单规则 | `mysql/queries.py`；视图 `v_revenue` |
| 客人、客房、房型、操作员的维护 | `views/GuestsView.vue`、`RoomsView.vue`（客房和房型是它的两个标签页）、`UsersView.vue`；`components/GuestFormDialog.vue` 是客人的表单，开房和预订时也复用 | `api/guests.py`、`rooms.py`、`room_types.py`、`users.py` | `application/guests.py`、`rooms.py`、`users.py` | `domain/guest.py`、`room.py`、`room_type.py`、`user.py` | `mysql/` 下对应的仓储；外键阻止删除被引用的记录 |
| 推演 | `layouts/MainLayout.vue`（顶栏时钟和“进入推演”）、`components/SimBar.vue`、`sim.js`、`clock.js`；`api/http.js` 加 `X-Mode`、处理推演库不存在 | `api/sandbox.py`、`api/context.py` | 接口定义在 `application/sandbox.py` | 无 | `infrastructure/sandbox.py`、`clock.py`、`db.py`；推演库里的 `sim_clock` 表 |
| 当前时间 | `clock.js`、`api/http.js` 读 `X-Now` | `api/clock.py`、`api/__init__.py` 写 `X-Now` | `application/clock.py` | 领域层只接收时间参数 | `infrastructure/clock.py` |
| 出错提示 | `utils/feedback.js`、`api/http.js` | `api/errors.py` | `application/errors.py` | `domain/errors.py` | `infrastructure/errors.py` 把数据库报错翻译成业务异常 |
| 权限 | `router/index.js` 只隐藏菜单 | `api/context.py` 的两个装饰器 | 不判断 | `domain/user.py` 的 `require_admin` | — |

存储过程 `sp_checkout` 不在上表里：应用运行时不调用它，账单在领域层算。它保留为数据库层面独立可用的退房方式。

## 后端 `app/`

| 文件 | 作用 |
|---|---|
| `app.py` | 入口：创建 Flask 应用，注册 API |
| `config.py` | 读 `.env` 或默认值，给出数据库连接参数和 `SECRET_KEY` |
| `container.py` | 把基础设施层的实现交给用例；为每次请求统一发放一个数据库连接和一个时钟 |

### API 层 `app/api/`

| 文件 | 作用 |
|---|---|
| `__init__.py` | 注册蓝图、错误处理，以及每个请求前后的钩子：定模式、写 `X-Now`、关连接 |
| `context.py` | 一次请求的公共部分：模式、`Container`、当前操作员；`login_required`、`admin_required` |
| `parsing.py` | 把请求体和查询参数转成 `int`、`str`、`date`、`Decimal`，只检查格式 |
| `serializers.py` | 把用例返回的对象转成 JSON；字段名和格式只在这里决定 |
| `errors.py` | 业务异常到状态码和 `{"error": ...}` 的统一翻译 |
| `auth.py`、`clock.py`、`sandbox.py` | 登录；当前时间；推演库的查看、创建、前进、丢弃 |
| `room_types.py`、`rooms.py`、`guests.py`、`users.py` | 房型、客房、客人、操作员 |
| `availability.py`、`reservations.py`、`stays.py`、`reports.py` | 房量、预订、入住单、报表 |

### 应用层 `app/application/`

| 文件 | 作用 |
|---|---|
| `auth.py`、`users.py` | 登录与改自己的密码；操作员管理，含“不能删自己”“至少留一个管理员” |
| `rooms.py`、`guests.py` | 房型与客房的维护和房态操作；客人档案 |
| `availability.py` | 各房型的剩余间数、某房型逐晚的明细 |
| `reservations.py` | 新建、修改、取消、标记未到、办理入住 |
| `stays.py` | 散客开房、消费、续住、补押金、账单、退房 |
| `reports.py` | 营收报表的合计、按天、按房型；在住客人的预计收入 |
| `queries.py` | 只读查询的接口和返回的数据结构 |
| `clock.py` | 时钟接口，以及一次请求只读一次时间的 `FrozenClock` |
| `sandbox.py` | 推演管理的接口 |
| `errors.py` | 应用层自己的两个异常：登录失败、推演库不存在 |
| `_support.py` | 用例共用的小函数 |

### 领域层 `app/domain/`

业务对象、规则、仓储接口，只用标准库。每个文件和其中的规则见 [domain.md](domain.md)。

### 基础设施层 `app/infrastructure/`

| 文件 | 作用 |
|---|---|
| `db.py` | 建立连接（全系统唯一的一处）、按模式选库、事务、`UnitOfWork` 的实现 |
| `errors.py` | 按约束名把 MySQL 报错翻译成业务异常 |
| `clock.py` | 时钟的两个实现：真实时间、推演时间 |
| `sandbox.py` | 推演库的创建、前进、丢弃 |
| `security.py` | 密码哈希 |
| `mysql/room_type_repo.py`、`room_repo.py`、`guest_repo.py`、`user_repo.py`、`reservation_repo.py`、`stay_repo.py` | 六个仓储，各管一张表；入住单的仓储连同消费明细一起存取 |
| `mysql/queries.py` | 只读查询的实现，三个视图在这里使用 |

## 前端 `frontend/`

| 路径 | 作用 |
|---|---|
| `package.json`、`vite.config.js`、`index.html` | 前端工程；`vite.config.js` 把 `/api` 转发到后端 |
| `src/api/` | 接口层：每个后端操作一个函数；`http.js` 是唯一发请求的地方 |
| `src/views/` | 每个页面一个文件 |
| `src/components/` | 共用组件：开房、预订入住、客人表单与选择、账单、改密码、推演通栏 |
| `src/layouts/`、`src/router/`、`src/stores/` | 侧栏加顶栏的布局；路由与角色守卫；当前登录的操作员 |
| `src/clock.js`、`src/sim.js` | 全局时钟与模式；进入、退出推演和对推演库的操作 |
| `src/utils/` | 日期（`date.js` 的 `today()` 取的是后端时间）、金额格式、统一的出错提示 |

详见 [frontend.md](frontend.md)。

## 数据库 `sql/`

| 文件 | 作用 |
|---|---|
| `initial.sql` | 建库，7 张表、3 个视图、1 个存储过程、1 个触发器，不含数据。开头会删库 |
| `default_data.sql` | 系统能登录、能开房的最小数据：4 种房型、10 间客房、3 个操作员 |
| `demo_data.sql` | 可选的演练数据：8 位客人、4 张预订单、5 张入住单、8 笔消费，日期相对导入当天 |

表结构和演练数据的情形见 [database.md](database.md)。

## 工具 `tools/`

| 文件 | 作用 |
|---|---|
| `init_db.py` | 建库并导入数据，最后自检 |
| `start.py` | 检查环境，同时启动后端和前端 |
| `port.py` | 查出占用端口的进程，需要时结束它 |
| `sandbox.py` | 推演库的创建、拨时间、查看、丢弃 |

用法见 [tools.md](tools.md)。

## 测试 `tests/`

| 路径 | 测什么 | 需要数据库 |
|---|---|---|
| `domain/` | 领域规则。用 `fakes.py` 里的内存假仓储 | 否 |
| `infrastructure/` | 连接与事务、报错翻译、仓储、查询、时钟、推演、密码哈希 | 是 |
| `application/` | 用例，经由 `container.py` 使用真实的仓储 | 是 |
| `api/` | 接口，用 Flask 的测试客户端；会改数据的都在推演库里做。`test_demo_walkthrough.py` 把 [demo.md](demo.md) 的演示流程从头走一遍 | 是 |
| `conftest.py` | 共用的夹具：独立的测试库、自动回滚的事务、推演库 | — |

需要数据库的测试自己另建一个 `hotel_manage_test` 库，跑完删除，不碰开发用的库；连不上 MySQL 时自动跳过。

## 其他

| 路径 | 作用 | 进 git |
|---|---|---|
| `pyproject.toml`、`uv.lock` | 后端的依赖声明和精确版本 | ✅ |
| `docs/.env.example` | `.env` 的模板 | ✅ |
| `.vscode/` | VSCode 工作区设置、推荐扩展、运行配置 | ✅ |
| `.env` | 本机真实的连接串，含密码 | ❌ |
| `.venv/`、`frontend/node_modules/`、`frontend/dist/` | 装出来的依赖和构建产物 | ❌ |
| `.local/` | 本地的参考资料 | ❌ |
