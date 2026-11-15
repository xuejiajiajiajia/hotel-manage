"""营收报表。

营收只算已退房结算的入住单。查询接口给出明细，这里把明细加工成报表：
合计、按天、按房型。

在住客人的预计收入是另一回事：没结账的不算营收，它是“如果这些客人现在
都退房，账单加起来是多少”，要用领域层的账单规则逐张算，单独给出。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from domain.errors import ValidationError
from domain.repositories import RoomTypeRepository, StayRepository

from .clock import FrozenClock
from .queries import ReportQueries, RevenueItem

MAX_RANGE_DAYS = 366
ZERO = Decimal("0.00")


@dataclass(frozen=True)
class RevenueSummary:
    stay_count: int
    nights: int
    room_fee: Decimal
    charges: Decimal
    total: Decimal


@dataclass(frozen=True)
class DailyRevenue:
    day: date  # 按退房日期归属
    room_fee: Decimal
    charges: Decimal
    total: Decimal


@dataclass(frozen=True)
class TypeRevenue:
    type_id: int
    type_name: str
    stay_count: int
    nights: int
    room_fee: Decimal
    charges: Decimal
    total: Decimal


@dataclass(frozen=True)
class RevenueReport:
    date_from: date
    date_to: date
    summary: RevenueSummary
    by_day: list[DailyRevenue]  # 区间内的每一天都有，没有营收的日子各项为 0
    by_type: list[TypeRevenue]  # 所有房型都有，没有营收的房型各项为 0
    items: list[RevenueItem]  # 明细，按退房时间排列


@dataclass(frozen=True)
class InHouseEstimate:
    """在住客人如果现在都退房，账单加起来是多少。不计入营收。"""

    stay_count: int
    room_fee: Decimal
    charges: Decimal
    total: Decimal


class ReportUseCases:
    def __init__(
        self,
        queries: ReportQueries,
        room_types: RoomTypeRepository,
        stays: StayRepository,
        clock: FrozenClock,
    ) -> None:
        self._queries = queries
        self._room_types = room_types
        self._stays = stays
        self._clock = clock

    def revenue(self, date_from: date, date_to: date) -> RevenueReport:
        """退房日期在 date_from 到 date_to 之间（两头都算）的营收。"""
        if date_to < date_from:
            raise ValidationError("结束日期不能早于开始日期")
        if (date_to - date_from).days >= MAX_RANGE_DAYS:
            raise ValidationError(f"一次最多查询 {MAX_RANGE_DAYS} 天")

        items = self._queries.revenue(date_from, date_to)

        day_count = (date_to - date_from).days + 1
        by_day = {date_from + timedelta(days=n): [ZERO, ZERO] for n in range(day_count)}
        types = [t for t in self._room_types.list_all() if t.type_id is not None]
        by_type = {t.type_id: [0, 0, ZERO, ZERO] for t in types}

        for item in items:
            day = by_day[item.checkout_time.date()]
            day[0] += item.room_fee
            day[1] += item.charges
            # 入住单的房间后来换了房型、而那个房型又被删掉的情况不会出现：
            # 有入住记录的房间所属的房型受外键保护，删不掉
            row = by_type[item.type_id]
            row[0] += 1
            row[1] += item.nights
            row[2] += item.room_fee
            row[3] += item.charges

        room_fee = sum((item.room_fee for item in items), ZERO)
        charges = sum((item.charges for item in items), ZERO)
        return RevenueReport(
            date_from=date_from,
            date_to=date_to,
            summary=RevenueSummary(len(items), sum(item.nights for item in items), room_fee, charges, room_fee + charges),
            by_day=[DailyRevenue(day, fee, extra, fee + extra) for day, (fee, extra) in by_day.items()],
            by_type=[
                TypeRevenue(t.type_id, t.name, *by_type[t.type_id], by_type[t.type_id][2] + by_type[t.type_id][3])
                for t in types
            ],
            items=items,
        )

    def in_house_estimate(self) -> InHouseEstimate:
        now = self._clock.now()
        bills = [
            stay.bill_at(now)
            for room_type in self._room_types.list_all()
            if room_type.type_id is not None
            for stay in self._stays.list_in_house_by_type(room_type.type_id)
        ]
        room_fee = sum((bill.room_fee for bill in bills), ZERO)
        charges = sum((bill.charges for bill in bills), ZERO)
        return InHouseEstimate(len(bills), room_fee, charges, room_fee + charges)
