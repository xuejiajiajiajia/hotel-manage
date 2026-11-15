"""登录、修改密码、操作员管理。"""

import pytest

from application.errors import InvalidCredentials
from domain.errors import AlreadyExists, InUse, NotFound, ValidationError
from domain.values import Role


# ---- 登录 ----

def test_login_with_documented_accounts(app):
    admin = app.auth.login("admin", "admin123")
    assert (admin.user_id, admin.real_name, admin.role) == (1, "系统管理员", Role.ADMIN)
    assert app.auth.login("front01", "123456").role is Role.FRONT_DESK
    assert app.auth.login("  admin  ", "admin123").user_id == 1  # 账号两边的空格不算


@pytest.mark.parametrize(
    "account,password",
    [("admin", "wrong"), ("admin", ""), ("admin", "admin123 "), ("nobody", "admin123"), ("", ""), ("ADMIN1", "admin123")],
)
def test_login_failures_all_look_the_same(app, account, password):
    with pytest.raises(InvalidCredentials) as info:
        app.auth.login(account, password)
    assert info.value.message == "账号或密码不正确"  # 不透露是账号不存在还是密码不对


def test_current_user(app):
    assert app.auth.current_user(2).account == "front01"
    with pytest.raises(NotFound):
        app.auth.current_user(999)


# ---- 修改自己的密码 ----

def test_change_own_password(app):
    app.auth.change_own_password(2, "123456", "newpass1")
    assert app.auth.login("front01", "newpass1").user_id == 2
    with pytest.raises(InvalidCredentials):
        app.auth.login("front01", "123456")
    assert app.auth.login("front02", "123456")  # 别人的密码没动


def test_change_own_password_needs_the_old_one(app):
    with pytest.raises(ValidationError) as info:
        app.auth.change_own_password(2, "not-the-old-one", "newpass1")
    assert info.value.message == "原密码不正确"
    assert app.auth.login("front01", "123456")


def test_change_own_password_rejects_a_weak_one(app):
    with pytest.raises(ValidationError):
        app.auth.change_own_password(2, "123456", "123")
    assert app.auth.login("front01", "123456")


# ---- 操作员管理 ----

def test_list_users_has_no_passwords(app):
    users = app.users.list_all()
    assert [u.account for u in users] == ["admin", "front01", "front02"]
    assert not hasattr(users[0], "password_hash") and not hasattr(users[0], "password")


def test_create_user_can_then_log_in(app):
    user_id = app.users.create("front09", "secret99", "前台小赵", "前台")
    logged_in = app.auth.login("front09", "secret99")
    assert (logged_in.user_id, logged_in.real_name, logged_in.role) == (user_id, "前台小赵", Role.FRONT_DESK)
    assert logged_in.password_hash != "secret99"  # 存的是哈希
    assert "front09" in [u.account for u in app.users.list_all()]


def test_create_user_validation_and_conflicts(app):
    with pytest.raises(ValidationError):
        app.users.create("front09", "123", "前台小赵", "前台")  # 密码太短
    with pytest.raises(ValidationError):
        app.users.create("x", "secret99", "前台小赵", "前台")  # 账号太短
    with pytest.raises(ValidationError):
        app.users.create("front09", "secret99", "前台小赵", "经理")  # 没有这个角色
    with pytest.raises(AlreadyExists) as info:
        app.users.create("admin", "secret99", "另一个管理员", "管理员")
    assert info.value.message == "账号已存在"
    assert len(app.users.list_all()) == 3


def test_update_user_changes_name_and_role_but_not_account(app):
    app.users.update(2, "王经理", "管理员")
    updated = app.auth.login("front01", "123456")  # 账号和密码都没变
    assert (updated.real_name, updated.role) == ("王经理", Role.ADMIN)
    with pytest.raises(NotFound):
        app.users.update(999, "不存在", "前台")


def test_reset_password_without_the_old_one(app):
    app.users.reset_password(3, "brandnew1")
    assert app.auth.login("front02", "brandnew1").user_id == 3
    with pytest.raises(InvalidCredentials):
        app.auth.login("front02", "123456")
    with pytest.raises(ValidationError):
        app.users.reset_password(3, "123")
    with pytest.raises(NotFound):
        app.users.reset_password(999, "brandnew1")


def test_delete_user(app):
    user_id = app.users.create("temp01", "secret99", "临时工", "前台")
    app.users.delete(user_id)
    with pytest.raises(InvalidCredentials):
        app.auth.login("temp01", "secret99")
    with pytest.raises(NotFound):
        app.users.delete(user_id)


def test_user_who_handled_stays_cannot_be_deleted(app):
    with pytest.raises(InUse) as info:
        app.users.delete(2)  # front01 办理过入住单
    assert info.value.message == "这位操作员办理过入住单，不能删除"
    assert app.auth.login("front01", "123456")
