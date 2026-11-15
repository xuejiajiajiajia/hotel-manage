"""密码哈希。除最后一组外都不需要数据库。"""

import pytest

from domain.user import User, check_password_strength
from domain.values import Role
from infrastructure.security import WerkzeugPasswordHasher

hasher = WerkzeugPasswordHasher()


def test_hash_is_not_the_password():
    hashed = hasher.hash("admin123")
    assert "admin123" not in hashed
    assert hashed.startswith("scrypt:")


def test_same_password_hashes_differently_each_time():
    # 盐是随机的：两次结果不同，但都能通过比对
    first, second = hasher.hash("admin123"), hasher.hash("admin123")
    assert first != second
    assert hasher.verify("admin123", first) and hasher.verify("admin123", second)


def test_verify_accepts_the_right_password_only():
    hashed = hasher.hash("admin123")
    assert hasher.verify("admin123", hashed)
    for wrong in ("admin124", "ADMIN123", "admin123 ", " admin123", "admin12"):
        assert not hasher.verify(wrong, hashed), wrong


def test_hash_fits_the_password_column():
    # sys_user.password 是 VARCHAR(255)
    for password in ("123456", "x" * 128, "密码也可以是中文😀"):
        assert len(hasher.hash(password)) <= 255


def test_non_ascii_passwords_work():
    hashed = hasher.hash("密码也可以是中文😀")
    assert hasher.verify("密码也可以是中文😀", hashed)
    assert not hasher.verify("密码也可以是中文", hashed)


@pytest.mark.parametrize(
    "stored",
    [
        "",  # 空
        None,
        "admin123",  # 库里存的是明文（旧数据）
        "scrypt:32768:8:1$onlysalt",  # 缺一段
        "unknown$salt$hash",  # 不认识的算法
        "scrypt:abc$salt$hash",  # 参数不对
        "pbkdf2:sha256:notanumber$salt$hash",
    ],
)
def test_malformed_stored_hash_is_a_failed_check_not_an_error(stored):
    assert hasher.verify("admin123", stored) is False


def test_plaintext_in_the_database_never_matches_itself():
    # 即使库里误存了明文，用同样的明文也登不上
    assert not hasher.verify("admin123", "admin123")


@pytest.mark.parametrize("password", ["", None])
def test_empty_password_never_matches(password):
    assert hasher.verify(password, hasher.hash("admin123")) is False


def test_works_with_the_domain_user():
    """和领域层配合：先查强度，再算哈希，交给 User 保存。"""
    check_password_strength("newpass1")
    user = User("front09", hasher.hash("oldpass1"), "前台小赵", Role.FRONT_DESK)
    assert hasher.verify("oldpass1", user.password_hash)

    user.change_password(hasher.hash("newpass1"))
    assert hasher.verify("newpass1", user.password_hash)
    assert not hasher.verify("oldpass1", user.password_hash)


# ---- 默认账号（需要数据库）----

@pytest.mark.parametrize(
    "account,password",
    [("admin", "admin123"), ("front01", "123456"), ("front02", "123456")],
)
def test_default_accounts_can_log_in_with_documented_passwords(db, account, password):
    """sql/default_data.sql 里存的哈希，要和 README 里写的明文对得上。"""
    stored = db.query_one("SELECT password FROM sys_user WHERE account = %s", (account,))["password"]
    assert stored != password  # 库里不是明文
    assert hasher.verify(password, stored)
    assert not hasher.verify(password + "x", stored)


def test_a_new_hash_round_trips_through_the_database(db):
    """哈希写进库再读出来，没有被截断或改变编码。"""
    hashed = hasher.hash("密码也可以是中文😀")
    with pytest.raises(RuntimeError), db.transaction():
        db.execute("UPDATE sys_user SET password = %s WHERE account = 'front02'", (hashed,))
        stored = db.query_one("SELECT password FROM sys_user WHERE account = 'front02'")["password"]
        assert stored == hashed
        assert hasher.verify("密码也可以是中文😀", stored)
        raise RuntimeError("回滚，不改动测试库")
