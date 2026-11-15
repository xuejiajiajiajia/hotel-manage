"""操作员的存取：sys_user 表。password 列存的是哈希串。"""

from __future__ import annotations

from domain.errors import NotFound
from domain.user import User
from domain.values import Role

from ..db import Database

_COLUMNS = "user_id, account, password, real_name, role"


def _to_user(row: dict) -> User:
    return User(
        account=row["account"],
        password_hash=row["password"],
        real_name=row["real_name"],
        role=row["role"],
        user_id=row["user_id"],
    )


class MySQLUserRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, user_id: int) -> User | None:
        row = self._db.query_one(f"SELECT {_COLUMNS} FROM sys_user WHERE user_id = %s", (user_id,))
        return _to_user(row) if row else None

    def find_by_account(self, account: str) -> User | None:
        row = self._db.query_one(f"SELECT {_COLUMNS} FROM sys_user WHERE account = %s", (account,))
        return _to_user(row) if row else None

    def count_admins(self) -> int:
        row = self._db.query_one("SELECT COUNT(*) AS n FROM sys_user WHERE role = %s", (Role.ADMIN.value,))
        return row["n"]

    def add(self, user: User) -> int:
        user.user_id = self._db.insert(
            "INSERT INTO sys_user (account, password, real_name, role) VALUES (%s, %s, %s, %s)",
            (user.account, user.password_hash, user.real_name, user.role.value),
        )
        return user.user_id

    def save(self, user: User) -> None:
        # 账号创建后不能改，所以不更新 account
        matched = self._db.execute(
            "UPDATE sys_user SET password = %s, real_name = %s, role = %s WHERE user_id = %s",
            (user.password_hash, user.real_name, user.role.value, user.user_id),
        )
        if not matched:
            raise NotFound(f"操作员 {user.user_id} 不存在")

    def remove(self, user_id: int) -> None:
        if not self._db.execute("DELETE FROM sys_user WHERE user_id = %s", (user_id,)):
            raise NotFound(f"操作员 {user_id} 不存在")
