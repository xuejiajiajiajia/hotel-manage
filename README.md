# 宾馆客房管理系统

数据库原理与方法课程设计（2024 级计算科学，2026—2027 学年第 1 学期）。

- 技术栈：MySQL 8.0 + Flask + PyMySQL
- 数据库：`hotel_manage`（独立库，不与其它课程设计共用）
- 规模：7 张表、3 个视图、1 个存储过程、1 个触发器
- 进度：**数据库层已完成，应用层待开发**

## 目录结构

```
database_project/
├── app/                  Flask 应用（当前只有配置模块）
│   └── config.py         数据库连接配置，读 .env 或默认值
├── sql/
│   ├── initial.sql       建库、表、视图、存储过程、触发器（不含数据）
│   ├── default_data.sql  默认数据：房型、客房、操作员
│   └── demo_data.sql     演练数据：客人、预订、入住、消费（可选）
├── tools/
│   └── init_db.py        初始化工具：登录 MySQL 并按顺序执行 SQL
├── docs/
│   ├── .env.example      连接串模板
│   └── files.md          每个文件的作用与调用关系
├── .gitignore
└── README.md
```

## 快速开始

### 0. 安装依赖

```bat
uv sync
```

会在 `.venv/` 里装好 Flask、PyMySQL、cryptography。不用 uv 的话：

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

应用层尚未开发。完成后在 `app/` 目录运行 `python app.py`，访问 <http://127.0.0.1:5000>。

## 数据库对象

| 类型 | 名称 |
|---|---|
| 表 | room_type、room、guest、sys_user、reservation、check_in、charge |
| 视图 | v_room_status、v_occupancy、v_revenue |
| 存储过程 | sp_checkout（退房结算，事务 + 回滚） |
| 触发器 | trg_checkin_no_double（禁止同一房间重复开房） |

## 演示账号

| 账号 | 密码 | 角色 |
|---|---|---|
| admin | admin123 | 管理员 |
| front01 | 123456 | 前台 |
| front02 | 123456 | 前台 |

账号来自 `sql/default_data.sql`，首次初始化后即可使用。

## 文档

- [文件说明](docs/files.md)：每个文件的职责、调用关系、常见修改位置
- PowerDesigner 概念模型：`.local/宾馆客房管理系统.cdm`（本地资料，未纳入仓库）

## 环境

| 项 | 值 |
|---|---|
| MySQL | 8.0.46，`127.0.0.1:3306` |
| Python | 3.13（Anaconda），依赖 Flask 3.1.2、PyMySQL 2.2.8 |
| mysql 客户端 | 自动查找：`MYSQL_BIN` 环境变量（可写在 `.env`）→ PATH → 常见安装目录 |
