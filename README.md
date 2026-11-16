# 宾馆客房管理系统

数据库原理与方法课程设计（2024 级计算科学，2026—2027 学年第 1 学期）。

- 架构：B/S。浏览器 → Flask 接口 → MySQL，后端按依赖倒置分层
- 技术栈：MySQL 8 + Flask + PyMySQL；前端 Vue 3 + Vite + Element Plus
- 数据库：`hotel_manage`（独立库，不与其它课程设计共用）
- 规模：7 张表、3 个视图、1 个存储过程、1 个触发器
- 进度：**后端和前端均已完成**（数据库、领域层、基础设施层、应用层、API 层、前端界面），前后端已联调

## 功能

两种角色：**前台**办理日常业务，**管理员**在此之上还能维护基础资料、看报表、管理账号。

| 模块 | 能做什么 | 角色 |
|---|---|---|
| 首页 | 入住率、各状态的房间数、按楼层排列的房态图；在住的房间显示客人，标出今日离店和超期未退 | 全部 |
| 房量查询 | 任选一段日期，看每个房型还能卖几间，以及某个房型逐晚的可售、已订、在住、剩余 | 全部 |
| 预订 | 新建、改期或改间数、取消、标记未到；客人到店时一次开出这次要的所有房间，没用上的当场释放 | 全部 |
| 入住 | 散客开房、记消费和撤销、续住或提前离店、补押金、账单预览、退房结算 | 全部 |
| 客人 | 档案的增删改查，按姓名、电话、证件号查找 | 全部（删除仅管理员） |
| 客房 | 清扫完成、报修、修好，在首页的房态图上点房间操作 | 全部 |
| 客房与房型 | 增删改客房和房型，包括调价 | 管理员 |
| 营收报表 | 任选日期区间的合计、每日营收图、按房型汇总；另列在住客人的预计收入 | 管理员 |
| 操作员 | 新增和删除账号、改姓名和角色、重设密码；任何人都能改自己的密码 | 管理员 |
| 推演 | 把真实数据复制一份，在副本里往前拨时间、照常操作，看账目和房态会怎样；丢弃后真实数据不受影响 | 全部可进入，创建、拨时间、丢弃仅管理员 |

几条贯穿全系统的规则：

- **预订订的是房型和间数**，不绑定具体房间；被预订占着的房不会被开给别人。
- **房价在开房时记下**，之后房型调价不影响已有的入住单和历史营收。
- **整个系统只有一个时间来源**，在后端；界面上的“今天”和所有时间相关的判断都以它为准。
- **有业务记录的资料删不掉**：办理过入住的客人、客房、操作员，仍被客房或预订使用的房型。

## 目录结构

```
hotel-manage/
├── app/                  后端，Python 的导入根目录
│   ├── app.py            入口：创建 Flask 应用，注册 API
│   ├── config.py         数据库连接配置，读 .env 或默认值
│   ├── container.py      组装各层，并统一发放数据库连接
│   ├── domain/           领域层：业务对象、业务规则、仓储接口
│   ├── application/      应用层：用例，以及时钟、查询、推演管理的接口
│   ├── infrastructure/   基础设施层：连接与事务、报错翻译、仓储、只读查询、时钟、推演、密码哈希
│   └── api/              API 层：Flask 蓝图、登录与权限、序列化、统一错误处理
├── frontend/             前端：Vue 3 + Vite + Element Plus
│   └── src/
│       ├── api/          接口层：每个后端操作一个函数，页面只调用这里
│       ├── views/        每个页面一个文件
│       └── components/   共用组件：开房、预订入住、账单、推演通栏等
├── sql/
│   ├── initial.sql       建库、表、视图、存储过程、触发器（不含数据）
│   ├── default_data.sql  默认数据：房型、客房、操作员
│   └── demo_data.sql     演练数据：客人、预订、入住、消费（可选）
├── tools/
│   ├── init_db.py        初始化工具：登录 MySQL 并按顺序执行 SQL
│   ├── sandbox.py        推演库工具：创建、拨时间、查看、丢弃
│   ├── start.py          一键启动：检查环境，同时启动后端和前端
│   └── port.py           查出占用端口的进程，需要时结束它
├── tests/
│   ├── domain/           领域层单元测试，不需要数据库
│   ├── infrastructure/   基础设施层集成测试，需要 MySQL
│   ├── application/      用例的集成测试，需要 MySQL
│   └── api/              接口测试，需要 MySQL
├── docs/
│   ├── architecture.md   系统架构：分层、依赖方向、层间约定
│   ├── api.md            接口协议：前后端之间唯一的依据
│   ├── frontend.md       前端说明：结构、启动方式、接口层、时间与推演的界面
│   ├── domain.md         领域模型：对象、规则、状态流转
│   ├── database.md       数据库结构：表、字段、约束、视图、存储过程、触发器
│   ├── files.md          代码导览：按功能找代码，每个文件的作用
│   ├── tools.md          配置与工具：连接配置、四个命令行工具的用法
│   ├── demo.md           演示指引：约 20 分钟走完全部功能的流程和预期结果
│   └── .env.example      .env 的模板
├── pyproject.toml        依赖声明
├── .gitignore
└── README.md
```

## 快速开始

### 0. 安装依赖

```bat
uv sync
```

会在 `.venv/` 里装好 Flask、PyMySQL、cryptography。前端另外需要 Node.js 20 及以上；它的依赖不用手动装，第一次用 `tools\start.py` 启动时会自动 `npm install`。

后端不用 uv 的话：

```bat
pip install flask pymysql cryptography
```

### 1. 准备数据库连接

默认配置已写在 `app/config.py`，本机环境可以直接用。需要改账号或密码时：

```bat
copy docs\.env.example .env
```

然后编辑 `.env` 里的 `DATABASE_URL`。优先级：环境变量 > `.env` > 代码默认值。

### 2. 初始化数据库

```bat
python tools\init_db.py
```

依次执行 `initial.sql` → `default_data.sql`，最后自检表、视图、存储过程、触发器的数量。连接信息用配置里的，连得上就不会提问；密码不对时会当场问，并可以存进 `.env`。

| 命令 | 作用 |
|---|---|
| `python tools\init_db.py --seed` | 顺带导入演练数据（`--no-seed` 则不导入也不问） |
| `python tools\init_db.py --status` | 只看库里现在有哪些对象、每张表多少行，不改任何东西 |
| `python tools\init_db.py --dry-run` | 只检查连接和文件，列出将要做的事 |
| `python tools\init_db.py --seed -y` | 库已存在也不确认，直接重建（适合脚本里调用） |
| `python tools\init_db.py -i` | 逐项询问主机、端口、账号、密码 |

> 库已存在时，工具会先列出将被清空的数据，输入 `yes` 才会删掉重建。库不存在则直接新建。
> 在脚本或管道里调用（没有终端）时不会提问，此时要重建已有的库必须加 `-y`。

### 3. 启动应用

```bat
uv run python tools\start.py
```

一条命令完成全部事情：先检查环境，再同时启动后端和前端，就绪后自动打开浏览器；按一次 Ctrl+C 两个一起停。用下文的演示账号登录。

启动前会检查后端依赖、MySQL 能否连接、数据库是否已初始化、演练数据是不是当天导入的、Node.js 和前端依赖、5000 和 5173 两个端口是否空闲。哪一项不对，会用一句话说明该运行什么命令；前端依赖没装时自动 `npm install`。它不会删库或重建数据库。

提示“端口已经被占用”时，多半是上一次的后端或前端没关干净，用下表里的 `port.py` 查出来并结束它。

| 命令 | 作用 |
|---|---|
| `uv run python tools\start.py --check` | 只检查环境，不启动，也不安装任何东西 |
| `uv run python tools\start.py --no-browser` | 启动但不自动打开浏览器 |
| `python tools\port.py` | 看 5000、5173 两个端口被谁占着（程序名、进程号、命令行） |
| `python tools\port.py --kill` | 看完后确认一次，结束占用端口的进程；加 `-y` 不确认 |
| `python tools\port.py 8080` | 查看其他端口，可以给多个 |

> 演练数据的日期是相对导入那天的。隔了几天之后“今日抵店”“超期未退”这些状态会对不上，演示前用 `python tools\init_db.py --seed -y` 重新导入（会清空现有数据）。

**分开启动**

需要单独调试某一边时，也可以各开一个终端手动启动：

```bat
uv run python app\app.py
```

后端在 <http://127.0.0.1:5000> 启动，只提供 `/api` 下的 JSON 接口，不渲染页面。打开 <http://127.0.0.1:5000/api/clock> 能看到当前时间就说明启动成功。接口协议见 [docs/api.md](docs/api.md)。

再启动前端（需要 Node 20）：

```bat
cd frontend
npm install
npm run dev
```

打开 <http://localhost:5173>，用下文的演示账号登录。前端的开发服务器把 `/api` 转发到后端的 5000 端口，所以要先启动后端。详见 [docs/frontend.md](docs/frontend.md)。

### 4. 运行测试

```bat
uv run pytest
```

共 476 个测试：

- 领域层 141 个单元测试，不需要数据库，不到一秒跑完。
- 基础设施层 172 个、应用层 91 个、API 层 72 个测试，其中多数对着 MySQL 跑，合计约一分半钟。它们自己另建一个 `hotel_manage_test` 库，跑完删除，不碰开发用的库；连不上 MySQL 时自动跳过。

只跑领域层：`uv run pytest tests/domain`。

### 5. 推演：拨时间、试操作，不影响真实数据

```bat
python tools\sandbox.py start          创建推演库（真实库的一份副本）
python tools\sandbox.py advance 2d     把推演时间往前拨 2 天
python tools\sandbox.py status         查看当前的推演时间
python tools\sandbox.py end            丢弃推演库
```

推演库叫 `hotel_manage_sim`。在里面的任何操作都不会影响 `hotel_manage`，丢弃后一切消失。时间只能往前拨；想回到起点就丢弃后重新创建。详见 [系统架构](docs/architecture.md#时间与推演)。

## 数据库对象

| 类型 | 名称 |
|---|---|
| 表 | room_type、room、guest、sys_user、reservation、check_in、charge |
| 视图 | v_room_status、v_occupancy、v_revenue |
| 存储过程 | sp_checkout（退房结算，事务 + 回滚，退房时刻由调用者传入，各项金额分别返回） |
| 触发器 | trg_checkin_no_double（禁止同一房间重复开房） |

## 演示账号

| 账号 | 密码 | 角色 |
|---|---|---|
| admin | admin123 | 管理员 |
| front01 | 123456 | 前台 |
| front02 | 123456 | 前台 |

账号来自 `sql/default_data.sql`，首次初始化后即可使用。数据库里存的是密码的哈希值，不是上表中的明文。

## 常见问题

**启动时提示端口已经被占用。** 多半是上一次的后端或前端没关干净。`python tools\port.py` 看是谁占的，`python tools\port.py --kill` 结束它。

**提示连不上 MySQL。** 先确认 MySQL 服务已经启动（Windows 的“服务”里找 MySQL 开头的那一项）。地址、端口、账号或密码和默认值不同的话，把 `docs\.env.example` 复制到项目根目录、改名 `.env`，填上自己的连接串。

**首页没有“今日离店”“超期”，预订列表里没有“今日抵店”。** 演练数据的日期是相对导入那天算的，隔了几天就对不上了。运行 `python tools\init_db.py --seed -y` 重新导入，会清空现有数据。

**想把数据恢复成刚初始化的样子。** 同上，`python tools\init_db.py --seed -y`。只想试一试、不想动真实数据的话，用推演。

**进入推演时提示推演尚未开始。** 推演库还没创建，或者被别人丢弃了。用管理员账号点“进入推演”会创建一个；也可以用 `python tools\sandbox.py start`。

**命令行里的中文显示成乱码。** 先设置环境变量再运行：`set PYTHONIOENCODING=utf-8`。

**在同一个浏览器里开两个标签页，一个退出登录后另一个也掉线了。** 登录状态存在浏览器的 cookie 里，同一个浏览器的所有标签页共用。想同时用两个账号，用两个浏览器，或者其中一个开无痕窗口。

## 文档

- [系统架构](docs/architecture.md)：分层、依赖方向、一次请求的完整过程、层间约定
- [接口协议](docs/api.md)：每个接口的路径、权限、请求和返回，以及状态码、时间、金额的格式
- [前端说明](docs/frontend.md)：目录结构、启动方式、接口层、时间与推演模式在界面上的做法
- [领域模型](docs/domain.md)：业务对象、规则、状态流转图
- [数据库结构](docs/database.md)：E-R 图、每张表的字段与约束、视图、存储过程、触发器
- [代码导览](docs/files.md)：某个功能的代码在哪几个文件里，每个文件是干什么的
- [演示指引](docs/demo.md)：从演练数据出发、用推演拨时间走完全部功能的演示流程，每一步的预期结果
- [配置与工具](docs/tools.md)：连接配置、初始化、一键启动、端口、推演四个工具的用法，常见修改该改哪里

## 环境

| 项 | 值 |
|---|---|
| MySQL | 8+，`127.0.0.1:3306` |
| Python | 3.13，用 uv 管理 |
| 后端依赖 | Flask 3.1、PyMySQL 1.2、cryptography（MySQL 8 默认的登录认证方式需要它）；密码哈希用 Flask 自带的 Werkzeug。精确版本见 `uv.lock` |
| 测试依赖 | pytest |
| Node.js | 20 及以上 |
| 前端依赖 | Vue 3.5、Vue Router 4、Pinia 2、Element Plus 2.9 及其图标库、ECharts 5。精确版本见 `frontend/package-lock.json` |
| 前端构建 | Vite 5、@vitejs/plugin-vue |
| mysql 客户端 | 自动查找：`MYSQL_BIN` 环境变量（可写在 `.env`）→ PATH → 常见安装目录 |
