# 领域模型

本文说明 `app/domain/` 里有哪些业务对象、每个对象负责哪些规则。整体分层见 [architecture.md](architecture.md)。

领域层只用 Python 标准库，不依赖 Flask、PyMySQL，也不含 SQL。

## 总览

系统只有一个业务范围：宾馆前台接待。业务对象按“有没有自己的行为”分成两类。

**核心聚合**：有状态流转和业务规则。

| 聚合                                     | 文件               | 负责的规则                           |
| ---------------------------------------- | ------------------ | ------------------------------------ |
| 客房 `Room`                            | `room.py`        | 房态怎么流转                         |
| 预订 `Reservation`                     | `reservation.py` | 预订的状态流转、凭预订开房           |
| 入住单 `Stay`（含消费明细 `Charge`） | `stay.py`        | 住店期间的消费、押金、续住，退房结算 |

**参考数据**：只有字段校验，被核心聚合按编号引用。

| 对象              | 文件             | 说明           |
| ----------------- | ---------------- | -------------- |
| 房型 `RoomType` | `room_type.py` | 价格目录       |
| 客人 `Guest`    | `guest.py`     | 客人档案       |
| 操作员 `User`   | `user.py`      | 登录账号与角色 |

**领域服务**：规则要同时看多个聚合，放在哪一个里都不合适。

| 服务 | 文件 | 负责的规则 |
|---|---|---|
| 可用性 `Availability` | `availability.py` | 某房型在某段日期还剩几间可以卖 |
| 前台 `FrontDesk` | `front_desk.py` | 开房、预订客人入住、续住，保证不占用被预订的房 |

聚合之间只通过编号互相引用，不直接持有对方的对象：

```mermaid
flowchart LR
    Stay["入住单 Stay<br/>└ 消费明细 Charge"]
    Reservation["预订 Reservation"]
    Room["客房 Room"]
    RoomType["房型 RoomType"]
    Guest["客人 Guest"]
    User["操作员 User"]

    Stay -- room_no --> Room
    Stay -- guest_id --> Guest
    Stay -- operator_id --> User
    Stay -. "res_id（可空）" .-> Reservation
    Reservation -- guest_id --> Guest
    Reservation -- type_id --> RoomType
    Room -- type_id --> RoomType
```

消费明细放在入住单内部，因为它离开入住单没有意义，只能通过入住单增删。

## 客房 Room

客房的规则就是房态的流转。每个状态只能走图里的箭头，其他改法一律拒绝。

```mermaid
stateDiagram-v2
    direction LR
    state "空闲" as vacant
    state "已入住" as occupied
    state "待清扫" as dirty
    state "维修" as maintenance
    vacant --> occupied: occupy 开房
    occupied --> dirty: vacate 退房
    dirty --> vacant: mark_clean 清扫完成
    vacant --> maintenance: start_maintenance 报修
    dirty --> maintenance: start_maintenance 报修
    maintenance --> vacant: finish_maintenance 修好
```

| 方法                                | 作用                                       | 不满足条件时                          |
| ----------------------------------- | ------------------------------------------ | ------------------------------------- |
| `ensure_can_occupy()` | 检查能否开房，不改任何东西 | `RoomNotAvailable` |
| `occupy()` | 开房，只有空闲的房间可以 | `RoomNotAvailable` |
| `vacate()`                        | 客人退房，房间转为待清扫                   | `InvalidState`                      |
| `mark_clean()`                    | 清扫完成，恢复空闲                         | `InvalidState`                      |
| `start_maintenance(note)`         | 报修。有客人在住的房间不能停用             | `InvalidState`                      |
| `finish_maintenance()`            | 修好，恢复空闲并清除报修备注               | `InvalidState`                      |
| `update(floor_no, type_id, note)` | 改楼层、房型、备注。有客人在住时不能换房型 | `InvalidState`、`ValidationError` |
| `ensure_removable()`              | 删除前检查：有客人在住的不能删             | `InvalidState`                      |

其他规则：

- 房号由字母、数字、短横线组成，最长 10 位。房号是主键，不能修改。
- 楼层在 -3 到 100 之间。
- `is_sellable`：维修中的房间不算可售房，其余（包括正住着人的）都算。

## 预订 Reservation

客人订的是**房型和间数**，不是具体哪一间房。

```mermaid
stateDiagram-v2
    direction LR
    state "已预订" as booked
    state "已入住" as checked_in
    state "已取消" as cancelled
    state "未到" as no_show
    [*] --> booked: book
    booked --> checked_in: check_in 到店办理入住
    booked --> cancelled: cancel
    booked --> no_show: mark_no_show
    checked_in --> [*]
    cancelled --> [*]
    no_show --> [*]
```

已入住、已取消、未到都是终点，到了就不再变化。

| 方法 | 作用 | 规则 |
|---|---|---|
| `Reservation.book(...)` | 新建预订 | 抵店日不能早于今天；间数至少为 1 |
| `cancel()` | 取消 | 只有「已预订」可以 |
| `mark_no_show(today)` | 标记客人未到 | 只有「已预订」可以；抵店日当天起才能标记 |
| `ensure_can_check_in(today, rooms_taken)` | 检查今天能否凭它开这么多间，不改任何东西 | 只有「已预订」可以；今天必须在住店日期内；间数在 1 和预订间数之间 |
| `check_in(today, rooms_taken)` | 客人到店，一次开出 `rooms_taken` 间，返回被释放的间数 | 同上 |
| `reschedule(period, room_count, today)` | 改日期或间数 | 只有「已预订」可以；改完后是否还有房由调用方再查 |

### 入住一次办完

客人到店时说好这次要开几间，一起开出。订了 3 间只要 2 间，多出的 1 间当场释放，这张预订单到此结束，**不能再凭它开房**。客人之后想再加房，按散客处理。

这样设计是为了不留下“开到一半”的状态：如果允许分几次开，没开的房间要么一直占着卖不出去，要么需要有人记得手动放弃。

- `room_count` 保留当初预订的间数，`opened_count` 记录实际开出的间数。
- `held_rooms`：这张单现在还为客人留着几间房。只有「已预订」时留房，数量是 `room_count`；其他状态都是 0。
- “还有没有房”需要同时看其他预订和在住客人，单张预订单判断不了，由[可用性服务](#可用性-availability)负责。
- 具体开哪几间房、建入住单，由[前台服务](#前台-frontdesk)编排。

## 入住单 Stay

一位客人在一间房里从开房到退房的全过程。

```mermaid
stateDiagram-v2
    direction LR
    state "在住" as in_house
    state "已退房" as checked_out
    [*] --> in_house: Stay.open 开房
    in_house --> in_house: 加消费 / 撤销消费 / 续住 / 补押金
    in_house --> checked_out: check_out 退房结算
    checked_out --> [*]
```

退房之后整张单不可再改。

| 方法                                 | 作用               | 规则                                                                 |
| ------------------------------------ | ------------------ | -------------------------------------------------------------------- |
| `Stay.open(...)`                   | 开房               | 预计离店日必须晚于入住当天；房价大于 0；押金不为负                   |
| `add_charge(item, amount, at)`     | 记一笔消费         | 必须在住；项目名不为空且不超过 30 字；金额大于 0；时间不早于入住时间 |
| `remove_charge(charge_id)`         | 撤销记错的消费     | 必须在住；找不到抛 `NotFound`                                      |
| `change_expect_leave(date, today)` | 续住或提前离店     | 必须在住；不早于今天；晚于入住当天                                   |
| `add_deposit(amount)`              | 补交押金           | 必须在住；金额大于 0                                                 |
| `bill_at(moment)`                  | 预览此刻退房的账单 | 不改变任何状态                                                       |
| `check_out(now)`                   | 退房结算，返回账单 | 必须在住                                                             |

### 房价快照

开房时，入住单把房型**当时的单价**复制一份存在自己的 `room_price` 里。之后房型怎么调价，这张单的房费都按开房那一刻的价格计算。

核心聚合只在创建的瞬间读一次参考数据，此后不再依赖它。这也是房型可以保持简单的原因。

### 账单

`Bill` 是一个值对象，所有金额由四个输入推出：

| 项                  | 计算                               |
| ------------------- | ---------------------------------- |
| 晚数 `nights`     | 离店日期减入住日期，不足一晚按一晚 |
| 房费 `room_fee`   | 房价 × 晚数                       |
| 消费 `charges`    | 各笔消费之和                       |
| 合计 `total`      | 房费 + 消费                        |
| 应退 `refund`     | 押金大于合计时，退还差额           |
| 应补 `amount_due` | 押金不够时，客人补交差额           |

晚数按**日期**算，不看具体时刻：14 日任意时刻入住、16 日任意时刻退房是 2 晚；当天入住当天退房算 1 晚。

### 占房日期

`occupancy(today)` 返回这张单实际占着房间的日期，用于计算可售房。正常是入住日到预计离店日；过了预计离店日还没退房的，按至少占到今晚计算。

## 参考数据

**房型 RoomType**

- 名称不为空，不超过 20 字。
- 床位数至少为 1；最多可住人数不少于床位数。
- 房价大于 0。

**客人 Guest**

- 姓名不为空，不超过 20 字。
- 性别为男或女。
- 联系电话 5 到 20 位，可含数字、加号、短横线、空格。
- 身份证号可以为空（外宾、儿童）；填写时须为 18 位，只校验格式。
- 会员等级为普通、银卡、金卡之一，默认普通。

**操作员 User**

- 账号由字母、数字、下划线组成，长度 3 到 20，创建后不能修改。
- 角色为管理员或前台。`require_admin()` 在不是管理员时抛 `PermissionDenied`。
- 只保存密码的哈希值。明文密码 6 到 128 位（`check_password_strength`），上限是为了不让极长的输入耗尽算哈希的时间。哈希怎么算由基础设施层通过 `PasswordHasher` 接口提供，实现在 `app/infrastructure/security.py`。

三者的 `update(...)` 方法都是整体修改：校验不通过时保持原值不变。

## 值对象

值对象没有编号、不可变、按值比较，都在 `values.py`。

| 值对象                | 说明                                                         |
| --------------------- | ------------------------------------------------------------ |
| `StayPeriod`        | 一段住店日期：抵店日（含）到离店日（不含）。离店必须晚于抵店 |
| `Bill`              | 账单，见上文                                                 |
| `RoomStatus`        | 空闲、已入住、待清扫、维修                                   |
| `ReservationStatus` | 已预订、已入住、已取消、未到                                 |
| `StayStatus`        | 在住、已退房                                                 |
| `Role`              | 管理员、前台                                                 |
| `Gender`            | 男、女                                                       |
| `MemberLevel`       | 普通、银卡、金卡                                             |

枚举的取值就是数据库里存的中文，可以直接用数据库的值构造，如 `RoomStatus("待清扫")`。

**日期重叠**：`StayPeriod.overlaps()` 判断两段日期有没有共同的晚上。首尾相接不算重叠：一位客人 22 日离店，另一位 22 日抵店，同一间房可以接着卖。

**金额**：`money()` 把输入规整成两位小数的 `Decimal`，四舍五入；不是有效数字时抛 `ValidationError`。全程不使用浮点数计算金额。

## 可用性 Availability

某个房型在某段日期里还剩几间可以卖。这条规则要同时看客房、预订、入住单三个聚合，放在其中任何一个里都不合适，所以单独成为一个领域服务（`availability.py`）。它只依赖仓储接口。

```
某一晚的剩余 = 可售房数（不含维修中的）
             - 当晚还留着房的预订所占的间数
             - 当晚住着人的房间数

一段日期的剩余 = 其中最紧张的那一晚的剩余
```

**为什么逐晚计算**：两张互不重叠的预订可以先后用同一间房。例如共 2 间房，A 订 20 日一晚，B 订 22 日一晚，C 想住 20 日到 23 日。每一晚都只被占 1 间，C 订得下；如果把这段日期里碰到的预订全部相加，会得出剩余 0 间而错误地拒绝。

每个方法只回答一个问题：

| 方法 | 回答的问题 | 返回 |
|---|---|---|
| `nightly(type_id, period, today, exclude_res_id=None)` | 这个房型每一晚的房量是多少 | `NightAvailability` 列表，按日期排列 |
| `remaining(type_id, period, today, exclude_res_id=None)` | 这个房型这段日期还能卖几间 | 整数 |
| `remaining_by_type(period, today)` | 所有房型这段日期各还能卖几间 | 字典：房型编号 → 间数 |
| `ensure(type_id, period, room_count, today, exclude_res_id=None)` | 新建或修改预订：够不够 `room_count` 间 | 不够时抛 `NoAvailability` |
| `ensure_can_open(type_id, period, room_count, today, reservation=None)` | 开房、续住：住进去会不会占掉别人订好的房 | 不够时抛 `NoAvailability` |

`NightAvailability` 是某一晚的房量：`night`（日期）、`sellable`（可售）、`reserved`（预订留着的）、`occupied`（住着人的），以及由它们算出的 `remaining`。

说明：

- `exclude_res_id` 用于修改某张预订时，不把它自己算进“已订”。
- 剩余间数可能为负：房间转入维修后，已有的预订可能超出可售房数。
- 报错信息会指出是哪一晚不够，例如“该房型 2026-11-21 当晚只剩 0 间，不够 1 间”。
- `ensure_can_open` 传入 `reservation` 时，预订日期之内的晚上不检查：客人用的是自己订下的房，只是从“预订留着”变成“住着人”。超出预订日期的那几晚没有人替他留房，仍然要有空余。

## 前台 FrontDesk

开房和续住都要同时改动几个聚合，而且都受同一条规则约束：**已经被预订占着的房，不能再分配给别人。**

一间房现在空着，不等于可以开。标准间共 3 间、今天都空着，但明天起有预订订满了 3 间；今天来的散客要住 3 晚，开给他之后明天就少一间。把这条检查写进领域服务（`front_desk.py`），开房和续住就不可能绕过它。

| 方法 | 作用 | 成功后 |
|---|---|---|
| `open_room(room, room_type, guest_id, operator_id, now, expect_leave, deposit)` | 散客开一间房 | 房间变为「已入住」；返回一张入住单 |
| `check_in_reservation(reservation, rooms, room_type, operator_id, now, expect_leave=None, deposit=0, guest_ids=None)` | 预订客人到店，一次开出 `rooms` 里的所有房间 | 这些房间变为「已入住」；预订单变为「已入住」；返回每间一张入住单 |
| `extend_stay(stay, room, expect_leave, today)` | 续住或提前离店 | 入住单的预计离店日被修改 |

规则：

- **散客开房**：房间必须空闲；住店的每一晚，该房型都至少还剩 1 间没被订走。
- **预订客人入住**：
  - 所选房间都必须空闲，且都是预订单订的房型；不能重复选同一间。
  - 开的间数可以少于预订的间数，没用上的当场释放。
  - `expect_leave` 不填就用预订的离店日。填了更晚的日期，超出预订的那几晚要有空余。
  - `deposit` 是每间房的押金。`guest_ids` 依次是每间房登记的客人，不填则都登记在订房人名下。
  - 只要有一间房不满足条件，整次入住都不办理。
- **续住**：只检查新增的那几晚，之前的晚上这位客人本来就占着。提前离店不需要检查。
- 新建的入住单会记下房型此刻的价格（[房价快照](#房价快照)）。

这个服务只修改传进来的对象，不负责保存；保存由应用层的用例在同一个事务里完成。**所有检查都在修改之前做完**，一旦抛出异常，传进来的对象都保持原样。

## 仓储接口

`repositories.py` 用 `Protocol` 定义领域层需要的存取能力，由基础设施层实现。实现类不需要显式继承，方法签名对得上即可。

| 接口                      | 主要方法                                                                                                   |
| ------------------------- | ---------------------------------------------------------------------------------------------------------- |
| `RoomTypeRepository`    | `get`、`list_all`、`add`、`save`、`remove`                                                       |
| `RoomRepository`        | `get`、`list_by_type`、`add`、`save`、`remove`                                                   |
| `GuestRepository`       | `get`、`find_by_id_card`、`add`、`save`、`remove`                                                |
| `UserRepository`        | `get`、`find_by_account`、`count_admins`、`add`、`save`、`remove`                              |
| `ReservationRepository` | `get`、`list_holding_by_type`、`add`、`save`                                                       |
| `StayRepository` | `get`、`find_in_house_by_room`、`list_in_house_by_type`、`add`、`save` |
| `UnitOfWork`            | 事务：`with uow:` 正常结束提交，抛异常回滚                                                               |
| `PasswordHasher`        | `hash`、`verify`                                                                                       |

约定：

- `get` 找不到返回 `None`，由调用方决定是否抛 `NotFound`。
- `add` 返回数据库分配的编号（客房的主键是房号，`add` 不返回）。
- `save` 保存对已有对象的修改。`StayRepository.save` 同时让库里的消费明细与 `stay.charges` 一致。
- 唯一性冲突抛 `AlreadyExists`，被引用而删不掉抛 `InUse`。

这些接口的实现在 `app/infrastructure/mysql/`，每个接口一个类。`save`、`remove` 在对象不存在时抛 `NotFound`。

这些仓储只服务于写操作。列表、报表等只读查询不经过它们，见 [architecture.md](architecture.md#只读查询走捷径)。

## 业务异常

都在 `errors.py`，继承自 `DomainError`。每个异常的 `message` 是可以直接显示给操作员的中文。

| 异常                 | 含义                                           |
| -------------------- | ---------------------------------------------- |
| `ValidationError`  | 输入的数据不合法：缺字段、格式不对、数值越界   |
| `NotFound`         | 要操作的对象不存在                             |
| `AlreadyExists`    | 唯一性冲突：房号、房型名、账号、证件号已被占用 |
| `InvalidState`     | 对象当前的状态不允许这个操作                   |
| `RoomNotAvailable` | 这间房现在不能开房（`InvalidState` 的子类）  |
| `NoAvailability`   | 该房型在所选日期内剩余间数不够                 |
| `InUse`            | 对象还被别的数据引用，不能删除                 |
| `PermissionDenied` | 当前操作员的角色无权操作                       |

## 测试

```bat
uv run pytest
```

测试在 `tests/domain/`，共 141 个，不需要数据库。涉及仓储的测试用 `fakes.py` 里的内存假仓储代替 MySQL。

| 文件 | 覆盖 |
|---|---|
| `test_values.py` | 金额规整、住店日期、逐晚遍历、重叠判断、晚数、账单 |
| `test_room.py` | 房态流转的合法与非法路径、资料校验 |
| `test_reservation.py` | 预订的状态流转、一次办完入住、少开时释放其余、改期 |
| `test_stay.py` | 开房、消费、续住、押金、账单预览、退房后冻结 |
| `test_reference_data.py` | 房型、客人、操作员的校验与修改 |
| `test_availability.py` | 维修房、逐晚计算、最紧张的一晚、逐晚明细、各房型一览、在住客人、超期未走、开房检查 |
| `test_front_desk.py` | 散客开房、预订客人一次开多间、释放的房可再卖、失败时对象不变、续住 |
| `fakes.py` | 内存假仓储和造测试数据的函数 |

