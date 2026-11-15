-- ============================================================
-- 宾馆客房管理系统 · 演练数据
-- 内容：客人、预订、入住单、消费明细
-- 定位：非必需，用于界面演示、截图和答辩；不跑也不影响系统启动
-- 前提：先执行 initial.sql + default_data.sql
-- 重跑：不能单独重复执行（主键会冲突），要重置请先重跑 initial.sql
--
-- 日期都是相对导入当天算的，所以不管哪天导入，数据和“今天”的关系都一样：
-- 有预计今天离店的、有超期没走的、有今天到店的预订、有未来几天的预订。
-- ============================================================

USE hotel_manage;

-- 导入这一刻的日期。下面所有日期都基于它，脚本里别处不再取当前时间。
SET @today = CURDATE();


-- 0. 把客房状态调整成与下面的入住单一致
--    （默认数据里客房都是「空闲」，这些状态是业务发生后才会出现的）
UPDATE room SET room_status = '已入住'
 WHERE room_no IN ('302', '304', '501', '802');

UPDATE room SET room_status = '待清扫', note = '客人昨天退房'
 WHERE room_no = '503';


-- 1. 客人（8 位，最后一位没有身份证，演示 UNIQUE 允许多个 NULL）
INSERT INTO guest (guest_id, id_card, guest_name, gender, phone, member_level) VALUES
(1, '440101199001011234', '张三',       '男', '13800000001', '金卡'),
(2, '440101199202022345', '李四',       '女', '13800000002', '普通'),
(3, '440101199303033456', '王五',       '男', '13800000003', '银卡'),
(4, '440101199404044567', '赵六',       '女', '13800000004', '普通'),
(5, '440101199505055678', '孙七',       '男', '13800000005', '金卡'),
(6, '440101199606066789', '周八',       '女', '13800000006', '普通'),
(7, '440101199707077890', '吴九',       '男', '13800000007', '普通'),
(8, NULL,                 'John Smith', '男', '13900000008', '普通');


-- 2. 预订（4 条）
--    1 号：今天到店、订 2 间标准间，301 和 303 都空着，可以直接演示一次开两间
--    2 号：后天到店    3 号：九天后到店    4 号：已取消的历史预订
INSERT INTO reservation (res_id, guest_id, type_id, arrive_date, leave_date, room_count, res_status) VALUES
(1, 3, 1, @today,                   @today + INTERVAL 2 DAY,  2, '已预订'),
(2, 4, 2, @today + INTERVAL 2 DAY,  @today + INTERVAL 3 DAY,  1, '已预订'),
(3, 5, 4, @today + INTERVAL 9 DAY,  @today + INTERVAL 11 DAY, 1, '已预订'),
(4, 6, 1, @today - INTERVAL 6 DAY,  @today - INTERVAL 5 DAY,  1, '已取消');


-- 3. 入住单（4 条在住 + 1 条已退房）
--    1 号：正常在住，明天离店          2 号：预计今天离店，可以演示退房
--    3 号：预计昨天离店却还没走（超期）  4 号：长住，四天后离店
--    5 号：昨天已退房，营收视图里有它
--    room_price 是开房时的房价：按各房间所属房型当时的价格填
INSERT INTO check_in (checkin_id, guest_id, room_no, user_id, checkin_time, expect_leave, actual_leave, deposit, ci_status, room_price) VALUES
(1, 1, '302', 2, TIMESTAMP(@today - INTERVAL 2 DAY, '14:20:00'), @today + INTERVAL 1 DAY, NULL, 500.00,  '在住', 288.00),
(2, 2, '304', 2, TIMESTAMP(@today - INTERVAL 1 DAY, '09:10:00'), @today,                  NULL, 300.00,  '在住', 328.00),
(3, 5, '501', 3, TIMESTAMP(@today - INTERVAL 4 DAY, '18:00:00'), @today - INTERVAL 1 DAY, NULL, 800.00,  '在住', 358.00),
(4, 8, '802', 3, TIMESTAMP(@today - INTERVAL 3 DAY, '20:30:00'), @today + INTERVAL 4 DAY, NULL, 1000.00, '在住', 688.00),
(5, 3, '503', 2, TIMESTAMP(@today - INTERVAL 3 DAY, '15:00:00'), @today - INTERVAL 1 DAY,
                 TIMESTAMP(@today - INTERVAL 1 DAY, '11:30:00'),                                400.00,  '已退房', 358.00);


-- 4. 消费明细（8 笔），时间都在各自入住单的入住之后
INSERT INTO charge (charge_id, checkin_id, item_name, amount, charge_time) VALUES
(1, 1, '洗衣服务',      30.00, TIMESTAMP(@today - INTERVAL 1 DAY, '10:05:00')),
(2, 1, '迷你吧-矿泉水',  5.00, TIMESTAMP(@today - INTERVAL 2 DAY, '21:30:00')),
(3, 2, '餐厅午餐',      88.00, TIMESTAMP(@today - INTERVAL 1 DAY, '12:40:00')),
(4, 3, '温泉门票',     200.00, TIMESTAMP(@today - INTERVAL 3 DAY, '16:00:00')),
(5, 3, '洗衣服务',      45.00, TIMESTAMP(@today - INTERVAL 2 DAY, '09:20:00')),
(6, 4, '迷你吧-红酒',  168.00, TIMESTAMP(@today - INTERVAL 3 DAY, '22:10:00')),
(7, 5, '餐厅晚餐',     120.00, TIMESTAMP(@today - INTERVAL 3 DAY, '19:00:00')),
(8, 5, '洗衣服务',      25.00, TIMESTAMP(@today - INTERVAL 2 DAY, '08:30:00'));


-- ------------------------------------------------------------
-- 自检：条数 + 房态分布
-- ------------------------------------------------------------
SELECT (SELECT COUNT(*) FROM guest)       客人,
       (SELECT COUNT(*) FROM reservation) 预订,
       (SELECT COUNT(*) FROM check_in)    入住单,
       (SELECT COUNT(*) FROM charge)      消费;

SELECT room_status AS 状态, COUNT(*) AS 间数
FROM room GROUP BY room_status ORDER BY 间数 DESC;


-- ------------------------------------------------------------
-- 可选测试（都会改数据，默认注释掉）
-- 数据库对象不自己取时间：入住时间、退房时的“现在”都要由调用者给出。
--
-- 1) 重复开房：应被触发器 trg_checkin_no_double 拒绝
-- INSERT INTO check_in (guest_id, room_no, user_id, checkin_time, expect_leave, deposit, room_price)
-- VALUES (2, '302', 2, NOW(), CURDATE() + INTERVAL 3 DAY, 500.00, 288.00);
--
-- 2) 退房结算：第二个参数是退房时刻。
--    应分别返回晚数、房费、消费、合计、押金、差额，并把房间改成「待清扫」
-- CALL sp_checkout(2, NOW(), @nights, @room_fee, @charges, @total, @deposit, @balance, @msg);
-- SELECT @nights, @room_fee, @charges, @total, @deposit, @balance, @msg;
-- ------------------------------------------------------------
