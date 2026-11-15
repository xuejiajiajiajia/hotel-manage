"""操作员：登录系统的人，参考数据。

这里只保存密码的哈希值。怎么算哈希、怎么比对是 infrastructure 的事，
通过 repositories.PasswordHasher 这个接口注入。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import PermissionDenied, ValidationError
from .values import Role

ACCOUNT = re.compile(r"[A-Za-z0-9_]{3,20}")
MIN_PASSWORD_LENGTH = 6
MAX_PASSWORD_LENGTH = 128


@dataclass
class User:
    account: str
    password_hash: str
    real_name: str
    role: Role
    user_id: int | None = None

    def __post_init__(self) -> None:
        self.account = (self.account or "").strip()
        self.real_name = (self.real_name or "").strip()
        try:
            self.role = Role(self.role)
        except ValueError:
            raise ValidationError("角色只能是管理员或前台") from None

        if not ACCOUNT.fullmatch(self.account):
            raise ValidationError("账号只能用字母、数字、下划线，长度 3 到 20")
        if not self.real_name:
            raise ValidationError("姓名不能为空")
        if len(self.real_name) > 20:
            raise ValidationError("姓名不能超过 20 个字")
        if not self.password_hash:
            raise ValidationError("密码不能为空")

    @property
    def is_admin(self) -> bool:
        return self.role is Role.ADMIN

    def require_admin(self) -> None:
        if not self.is_admin:
            raise PermissionDenied("只有管理员可以进行这个操作")

    def change_password(self, new_hash: str) -> None:
        if not new_hash:
            raise ValidationError("密码不能为空")
        self.password_hash = new_hash

    def update_profile(self, real_name: str, role: Role | str) -> None:
        """改姓名和角色。账号一旦创建不能改。校验不通过时保持原值不变。"""
        updated = User(self.account, self.password_hash, real_name, role, self.user_id)  # type: ignore[arg-type]
        self.__dict__.update(updated.__dict__)


def check_password_strength(password: str) -> None:
    """明文密码的要求。在算哈希之前调用。

    上限是为了不让人提交一个极长的字符串去耗尽算哈希的时间，
    正常的密码远到不了这个长度。
    """
    length = len(password or "")
    if length < MIN_PASSWORD_LENGTH:
        raise ValidationError(f"密码至少 {MIN_PASSWORD_LENGTH} 位")
    if length > MAX_PASSWORD_LENGTH:
        raise ValidationError(f"密码不能超过 {MAX_PASSWORD_LENGTH} 位")
