"""入口：创建 Flask 应用，注册 API。

    python app/app.py        在 http://127.0.0.1:5000 启动

后端只提供 /api 下的 JSON 接口，不渲染页面。
"""

from __future__ import annotations

from flask import Flask

import config
from api import register_api


def create_app(settings: dict | None = None) -> Flask:
    """settings：数据库连接配置，不给就用 config.db_settings()。测试用它指向测试库。"""
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=config.SECRET_KEY,
        DB_SETTINGS=settings,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    app.json.ensure_ascii = False  # 中文原样输出
    app.json.sort_keys = False  # 字段保持协议里的顺序
    register_api(app)
    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000)
