"""入住单：核心聚合。一位客人在一间房里从开房到退房的全过程。

消费明细（Charge）是它的内部成员：离开入住单没有意义，只能通过入住单增删。

    在住 ──退房结算──> 已退房（之后不可再改）

开房时把房型当时的单价抄一份存在 room_price 里。之后房型再怎么调价，
这张单的房费都按开房那一刻的价格算。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

from .errors import InvalidState, NotFound, ValidationError
from .values import Bill, StayPeriod, StayStatus, money, nights_between


@dataclass
class Charge:
    """住店期间的一笔消费：洗衣、餐饮、迷你吧等。"""

    item_name: str
    amount: Decimal
    charge_time: datetime
    charge_id: int | None = None

    def __post_init__(self) -> None:
        self.item_name = (self.item_name or "").strip()
        self.amount = money(self.amount, "消费金额")
        if not self.item_name:
            raise ValidationError("费用项目不能为空")
        if len(self.item_name) > 30:
            raise ValidationError("费用项目不能超过 30 个字")
        if self.amount <= 0:
            raise ValidationError("消费金额必须大于 0")


@dataclass
class Stay:
    guest_id: int
    room_no: str
    operator_id: int
    checkin_time: datetime
    expect_leave: date
    room_price: Decimal
    deposit: Decimal = Decimal("0.00")
    res_id: int | None = None  # 凭预订入住时，记下是哪张预订单
    actual_leave: datetime | None = None
    status: StayStatus = StayStatus.IN_HOUSE
    charges: list[Charge] = field(default_factory=list)
    stay_id: int | None = None

    def __post_init__(self) -> None:
        self.status = StayStatus(self.status)
        self.room_price = money(self.room_price, "房价")
        self.deposit = money(self.deposit, "押金")
        if self.room_price <= 0:
            raise ValidationError("房价必须大于 0")
        if self.deposit < 0:
            raise ValidationError("押金不能为负数")

    @classmethod
    def open(
        cls,
        guest_id: int,
        room_no: str,
        operator_id: int,
        now: datetime,
        expect_leave: date,
        room_price: Decimal | int | str,
        deposit: Decimal | int | str = 0,
        res_id: int | None = None,
    ) -> Stay:
        """开房。预计离店日必须在今天之后（至少住一晚）。"""
        if expect_leave <= now.date():
            raise ValidationError("预计离店日期必须晚于入住当天")
        return cls(
            guest_id=guest_id,
            room_no=room_no,
            operator_id=operator_id,
            checkin_time=now,
            expect_leave=expect_leave,
            room_price=room_price,  # type: ignore[arg-type]  __post_init__ 里规整
            deposit=deposit,  # type: ignore[arg-type]
            res_id=res_id,
        )

    # ---- 住店期间 ----

    @property
    def is_in_house(self) -> bool:
        return self.status is StayStatus.IN_HOUSE

    def add_charge(self, item_name: str, amount: Decimal | int | str, at: datetime) -> Charge:
        self._require_in_house("添加消费")
        if at < self.checkin_time:
            raise ValidationError("消费时间不能早于入住时间")
        charge = Charge(item_name, amount, at)  # type: ignore[arg-type]
        self.charges.append(charge)
        return charge

    def remove_charge(self, charge_id: int) -> Charge:
        """撤销一笔记错的消费。"""
        self._require_in_house("撤销消费")
        for charge in self.charges:
            if charge.charge_id == charge_id:
                self.charges.remove(charge)
                return charge
        raise NotFound(f"这张入住单里没有编号为 {charge_id} 的消费")

    def change_expect_leave(self, expect_leave: date, today: date) -> None:
        """续住或提前离店：改预计离店日。"""
        self._require_in_house("修改预计离店日期")
        if expect_leave <= self.checkin_time.date():
            raise ValidationError("预计离店日期必须晚于入住当天")
        if expect_leave < today:
            raise ValidationError("预计离店日期不能早于今天")
        self.expect_leave = expect_leave

    def add_deposit(self, amount: Decimal | int | str) -> None:
        """补交押金。"""
        self._require_in_house("补交押金")
        extra = money(amount, "押金")
        if extra <= 0:
            raise ValidationError("补交的押金必须大于 0")
        self.deposit += extra

    def is_overdue(self, today: date) -> bool:
        """过了预计离店日还没退房。"""
        return self.is_in_house and today > self.expect_leave

    def occupancy(self, today: date) -> StayPeriod:
        """这张单实际占着房间的日期，用来算可售房。

        正常是入住日到预计离店日；已经超期还没走的，按至少占到今晚算。
        """
        leave = max(self.expect_leave, today + timedelta(days=1))
        return StayPeriod(self.checkin_time.date(), leave)

    # ---- 结算 ----

    @property
    def charges_total(self) -> Decimal:
        return sum((charge.amount for charge in self.charges), Decimal("0.00"))

    def bill_at(self, moment: datetime) -> Bill:
        """如果在 moment 这一刻退房，账单是多少。在住时可随时预览。"""
        leave = self.actual_leave or moment
        if leave < self.checkin_time:
            raise ValidationError("离店时间不能早于入住时间")
        return Bill(
            nights=nights_between(self.checkin_time, leave),
            room_price=self.room_price,
            charges=self.charges_total,
            deposit=self.deposit,
        )

    def check_out(self, now: datetime) -> Bill:
        """退房结算。之后这张单就定格了。"""
        self._require_in_house("退房")
        bill = self.bill_at(now)
        self.actual_leave = now
        self.status = StayStatus.CHECKED_OUT
        return bill

    def _require_in_house(self, action: str) -> None:
        if not self.is_in_house:
            raise InvalidState(f"入住单当前为「{self.status.value}」，不能{action}")
