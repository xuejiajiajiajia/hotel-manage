# 项目文件说明

一句话概括：**`sql/` 是数据库的定义，`tools/` 是把它跑起来的工具，`app/` 是后端应用，`frontend/` 是前端界面。**

后端怎么分层见 [architecture.md](architecture.md)，前端的结构见 [frontend.md](frontend.md)，领域层里的业务对象和规则见 [domain.md](domain.md)，数据库的表结构见 [database.md](database.md)。

## 文件清单

| 路径 | 作用 | 谁在用 | 进 git |
|---|---|---|---|
| `README.md` | 项目总览、快速开始 | 人 | ✅ |
| `.gitignore` | 忽略 IDE 配置、Python 缓存、本地密钥 | git | ✅ |
| `docs/.env.example` | `.env` 的模板：数据库连接串，以及可选的 `SECRET_KEY`、`MYSQL_BIN` | 人（复制成 `.env`） | ✅ |
| `docs/files.md` | 本文件 | 人 | ✅ |
| `.env` | 本机真实的连接串，含密码 | `app/config.py` | ❌ |
| `app/config.py` | 读 `.env` 或默认值，解析出 pymysql 参数 | 初始化工具、应用 | ✅ |
| `app/domain/` | 领域层：业务对象、业务规则、仓储接口，只用标准库 | 应用层、基础设施层 | ✅ |
| `tests/domain/` | 领域层单元测试，`uv run pytest` 运行 | 人 | ✅ |
| `docs/architecture.md` | 系统架构说明 | 人 | ✅ |
| `docs/domain.md` | 领域模型说明 | 人 | ✅ |
| `docs/database.md` | 数据库结构说明（数据字典） | 人 | ✅ |
| `sql/initial.sql` | 建库 + 7 表 + 3 视图 + 存储过程 + 触发器 | 初始化工具、DBeaver | ✅ |
| `sql/default_data.sql` | 默认数据：房型、客房、操作员 | 初始化工具、DBeaver | ✅ |
| `sql/demo_data.sql` | 演练数据：客人、预订、入住单、消费 | 初始化工具、DBeaver | ✅ |
| `tools/init_db.py` | 登录 MySQL，按顺序执行上面的 SQL，最后自检 | 人 | ✅ |
| `tools/sandbox.py` | 推演库的命令行工具：创建、拨时间、查看、丢弃 | 人 | ✅ |
| `tools/start.py` | 一键启动：检查环境（依赖、MySQL、数据库、演练数据、端口），同时启动后端和前端并打开浏览器，Ctrl+C 一起停 | 人 | ✅ |
| `tools/port.py` | 查出占用端口的进程（默认看 5000 和 5173），`--kill` 结束它们 | 人 | ✅ |
| `app/application/` | 应用层：用例（登录、操作员、房型与客房、客人、可用性、预订、入住单、报表），以及时钟、查询、推演管理的接口 | API 层 | ✅ |
| `app/container.py` | 把基础设施层的实现交给用例，并为每次请求统一发放一个数据库连接 | API 层、测试 | ✅ |
| `app/app.py` | 入口：创建 Flask 应用并注册 API；`python app/app.py` 在 5000 端口启动 | 人 | ✅ |
| `app/api/` | API 层：每个模块一个蓝图，外加请求的公共部分 `context.py`、解析 `parsing.py`、序列化 `serializers.py`、统一错误处理 `errors.py` | `app/app.py`、前端 | ✅ |
| `tests/api/` | 接口测试，用 Flask 的测试客户端；会改数据的都在推演库里做 | 人 | ✅ |
| `docs/api.md` | 接口协议：前后端之间唯一的依据 | 人、前端 | ✅ |
| `docs/frontend.md` | 前端说明：结构、启动方式、接口层、时间与推演的界面 | 人 | ✅ |
| `frontend/` | 前端工程：`package.json`、`vite.config.js`（把 `/api` 转发到后端）、`index.html` | npm / Vite | ✅ |
| `frontend/src/api/` | 接口层：每个后端操作一个函数；`http.js` 是唯一发请求的地方，统一加 `X-Mode`、读 `X-Now` | 页面 | ✅ |
| `frontend/src/views/`、`components/`、`layouts/` | 页面、共用组件、侧栏加顶栏的布局 | 路由 | ✅ |
| `frontend/src/router/`、`stores/` | 路由与角色守卫、当前登录的操作员 | 页面 | ✅ |
| `frontend/src/clock.js`、`sim.js` | 全局时钟与模式；进入、退出推演和对推演库的操作 | 接口层、页面 | ✅ |
| `frontend/node_modules/`、`frontend/dist/` | `npm install` 装的依赖、`npm run build` 的产物 | npm / Vite | ❌ |
| `tests/application/` | 用例的集成测试，经由 `container.py` 使用真实的仓储 | 人 | ✅ |
| `tests/conftest.py` | 需要数据库的测试共用的夹具：独立的测试库、自动回滚的事务、推演库 | 测试 | ✅ |
| `app/infrastructure/` | 基础设施层：连接与事务 `db.py`、报错翻译 `errors.py`、六个仓储和只读查询 `mysql/`、时钟实现 `clock.py`、推演管理 `sandbox.py`、密码哈希 `security.py` | 工具、`app/container.py` | ✅ |
| `tests/infrastructure/` | 基础设施层集成测试，对着 MySQL 里一个独立的测试库跑，连不上时自动跳过 | 人 | ✅ |
| `pyproject.toml` | 项目元数据与依赖：Flask、PyMySQL、cryptography | uv / pip / IDE | ✅ |
| `uv.lock` | 依赖的精确版本，`uv sync` 按它安装 | uv | ✅ |
| `.vscode/` | VSCode 工作区设置、推荐扩展、运行配置 | VSCode | ✅ |
| `.venv/` | `uv sync` 建出来的虚拟环境 | Python | ❌ |
| `.idea/` | PyCharm 工程配置 | IDE | ❌ |
| `.local/` | 参考资料、旧项目快照 | 人 | ❌ |

## 每个文件到底做什么

### `app/config.py`

连接信息的唯一来源。默认值直接写在文件里（课设本机环境）：

```python
DEFAULT_DATABASE_URL = "mysql+pymysql://root:383838@127.0.0.1:3306/hotel_manage?charset=utf8mb4"
```

优先级：**环境变量 `DATABASE_URL` > 根目录 `.env` > 默认值**。

`db_settings()` 把 URL 拆成 `host / port / user / password / database / charset`，应用和工具都调用它，不再各自维护一份。

另有 `SECRET_KEY`：给登录用的 session cookie 签名，同样先读环境变量和 `.env`，没有就用开发用的默认值。

### `sql/initial.sql`

只建结构，不含任何 `INSERT`：

- `DROP DATABASE IF EXISTS hotel_manage` + `CREATE DATABASE`
- 7 张表：room_type、room、guest、sys_user、reservation、check_in、charge
- 3 个视图：v_room_status、v_occupancy、v_revenue
- 1 个存储过程：sp_checkout（退房结算，事务 + 回滚，退房时刻由调用者传入，各项金额用 OUT 参数分别返回）
- 1 个触发器：trg_checkin_no_double（同一房间不能重复开房）

> 注意：开头会删库，跑之前确认里面没有要保留的数据。

### `sql/default_data.sql`

系统能登录、能开房的最小数据：4 种房型、10 间客房（初始都是空闲，305 维修）、3 个操作员账号。

### `sql/demo_data.sql`

可选。8 位客人、4 条预订、5 张入住单、8 笔消费，并同步把 302/304/501/802 改成「已入住」、503 改成「待清扫」。不跑它，系统是空的但能登录。

### `tools/init_db.py`

```
python tools/init_db.py            # 建库 + 默认数据
python tools/init_db.py --seed     # 顺带导入演练数据
python tools/init_db.py --status   # 只看当前状态，不改数据库
python tools/init_db.py --dry-run  # 只检查，列出将要做的事
python tools/init_db.py --seed -y  # 不确认，直接重建（脚本里用）
```

流程：

1. `import config` 读连接信息；从 `initial.sql` 里解析库名，和 `DATABASE_URL` 比对，不一致直接退出
2. 找 `mysql` 客户端：`MYSQL_BIN` → PATH → 常见安装目录
3. 用配置里的账号密码连接。密码不对且有终端时当场询问，连上后可选择写入 `.env`；`-i` 则逐项询问
4. 库已存在：列出会被清空的数据，输入 `yes` 才继续（`-y` 跳过）；库不存在：直接新建
5. 依次执行 SQL（在 `sql/` 目录下用相对文件名，避免中文路径问题）
6. 自检：统计表、视图、存储过程、触发器，和 `initial.sql` 里 `CREATE` 的数量核对

没有终端时（管道、脚本里调用）不会提问，此时重建已有的库必须加 `-y`。

退出码：0 成功；1 取消、连接失败或执行出错；2 对象数量和 `initial.sql` 对不上。

### `tools/sandbox.py`

```
python tools/sandbox.py start        # 创建推演库（已有则丢弃重建）
python tools/sandbox.py status       # 推演库在不在、现在的推演时间
python tools/sandbox.py advance 2d   # 往前拨，写法如 2d、3h30m
python tools/sandbox.py end          # 丢弃推演库
```

和界面上的推演通栏、`/api/sandbox` 的四个接口做的是同一件事，背后都是 `app/infrastructure/sandbox.py`。

### `tools/start.py`

```
python tools/start.py              # 检查、启动后端和前端、打开浏览器；Ctrl+C 一起停
python tools/start.py --check      # 只检查，不启动，也不安装任何东西
python tools/start.py --no-browser # 启动但不打开浏览器
```

流程：

1. 逐项检查：后端依赖、MySQL 能否连接、数据库是否初始化、演练数据是不是当天导入的、Node.js 和前端依赖、5000 与 5173 端口是否空闲。不通过的项各给一句处理办法
2. 前端缺 `node_modules` 时自动 `npm install`；演练数据过期只提醒，不拦着启动
3. 启动 `app/app.py` 和 `npm run dev` 两个子进程，输出合并到当前终端，各带 `[后端]`、`[前端]` 的前缀
4. 两边都有响应后打印访问地址并打开浏览器
5. 按 Ctrl+C，或其中一个进程自己退出时，把两个都停掉（连同 npm 背后的 node 进程）

它不会删库或重建数据库，需要重建时只给出命令。

退出码：0 正常停止或检查通过；1 检查没通过、启动失败，或某个进程中途退出。

### `tools/port.py`

```
python tools/port.py              # 看 5000、5173 被谁占着
python tools/port.py 8080 3306    # 看指定的端口
python tools/port.py --kill       # 确认后结束占用端口的进程
python tools/port.py --kill -y    # 不确认，直接结束
```

列出正在监听这些端口的进程：程序名、进程号、完整命令行。`--kill` 连同子进程一起结束。默认的两个端口取自 `start.py`，只定义一次。

## 调用关系

```
docs/.env.example ──复制并改名──> .env ─┐
                                        ├──> app/config.py
app/config.py 里的默认值 ───────────────┘         │
                                                  ├──> tools/init_db.py ──> sql/*.sql
                                                  └──> app/container.py ──> app/api/ ──> app/app.py
```

## 执行顺序

1. 复制 `docs/.env.example` 到项目根目录，改名 `.env`（默认值能用时这步可跳过）
2. `python tools/init_db.py`
3. `python tools/start.py` 启动后端和前端（也可以分开启动：`python app/app.py`，以及在 `frontend/` 里 `npm run dev`）

## 常见修改

| 想改什么 | 改哪里 |
|---|---|
| 库名 | `sql/initial.sql`（DROP/CREATE/USE/自检 4 处）+ `.env` 或 `app/config.py` 默认值 |
| 数据库账号密码 | `.env` 或 `app/config.py` 默认值 |
| 表结构 | `sql/initial.sql`，改完重新执行 `tools/init_db.py` |
| 演示数据 | `sql/demo_data.sql` |
| 加一张表 | `sql/initial.sql` 建表 + 更新 `docs/database.md` 的数据字典 |
