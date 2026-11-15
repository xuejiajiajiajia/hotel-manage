"""组装：把基础设施层的具体实现交给应用层的用例。

整个程序里只有这里知道“用的是 MySQL”：领域层和应用层只认接口，
api 层只认这里交出来的用例。

它也是数据库连接统一发出的地方。一次请求对应一个 Container：

    with open_container(mode) as c:
        c.stays.check_out(stay_id)

open_container 按模式（正常 / 推演）建立一个连接，这次请求里用到的仓储、
查询、时钟、事务全都共用它，请求结束时关闭。仓储和查询自己从不连库。

一次请求里时间也只读一次：Container 持有一个 FrozenClock，所有用例共用。
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import cached_property

from application.auth import AuthUseCases
from application.availability import AvailabilityUseCases
from application.clock import Clock, FrozenClock
from application.guests import GuestUseCases
from application.reports import ReportUseCases
from application.reservations import ReservationUseCases
from application.rooms import RoomTypeUseCases, RoomUseCases
from application.sandbox import SandboxManager
from application.stays import StayUseCases
from application.users import UserUseCases
from domain.availability import Availability
from domain.front_desk import FrontDesk
from infrastructure.clock import clock_for
from infrastructure.db import Database, Mode, MySQLUnitOfWork, connect
from infrastructure.mysql import (
    MySQLGuestQueries,
    MySQLGuestRepository,
    MySQLReportQueries,
    MySQLReservationQueries,
    MySQLReservationRepository,
    MySQLRoomQueries,
    MySQLRoomRepository,
    MySQLRoomTypeRepository,
    MySQLStayQueries,
    MySQLStayRepository,
    MySQLUserQueries,
    MySQLUserRepository,
)
from infrastructure.sandbox import Sandbox
from infrastructure.security import WerkzeugPasswordHasher


class Container:
    """一次请求用到的全部对象。用到哪个才创建哪个。"""

    def __init__(self, db: Database, clock: Clock | None = None) -> None:
        self.db = db
        # 不管传进来的是什么时钟，都包成“只读一次”的
        self.clock = FrozenClock(clock or clock_for(db))

    @property
    def mode(self) -> Mode:
        return self.db.mode

    # ---- 用例：api 层只用这些 ----

    @cached_property
    def auth(self) -> AuthUseCases:
        return AuthUseCases(self._users, self._hasher, self._uow)

    @cached_property
    def users(self) -> UserUseCases:
        return UserUseCases(self._users, MySQLUserQueries(self.db), self._hasher, self._uow)

    @cached_property
    def room_types(self) -> RoomTypeUseCases:
        return RoomTypeUseCases(self._room_types, self._room_queries, self._uow)

    @cached_property
    def rooms(self) -> RoomUseCases:
        return RoomUseCases(self._rooms, self._room_queries, self._uow)

    @cached_property
    def guests(self) -> GuestUseCases:
        return GuestUseCases(self._guests, MySQLGuestQueries(self.db), self._uow)

    @cached_property
    def availability(self) -> AvailabilityUseCases:
        return AvailabilityUseCases(self._availability, self._room_types, self.clock)

    @cached_property
    def reservations(self) -> ReservationUseCases:
        return ReservationUseCases(
            self._reservations,
            self._guests,
            self._room_types,
            self._rooms,
            self._stays,
            MySQLReservationQueries(self.db),
            self._availability,
            self._front_desk,
            self._uow,
            self.clock,
        )

    @cached_property
    def stays(self) -> StayUseCases:
        return StayUseCases(
            self._stays,
            self._rooms,
            self._room_types,
            self._guests,
            MySQLStayQueries(self.db),
            self._front_desk,
            self._uow,
            self.clock,
        )

    @cached_property
    def reports(self) -> ReportUseCases:
        return ReportUseCases(MySQLReportQueries(self.db), self._room_types, self._stays, self.clock)

    # ---- 以下是组装用的零件 ----

    @cached_property
    def _uow(self) -> MySQLUnitOfWork:
        return MySQLUnitOfWork(self.db)

    @cached_property
    def _hasher(self) -> WerkzeugPasswordHasher:
        return WerkzeugPasswordHasher()

    @cached_property
    def _users(self) -> MySQLUserRepository:
        return MySQLUserRepository(self.db)

    @cached_property
    def _room_types(self) -> MySQLRoomTypeRepository:
        return MySQLRoomTypeRepository(self.db)

    @cached_property
    def _rooms(self) -> MySQLRoomRepository:
        return MySQLRoomRepository(self.db)

    @cached_property
    def _guests(self) -> MySQLGuestRepository:
        return MySQLGuestRepository(self.db)

    @cached_property
    def _reservations(self) -> MySQLReservationRepository:
        return MySQLReservationRepository(self.db)

    @cached_property
    def _stays(self) -> MySQLStayRepository:
        return MySQLStayRepository(self.db)

    @cached_property
    def _room_queries(self) -> MySQLRoomQueries:
        return MySQLRoomQueries(self.db)

    @cached_property
    def _availability(self) -> Availability:
        return Availability(self._rooms, self._reservations, self._stays, self._room_types)

    @cached_property
    def _front_desk(self) -> FrontDesk:
        return FrontDesk(self._availability)


@contextmanager
def open_container(mode: Mode | str = Mode.NORMAL, settings: dict | None = None) -> Iterator[Container]:
    """为一次请求建立连接并交出 Container，结束时关闭连接。

    推演模式而推演库不存在时抛 SandboxNotFound。
    """
    db = connect(mode, settings)
    try:
        yield Container(db)
    finally:
        db.close()


def sandbox_manager(settings: dict | None = None) -> SandboxManager:
    """推演库的管理入口：查看、创建、往前拨、丢弃。

    它不属于某一次请求的连接：创建和删除推演库要用不选库的管理连接，
    而且不管当前请求在哪个模式下都能操作。
    """
    return Sandbox(settings)
