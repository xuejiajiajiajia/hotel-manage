"""数据库连接配置。

连接信息统一放在项目根目录的 .env 里（不提交 git），格式：

    DATABASE_URL=mysql+pymysql://用户名:密码@主机:端口/库名?charset=utf8mb4

.env 不存在时，也可以直接用同名环境变量覆盖。
"""

import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def _load_env(path=ENV_FILE):
    """把 .env 里的 KEY=VALUE 读进环境变量；已存在的环境变量优先。"""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env()

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()


def db_settings():
    """把 DATABASE_URL 解析成 pymysql.connect() 需要的参数。"""
    if not DATABASE_URL:
        raise RuntimeError(
            "没有找到 DATABASE_URL。请把项目根目录的 .env.example 复制为 .env，"
            "填好 MySQL 连接串后再启动。"
        )

    url = urlparse(DATABASE_URL)
    if url.scheme not in ("mysql", "mysql+pymysql"):
        raise ValueError(
            "DATABASE_URL 的协议必须是 mysql 或 mysql+pymysql，"
            f"当前是 {url.scheme!r}"
        )

    database = url.path.lstrip("/")
    if not database:
        raise ValueError("DATABASE_URL 缺少库名，例如 .../hotel_manage")

    return {
        "host": url.hostname or "127.0.0.1",
        "port": url.port or 3306,
        "user": unquote(url.username or "root"),
        "password": unquote(url.password or ""),
        "database": database,
        "charset": parse_qs(url.query).get("charset", ["utf8mb4"])[0],
    }