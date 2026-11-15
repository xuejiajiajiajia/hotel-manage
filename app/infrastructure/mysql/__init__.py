"""仓储和只读查询的 MySQL 实现。

仓储：领域层 domain/repositories.py 里每个接口对应一个类，为“改数据”服务。
查询：application/queries.py 里每个接口对应一个类（queries.py），为“看数据”服务。

所有 SQL 都在这个包里，一律参数化。每个类只做两件事：把领域对象存成数据行，
把数据行读成领域对象。业务判断不在这里。

数据库的列名和领域对象的字段名不完全一样，对照见 docs/database.md 的
“表与领域对象的对应”。

约定（与接口一致）：
    get / find_*   找不到返回 None
    add            返回数据库分配的编号（客房的主键是房号，不返回）
    save / remove  对象不存在时抛 NotFound
    唯一性冲突抛 AlreadyExists，被引用而删不掉抛 InUse（由 db.py 统一翻译）
"""

from .guest_repo import MySQLGuestRepository
from .queries import (
    MySQLGuestQueries,
    MySQLReportQueries,
    MySQLReservationQueries,
    MySQLRoomQueries,
    MySQLStayQueries,
    MySQLUserQueries,
)
from .reservation_repo import MySQLReservationRepository
from .room_repo import MySQLRoomRepository
from .room_type_repo import MySQLRoomTypeRepository
from .stay_repo import MySQLStayRepository
from .user_repo import MySQLUserRepository

__all__ = [
    "MySQLGuestQueries",
    "MySQLReportQueries",
    "MySQLReservationQueries",
    "MySQLRoomQueries",
    "MySQLStayQueries",
    "MySQLUserQueries",
    "MySQLGuestRepository",
    "MySQLReservationRepository",
    "MySQLRoomRepository",
    "MySQLRoomTypeRepository",
    "MySQLStayRepository",
    "MySQLUserRepository",
]
