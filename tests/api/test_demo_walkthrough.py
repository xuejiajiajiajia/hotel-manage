"""把 docs/demo.md 的演示脚本从头到尾走一遍。

演示指引里写的每一步、每一个数字都在这里核对过。改了演练数据或计费规则之后，
这个测试不过，就说明演示指引也要跟着改。

全程在推演库里做，和演示时一样；用到的日期都相对“今天”。
"""

from __future__ import annotations

from conftest import data, days, error

DAY = 86400
STANDARD, KING, TWIN, SUITE = 1, 2, 3, 4


def rooms(api) -> dict[str, dict]:
    return {r["room_no"]: r for r in data(api.get("/api/rooms"))}


def remaining(api, arrive: int, leave: int) -> dict[int, int]:
    rows = data(api.get("/api/availability", {"arrive_date": days(arrive), "leave_date": days(leave)}))
    return {r["type_id"]: r["remaining"] for r in rows}


def bill_of(api, stay_id: int) -> tuple:
    b = data(api.get(f"/api/stays/{stay_id}/bill"))
    return b["nights"], b["room_fee"], b["charges"], b["total"], b["deposit"], b["refund"], b["amount_due"]


def test_demo_walkthrough(admin):
    api = admin

    # ---------- 一、先看一眼 ----------
    assert data(api.get("/api/rooms/occupancy")) == {
        "total": 10, "occupied": 4, "vacant": 4, "dirty": 1, "maintenance": 1, "occupancy_rate": 40,
    }
    assert remaining(api, 0, 1) == {STANDARD: 0, KING: 2, TWIN: 0, SUITE: 1}  # 只看今晚
    assert remaining(api, 0, 7) == remaining(api, 0, 1)  # 页面默认查 7 晚，最紧张的一晚恰好也是这些数
    assert bill_of(api, 1) == (2, 576, 35, 611, 500, 0, 111)  # 张三，302
    assert data(api.get("/api/reports/revenue", {"from": days(-7), "to": days(0)}))["summary"]["total"] == 861

    # ---------- 二、第一天 ----------
    # 1. 301 空着，但给散客开不了：标准间今晚被王五的预订留着
    message = error(api.post("/api/stays", {"guest_id": 6, "room_no": "301", "expect_leave": days(1), "deposit": 300}), 409)
    assert message == f"该房型 {days(0)} 当晚只剩 0 间没被订走，不能住到 {days(1)}"
    assert rooms(api)["301"]["room_status"] == "空闲"

    # 2. 预订客人入住：王五订了 2 间标准间，一次开 301、303，第二间登记给吴九
    result = data(
        api.post("/api/reservations/1/check-in", {"room_nos": ["301", "303"], "guest_ids": [3, 7], "deposit": 300}),
        201,
    )
    wang_a, wang_b = result["stay_ids"]
    assert result["released"] == 0
    assert [rooms(api)[no]["room_status"] for no in ("301", "303")] == ["已入住", "已入住"]

    # 3. 房量不够的预订被拒，并指出是哪一晚
    message = error(
        api.post("/api/reservations", {"guest_id": 6, "type_id": KING, "arrive_date": days(2), "leave_date": days(3), "room_count": 3}),
        409,
    )
    assert message == f"该房型 {days(2)} 当晚只剩 2 间，不够 3 间"

    # 4. 散客开房、记消费、撤销记错的一笔
    zhou = data(api.post("/api/stays", {"guest_id": 6, "room_no": "502", "expect_leave": days(1), "deposit": 500}), 201)["stay_id"]
    data(api.post(f"/api/stays/{zhou}/charges", {"item_name": "餐厅晚餐", "amount": 128.5}), 201)
    wrong = data(api.post(f"/api/stays/{zhou}/charges", {"item_name": "记错了", "amount": 999}), 201)["charge_id"]
    data(api.delete(f"/api/stays/{zhou}/charges/{wrong}"))
    assert bill_of(api, zhou) == (1, 358, 128.5, 486.5, 500, 13.5, 0)

    # 5. 今天该走的李四（304）退房，然后打扫
    assert bill_of(api, 2) == (1, 328, 88, 416, 300, 0, 116)
    data(api.post("/api/stays/2/check-out"))
    assert rooms(api)["304"]["room_status"] == "待清扫"
    data(api.post("/api/rooms/304/clean"))

    # 6. 超期没走的孙七（501）：补押金，续住到后天
    assert bill_of(api, 3) == (4, 1432, 245, 1677, 800, 0, 877)
    data(api.post("/api/stays/3/deposit", {"amount": 500}))
    data(api.put("/api/stays/3/expect-leave", {"expect_leave": days(2)}))
    assert bill_of(api, 3) == (4, 1432, 245, 1677, 1300, 0, 377)

    # 7. 新客人订明天的双床房；之后这几晚双床房已满（界面上显示“已满”，选不了）
    chen = data(api.post("/api/guests", {"guest_name": "陈十一", "gender": "女", "phone": "13700000011"}), 201)["guest_id"]
    booking = {"guest_id": chen, "type_id": TWIN, "arrive_date": days(1), "leave_date": days(3)}
    chen_res = data(api.post("/api/reservations", booking), 201)["res_id"]
    assert remaining(api, 1, 3)[TWIN] == 0
    assert error(api.post("/api/reservations", {**booking, "guest_id": 8}), 409) == f"该房型 {days(1)} 当晚只剩 0 间，不够 1 间"

    # 8. 305 修好了，双床房多出一间可卖
    data(api.post("/api/rooms/305/maintenance/finish"))
    assert remaining(api, 1, 3)[TWIN] == 1

    # ---------- 三、拨到第二天 ----------
    data(api.post("/api/sandbox/advance", {"seconds": DAY}))
    assert data(api.get("/api/clock"))["today"] == days(1)
    assert rooms(api)["302"]["expect_leave"] == rooms(api)["502"]["expect_leave"] == days(1)  # 张三、周八今天离店

    # 9. 周八退房：押金有余，应退
    assert bill_of(api, zhou) == (1, 358, 128.5, 486.5, 500, 13.5, 0)
    data(api.post(f"/api/stays/{zhou}/check-out"))
    data(api.post("/api/rooms/502/clean"))

    # 10. 陈十一今天到店，办理入住
    chen_stay = data(api.post(f"/api/reservations/{chen_res}/check-in", {"room_nos": ["304"], "deposit": 300}), 201)["stay_ids"][0]

    # 11. 标准间调价 288 → 318：张三的账单仍按开房时的 288 算
    data(api.put("/api/room-types/1", {"type_name": "标准间", "bed_count": 2, "max_guests": 2, "price": 318, "description": "两张1.2米单人床"}))
    assert data(api.get("/api/room-types"))[0]["price"] == 318
    assert bill_of(api, 1) == (3, 864, 35, 899, 500, 0, 399)
    assert data(api.get("/api/stays/1"))["room_price"] == 288
    data(api.post("/api/stays/1/check-out"))

    # ---------- 四、拨到第三天 ----------
    data(api.post("/api/sandbox/advance", {"seconds": DAY}))
    assert data(api.get("/api/clock"))["today"] == days(2)

    # 12. 王五的两间今天离店：各住 2 晚
    for stay_id in (wang_a, wang_b):
        assert bill_of(api, stay_id) == (2, 576, 0, 576, 300, 0, 276)
        data(api.post(f"/api/stays/{stay_id}/check-out"))

    # 13. 孙七退房：从四天前住到今天，共 6 晚
    assert bill_of(api, 3) == (6, 2148, 245, 2393, 1300, 0, 1093)
    data(api.post("/api/stays/3/check-out"))

    # 14. 赵六今天该到却没来：标记未到，留的房放出来；孙七九天后的预订取消
    assert remaining(api, 2, 3)[KING] == 2
    data(api.post("/api/reservations/2/no-show"))
    assert remaining(api, 2, 3)[KING] == 3
    data(api.post("/api/reservations/3/cancel"))

    # 15. 营收报表
    report = data(api.get("/api/reports/revenue", {"from": days(-1), "to": days(2)}))
    assert [(d["date"], d["total"]) for d in report["by_day"]] == [
        (days(-1), 861), (days(0), 416), (days(1), 1385.5), (days(2), 3545),
    ]
    assert report["summary"] == {"stay_count": 7, "nights": 17, "room_fee": 5566, "charges": 641.5, "total": 6207.5}
    assert [(t["type_name"], t["stay_count"], t["total"]) for t in report["by_type"]] == [
        ("标准间", 3, 2051), ("大床房", 3, 3740.5), ("双床房", 1, 416), ("豪华套房", 0, 0),
    ]
    estimate = data(api.get("/api/reports/in-house-estimate"))
    assert (estimate["stay_count"], estimate["total"]) == (2, 5 * 688 + 168 + 328)  # John Smith 5 晚、陈十一 1 晚

    # ---------- 五、管理员的维护操作和它们的限制 ----------
    assert error(api.delete("/api/users/1"), 409) == "不能删除当前登录的账号"
    assert error(api.put("/api/users/1", {"real_name": "系统管理员", "role": "前台"}), 409) == "至少要保留一个管理员"
    assert error(api.delete("/api/users/2"), 409)  # 前台小王办理过入住单
    new_user = data(api.post("/api/users", {"account": "front03", "password": "123456", "real_name": "前台小陈", "role": "前台"}), 201)["user_id"]
    data(api.post(f"/api/users/{new_user}/password", {"password": "654321"}))
    data(api.delete(f"/api/users/{new_user}"))

    assert error(api.delete("/api/guests/1"), 409)  # 张三有入住记录
    assert error(api.delete("/api/rooms/302"), 409)  # 302 有入住记录
    assert error(api.delete("/api/room-types/1"), 409)  # 标准间还有客房
    data(api.post("/api/rooms", {"room_no": "306", "floor_no": 3, "type_id": STANDARD}), 201)
    data(api.delete("/api/rooms/306"))

    # ---------- 六、前台的视角 ----------
    api.login("front01", "123456")
    assert error(api.get("/api/reports/revenue", {"from": days(0), "to": days(2)}), 403)
    assert error(api.post("/api/sandbox/advance", {"seconds": DAY}), 403)
    data(api.post("/api/rooms/301/clean"))  # 前台可以做房态操作

    # ---------- 七、真实数据没有被碰过 ----------
    assert data(api.get("/api/rooms/occupancy", mode=None))["occupied"] == 4
    assert data(api.get("/api/clock", mode=None))["today"] == days(0)
    assert chen_stay and len(data(api.get("/api/guests", mode=None))) == 8
