"""客房：核心聚合之一。它的规则就是房态怎么流转。

    空闲 ──开房──> 已入住 ──退房──> 待清扫 ──清扫完成──> 空闲
    空闲 / 待清扫 ──报修──> 维修 ──修好──> 空闲

每个状态只能走图里画出的箭头，其它改法一律拒绝。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import InvalidState, RoomNotAvailable, ValidationError
from .values import RoomStatus

ROOM_NO = re.compile(r"[A-Za-z0-9\-]{1,10}")
MIN_FLOOR, MAX_FLOOR = -3, 100


@dataclass
class Room:
    room_no: str
    floor_no: int
    type_id: int
    status: RoomStatus = RoomStatus.VACANT
    note: str | None = None

    def __post_init__(self) -> None:
        self.room_no = (self.room_no or "").strip()
        self.note = (self.note or "").strip() or None
        self.status = RoomStatus(self.status)
        if not ROOM_NO.fullmatch(self.room_no):
            raise ValidationError("房号只能用字母、数字、短横线，最长 10 位")
        self._check_floor(self.floor_no)

    @staticmethod
    def _check_floor(floor_no: int) -> None:
        if not MIN_FLOOR <= floor_no <= MAX_FLOOR:
            raise ValidationError(f"楼层应在 {MIN_FLOOR} 到 {MAX_FLOOR} 之间")

    # ---- 房态流转 ----

    def ensure_can_occupy(self) -> None:
        """这间房现在能不能开。只检查，不改任何东西。"""
        if self.status is not RoomStatus.VACANT:
            raise RoomNotAvailable(
                f"房间 {self.room_no} 当前为「{self.status.value}」，不能开房"
            )

    def occupy(self) -> None:
        """开房。只有空闲的房间能开。"""
        self.ensure_can_occupy()
        self.status = RoomStatus.OCCUPIED

    def vacate(self) -> None:
        """客人退房，房间等待清扫。"""
        self._require(RoomStatus.OCCUPIED, "办理退房")
        self.status = RoomStatus.DIRTY

    def mark_clean(self) -> None:
        """清扫完成，可以再卖。"""
        self._require(RoomStatus.DIRTY, "标记清扫完成")
        self.status = RoomStatus.VACANT

    def start_maintenance(self, note: str | None = None) -> None:
        """报修。有客人住着的房间不能直接停用。"""
        if self.status not in (RoomStatus.VACANT, RoomStatus.DIRTY):
            raise InvalidState(
                f"房间 {self.room_no} 当前为「{self.status.value}」，不能转为维修"
            )
        self.status = RoomStatus.MAINTENANCE
        if note is not None:
            self.note = note.strip() or None

    def finish_maintenance(self) -> None:
        """修好了，恢复空闲并清掉报修备注。"""
        self._require(RoomStatus.MAINTENANCE, "结束维修")
        self.status = RoomStatus.VACANT
        self.note = None

    def _require(self, expected: RoomStatus, action: str) -> None:
        if self.status is not expected:
            raise InvalidState(
                f"房间 {self.room_no} 当前为「{self.status.value}」，不能{action}"
            )

    # ---- 资料维护 ----

    @property
    def is_sellable(self) -> bool:
        """算不算可售房。维修中的不算，其余（包括正住着人的）都算。"""
        return self.status is not RoomStatus.MAINTENANCE

    def update(self, floor_no: int, type_id: int, note: str | None = None) -> None:
        """改楼层、房型、备注。房号是主键，不能改。"""
        self._check_floor(floor_no)
        if type_id != self.type_id and self.status is RoomStatus.OCCUPIED:
            raise InvalidState(f"房间 {self.room_no} 有客人在住，不能更换房型")
        self.floor_no = floor_no
        self.type_id = type_id
        self.note = (note or "").strip() or None

    def ensure_removable(self) -> None:
        if self.status is RoomStatus.OCCUPIED:
            raise InvalidState(f"房间 {self.room_no} 有客人在住，不能删除")
