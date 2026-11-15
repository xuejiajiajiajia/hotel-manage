"""客人档案：参考数据，被预订和入住单按编号引用。"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import ValidationError
from .values import Gender, MemberLevel

# 18 位居民身份证：17 位数字 + 1 位数字或 X。只校验格式，不校验校验位，
# 演示数据里的证件号是编的。
ID_CARD = re.compile(r"\d{17}[\dXx]")
PHONE = re.compile(r"[0-9+\-\s]{5,20}")


@dataclass
class Guest:
    name: str
    gender: Gender
    phone: str
    id_card: str | None = None  # 外宾、儿童可以没有
    member_level: MemberLevel = MemberLevel.NORMAL
    guest_id: int | None = None

    def __post_init__(self) -> None:
        self.name = (self.name or "").strip()
        self.phone = (self.phone or "").strip()
        self.id_card = (self.id_card or "").strip().upper() or None
        self.gender = _enum(Gender, self.gender, "性别只能是男或女")
        self.member_level = _enum(MemberLevel, self.member_level, "会员等级不存在")

        if not self.name:
            raise ValidationError("姓名不能为空")
        if len(self.name) > 20:
            raise ValidationError("姓名不能超过 20 个字")
        if not PHONE.fullmatch(self.phone):
            raise ValidationError("联系电话格式不对")
        if self.id_card is not None and not ID_CARD.fullmatch(self.id_card):
            raise ValidationError("身份证号应为 18 位")

    def update(
        self,
        name: str,
        gender: Gender | str,
        phone: str,
        id_card: str | None = None,
        member_level: MemberLevel | str = MemberLevel.NORMAL,
    ) -> None:
        """整体修改。校验不通过时保持原值不变。"""
        updated = Guest(name, gender, phone, id_card, member_level, self.guest_id)  # type: ignore[arg-type]
        self.__dict__.update(updated.__dict__)


def _enum(kind, value, message: str):
    """接受枚举成员或它的中文取值。"""
    try:
        return kind(value)
    except ValueError:
        raise ValidationError(message) from None
