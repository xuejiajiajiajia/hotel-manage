"""数据库连接配置。

课程设计本机环境，默认连接串直接写在这里，开箱即用：

    mysql+pymysql://root:383838@127.0.0.1:3306/hotel_manage?charset=utf8mb4

换机器、换账号时，把 docs/.env.example 复制到项目根目录并改名 .env，
或者直接设置环境变量 DATABASE_URL。优先级：环境变量 > .env > 默认值。
"""

import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"

DEFAULT_DATABASE_URL = (
    "mysql+pymysql://root:383838@127.0.0.1:3306/hotel_manage?charset=utf8mb4"
)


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

DATABASE_URL = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL).strip()

# 给登录用的 session cookie 签名。换机器部署时在 .env 里设置 SECRET_KEY 换掉默认值
SECRET_KEY = os.environ.get("SECRET_KEY", "hotel-manage-dev-secret")


def db_settings():
    """把 DATABASE_URL 解析成 pymysql.connect() 需要的参数。"""
    if not DATABASE_URL:
        raise RuntimeError(
            "DATABASE_URL 为空。请检查 .env 或环境变量里的连接串。"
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