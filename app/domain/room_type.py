"""房型：价格目录，属于参考数据。

被客房和预订按编号引用。它自己没有状态流转，只有字段校验。
入住单开房时会把当时的 price 复制一份存下来，之后改价不影响已开的单。
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .errors import ValidationError
from .values import money


@dataclass
class RoomType:
    name: str
    bed_count: int
    max_guests: int
    price: Decimal
    description: str | None = None
    type_id: int | None = None  # 新建、还没存进数据库时为 None

    def __post_init__(self) -> None:
        self.name = (self.name or "").strip()
        self.description = (self.description or "").strip() or None
        self.price = money(self.price, "房价")
        self._check()

    def _check(self) -> None:
        if not self.name:
            raise ValidationError("房型名称不能为空")
        if len(self.name) > 20:
            raise ValidationError("房型名称不能超过 20 个字")
        if self.bed_count < 1:
            raise ValidationError("床位数至少为 1")
        if self.max_guests < self.bed_count:
            raise ValidationError("最多可住人数不能少于床位数")
        if self.price <= 0:
            raise ValidationError("房价必须大于 0")

    def update(
        self,
        name: str,
        bed_count: int,
        max_guests: int,
        price: Decimal | int | str,
        description: str | None = None,
    ) -> None:
        """整体修改。校验不通过时保持原值不变。"""
        updated = RoomType(name, bed_count, max_guests, price, description, self.type_id)
        self.__dict__.update(updated.__dict__)
