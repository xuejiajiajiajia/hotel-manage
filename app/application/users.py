"""操作员管理。这些操作只有管理员能做，由 api 层把关。

尚未实现的限制（见 docs/architecture.md 的“待定事项”）：不能删除自己、
至少保留一个管理员。目前删除只受数据库外键约束：办理过入住单的操作员删不掉。
"""

from __future__ import annotations

from domain.repositories import PasswordHasher, UnitOfWork, UserRepository
from domain.user import User, check_password_strength
from domain.values import Role

from ._support import require
from .queries import UserInfo, UserQueries


class UserUseCases:
    def __init__(
        self, users: UserRepository, queries: UserQueries, hasher: PasswordHasher, uow: UnitOfWork
    ) -> None:
        self._users = users
        self._queries = queries
        self._hasher = hasher
        self._uow = uow

    def list_all(self) -> list[UserInfo]:
        return self._queries.users()

    def create(self, account: str, password: str, real_name: str, role: Role | str) -> int:
        check_password_strength(password)
        with self._uow:
            return self._users.add(User(account, self._hasher.hash(password), real_name, role))  # type: ignore[arg-type]

    def update(self, user_id: int, real_name: str, role: Role | str) -> None:
        """改姓名和角色。账号创建后不能改。"""
        with self._uow:
            user = self._get(user_id)
            user.update_profile(real_name, role)
            self._users.save(user)

    def reset_password(self, user_id: int, password: str) -> None:
        """管理员替别人重设密码，不需要原密码。"""
        check_password_strength(password)
        with self._uow:
            user = self._get(user_id)
            user.change_password(self._hasher.hash(password))
            self._users.save(user)

    def delete(self, user_id: int) -> None:
        with self._uow:
            self._users.remove(user_id)

    def _get(self, user_id: int) -> User:
        return require(self._users.get(user_id), f"操作员 {user_id} 不存在")
