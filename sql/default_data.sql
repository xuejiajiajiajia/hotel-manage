-- ============================================================
-- 宾馆客房管理系统 · 默认数据
-- 内容：房型（4）+ 客房（10）+ 操作员账号（3）
-- 定位：系统跑起来就需要的基础数据，不含任何业务单据
-- 顺序：initial.sql → default_data.sql →（可选）demo_data.sql
-- 重跑：不能单独重复执行（主键会冲突），要重置请先重跑 initial.sql
-- ============================================================

USE hotel_manage;


-- 1. 房型（4 种）
INSERT INTO room_type (type_id, type_name, bed_count, max_guests, price, description) VALUES
(1, '标准间',   2, 2, 288.00, '两张1.2米单人床'),
(2, '大床房',   1, 2, 358.00, '一张1.8米大床'),
(3, '双床房',   2, 3, 328.00, '两张1.2米床，可加床'),
(4, '豪华套房', 2, 4, 688.00, '一室一厅，含会客区');


-- 2. 客房（10 间）：初始状态只有「空闲」，305 因故障标为「维修」
--    「已入住」「待清扫」是业务发生后才有，属于演练数据
INSERT INTO room (room_no, floor_no, type_id, room_status, note) VALUES
('301', 3, 1, '空闲', NULL),
('302', 3, 1, '空闲', NULL),
('303', 3, 1, '空闲', NULL),
('304', 3, 3, '空闲', NULL),
('305', 3, 3, '维修', '空调故障，报修中'),
('501', 5, 2, '空闲', NULL),
('502', 5, 2, '空闲', NULL),
('503', 5, 2, '空闲', NULL),
('801', 8, 4, '空闲', NULL),
('802', 8, 4, '空闲', NULL);


-- 3. 操作员（3 个，登录用）
INSERT INTO sys_user (user_id, account, password, real_name, role) VALUES
(1, 'admin',   'admin123', '系统管理员', '管理员'),
(2, 'front01', '123456',   '前台小王',   '前台'),
(3, 'front02', '123456',   '前台小李',   '前台');


-- ------------------------------------------------------------
-- 自检：条数 + 房态分布
-- ------------------------------------------------------------
SELECT (SELECT COUNT(*) FROM room_type) 房型,
       (SELECT COUNT(*) FROM room)      客房,
       (SELECT COUNT(*) FROM sys_user)  操作员;

SELECT room_status AS 状态, COUNT(*) AS 间数
FROM room GROUP BY room_status ORDER BY 间数 DESC;