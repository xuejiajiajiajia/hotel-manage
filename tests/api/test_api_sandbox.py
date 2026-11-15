"""X-Mode 与推演的四个接口。"""

from __future__ import annotations

from datetime import datetime, timedelta

from conftest import TODAY, data, days, error


def test_sim_request_without_a_sandbox(api, sandbox):
    api.login()
    for response in (api.get("/api/rooms", mode="sim"), api.get("/api/clock", mode="sim")):
        assert error(response, 409) == "推演尚未开始"
        assert response.get_json()["code"] == "SANDBOX_NOT_FOUND"
        assert response.headers["X-Now"][:10] == TODAY.isoformat()  # 给的是真实时间

    # 退出登录不受影响
    assert data(api.post("/api/auth/logout", mode="sim")) is None
    error(api.get("/api/auth/me"), 401)


def test_sandbox_lifecycle(api, sandbox):
    api.login()
    empty = {"exists": False, "created_at": None, "now": None, "offset_seconds": None}
    assert data(api.get("/api/sandbox")) == empty
    assert data(api.get("/api/sandbox", mode="sim")) == empty  # 带着 X-Mode 查询也正常

    response = api.post("/api/sandbox/advance", {"seconds": 60})
    assert error(response, 409) and response.get_json()["code"] == "SANDBOX_NOT_FOUND"

    state = data(api.post("/api/sandbox"), 201)
    assert (state["exists"], state["offset_seconds"]) == (True, 0)
    assert state["created_at"][:10] == TODAY.isoformat()
    assert data(api.get("/api/sandbox")) == {**state, "now": data(api.get("/api/sandbox"))["now"]}

    assert error(api.post("/api/sandbox/advance", {"seconds": 0}), 400)
    assert error(api.post("/api/sandbox/advance", {"seconds": -5}), 400)
    assert error(api.post("/api/sandbox/advance", {"seconds": "abc"}), 400)
    assert error(api.post("/api/sandbox/advance", {}), 400) == "缺少 seconds"

    # 拨两天：推演模式的请求，X-Now 立刻是新的推演时间
    response = api.post("/api/sandbox/advance", {"seconds": 172800}, mode="sim")
    advanced = data(response)
    assert advanced["offset_seconds"] == 172800
    assert response.headers["X-Now"] == advanced["now"]
    assert advanced["now"][:10] == days(2)

    # 没带 X-Mode 的请求，X-Now 是真实时间
    assert api.post("/api/sandbox/advance", {"seconds": 1}).headers["X-Now"][:10] == TODAY.isoformat()

    clock = data(api.get("/api/clock", mode="sim"))
    assert (clock["mode"], clock["today"]) == ("sim", days(2))
    assert data(api.get("/api/clock"))["today"] == TODAY.isoformat()

    # 丢弃：之后是真实时间；再丢弃一次也成功
    response = api.delete("/api/sandbox", mode="sim")
    assert data(response) is None
    assert response.headers["X-Now"][:10] == TODAY.isoformat()
    assert data(api.delete("/api/sandbox")) is None
    assert data(api.get("/api/sandbox")) == empty
    error(api.get("/api/rooms", mode="sim"), 409)


def test_recreating_starts_over_from_the_real_data(api, sandbox):
    api.login()
    data(api.post("/api/sandbox"), 201)
    data(api.post("/api/sandbox/advance", {"seconds": 3600}))
    data(api.post("/api/rooms/303/clean", mode="sim"))

    assert data(api.post("/api/sandbox"), 201)["offset_seconds"] == 0
    rooms = {r["room_no"]: r["room_status"] for r in data(api.get("/api/rooms", mode="sim"))}
    assert rooms["303"] == "待清扫"


def test_what_happens_in_the_sandbox_stays_there(admin):
    data(admin.post("/api/rooms/303/clean"))
    data(admin.post("/api/guests", {"guest_name": "只在推演里", "gender": "男", "phone": "13600000000"}), 201)

    in_sim = {r["room_no"]: r["room_status"] for r in data(admin.get("/api/rooms"))}
    in_real = {r["room_no"]: r["room_status"] for r in data(admin.get("/api/rooms", mode=None))}
    assert (in_sim["303"], in_real["303"]) == ("空闲", "待清扫")
    assert len(data(admin.get("/api/guests", mode=None))) == 8


def test_time_travel_changes_the_bill(admin):
    before = data(admin.get("/api/stays/1/bill"))
    data(admin.post("/api/sandbox/advance", {"seconds": 3 * 86400}))
    after = data(admin.get("/api/stays/1/bill"))
    assert after["nights"] == before["nights"] + 3
    assert after["room_fee"] == before["room_fee"] + 3 * 288
    assert data(admin.get("/api/stays/1/bill", mode=None)) == before  # 真实库的账单没变

    # 推演里的入住时间用的是推演时间
    data(admin.post("/api/rooms/303/clean"))
    data(admin.post("/api/reservations/1/cancel"))
    response = admin.post("/api/stays", {"guest_id": 7, "room_no": "303", "expect_leave": days(4)})
    stay = data(admin.get(f"/api/stays/{data(response, 201)['stay_id']}"))
    assert stay["checkin_time"] == response.headers["X-Now"].replace("T", " ")
    assert stay["checkin_time"][:10] == days(3)


def test_x_now_tracks_the_sandbox_clock(admin):
    data(admin.post("/api/sandbox/advance", {"seconds": 86400}))
    sim_now = datetime.fromisoformat(admin.get("/api/rooms").headers["X-Now"])
    real_now = datetime.fromisoformat(admin.get("/api/rooms", mode=None).headers["X-Now"])
    assert timedelta(hours=23, minutes=59) < sim_now - real_now < timedelta(hours=24, minutes=1)


def test_session_is_shared_but_the_user_is_looked_up_per_mode(admin):
    # 只在推演里存在的操作员
    body = {"account": "simonly", "password": "secret1", "real_name": "推演专用", "role": "管理员"}
    data(admin.post("/api/users", body), 201)
    admin.login("simonly", "secret1")
    assert data(admin.get("/api/auth/me"))["account"] == "simonly"

    # 同一个 session 到了正常模式：真实库里没有这个人
    assert error(admin.get("/api/auth/me", mode=None), 401) == "登录已失效，请重新登录"
    # 推演管理的接口按真实库判断身份
    error(admin.post("/api/sandbox/advance", {"seconds": 60}), 401)
    # 这个账号在正常模式下登录不了
    error(admin.post("/api/auth/login", {"account": "simonly", "password": "secret1"}, mode=None), 401)


def test_sandbox_admin_rights_come_from_the_real_database(admin):
    # 在推演里把 front01 提成管理员，再用它登录
    data(admin.put("/api/users/2", {"real_name": "前台小王", "role": "管理员"}))
    admin.login("front01", "123456")
    assert data(admin.get("/api/users"))  # 推演里它是管理员
    error(admin.post("/api/sandbox/advance", {"seconds": 60}), 403)  # 但推演库归真实库里的管理员管
    assert data(admin.get("/api/sandbox"))["exists"] is True
