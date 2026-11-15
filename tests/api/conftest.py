"""API 层测试的公共准备。

用 Flask 的测试客户端发请求，背后是真实的用例、仓储和测试库。

每个请求自己开连接、自己提交，没法像应用层测试那样靠回滚收场。所以：
    - 只读的测试用正常模式（api）；
    - 会改数据的测试都在推演库里做（sim_api、admin、front），推演库每个测试
      结束时丢弃，测试库本身始终是演练数据的初始状态。
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app import create_app

TODAY = date.today()


def days(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


class Api:
    """测试客户端的薄包装：自动带上模式的请求头，并提供两个取结果的小函数。"""

    def __init__(self, client, mode: str | None = None) -> None:
        self.client = client
        self.mode = mode  # "sim" 时每个请求带 X-Mode: sim

    def call(self, method: str, path: str, json=None, query=None, mode: str | None = "inherit"):
        mode = self.mode if mode == "inherit" else mode
        headers = {"X-Mode": mode} if mode else {}
        return self.client.open(path, method=method, json=json, query_string=query, headers=headers)

    def get(self, path, query=None, **kw):
        return self.call("GET", path, query=query, **kw)

    def post(self, path, json=None, **kw):
        return self.call("POST", path, json=json, **kw)

    def put(self, path, json=None, **kw):
        return self.call("PUT", path, json=json, **kw)

    def delete(self, path, **kw):
        return self.call("DELETE", path, **kw)

    def login(self, account: str = "admin", password: str = "admin123", **kw) -> dict:
        return data(self.post("/api/auth/login", {"account": account, "password": password}, **kw))


def data(response, status: int = 200):
    """断言成功并取出 data。"""
    assert response.status_code == status, response.get_data(as_text=True)
    assert "X-Now" in response.headers
    return response.get_json()["data"]


def error(response, status: int) -> str:
    """断言失败的状态码并取出提示。"""
    assert response.status_code == status, response.get_data(as_text=True)
    assert "X-Now" in response.headers
    return response.get_json()["error"]


@pytest.fixture
def flask_app(settings):
    return create_app(settings)


@pytest.fixture
def api(flask_app) -> Api:
    """正常模式、未登录。只用于不改数据的测试。"""
    return Api(flask_app.test_client())


@pytest.fixture
def sim_api(flask_app, sandbox) -> Api:
    """推演模式、未登录。推演库在测试结束时丢弃。"""
    sandbox.create()
    return Api(flask_app.test_client(), mode="sim")


@pytest.fixture
def admin(sim_api) -> Api:
    sim_api.login("admin", "admin123")
    return sim_api


@pytest.fixture
def front(sim_api) -> Api:
    sim_api.login("front01", "123456")
    return sim_api
