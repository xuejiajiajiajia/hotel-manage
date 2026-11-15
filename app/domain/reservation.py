"""预订：核心聚合之一。客人订的是房型和间数，不是具体哪一间房。

    已预订 ──客人到店开房──> 已入住
    已预订 ──取消──────────> 已取消
    已预订 ──过了抵店日没来─> 未到

“还有没有房”要同时看别的预订和在住的客人，一张预订单自己判断不了，
那条规则在 availability.py。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .errors import InvalidState, ValidationError
from .values import ReservationStatus, StayPeriod


@dataclass
class Reservation:
    guest_id: int
    type_id: int
    period: StayPeriod
    room_count: int = 1
    status: ReservationStatus = ReservationStatus.BOOKED
    res_id: int | None = None

    def __post_init__(self) -> None:
        self.status = ReservationStatus(self.status)
        if self.room_count < 1:
            raise ValidationError("预订间数至少为 1")

    @classmethod
    def book(
        cls,
        guest_id: int,
        type_id: int,
        period: StayPeriod,
        room_count: int,
        today: date,
    ) -> Reservation:
        """新建预订。抵店日不能是过去的日期。"""
        if period.arrive < today:
            raise ValidationError("抵店日期不能早于今天")
        return cls(guest_id, type_id, period, room_count)

    # ---- 状态流转 ----

    def cancel(self) -> None:
        self._require_booked("取消")
        self.status = ReservationStatus.CANCELLED

    def mark_no_show(self, today: date) -> None:
        """客人没来。抵店日当天起才能标记，提前标等于替客人取消。"""
        self._require_booked("标记为未到")
        if today < self.period.arrive:
            raise InvalidState("还没到抵店日期，不能标记为未到")
        self.status = ReservationStatus.NO_SHOW

    def register_room_opened(self, opened_before: int, today: date) -> None:
        """凭这张预订开了一间房。

        opened_before 是此前已经凭它开出的间数。订了多间时可以分几次开，
        第一次开房后状态就变成「已入住」，开满为止。
        """
        if self.status not in (ReservationStatus.BOOKED, ReservationStatus.CHECKED_IN):
            raise InvalidState(f"预订单当前为「{self.status.value}」，不能办理入住")
        if not self.period.arrive <= today < self.period.leave:
            raise InvalidState(
                f"预订的住店日期是 {self.period.arrive} 至 {self.period.leave}，"
                "今天不在这个范围内"
            )
        if opened_before >= self.room_count:
            raise InvalidState(f"这张预订单订的 {self.room_count} 间房已全部开出")
        self.status = ReservationStatus.CHECKED_IN

    # ---- 修改 ----

    def reschedule(self, period: StayPeriod, room_count: int, today: date) -> None:
        """改日期或间数。改完之后还有没有房，由调用方用 availability 再查一次。"""
        self._require_booked("修改")
        if period.arrive < today:
            raise ValidationError("抵店日期不能早于今天")
        if room_count < 1:
            raise ValidationError("预订间数至少为 1")
        self.period = period
        self.room_count = room_count

    @property
    def holds_rooms(self) -> bool:
        """这张单现在是否还在为客人留房（计入已订间数）。"""
        return self.status is ReservationStatus.BOOKED

    def _require_booked(self, action: str) -> None:
        if self.status is not ReservationStatus.BOOKED:
            raise InvalidState(f"预订单当前为「{self.status.value}」，不能{action}")
