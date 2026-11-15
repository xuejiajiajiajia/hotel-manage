"""预订：核心聚合之一。客人订的是房型和间数，不是具体哪一间房。

    已预订 ──客人到店办理入住──> 已入住
    已预订 ──取消──────────────> 已取消
    已预订 ──过了抵店日没来────> 未到

后三个都是终点，到了就不再变。

入住是一次办完的：客人到店时说好这次要开几间，一起开出；订了 3 间只要 2 间，
多出的 1 间当场释放，这张预订单到此结束，不能再凭它开房。所以只有「已预订」
状态的单子在为客人留房。客人之后想再加房，按散客处理。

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
    opened_count: int = 0  # 办理入住时实际开出的间数；没办入住前是 0
    res_id: int | None = None

    def __post_init__(self) -> None:
        self.status = ReservationStatus(self.status)
        if self.room_count < 1:
            raise ValidationError("预订间数至少为 1")
        if not 0 <= self.opened_count <= self.room_count:
            raise ValidationError("已开间数应在 0 和预订间数之间")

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

    def ensure_can_check_in(self, today: date, rooms_taken: int) -> None:
        """今天能不能凭这张预订开 rooms_taken 间房。只检查，不改任何东西。"""
        self._require_booked("办理入住")
        if not self.period.arrive <= today < self.period.leave:
            raise InvalidState(
                f"预订的住店日期是 {self.period.arrive} 至 {self.period.leave}，"
                "今天不在这个范围内"
            )
        if rooms_taken < 1:
            raise ValidationError("办理入住至少要开 1 间房")
        if rooms_taken > self.room_count:
            raise InvalidState(
                f"这张预订单只订了 {self.room_count} 间，不能开 {rooms_taken} 间"
            )

    def check_in(self, today: date, rooms_taken: int) -> int:
        """客人到店，一次开出 rooms_taken 间。返回没用上、被释放的间数。

        room_count 保留当初订的间数，opened_count 记下实际开出的间数。
        """
        self.ensure_can_check_in(today, rooms_taken)
        self.opened_count = rooms_taken
        self.status = ReservationStatus.CHECKED_IN
        return self.room_count - rooms_taken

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
    def held_rooms(self) -> int:
        """这张单现在还为客人留着几间房（计入已订间数）。

        只有「已预订」的单子留房。办完入住后，开出去的房由入住单占着，
        没用上的已经释放；已取消、未到的也不留房。
        """
        return self.room_count if self.status is ReservationStatus.BOOKED else 0

    def _require_booked(self, action: str) -> None:
        if self.status is not ReservationStatus.BOOKED:
            raise InvalidState(f"预订单当前为「{self.status.value}」，不能{action}")
