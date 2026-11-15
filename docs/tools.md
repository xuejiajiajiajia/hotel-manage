# 配置与工具

怎么配置数据库连接，以及 `tools/` 下四个命令行工具的用法。日常只需要 [README](../README.md) 里的快速开始；这里是细节。

## 一般的顺序

1. 默认的连接信息和本机不一样时，复制 `docs/.env.example` 到项目根目录，改名 `.env`，填上自己的
2. `python tools/init_db.py --seed` 建库并导入数据
3. `python tools/start.py` 启动后端和前端

## 配置

连接信息只有一个来源：`app/config.py`。应用和工具都调用它的 `db_settings()`，不各自维护一份。

优先级：**环境变量 > 项目根目录的 `.env` > 代码里的默认值**。

| 配置项 | 作用 | 默认 |
|---|---|---|
| `DATABASE_URL` | 数据库连接串，形如 `mysql+pymysql://用户名:密码@主机:端口/库名?charset=utf8mb4` | 写在 `config.py` 里，对应课设的本机环境 |
| `SECRET_KEY` | 给登录用的 session cookie 签名 | 一个开发用的固定值 |
| `MYSQL_BIN` | `mysql` 客户端的完整路径，只有 `init_db.py` 找不到它时才需要 | 自动查找 |

密码里含有 `@ : / ? #` 等字符时要先做 URL 编码，如 `@` 写成 `%40`。

```
docs/.env.example ──复制并改名──> .env ─┐
                                        ├──> app/config.py
app/config.py 里的默认值 ───────────────┘         │
                                                  ├──> tools/*.py
                                                  └──> app/container.py ──> app/api/ ──> app/app.py
```

## `init_db.py`：建库与初始化

```
python tools/init_db.py            # 建库 + 默认数据
python tools/init_db.py --seed     # 顺带导入演练数据
python tools/init_db.py --status   # 只看当前状态，不改数据库
python tools/init_db.py --dry-run  # 只检查，列出将要做的事
python tools/init_db.py --seed -y  # 不确认，直接重建（脚本里用）
python tools/init_db.py -i         # 逐项询问主机、端口、账号、密码
```

流程：

1. 读连接信息；从 `initial.sql` 里解析库名，和 `DATABASE_URL` 比对，不一致直接退出
2. 找 `mysql` 客户端：`MYSQL_BIN` → PATH → 常见安装目录
3. 用配置里的账号密码连接。密码不对且有终端时当场询问，连上后可选择写入 `.env`
4. 库已存在：列出会被清空的数据，输入 `yes` 才继续（`-y` 跳过）；库不存在：直接新建
5. 依次执行 `initial.sql`、`default_data.sql`，以及可选的 `demo_data.sql`
6. 自检：统计表、视图、存储过程、触发器，和 `initial.sql` 里 `CREATE` 的数量核对

没有终端时（管道、脚本里调用）不会提问，此时重建已有的库必须加 `-y`。

演练数据的日期是相对导入那天算的。隔了几天之后“今日抵店”“超期未退”这些状态会对不上，需要用 `--seed -y` 重新导入。

退出码：0 成功；1 取消、连接失败或执行出错；2 对象数量和 `initial.sql` 对不上。

## `start.py`：一键启动

```
python tools/start.py              # 检查、启动后端和前端、打开浏览器；Ctrl+C 一起停
python tools/start.py --check      # 只检查，不启动，也不安装任何东西
python tools/start.py --no-browser # 启动但不打开浏览器
```

流程：

1. 逐项检查，不通过的项各给一句处理办法：
   - 后端依赖是否已安装
   - MySQL 能否连接
   - 数据库是否已初始化、有没有操作员账号
   - 演练数据是不是当天导入的。这一项只提醒，不拦着启动
   - Node.js 和前端依赖。缺 `node_modules` 时自动 `npm install`
   - 5000 与 5173 端口是否空闲
2. 启动 `app/app.py` 和 `npm run dev` 两个子进程，输出合并到当前终端，各带 `[后端]`、`[前端]` 的前缀
3. 两边都有响应后打印访问地址并打开浏览器
4. 按 Ctrl+C，或其中一个进程自己退出时，把两个都停掉，连同 npm 背后的 node 进程

它不会删库或重建数据库，需要重建时只给出命令。

退出码：0 正常停止或检查通过；1 检查没通过、启动失败，或某个进程中途退出。

## `port.py`：查占用端口的进程

```
python tools/port.py              # 看 5000、5173 被谁占着
python tools/port.py 8080 3306    # 看指定的端口
python tools/port.py --kill       # 确认后结束占用端口的进程
python tools/port.py --kill -y    # 不确认，直接结束
```

列出正在监听这些端口的进程：程序名、进程号、完整命令行。`--kill` 连同子进程一起结束。只处理正在监听这些端口的进程，不碰别的。

默认的两个端口取自 `start.py`，只定义一次。

退出码：0 完成；1 取消了、没有终端可以确认，或结束之后端口仍被占用；2 端口号不合法。

## `sandbox.py`：推演库

```
python tools/sandbox.py start        # 创建推演库（已有则丢弃重建）
python tools/sandbox.py status       # 推演库在不在、现在的推演时间
python tools/sandbox.py advance 2d   # 往前拨，写法如 2d、3h30m
python tools/sandbox.py end          # 丢弃推演库
```

和界面上的推演通栏、`/api/sandbox` 的四个接口做的是同一件事，背后都是 `app/infrastructure/sandbox.py`。推演的含义和边界见 [architecture.md](architecture.md#时间与推演)。

## 常见修改

| 想改什么 | 改哪里 |
|---|---|
| 数据库账号密码 | `.env`，或 `app/config.py` 里的默认值 |
| 库名 | `sql/initial.sql`（DROP、CREATE、USE、自检共 4 处），以及 `.env` 或 `app/config.py` 的默认值 |
| 表结构 | `sql/initial.sql`，改完重新执行 `tools/init_db.py`，并更新 [database.md](database.md) |
| 约束的名字 | 除了 `sql/initial.sql`，还要改 `app/infrastructure/errors.py` 里按约束名查提示的对照表 |
| 演练数据 | `sql/demo_data.sql`。测试里有不少断言依赖它，改完要跑一遍测试 |
| 后端或前端的端口 | `tools/start.py` 开头的两个常量；前端转发的目标在 `frontend/vite.config.js`，后端监听的端口在 `app/app.py` |
| 接口的字段名或格式 | `app/api/serializers.py`，并更新 [api.md](api.md) 和前端的 `src/api/` |
