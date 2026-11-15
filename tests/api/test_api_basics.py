"""通用约定、登录与权限、各模块的读取接口。全部在正常模式下，不改数据。"""

from __future__ import annotations

import json
import re
from decimal import Decimal

import pytest

from api import serializers as to
from conftest import TODAY, data, days, error

CLOCK_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
MOMENT = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")


# ---- 时间 ----

def test_clock_needs_no_login_and_matches_x_now(api):
    response = api.get("/api/clock")
    clock = data(response)
    assert clock["mode"] == "normal"
    assert clock["today"] == TODAY.isoformat()
    assert CLOCK_TIME.fullmatch(clock["now"])
    assert response.headers["X-Now"] == clock["now"]


def test_every_response_carries_x_now_even_errors(api):
    for response in (api.get("/api/rooms"), api.get("/api/nothing"), api.post("/api/auth/logout")):
        assert CLOCK_TIME.fullmatch(response.headers["X-Now"])


# ---- 错误体 ----

def test_unknown_path_and_wrong_method_are_json_errors(api):
    assert error(api.get("/api/nothing"), 404) == "接口不存在"
    assert error(api.delete("/api/clock"), 405)


def test_malformed_body_is_400(api):
    response = api.client.post("/api/auth/login", data="{not json", content_type="application/json")
    assert error(response, 400) == "请求体不是有效的 JSON"
    response = api.client.post("/api/auth/login", data="[1, 2]", content_type="application/json")
    assert error(response, 400) == "请求体必须是一个 JSON 对象"


# ---- 登录 ----

def test_login_me_logout(api):
    assert error(api.get("/api/auth/me"), 401) == "请先登录"

    user = api.login("admin", "admin123")
    assert user == {"user_id": 1, "account": "admin", "real_name": "系统管理员", "role": "管理员"}
    assert data(api.get("/api/auth/me")) == user

    assert data(api.post("/api/auth/logout")) is None
    error(api.get("/api/auth/me"), 401)
    assert data(api.post("/api/auth/logout")) is None  # 未登录时退出也成功


def test_login_failures(api):
    assert error(api.post("/api/auth/login", {"account": "admin", "password": "wrong"}), 401) == "账号或密码不正确"
    assert error(api.post("/api/auth/login", {"account": "nobody", "password": "admin123"}), 401) == "账号或密码不正确"
    assert error(api.post("/api/auth/login", {"account": "admin"}), 400) == "缺少 password"
    error(api.get("/api/auth/me"), 401)


@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "/api/room-types"),
        ("GET", "/api/rooms"),
        ("GET", "/api/rooms/occupancy"),
        ("GET", "/api/guests"),
        ("GET", "/api/users"),
        ("GET", "/api/availability"),
        ("GET", "/api/reservations"),
        ("GET", "/api/stays"),
        ("GET", "/api/stays/1/bill"),
        ("GET", "/api/reports/revenue"),
        ("GET", "/api/sandbox"),
        ("POST", "/api/stays"),
        ("POST", "/api/auth/password"),
        ("DELETE", "/api/sandbox"),
    ],
)
def test_everything_else_requires_login(api, method, path):
    assert error(api.call(method, path), 401) == "请先登录"


@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "/api/users"),
        ("POST", "/api/users"),
        ("DELETE", "/api/users/3"),
        ("POST", "/api/room-types"),
        ("PUT", "/api/room-types/1"),
        ("POST", "/api/rooms"),
        ("DELETE", "/api/rooms/301"),
        ("DELETE", "/api/guests/7"),
        ("GET", "/api/reports/revenue"),
        ("GET", "/api/reports/in-house-estimate"),
        ("POST", "/api/sandbox"),
        ("POST", "/api/sandbox/advance"),
        ("DELETE", "/api/sandbox"),
    ],
)
def test_admin_only_endpoints_reject_front_desk(api, method, path):
    api.login("front01", "123456")
    assert error(api.call(method, path), 403) == "只有管理员可以进行这个操作"


# ---- 读取接口 ----

def test_room_types(api):
    api.login("front01", "123456")
    types = data(api.get("/api/room-types"))
    assert types[0] == {
        "type_id": 1,
        "type_name": "标准间",
        "bed_count": 2,
        "max_guests": 2,
        "price": 288,
        "description": "两张1.2米单人床",
        "room_count": 3,
    }
    assert [t["type_id"] for t in types] == [1, 2, 3, 4]


def test_rooms_and_occupancy(api):
    api.login("front01", "123456")
    rooms = {r["room_no"]: r for r in data(api.get("/api/rooms"))}
    assert len(rooms) == 10
    assert rooms["302"] == {
        "room_no": "302",
        "floor_no": 3,
        "type_id": 1,
        "type_name": "标准间",
        "price": 288,
        "room_status": "已入住",
        "note": None,
        "stay_id": 1,
        "guest_name": "张三",
        "expect_leave": days(1),
    }
    assert (rooms["301"]["room_status"], rooms["301"]["stay_id"], rooms["301"]["guest_name"]) == ("空闲", None, None)

    assert data(api.get("/api/rooms/occupancy")) == {
        "total": 10,
        "occupied": 4,
        "vacant": 4,
        "dirty": 1,
        "maintenance": 1,
        "occupancy_rate": 40,
    }


def test_guests_and_keyword(api):
    api.login("front01", "123456")
    assert len(data(api.get("/api/guests"))) == 8
    found = data(api.get("/api/guests", {"keyword": "Smith"}))
    assert found == [
        {
            "guest_id": 8,
            "guest_name": "John Smith",
            "gender": "男",
            "phone": "13900000008",
            "id_card": None,
            "member_level": "普通",
        }
    ]


def test_users_never_include_password(api):
    api.login()
    users = data(api.get("/api/users"))
    assert [u["account"] for u in users] == ["admin", "front01", "front02"]
    assert all(set(u) == {"user_id", "account", "real_name", "role"} for u in users)


def test_availability(api):
    api.login("front01", "123456")
    rows = data(api.get("/api/availability", {"arrive_date": days(0), "leave_date": days(1)}))
    assert [set(r) for r in rows] == [{"type_id", "type_name", "price", "remaining"}] * 4
    # 标准间 3 间：302 在住，预订 1 订了 2 间，今晚已经没有可卖的
    assert rows[0]["remaining"] == 0

    nights = data(api.get("/api/availability/1/nightly", {"arrive_date": days(0), "leave_date": days(2)}))
    assert nights[0] == {"night": days(0), "sellable": 3, "reserved": 2, "occupied": 1, "remaining": 0}
    assert [n["night"] for n in nights] == [days(0), days(1)]

    error(api.get("/api/availability/99/nightly", {"arrive_date": days(0), "leave_date": days(2)}), 404)


def test_bad_dates_are_400(api):
    api.login("front01", "123456")
    assert error(api.get("/api/availability", {"leave_date": days(1)}), 400) == "缺少 arrive_date"
    message = error(api.get("/api/availability", {"arrive_date": "2026/11/16", "leave_date": days(1)}), 400)
    assert message == "arrive_date 应为 YYYY-MM-DD 格式的日期"
    # 格式对了但不合规则：由领域层拒绝
    assert error(api.get("/api/availability", {"arrive_date": days(1), "leave_date": days(1)}), 400)


def test_reservations_and_status_filter(api):
    api.login("front01", "123456")
    everything = data(api.get("/api/reservations"))
    assert [r["res_id"] for r in everything] == [4, 1, 2, 3]  # 按抵店日
    assert everything[1] == {
        "res_id": 1,
        "guest_id": 3,
        "guest_name": "王五",
        "phone": "13800000003",
        "type_id": 1,
        "type_name": "标准间",
        "price": 288,
        "arrive_date": days(0),
        "leave_date": days(2),
        "room_count": 2,
        "opened_count": 0,
        "status": "已预订",
    }
    assert [r["res_id"] for r in data(api.get("/api/reservations", {"status": "已取消"}))] == [4]
    assert "只能是" in error(api.get("/api/reservations", {"status": "不存在的状态"}), 400)


def test_stays_list_detail_and_bill(api):
    api.login("front01", "123456")
    stays = data(api.get("/api/stays"))
    assert len(stays) == 5
    assert [s["stay_id"] for s in data(api.get("/api/stays", {"status": "已退房"}))] == [5]

    detail = data(api.get("/api/stays/1"))
    assert detail["charges"] == [
        {"charge_id": 2, "item_name": "迷你吧-矿泉水", "amount": 5, "charge_time": days(-2) + " 21:30:00"},
        {"charge_id": 1, "item_name": "洗衣服务", "amount": 30, "charge_time": days(-1) + " 10:05:00"},
    ]
    del detail["charges"]
    assert detail == next(s for s in stays if s["stay_id"] == 1)
    assert detail == {
        "stay_id": 1,
        "guest_id": 1,
        "guest_name": "张三",
        "phone": "13800000001",
        "member_level": "金卡",
        "room_no": "302",
        "type_id": 1,
        "type_name": "标准间",
        "room_price": 288,
        "res_id": None,
        "operator_id": 2,
        "operator_name": "前台小王",
        "checkin_time": days(-2) + " 14:20:00",
        "expect_leave": days(1),
        "actual_leave": None,
        "deposit": 500,
        "charges_total": 35,
        "status": "在住",
    }

    # 前天入住，现在退房是 2 晚
    assert data(api.get("/api/stays/1/bill")) == {
        "nights": 2,
        "room_price": 288,
        "room_fee": 576,
        "charges": 35,
        "total": 611,
        "deposit": 500,
        "refund": 0,
        "amount_due": 111,
    }
    assert error(api.get("/api/stays/999"), 404) == "入住单 999 不存在"


def test_revenue_report(api):
    api.login()
    report = data(api.get("/api/reports/revenue", {"from": days(-2), "to": days(0)}))
    assert (report["from"], report["to"]) == (days(-2), days(0))
    # 只有入住单 5 已退房（大床房 503）：2 晚 × 358 + 消费 145
    assert report["summary"] == {"stay_count": 1, "nights": 2, "room_fee": 716, "charges": 145, "total": 861}
    assert [d["date"] for d in report["by_day"]] == [days(-2), days(-1), days(0)]
    assert report["by_day"][1] == {"date": days(-1), "room_fee": 716, "charges": 145, "total": 861}
    assert report["by_day"][0]["total"] == 0
    assert len(report["by_type"]) == 4
    assert [t["total"] for t in report["by_type"]] == [0, 861, 0, 0]
    item = report["items"][0]
    assert (item["stay_id"], item["room_no"], item["total"]) == (5, "503", 861)
    assert MOMENT.fullmatch(item["checkout_time"])

    assert error(api.get("/api/reports/revenue", {"from": days(0), "to": days(-1)}), 400)
    assert error(api.get("/api/reports/revenue", {"from": days(0)}), 400) == "缺少 to"


def test_in_house_estimate(api):
    api.login()
    estimate = data(api.get("/api/reports/in-house-estimate"))
    assert set(estimate) == {"stay_count", "room_fee", "charges", "total"}
    assert estimate["stay_count"] == 4
    assert estimate["total"] == estimate["room_fee"] + estimate["charges"]


# ---- 金额 ----

@pytest.mark.parametrize(
    "amount, text",
    [("288.00", "288"), ("288.50", "288.5"), ("0.10", "0.1"), ("0.07", "0.07"), ("1234567.89", "1234567.89"), ("0.00", "0")],
)
def test_money_becomes_a_number_without_float_noise(amount, text):
    assert json.dumps(to.number(Decimal(amount))) == text
