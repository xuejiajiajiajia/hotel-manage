"""登录，以及操作员修改自己的密码。

登录状态怎么保存（session）是 api 层的事。这里只回答“这个账号和密码对不对”，
对的话把这个操作员是谁告诉调用方。
"""

from __future__ import annotations

from domain.errors import ValidationError
from domain.repositories import PasswordHasher, UnitOfWork, UserRepository
from domain.user import User, check_password_strength

from ._support import require
from .errors import InvalidCredentials


class AuthUseCases:
    def __init__(self, users: UserRepository, hasher: PasswordHasher, uow: UnitOfWork) -> None:
        self._users = users
        self._hasher = hasher
        self._uow = uow

    def login(self, account: str, password: str) -> User:
        """账号和密码都对就返回这个操作员，否则抛 InvalidCredentials。"""
        user = self._users.find_by_account((account or "").strip())
        if user is None or not self._hasher.verify(password, user.password_hash):
            raise InvalidCredentials()
        return user

    def current_user(self, user_id: int) -> User:
        """已登录的操作员是谁。账号被删掉后会抛 NotFound。"""
        return require(self._users.get(user_id), "当前登录的账号已不存在")

    def change_own_password(self, user_id: int, old_password: str, new_password: str) -> None:
        """修改自己的密码：要先给出原密码。"""
        with self._uow:
            user = require(self._users.get(user_id), "当前登录的账号已不存在")
            if not self._hasher.verify(old_password, user.password_hash):
                raise ValidationError("原密码不正确")
            check_password_strength(new_password)
            user.change_password(self._hasher.hash(new_password))
            self._users.save(user)
