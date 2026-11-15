"""领域层：宾馆前台业务的规则本身。

这里只用标准库，不 import flask、pymysql，也不出现 SQL。
数据怎么存、请求怎么来，分别是 infrastructure 和 api 的事；
它们依赖本层定义的对象和接口，本层不依赖它们。

    errors.py        业务异常
    values.py        值对象：状态枚举、住店日期、账单
    room.py          客房（核心聚合）
    reservation.py   预订（核心聚合）
    stay.py          入住单 + 消费明细（核心聚合）
    room_type.py     房型（参考数据）
    guest.py         客人（参考数据）
    user.py          操作员（参考数据）
    repositories.py  仓储接口，由 infrastructure 实现
    availability.py  领域服务：某房型在某段日期还剩几间可以卖
    front_desk.py    领域服务：开房、预订客人入住、续住
"""
