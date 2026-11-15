"""操作员管理。这些操作只有管理员能做，由 api 层把关。

删除和降级有三道限制：
    - 不能删除自己正在用的账号：否则下一个请求就成了未登录；
    - 至少保留一个管理员：删掉或降级最后一个管理员之后，就没人能管理账号了；
    - 办理过入住单的操作员删不掉：由数据库外键保证，历史记录不会指向不存在的人。
"""

from __future__ import annotations

from domain.errors import InvalidState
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
        """改姓名和角色。账号创建后不能改。不能把最后一个管理员改成前台。"""
        with self._uow:
            user = self._get(user_id)
            was_admin = user.is_admin
            user.update_profile(real_name, role)
            if was_admin and not user.is_admin:
                self._ensure_another_admin_remains()
            self._users.save(user)

    def reset_password(self, user_id: int, password: str) -> None:
        """管理员替别人重设密码，不需要原密码。"""
        check_password_strength(password)
        with self._uow:
            user = self._get(user_id)
            user.change_password(self._hasher.hash(password))
            self._users.save(user)

    def delete(self, user_id: int, acting_user_id: int) -> None:
        """删除操作员。acting_user_id 是正在执行这个操作的人。"""
        with self._uow:
            if user_id == acting_user_id:
                raise InvalidState("不能删除当前登录的账号")
            if self._get(user_id).is_admin:
                self._ensure_another_admin_remains()
            self._users.remove(user_id)

    def _ensure_another_admin_remains(self) -> None:
        """在改动落库之前调用：此时被操作的那位还算在管理员人数里。"""
        if self._users.count_admins() <= 1:
            raise InvalidState("至少要保留一个管理员")

    def _get(self, user_id: int) -> User:
        return require(self._users.get(user_id), f"操作员 {user_id} 不存在")
