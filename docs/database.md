# 数据库结构

本文说明 `hotel_manage` 库里有哪些表、每个字段的含义和约束，以及视图、存储过程、触发器。内容与 `sql/initial.sql` 一致；两者有出入时以脚本为准。

各表背后的业务规则见 [domain.md](domain.md)，后端怎么分层见 [architecture.md](architecture.md)。

## 概览

| 项 | 值 |
|---|---|
| 数据库 | `hotel_manage` |
| MySQL 版本 | 8.x（开发环境 8.4.9；CHECK 约束需要 8.0.16 及以上） |
| 字符集 / 排序规则 | `utf8mb4` / `utf8mb4_0900_ai_ci` |
| 存储引擎 | InnoDB |

| 类型 | 数量 | 名称 |
|---|---|---|
| 表 | 7 | `room_type`、`room`、`guest`、`sys_user`、`reservation`、`check_in`、`charge` |
| 视图 | 3 | `v_room_status`、`v_occupancy`、`v_revenue` |
| 存储过程 | 1 | `sp_checkout` |
| 触发器 | 1 | `trg_checkin_no_double` |

建库和初始化：

```bat
python tools\init_db.py --seed
```

## 表间关系

```mermaid
erDiagram
    room_type ||--o{ room : "房型下有多间客房"
    room_type ||--o{ reservation : "预订指定房型"
    guest ||--o{ reservation : "客人下预订"
    guest ||--o{ check_in : "客人入住"
    room ||--o{ check_in : "房间被入住"
    sys_user ||--o{ check_in : "操作员经办"
    reservation |o--o{ check_in : "预订转为入住（散客为空）"
    check_in ||--o{ charge : "入住期间的消费"

    room_type {
        int type_id PK
        varchar type_name UK
        decimal price
    }
    room {
        varchar room_no PK
        int type_id FK
        varchar room_status
    }
    guest {
        int guest_id PK
        varchar id_card UK
        varchar guest_name
    }
    sys_user {
        int user_id PK
        varchar account UK
        varchar role
    }
    reservation {
        int res_id PK
        int guest_id FK
        int type_id FK
        date arrive_date
        date leave_date
        smallint room_count
        smallint opened_count
        varchar res_status
    }
    check_in {
        int checkin_id PK
        int guest_id FK
        varchar room_no FK
        int user_id FK
        int res_id FK
        decimal room_price
        varchar ci_status
    }
    charge {
        int charge_id PK
        int checkin_id FK
        decimal amount
    }
```

外键一览：

| 子表.列 | 父表.列 | 父记录被更新 | 父记录被删除 |
|---|---|---|---|
| `room.type_id` | `room_type.type_id` | 级联 | 禁止 |
| `reservation.guest_id` | `guest.guest_id` | 级联 | 禁止 |
| `reservation.type_id` | `room_type.type_id` | 级联 | 禁止 |
| `check_in.guest_id` | `guest.guest_id` | 级联 | 禁止 |
| `check_in.room_no` | `room.room_no` | 级联 | 禁止 |
| `check_in.user_id` | `sys_user.user_id` | 级联 | 禁止 |
| `check_in.res_id` | `reservation.res_id` | 级联 | 禁止 |
| `charge.checkin_id` | `check_in.checkin_id` | 级联 | **级联** |

“禁止”的意思是：只要还有子记录引用，父记录就删不掉。例如还有客房属于某个房型时，这个房型不能删；有过入住记录的客人不能删。

唯一的例外是消费明细：删除一张入住单时，它的消费明细跟着一起删。消费明细离开入住单没有意义。

## 表

下面每张表的“约束”一列里，PK 是主键，UK 是唯一，FK 是外键。

### room_type 客房类型表

价格目录，被客房和预订引用。

| 字段 | 类型 | 可空 | 默认值 | 约束 | 说明 |
|---|---|---|---|---|---|
| `type_id` | INT | 否 | 自增 | PK | 房型编号 |
| `type_name` | VARCHAR(20) | 否 | | UK | 房型名称，如标准间 |
| `bed_count` | TINYINT | 否 | 1 | | 床位数 |
| `max_guests` | TINYINT | 否 | 2 | | 最多可住人数 |
| `price` | DECIMAL(8,2) | 否 | | | 标准单价（元/晚） |
| `description` | VARCHAR(200) | 是 | | | 房型描述 |

| 约束名 | 内容 |
|---|---|
| `uk_type_name` | 房型名称不能重复 |
| `ck_price` | `price > 0` |
| `ck_guests` | `max_guests >= bed_count` |

### room 客房表

| 字段 | 类型 | 可空 | 默认值 | 约束 | 说明 |
|---|---|---|---|---|---|
| `room_no` | VARCHAR(10) | 否 | | PK | 房号，如 301 |
| `floor_no` | SMALLINT | 否 | | | 楼层 |
| `type_id` | INT | 否 | | FK → `room_type` | 房型编号 |
| `room_status` | VARCHAR(10) | 否 | 空闲 | | 房态 |
| `note` | VARCHAR(200) | 是 | | | 备注，如报修原因 |

| 约束名 | 内容 |
|---|---|
| `ck_floor` | `floor_no` 在 -3 到 100 之间 |
| `ck_room_status` | `room_status` 只能是 空闲、已入住、待清扫、维修 |

索引：`idx_room_type (type_id)`。

房号是业务上有意义的主键，没有另设自增编号。

### guest 客人表

| 字段 | 类型 | 可空 | 默认值 | 约束 | 说明 |
|---|---|---|---|---|---|
| `guest_id` | INT | 否 | 自增 | PK | 客人编号 |
| `id_card` | VARCHAR(18) | 是 | | UK | 身份证号；外宾、儿童可以为空 |
| `guest_name` | VARCHAR(20) | 否 | | | 姓名 |
| `gender` | CHAR(2) | 否 | | | 性别 |
| `phone` | VARCHAR(20) | 否 | | | 联系电话 |
| `member_level` | VARCHAR(10) | 否 | 普通 | | 会员等级 |

| 约束名 | 内容 |
|---|---|
| `uk_id_card` | 身份证号不能重复。唯一约束允许多个 NULL，所以多位没有身份证的客人可以并存 |
| `ck_gender` | `gender` 只能是 男、女 |
| `ck_member_level` | `member_level` 只能是 普通、银卡、金卡 |

### sys_user 操作员表

登录系统的人。

| 字段 | 类型 | 可空 | 默认值 | 约束 | 说明 |
|---|---|---|---|---|---|
| `user_id` | INT | 否 | 自增 | PK | 操作员编号 |
| `account` | VARCHAR(20) | 否 | | UK | 登录账号 |
| `password` | VARCHAR(255) | 否 | | | 密码的哈希值，不存明文 |
| `real_name` | VARCHAR(20) | 否 | | | 姓名 |
| `role` | VARCHAR(10) | 否 | | | 角色 |

| 约束名 | 内容 |
|---|---|
| `uk_account` | 账号不能重复 |
| `ck_role` | `role` 只能是 管理员、前台 |

`password` 存的是 Werkzeug 生成的哈希串（scrypt 格式，约 160 个字符），由 `app/infrastructure/security.py` 生成和校验。登录时按账号取出这一行，由程序校验密码，不在 SQL 里比对。同一个密码每次算出的哈希串都不同，所以也无法在 SQL 里比对。

### reservation 预订单表

客人订的是房型和间数，不绑定具体房间。

| 字段 | 类型 | 可空 | 默认值 | 约束 | 说明 |
|---|---|---|---|---|---|
| `res_id` | INT | 否 | 自增 | PK | 预订单号 |
| `guest_id` | INT | 否 | | FK → `guest` | 订房的客人 |
| `type_id` | INT | 否 | | FK → `room_type` | 订的房型 |
| `arrive_date` | DATE | 否 | | | 预抵日期 |
| `leave_date` | DATE | 否 | | | 预离日期 |
| `room_count` | SMALLINT | 否 | 1 | | 预订的间数 |
| `res_status` | VARCHAR(10) | 否 | 已预订 | | 预订状态 |
| `opened_count` | SMALLINT | 否 | 0 | | 办理入住时实际开出的间数 |

| 约束名 | 内容 |
|---|---|
| `ck_res_dates` | `leave_date > arrive_date` |
| `ck_res_count` | `room_count > 0` |
| `ck_res_status` | `res_status` 只能是 已预订、已入住、已取消、未到 |
| `ck_res_opened` | `opened_count` 在 0 和 `room_count` 之间 |

索引：`idx_res_guest (guest_id)`、`idx_res_type (type_id)`。

`room_count` 和 `opened_count` 的区别：客人订了 3 间，到店只要 2 间，则 `room_count` 仍是 3，`opened_count` 是 2，多出的 1 间在办理入住时已经释放。没办入住之前 `opened_count` 是 0。

### check_in 入住单表

一位客人在一间房里从开房到退房的记录。

| 字段 | 类型 | 可空 | 默认值 | 约束 | 说明 |
|---|---|---|---|---|---|
| `checkin_id` | INT | 否 | 自增 | PK | 入住单号 |
| `guest_id` | INT | 否 | | FK → `guest` | 入住的客人 |
| `room_no` | VARCHAR(10) | 否 | | FK → `room` | 房号 |
| `user_id` | INT | 否 | | FK → `sys_user` | 经办的操作员 |
| `checkin_time` | DATETIME | 否 | | | 入住时间，由应用写入 |
| `expect_leave` | DATE | 否 | | | 预计离店日期 |
| `actual_leave` | DATETIME | 是 | | | 实际离店时间；在住时为空 |
| `deposit` | DECIMAL(8,2) | 否 | 0.00 | | 押金 |
| `ci_status` | VARCHAR(10) | 否 | 在住 | | 入住单状态 |
| `room_price` | DECIMAL(8,2) | 否 | | | 开房时的房价（元/晚） |
| `res_id` | INT | 是 | | FK → `reservation` | 来自哪张预订单；散客开房为空 |

| 约束名 | 内容 |
|---|---|
| `ck_ci_deposit` | `deposit >= 0` |
| `ck_ci_status` | `ci_status` 只能是 在住、已退房 |
| `ck_ci_price` | `room_price > 0` |

索引：`idx_ci_guest (guest_id)`、`idx_ci_room (room_no)`、`idx_ci_user (user_id)`、`idx_ci_res (res_id)`。

触发器：`trg_checkin_no_double`，见[下文](#触发器)。

两个需要说明的字段：

- **`room_price` 是房价快照**。开房时把房型当时的价格抄一份存在这里，之后算房费只看这一列。房型以后调价，不影响已有的入住单，也不影响历史营收。它没有默认值，插入入住单时必须给出。
- **`res_id` 把入住单和预订单连起来**。预订客人到店一次开出几间房，就产生几张入住单，它们的 `res_id` 相同。

### charge 消费明细表

住店期间的消费，如洗衣、餐饮、迷你吧。

| 字段 | 类型 | 可空 | 默认值 | 约束 | 说明 |
|---|---|---|---|---|---|
| `charge_id` | INT | 否 | 自增 | PK | 费用编号 |
| `checkin_id` | INT | 否 | | FK → `check_in` | 所属入住单 |
| `item_name` | VARCHAR(30) | 否 | | | 费用项目 |
| `amount` | DECIMAL(8,2) | 否 | | | 金额 |
| `charge_time` | DATETIME | 否 | | | 发生时间，由应用写入 |

| 约束名 | 内容 |
|---|---|
| `ck_amount` | `amount > 0` |

索引：`idx_charge_ci (checkin_id)`。

## 状态取值汇总

所有状态列都是 VARCHAR 加 CHECK 约束，存的就是中文。

| 表.列 | 允许的取值 |
|---|---|
| `room.room_status` | 空闲、已入住、待清扫、维修 |
| `reservation.res_status` | 已预订、已入住、已取消、未到 |
| `check_in.ci_status` | 在住、已退房 |
| `sys_user.role` | 管理员、前台 |
| `guest.gender` | 男、女 |
| `guest.member_level` | 普通、银卡、金卡 |

CHECK 只限定取值范围，不限定状态怎么变。状态流转的规则（如只有空闲的房间才能开房）在领域层，见 [domain.md](domain.md)。

## 视图

视图不存数据，每次查询时由数据库按定义现算。它们给只读页面使用，列名直接用中文。程序里读取它们的地方是 `app/infrastructure/mysql/queries.py`。

### v_room_status 房态视图

客房连上房型，一行一间房，按房号排序。用于首页房态图和客房列表。

| 列 | 来源 |
|---|---|
| 房号 | `room.room_no` |
| 楼层 | `room.floor_no` |
| 房型 | `room_type.type_name` |
| 单价 | `room_type.price`（当前价格） |
| 状态 | `room.room_status` |
| 备注 | `room.note` |

### v_occupancy 入住率视图

只有一行，是全店房态的统计。用于首页的统计卡片。

| 列 | 计算 |
|---|---|
| 总房间数 | 客房总数 |
| 已入住、空闲、待清扫、维修 | 各状态的间数 |
| 入住率 | 已入住 ÷ 总房间数 × 100，保留一位小数 |

### v_revenue 营收视图

一行一张**已退房**的入住单，按入住单号倒序。用于营收报表。没结账的不算收入，所以在住的入住单不在这里。

| 列 | 来源或计算 |
|---|---|
| 入住单号、房号、入住时间、离店时间 | `check_in` |
| 客人 | `guest.guest_name` |
| 房型 | `room_type.type_name` |
| 单价 | `check_in.room_price`（开房时的价格） |
| 晚数 | 离店日期减入住日期，不足一晚按一晚 |
| 房费 | 单价 × 晚数 |
| 消费 | 这张入住单所有消费明细之和，没有则为 0 |
| 合计 | 房费 + 消费 |

注意 `v_room_status` 的单价是房型的当前价格（展示“现在卖多少钱”），`v_revenue` 的单价是入住单上的快照（展示“当时按多少钱收的”），两者有意不同。

在住客人到目前为止的账单需要知道“现在”是什么时间，视图不处理，由应用的领域层计算（`Stay.bill_at`）。

## 存储过程

### sp_checkout 退房结算

在一个事务里完成退房：算出账单，把入住单标记为已退房并写入离店时间，把房间改为待清扫。中途出现任何 SQL 异常都会回滚。

| 参数 | 方向 | 类型 | 说明 |
|---|---|---|---|
| `p_checkin_id` | IN | INT | 要退房的入住单号 |
| `p_now` | IN | DATETIME | 退房时刻，由调用者给出。存储过程不自己取当前时间 |
| `p_nights` | OUT | INT | 计费晚数 |
| `p_room_fee` | OUT | DECIMAL(10,2) | 房费 = 房价快照 × 晚数 |
| `p_charges` | OUT | DECIMAL(10,2) | 消费合计 |
| `p_total` | OUT | DECIMAL(10,2) | 合计 = 房费 + 消费 |
| `p_deposit` | OUT | DECIMAL(8,2) | 押金 |
| `p_balance` | OUT | DECIMAL(10,2) | 押金 − 合计。正数是应退给客人的，负数是客人还要补的 |
| `p_msg` | OUT | VARCHAR(200) | 结果说明 |

| 情况 | `p_msg` | 其余输出 | 数据 |
|---|---|---|---|
| 成功 | `退房成功` | 各项金额 | 入住单变为已退房，离店时间写入 `p_now`，房间变为待清扫 |
| 入住单不存在 | `入住单 N 不存在` | 全部为 NULL | 不变 |
| 入住单不是在住状态 | `该单状态为「已退房」，不能退房` | 全部为 NULL | 不变 |
| `p_now` 为空或早于入住时间 | `退房时刻不能为空，也不能早于入住时间` | 全部为 NULL | 不变 |
| 执行中出现 SQL 异常 | `结算失败，已回滚` | 全部为 NULL | 不变 |

调用示例（在 SQL 客户端里手动调用时，退房时刻可以写 `NOW()`）：

```sql
CALL sp_checkout(2, NOW(), @nights, @room_fee, @charges, @total, @deposit, @balance, @msg);
SELECT @nights, @room_fee, @charges, @total, @deposit, @balance, @msg;
```

**它在系统里的定位**：应用程序的账单在领域层计算（`Stay.check_out`），运行时不调用这个存储过程。它是数据库层面独立可用的退房方式，可以在 SQL 客户端里直接使用。两边采用同一条计费规则，对同一张入住单、同一个退房时刻算出的各项数字一致。

## 触发器

### trg_checkin_no_double

| 项 | 值 |
|---|---|
| 所在表 | `check_in` |
| 触发时机 | `BEFORE INSERT`，每行一次 |
| 作用 | 同一间房不能同时有两张在住的入住单 |

插入一张状态为「在住」的入住单时，如果这间房已经有一张在住的入住单，触发器抛出 `SQLSTATE '45000'`，消息为“该房间已有在住客人，不能重复开房”，插入被拒绝。

这条规则在领域层也有（只有空闲的房间才能开房）。触发器是最后一道防线：即使有人绕过应用直接写库，也不会出现一间房住两拨人。

## 时间的处理

数据库里的任何对象都**不自己取当前时间**：表没有时间默认值，视图、存储过程、触发器里没有 `NOW()`、`CURDATE()`。

| 需要时间的地方 | 时间从哪来 |
|---|---|
| `check_in.checkin_time`、`charge.charge_time` | 应用写入，没有默认值，不给会被拒绝 |
| `check_in.actual_leave` | 应用写入；或 `sp_checkout` 的 `p_now` 参数 |
| `sp_checkout` 计算晚数 | `p_now` 参数 |
| `v_revenue` | 只看已退房的单子，用已经存下的离店时间，不需要“现在” |

这样做是因为整个系统只有一个时间来源，在后端的应用层（见 [architecture.md](architecture.md#时间与推演)）。推演时这个时间是往前拨过的；如果数据库自己取时间，取到的会是真实时间，两边就对不上了。

唯一的例外是 `sql/demo_data.sql`：它在导入的那一刻取一次当天日期，用来生成相对日期的演练数据。那是数据脚本，不是数据库对象。

## 推演库

推演时，程序会把 `hotel_manage` 完整复制成另一个库 `hotel_manage_sim`，在副本里操作，结束后删除。它不由 `sql/initial.sql` 创建，而是由程序在运行时创建和删除（见 `app/infrastructure/sandbox.py`、`tools/sandbox.py`）。

- 副本里有和真实库完全相同的表、数据、约束、视图、存储过程、触发器，外键和视图都指向副本内部。
- 副本比真实库多一张表 `sim_clock`，只有一行，记录推演时间比真实时间快多少。

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | TINYINT | 主键，固定为 1（`ck_sim_clock_single`：这张表只能有一行） |
| `offset_seconds` | BIGINT | 推演时间比真实时间快多少秒（`ck_sim_clock_forward`：不能为负，时间只能往前） |
| `created_at` | DATETIME | 推演库创建时的真实时间 |

真实库里没有 `sim_clock`，也没有任何和推演有关的结构。

创建和删除推演库需要数据库账号有建库、删库的权限。

## 表与领域对象的对应

数据库的命名和领域层（`app/domain/`）的命名不完全一样，对照如下。两边的转换由 `app/infrastructure/mysql/` 里的仓储完成。

| 表 | 领域对象 | 命名不同的字段 |
|---|---|---|
| `room_type` | `RoomType` | `type_name` ↔ `name` |
| `room` | `Room` | `room_status` ↔ `status` |
| `guest` | `Guest` | `guest_name` ↔ `name` |
| `sys_user` | `User` | `password` ↔ `password_hash` |
| `reservation` | `Reservation` | `arrive_date`、`leave_date` ↔ `period`（一个住店日期值对象）；`res_status` ↔ `status` |
| `check_in` | `Stay` | `checkin_id` ↔ `stay_id`；`user_id` ↔ `operator_id`；`ci_status` ↔ `status` |
| `charge` | `Charge` | 属于 `Stay` 的内部成员，不单独存取；领域对象里没有 `checkin_id` |

## 数据库不负责的规则

以下规则只在领域层校验，数据库不做检查。直接用 SQL 改库时要自己留意。

- **可用性**：数据库不会阻止超订。“这个房型这几晚还有没有房”只由领域层的可用性服务判断。
- **状态流转的顺序**：直接把一间「维修」的房改成「已入住」，数据库会接受。
- **房态与入住单的一致**：`room.room_status` 是单独存的一份，数据库不保证它和 `check_in` 对得上。应用里两者总是在同一个事务里一起改；`sp_checkout` 也是如此。
- **预订日期与今天的关系**：如“抵店日不能早于今天”。数据库不知道今天是几号，见[时间的处理](#时间的处理)。

## 初始数据

| 脚本 | 内容 |
|---|---|
| `sql/default_data.sql` | 系统运行必需的数据：4 种房型、10 间客房、3 个操作员账号 |
| `sql/demo_data.sql` | 可选的演练数据：8 位客人、4 张预订单、5 张入住单、8 笔消费。日期相对导入当天生成 |

演练数据不管哪天导入，和“今天”的关系都一样：

| 数据 | 情形 |
|---|---|
| 入住单 1 | 在住，明天离店 |
| 入住单 2 | 在住，预计今天离店 |
| 入住单 3 | 在住，预计昨天离店却还没走（超期） |
| 入住单 4 | 在住，四天后离店 |
| 入住单 5 | 昨天已退房，住过的 503 现在是待清扫 |
| 预订 1 | 今天到店，订 2 间标准间；301、303 都空着，可以直接一次开两间 |
| 预订 2、3 | 后天、九天后到店 |
| 预订 4 | 已取消 |

默认账号的明文密码见 [README](../README.md#演示账号)，库里存的是对应的哈希值。
