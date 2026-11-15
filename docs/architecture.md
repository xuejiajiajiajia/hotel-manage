# 系统架构

宾馆客房管理系统采用 **B/S 架构**：用户用浏览器操作，浏览器通过 HTTP 接口访问 Flask 后端，后端访问 MySQL。本文说明后端内部怎么分层、各层之间怎么调用。

领域层里具体有哪些对象和规则，见 [domain.md](domain.md)；数据库的表结构见 [database.md](database.md)。

## 当前进度

| 部分 | 目录 | 状态 |
|---|---|---|
| 数据库 | `sql/` | 已完成，表结构已按领域模型调整（见文末） |
| 领域层 | `app/domain/` | 已完成，140 个单元测试 |
| 基础设施层 | `app/infrastructure/` | 未开始 |
| 应用层 | `app/application/` | 未开始 |
| API 层 | `app/api/` | 未开始 |
| 前端 | `frontend/` | 未开始 |

下文中未开始的部分描述的是设计，代码示例是示意。

## 分层与依赖方向

后端分四层，按**依赖倒置**组织：业务规则在中心，数据库和 Web 框架是外围的细节，外围依赖中心，中心不依赖外围。

```mermaid
flowchart TB
    FE["前端（浏览器）"]
    API["API 层<br/>Flask 蓝图：解析请求、检查登录、返回 JSON"]
    APP["应用层<br/>用例：编排流程、划定事务"]
    DOM["领域层<br/>业务对象、业务规则、仓储接口"]
    INF["基础设施层<br/>仓储的 MySQL 实现、连接、事务"]
    DB[("MySQL<br/>表、视图、存储过程、触发器")]

    FE -- "HTTP + JSON" --> API
    API --> APP
    APP --> DOM
    INF -- "实现仓储接口" --> DOM
    INF --> DB
```

箭头表示“依赖”（谁 import 谁）。关键在右下角：基础设施层的箭头指向领域层，而不是反过来。

传统的分层是“业务层调用数据访问层”，业务代码因此依赖 PyMySQL 和 SQL。这里反过来：**领域层自己定义它需要的仓储接口**（“我需要能按房号取出一间客房”），基础设施层去实现这些接口。领域层的代码里不出现 `flask`、`pymysql`，也不出现 SQL。

这样做的好处：

- 业务规则可以脱离数据库测试。领域层的 140 个测试 0.2 秒跑完，不需要启动 MySQL。
- 换数据库、换 Web 框架都不用改业务规则。
- 每条业务规则只有一个地方可找。

## 各层职责

| 层 | 负责 | 不负责 |
|---|---|---|
| API 层 | 把 HTTP 请求翻译成对用例的调用，把结果翻译成 JSON；检查是否登录、是否管理员；把业务异常翻译成状态码 | 任何业务判断 |
| 应用层 | 一个用例对应用户的一个操作（开房、退房、新建预订）：取出对象、调用领域对象的方法、保存，整个过程在一个事务里 | 规则本身；HTTP；SQL |
| 领域层 | 规则本身：房态怎么流转、账单怎么算、还有没有房；定义仓储接口 | 数据怎么存；请求怎么来 |
| 基础设施层 | 用 SQL 实现仓储接口；管理连接和事务；把数据库报错翻译成业务异常 | 业务判断 |

## 目录结构

```
app/
├── app.py              入口：创建 Flask 应用、注册蓝图
├── config.py           数据库连接配置
├── container.py        组装：把 MySQL 实现注入用例（唯一知道“用的是 MySQL”的地方）
├── api/                API 层：每个模块一个蓝图，外加序列化和统一错误处理
├── application/        应用层：用例和只读查询接口
├── domain/             领域层（已实现）
└── infrastructure/     基础设施层
    ├── db.py           连接与事务
    └── mysql/          每个仓储一个实现，SQL 都在这里
frontend/               前端
tests/
└── domain/             领域层单元测试（已实现）
```

`app/` 是 Python 的导入根目录，所以代码里写 `from domain.room import Room`。

## 一次写操作的完整过程

以开房为例，`POST /api/stays`：

```mermaid
sequenceDiagram
    participant FE as 前端
    participant API as API 层
    participant UC as 用例 OpenRoom
    participant D as 领域对象
    participant R as 仓储（MySQL 实现）

    FE->>API: POST /api/stays {guest_id, room_no, ...}
    API->>API: 检查登录；JSON 转成 int / date / Decimal
    API->>UC: execute(guest_id, room_no, operator_id, ...)
    activate UC
    Note over UC: 开始事务
    UC->>R: rooms.get(room_no)、room_types.get(type_id)
    R-->>UC: Room、RoomType
    UC->>D: front_desk.open_room(room, room_type, ...)
    Note over D: 房间不是空闲抛 RoomNotAvailable<br/>会占掉别人订好的房抛 NoAvailability<br/>都通过后：房间改为已入住，建入住单并记下房价
    D-->>UC: Stay
    UC->>R: rooms.save(room)、stays.add(stay)
    Note over UC: 提交事务
    UC-->>API: stay_id
    deactivate UC
    API-->>FE: 201 {"data": {"stay_id": 6}}
```

如果中途抛出业务异常，事务回滚，API 层的统一错误处理器把它转成 `{"error": "房间 302 当前为「已入住」，不能开房"}` 和对应的状态码。

## 层与层之间的约定

**API 层 → 应用层**

1. 传进去的是基本类型（`int`、`str`、`date`、`Decimal`）。`request`、`session` 这些 Flask 对象不越过 API 层。
2. 返回的是领域对象或结果对象，由 API 层决定怎么转成 JSON。领域对象不提供 `to_json()` 之类的方法。
3. 出错靠异常。领域层和应用层只抛 `domain/errors.py` 里的业务异常，接口函数里不写 `try`。
4. 当前登录的操作员由 API 层从 session 取出，作为参数传入。

**业务异常与 HTTP 状态码**

| 业务异常 | 含义 | 状态码 |
|---|---|---|
| `ValidationError` | 输入不合法 | 400 |
| `PermissionDenied` | 角色无权操作 | 403 |
| `NotFound` | 对象不存在 | 404 |
| `AlreadyExists`、`InUse` | 唯一性冲突、被引用不能删 | 409 |
| `InvalidState`、`RoomNotAvailable`、`NoAvailability` | 当前状态不允许、没有房 | 409 |

未登录由 API 层直接返回 401，不经过领域层。

**应用层 → 基础设施层**

应用层只认识 `domain/repositories.py` 里的接口。具体实现由 `container.py` 在每个请求里组装并传入：

```python
# container.py（示意）
def open_room() -> OpenRoom:
    db = get_db()                      # 当前请求的数据库连接
    return OpenRoom(MySQLRoomRepository(db), MySQLStayRepository(db),
                    MySQLRoomTypeRepository(db), MySQLUnitOfWork(db))
```

不使用依赖注入框架，手写构造函数调用即可。

**事务**

事务边界由应用层决定（“这几步要么全成功、要么全不变”），通过 `UnitOfWork` 接口表达，怎么开始、提交、回滚由基础设施层实现。

**数据库报错的翻译**

分两次，各层只处理自己认识的东西：

1. 基础设施层把 MySQL 报错转成业务异常：触发器抛出的 `45000`、外键约束、CHECK 约束、唯一键冲突。
2. API 层把业务异常转成 HTTP 状态码和 `{"error": "..."}`。

## 只读查询走捷径

上面是“改数据”的路径。列表页、房态图、报表这些只读请求，不把数据还原成领域对象再转回 JSON，而是走一条更短的路：

```
API 层 → 查询接口（定义在应用层）→ MySQL 实现（直接查视图，返回字典列表）
```

数据库里的三个视图在这里使用：

| 视图 | 用在哪 |
|---|---|
| `v_room_status` | 首页房态图、客房列表 |
| `v_occupancy` | 首页入住率卡片 |
| `v_revenue` | 营收报表 |

领域模型只为有规则的写操作服务。

## 规则放在领域层还是数据库

课程要求展示约束、触发器、存储过程；领域驱动的做法是规则都在领域模型里。两者这样协调：

- **领域层是规则的权威表述**。状态流转、可用性检查、账单计算都在领域层，可以脱离数据库测试。
- **数据库约束是最后一道防线**，和领域规则故意重复。主键、外键、CHECK、“同一房间不能重复开房”的触发器都保留，防止有人绕过应用直接改库。
- **存储过程和触发器只在基础设施层内部使用**。应用层和领域层不知道它们的存在。

## 数据库与领域模型的对应

领域模型建好之后，对 `sql/initial.sql` 做了以下调整，使表结构能够支撑领域层的规则。调整后的完整结构见 [database.md](database.md)。

**计算和关联方式的改变**

| 改动 | 原因 |
|---|---|
| `check_in` 增加 `room_price`；`v_revenue` 和 `sp_checkout` 改用它计算房费 | 房价快照。原来房费按房型的当前价格计算，房型一调价，在住客人的房费和历史营收都会跟着变 |
| `check_in` 增加可空的 `res_id` 外键 | 记录入住单来自哪张预订单；散客开房为空。一张预订对应多张入住单 |
| `reservation` 增加 `opened_count` | 记录办理入住时实际开出的间数；`room_count` 保留当初预订的间数 |
| `sys_user.password` 加长到 `VARCHAR(255)`，存哈希值 | 原来是明文。登录时按账号取出记录，由程序校验密码，不在 SQL 里比对 |
| `sp_checkout` 用多个 OUT 参数分别返回晚数、房费、消费、合计、押金、差额 | 原来返回一句拼好的文字，调用方拿不到各项数字 |

**取值约束的补齐**

| 改动 | 取值 |
|---|---|
| `room.room_status` 加 CHECK | 空闲、已入住、待清扫、维修 |
| `reservation.res_status` 加 CHECK | 已预订、已入住、已取消、未到 |
| `guest.member_level` 改为 NOT NULL 并加 CHECK | 普通、银卡、金卡 |
| `check_in.room_price` 加 CHECK | 大于 0 |
| `reservation.opened_count` 加 CHECK | 在 0 和 `room_count` 之间 |

**`sp_checkout` 的定位**

账单计算在领域层（`Stay.check_out`），应用运行时不调用这个存储过程。它保留为数据库层面独立可用的退房方式，可以在 SQL 客户端里直接调用。两边用的是同一条计费规则，已核对过对同一张入住单算出的各项数字一致。

**数据库不负责的规则**

以下规则只在领域层，数据库不做检查：

- 可用性：数据库不会阻止超订，“这个房型这几晚还有没有房”只由可用性服务判断。
- 状态流转的顺序：CHECK 只限定取值范围，不限定怎么变。直接用 SQL 把一间「维修」的房改成「已入住」，数据库会接受。
