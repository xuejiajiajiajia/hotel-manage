"""会改数据的接口。全部在推演库里做，推演库每个测试结束时丢弃。"""

from __future__ import annotations

from conftest import data, days, error

STANDARD, KING = 1, 2


def room(api, room_no: str) -> dict:
    return next(r for r in data(api.get("/api/rooms")) if r["room_no"] == room_no)


def reservation(api, res_id: int) -> dict:
    return next(r for r in data(api.get("/api/reservations")) if r["res_id"] == res_id)


# ---- 房型、客房 ----

def test_room_type_crud(admin):
    body = {"type_name": "家庭房", "bed_count": 3, "max_guests": 4, "price": 428.5}
    type_id = data(admin.post("/api/room-types", body), 201)["type_id"]
    created = next(t for t in data(admin.get("/api/room-types")) if t["type_id"] == type_id)
    assert (created["price"], created["description"], created["room_count"]) == (428.5, None, 0)

    assert error(admin.post("/api/room-types", body), 409)  # 名称重复
    assert error(admin.post("/api/room-types", {**body, "type_name": "亲子房", "price": -1}), 400)
    assert error(admin.post("/api/room-types", {"type_name": "亲子房"}), 400) == "缺少 bed_count"

    data(admin.put(f"/api/room-types/{type_id}", {**body, "price": "399.99", "description": "三张床"}))
    updated = next(t for t in data(admin.get("/api/room-types")) if t["type_id"] == type_id)
    assert (updated["price"], updated["description"]) == (399.99, "三张床")

    assert data(admin.delete(f"/api/room-types/{type_id}")) is None
    assert error(admin.delete(f"/api/room-types/{STANDARD}"), 409)  # 还有客房在用
    assert error(admin.put("/api/room-types/999", body), 404)


def test_room_crud(admin):
    assert data(admin.post("/api/rooms", {"room_no": "601", "floor_no": 6, "type_id": KING}), 201) is None
    assert room(admin, "601")["room_status"] == "空闲"
    assert error(admin.post("/api/rooms", {"room_no": "601", "floor_no": 6, "type_id": KING}), 409)
    assert error(admin.post("/api/rooms", {"room_no": "602", "floor_no": 6, "type_id": 99}), 404)

    data(admin.put("/api/rooms/601", {"floor_no": 6, "type_id": STANDARD, "note": "靠电梯"}))
    assert (room(admin, "601")["type_id"], room(admin, "601")["note"]) == (STANDARD, "靠电梯")

    assert error(admin.put("/api/rooms/302", {"floor_no": 3, "type_id": KING}), 409)  # 有客人在住不能换房型
    assert error(admin.delete("/api/rooms/302"), 409)
    assert data(admin.delete("/api/rooms/601")) is None
    assert error(admin.delete("/api/rooms/601"), 404)


def test_front_desk_can_change_room_status(front):
    data(front.post("/api/rooms/303/clean"))
    assert room(front, "303")["room_status"] == "空闲"
    assert error(front.post("/api/rooms/303/clean"), 409)  # 已经不是待清扫

    data(front.post("/api/rooms/303/maintenance", {"note": "水龙头漏水"}))
    assert (room(front, "303")["room_status"], room(front, "303")["note"]) == ("维修", "水龙头漏水")
    data(front.post("/api/rooms/303/maintenance/finish"))
    assert room(front, "303")["room_status"] == "空闲"

    assert error(front.post("/api/rooms/302/maintenance"), 409)  # 有人住着
    assert error(front.post("/api/rooms/999/clean"), 404) == "房间 999 不存在"


# ---- 客人 ----

def test_guest_crud(front):
    body = {"guest_name": "郑十", "gender": "女", "phone": "13700000010"}
    guest_id = data(front.post("/api/guests", body), 201)["guest_id"]
    created = data(front.get("/api/guests", {"keyword": "郑十"}))[0]
    assert (created["id_card"], created["member_level"]) == (None, "普通")

    data(front.put(f"/api/guests/{guest_id}", {**body, "member_level": "银卡", "id_card": "440101200001011234"}))
    assert data(front.get("/api/guests", {"keyword": "郑十"}))[0]["member_level"] == "银卡"

    # 证件号和张三重复
    assert error(front.post("/api/guests", {**body, "id_card": "440101199001011234"}), 409)
    assert error(front.post("/api/guests", {**body, "gender": "未知"}), 400)
    assert error(front.delete(f"/api/guests/{guest_id}"), 403)  # 删除仅管理员

    front.login("admin", "admin123")
    assert data(front.delete(f"/api/guests/{guest_id}")) is None
    assert error(front.delete("/api/guests/1"), 409)  # 有入住记录


# ---- 操作员 ----

def test_user_management(admin):
    body = {"account": "front09", "password": "secret1", "real_name": "前台小赵", "role": "前台"}
    user_id = data(admin.post("/api/users", body), 201)["user_id"]
    assert error(admin.post("/api/users", body), 409)
    assert error(admin.post("/api/users", {**body, "account": "front10", "password": "123"}), 400)

    data(admin.put(f"/api/users/{user_id}", {"real_name": "赵经理", "role": "管理员"}))
    data(admin.post(f"/api/users/{user_id}/password", {"password": "changed1"}))
    assert admin.login("front09", "changed1") == {
        "user_id": user_id,
        "account": "front09",
        "real_name": "赵经理",
        "role": "管理员",
    }

    # 现在登录的是 front09
    assert error(admin.delete(f"/api/users/{user_id}"), 409) == "不能删除当前登录的账号"
    assert error(admin.delete("/api/users/2"), 409)  # front01 办理过入住单
    assert data(admin.delete("/api/users/1")) is None  # 还有别的管理员，可以删
    assert error(admin.put(f"/api/users/{user_id}", {"real_name": "赵经理", "role": "前台"}), 409) == "至少要保留一个管理员"


def test_change_own_password(front):
    assert error(front.post("/api/auth/password", {"old_password": "wrong", "new_password": "abcdef"}), 400) == "原密码不正确"
    assert error(front.post("/api/auth/password", {"old_password": "123456", "new_password": "abc"}), 400)
    assert data(front.post("/api/auth/password", {"old_password": "123456", "new_password": "abcdef"})) is None
    front.post("/api/auth/logout")
    error(front.post("/api/auth/login", {"account": "front01", "password": "123456"}), 401)
    front.login("front01", "abcdef")


def test_role_change_takes_effect_on_the_next_request(admin):
    data(admin.put("/api/users/1", {"real_name": "系统管理员", "role": "管理员"}))
    data(admin.post("/api/users", {"account": "boss", "password": "secret1", "real_name": "老板", "role": "管理员"}), 201)
    data(admin.put("/api/users/1", {"real_name": "系统管理员", "role": "前台"}))  # 把自己降级
    error(admin.get("/api/users"), 403)


# ---- 预订 ----

def test_reservation_lifecycle(front):
    body = {"guest_id": 7, "type_id": KING, "arrive_date": days(5), "leave_date": days(7)}
    res_id = data(front.post("/api/reservations", body), 201)["res_id"]
    created = reservation(front, res_id)
    assert (created["room_count"], created["status"], created["guest_name"]) == (1, "已预订", "吴九")

    # 大床房一共 3 间
    assert "只剩" in error(front.post("/api/reservations", {**body, "room_count": 3}), 409)
    assert error(front.post("/api/reservations", {**body, "guest_id": 999}), 404)
    assert error(front.post("/api/reservations", {**body, "arrive_date": days(-1)}), 400)

    data(front.put(f"/api/reservations/{res_id}", {"arrive_date": days(5), "leave_date": days(8), "room_count": 3}))
    assert (reservation(front, res_id)["leave_date"], reservation(front, res_id)["room_count"]) == (days(8), 3)

    assert error(front.post(f"/api/reservations/{res_id}/no-show"), 409)  # 还没到抵店日
    assert data(front.post(f"/api/reservations/{res_id}/cancel")) is None
    assert reservation(front, res_id)["status"] == "已取消"
    assert error(front.post(f"/api/reservations/{res_id}/cancel"), 409)

    assert data(front.post("/api/reservations/1/no-show")) is None  # 预订 1 今天抵店
    assert reservation(front, 1)["status"] == "未到"


def test_reservation_check_in_opens_several_rooms_at_once(front):
    data(front.post("/api/rooms/303/clean"))  # 标准间现在有 301、303 两间空房
    result = data(
        front.post(
            "/api/reservations/1/check-in",
            {"room_nos": ["301", "303"], "guest_ids": [3, 7], "expect_leave": days(2), "deposit": 300},
        ),
        201,
    )
    assert len(result["stay_ids"]) == 2 and result["released"] == 0
    assert (reservation(front, 1)["status"], reservation(front, 1)["opened_count"]) == ("已入住", 2)

    first, second = (data(front.get(f"/api/stays/{stay_id}")) for stay_id in result["stay_ids"])
    assert (first["room_no"], first["guest_name"], second["room_no"], second["guest_name"]) == ("301", "王五", "303", "吴九")
    assert (first["res_id"], first["deposit"], first["room_price"], first["expect_leave"]) == (1, 300, 288, days(2))
    assert first["operator_name"] == "前台小王"  # 经办人是当前登录的操作员
    assert room(front, "301")["room_status"] == "已入住"


def test_reservation_check_in_with_fewer_rooms_releases_the_rest(front):
    result = data(front.post("/api/reservations/1/check-in", {"room_nos": ["301"]}), 201)
    assert len(result["stay_ids"]) == 1 and result["released"] == 1
    stay = data(front.get(f"/api/stays/{result['stay_ids'][0]}"))
    assert (stay["guest_name"], stay["deposit"], stay["expect_leave"]) == ("王五", 0, days(2))
    assert error(front.post("/api/reservations/1/check-in", {"room_nos": ["303"]}), 409)  # 不能再凭这张预订开房


def test_reservation_check_in_is_all_or_nothing(front):
    # 303 待清扫，不能开：301 也不应该被开出去
    assert error(front.post("/api/reservations/1/check-in", {"room_nos": ["301", "303"]}), 409)
    assert room(front, "301")["room_status"] == "空闲"
    assert reservation(front, 1)["status"] == "已预订"

    assert error(front.post("/api/reservations/1/check-in", {}), 400) == "room_nos 应为字符串数组"
    assert error(front.post("/api/reservations/1/check-in", {"room_nos": []}), 400)
    assert error(front.post("/api/reservations/1/check-in", {"room_nos": ["999"]}), 404)


# ---- 入住单 ----

def test_walk_in_stay_from_open_to_check_out(front):
    body = {"guest_id": 7, "room_no": "502", "expect_leave": days(1), "deposit": 300}
    stay_id = data(front.post("/api/stays", body), 201)["stay_id"]
    assert (room(front, "502")["room_status"], room(front, "502")["stay_id"]) == ("已入住", stay_id)
    assert error(front.post("/api/stays", body), 409)  # 已经住着人

    charge_id = data(front.post(f"/api/stays/{stay_id}/charges", {"item_name": "迷你吧", "amount": 12.35}), 201)["charge_id"]
    wrong = data(front.post(f"/api/stays/{stay_id}/charges", {"item_name": "记错了", "amount": "99"}), 201)["charge_id"]
    assert data(front.delete(f"/api/stays/{stay_id}/charges/{wrong}")) is None
    assert error(front.post(f"/api/stays/{stay_id}/charges", {"item_name": "", "amount": 5}), 400)
    assert error(front.post(f"/api/stays/{stay_id}/charges", {"item_name": "x", "amount": "abc"}), 400)

    assert data(front.post(f"/api/stays/{stay_id}/deposit", {"amount": 100.1})) is None
    assert data(front.put(f"/api/stays/{stay_id}/expect-leave", {"expect_leave": days(2)})) is None
    assert error(front.put(f"/api/stays/{stay_id}/expect-leave", {"expect_leave": "明天"}), 400)

    detail = data(front.get(f"/api/stays/{stay_id}"))
    assert (detail["deposit"], detail["charges_total"], detail["expect_leave"]) == (400.1, 12.35, days(2))
    (charge,) = detail["charges"]  # 记错的那笔已经撤销
    assert (charge["charge_id"], charge["item_name"], charge["amount"]) == (charge_id, "迷你吧", 12.35)
    assert charge["charge_time"][:10] == days(0)
    assert (detail["res_id"], detail["operator_name"], detail["room_price"]) == (None, "前台小王", 358)

    expected = {
        "nights": 1,
        "room_price": 358,
        "room_fee": 358,
        "charges": 12.35,
        "total": 370.35,
        "deposit": 400.1,
        "refund": 29.75,
        "amount_due": 0,
    }
    assert data(front.get(f"/api/stays/{stay_id}/bill")) == expected
    assert data(front.get(f"/api/stays/{stay_id}"))["status"] == "在住"  # 预览不改数据

    assert data(front.post(f"/api/stays/{stay_id}/check-out")) == expected
    after = data(front.get(f"/api/stays/{stay_id}"))
    assert (after["status"], after["actual_leave"][:10]) == ("已退房", days(0))
    assert room(front, "502")["room_status"] == "待清扫"
    assert data(front.get(f"/api/stays/{stay_id}/bill")) == expected  # 已退房：结算时的账单

    # 已退房的入住单不能再改
    assert error(front.post(f"/api/stays/{stay_id}/check-out"), 409)
    assert error(front.post(f"/api/stays/{stay_id}/charges", {"item_name": "x", "amount": 1}), 409)
    assert error(front.post(f"/api/stays/{stay_id}/deposit", {"amount": 1}), 409)


def test_open_room_rejections(front):
    assert error(front.post("/api/stays", {"guest_id": 7, "room_no": "303", "expect_leave": days(1)}), 409)  # 待清扫
    assert error(front.post("/api/stays", {"guest_id": 7, "room_no": "999", "expect_leave": days(1)}), 404)
    assert error(front.post("/api/stays", {"guest_id": 7, "expect_leave": days(1)}), 400) == "缺少 room_no"
    # 301 空着，但标准间今晚被预订 1 订满了
    assert error(front.post("/api/stays", {"guest_id": 7, "room_no": "301", "expect_leave": days(1)}), 409)


def test_check_out_shows_up_in_revenue(admin):
    bill = data(admin.post("/api/stays/2/check-out"))
    report = data(admin.get("/api/reports/revenue", {"from": days(0), "to": days(0)}))
    assert report["summary"]["stay_count"] == 1
    assert report["summary"]["total"] == bill["total"]
    assert data(admin.get("/api/reports/in-house-estimate"))["stay_count"] == 3
