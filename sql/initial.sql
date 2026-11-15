-- ============================================================
-- 宾馆客房管理系统 · 数据库初始化脚本
-- 内容：建库 + 7 张表 + 3 个视图 + 1 个存储过程 + 1 个触发器
-- 不含任何 INSERT：演示数据见 demo_data.sql
-- 执行：DBeaver 里 Alt+X，或命令行 source sql/initial.sql
-- 注意：开头会 DROP 掉已有的 hotel_manage 库，库里的数据会一起清空
-- ============================================================

DROP DATABASE IF EXISTS hotel_manage;
CREATE DATABASE hotel_manage DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE hotel_manage;


-- ------------------------------------------------------------
-- 一、建表
-- ------------------------------------------------------------

CREATE TABLE room_type (
    type_id      INT          NOT NULL AUTO_INCREMENT         COMMENT '房型编号',
    type_name    VARCHAR(20)  NOT NULL                        COMMENT '房型名称，如标准间',
    bed_count    TINYINT      NOT NULL DEFAULT 1              COMMENT '床位数',
    max_guests   TINYINT      NOT NULL DEFAULT 2              COMMENT '最多可住人数',
    price        DECIMAL(8,2) NOT NULL                        COMMENT '标准单价(元/晚)',
    description  VARCHAR(200) DEFAULT NULL                    COMMENT '房型描述',
    PRIMARY KEY (type_id),
    UNIQUE KEY uk_type_name (type_name),
    CONSTRAINT ck_price  CHECK (price > 0),
    CONSTRAINT ck_guests CHECK (max_guests >= bed_count)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='客房类型表';


CREATE TABLE room (
    room_no     VARCHAR(10) NOT NULL               COMMENT '房号，如301',
    floor_no    SMALLINT    NOT NULL               COMMENT '楼层',
    type_id     INT         NOT NULL               COMMENT '房型编号',
    room_status VARCHAR(10) NOT NULL DEFAULT '空闲' COMMENT '空闲/已入住/维修/待清扫',
    note        VARCHAR(200) DEFAULT NULL          COMMENT '备注',
    PRIMARY KEY (room_no),
    KEY idx_room_type (type_id),
    CONSTRAINT fk_room_type FOREIGN KEY (type_id)
        REFERENCES room_type (type_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT ck_floor CHECK (floor_no BETWEEN -3 AND 100),
    CONSTRAINT ck_room_status CHECK (room_status IN ('空闲','已入住','待清扫','维修'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='客房表';


CREATE TABLE guest (
    guest_id     INT         NOT NULL AUTO_INCREMENT COMMENT '客人编号',
    id_card      VARCHAR(18) DEFAULT NULL            COMMENT '身份证号，外宾/儿童可空',
    guest_name   VARCHAR(20) NOT NULL                COMMENT '姓名',
    gender       CHAR(2)     NOT NULL                COMMENT '性别：男/女',
    phone        VARCHAR(20) NOT NULL                COMMENT '联系电话',
    member_level VARCHAR(10) NOT NULL DEFAULT '普通' COMMENT '会员等级：普通/银卡/金卡',
    PRIMARY KEY (guest_id),
    UNIQUE KEY uk_id_card (id_card),
    CONSTRAINT ck_gender CHECK (gender IN ('男','女')),
    CONSTRAINT ck_member_level CHECK (member_level IN ('普通','银卡','金卡'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='客人表';


CREATE TABLE sys_user (
    user_id   INT         NOT NULL AUTO_INCREMENT COMMENT '操作员编号',
    account   VARCHAR(20) NOT NULL                COMMENT '登录账号',
    password  VARCHAR(255) NOT NULL               COMMENT '密码的哈希值，不存明文',
    real_name VARCHAR(20) NOT NULL                COMMENT '姓名',
    role      VARCHAR(10) NOT NULL                COMMENT '角色：管理员/前台',
    PRIMARY KEY (user_id),
    UNIQUE KEY uk_account (account),
    CONSTRAINT ck_role CHECK (role IN ('管理员','前台'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='操作员表';


CREATE TABLE reservation (
    res_id      INT         NOT NULL AUTO_INCREMENT  COMMENT '预订单号',
    guest_id    INT         NOT NULL                 COMMENT '客人编号',
    type_id     INT         NOT NULL                 COMMENT '房型编号',
    arrive_date DATE        NOT NULL                 COMMENT '预抵日期',
    leave_date  DATE        NOT NULL                 COMMENT '预离日期',
    room_count  SMALLINT    NOT NULL DEFAULT 1       COMMENT '间数',
    res_status  VARCHAR(10) NOT NULL DEFAULT '已预订' COMMENT '已预订/已入住/已取消/未到',
    opened_count SMALLINT   NOT NULL DEFAULT 0       COMMENT '办理入住时实际开出的间数',
    PRIMARY KEY (res_id),
    KEY idx_res_guest (guest_id),
    KEY idx_res_type (type_id),
    CONSTRAINT fk_res_guest FOREIGN KEY (guest_id) REFERENCES guest (guest_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_res_type FOREIGN KEY (type_id) REFERENCES room_type (type_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT ck_res_dates CHECK (leave_date > arrive_date),
    CONSTRAINT ck_res_count CHECK (room_count > 0),
    CONSTRAINT ck_res_status CHECK (res_status IN ('已预订','已入住','已取消','未到')),
    CONSTRAINT ck_res_opened CHECK (opened_count BETWEEN 0 AND room_count)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='预订单表';


CREATE TABLE check_in (
    checkin_id   INT          NOT NULL AUTO_INCREMENT COMMENT '入住单号',
    guest_id     INT          NOT NULL                COMMENT '客人编号',
    room_no      VARCHAR(10)  NOT NULL                COMMENT '房号',
    user_id      INT          NOT NULL                COMMENT '经办人',
    checkin_time DATETIME     NOT NULL                COMMENT '入住时间，由应用写入',
    expect_leave DATE         NOT NULL                COMMENT '预计离店日期',
    actual_leave DATETIME     DEFAULT NULL            COMMENT '实际离店时间',
    deposit      DECIMAL(8,2) NOT NULL DEFAULT 0.00   COMMENT '押金',
    ci_status    VARCHAR(10)  NOT NULL DEFAULT '在住' COMMENT '在住/已退房',
    room_price   DECIMAL(8,2) NOT NULL                COMMENT '开房时的房价(元/晚)，之后房型调价不影响本单',
    res_id       INT          DEFAULT NULL            COMMENT '来自哪张预订单；散客开房为空',
    PRIMARY KEY (checkin_id),
    KEY idx_ci_guest (guest_id),
    KEY idx_ci_room (room_no),
    KEY idx_ci_user (user_id),
    KEY idx_ci_res (res_id),
    CONSTRAINT fk_ci_guest FOREIGN KEY (guest_id) REFERENCES guest (guest_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_ci_room FOREIGN KEY (room_no) REFERENCES room (room_no)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_ci_user FOREIGN KEY (user_id) REFERENCES sys_user (user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT ck_ci_deposit CHECK (deposit >= 0),
    CONSTRAINT fk_ci_res FOREIGN KEY (res_id) REFERENCES reservation (res_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT ck_ci_status CHECK (ci_status IN ('在住','已退房')),
    CONSTRAINT ck_ci_price CHECK (room_price > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='入住单表';


CREATE TABLE charge (
    charge_id   INT          NOT NULL AUTO_INCREMENT COMMENT '费用编号',
    checkin_id  INT          NOT NULL                COMMENT '入住单号',
    item_name   VARCHAR(30)  NOT NULL                COMMENT '费用项目',
    amount      DECIMAL(8,2) NOT NULL                COMMENT '金额',
    charge_time DATETIME     NOT NULL                COMMENT '发生时间，由应用写入',
    PRIMARY KEY (charge_id),
    KEY idx_charge_ci (checkin_id),
    CONSTRAINT fk_charge_ci FOREIGN KEY (checkin_id) REFERENCES check_in (checkin_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT ck_amount CHECK (amount > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='消费明细表';


-- ------------------------------------------------------------
-- 二、建视图
-- ------------------------------------------------------------

-- 房态视图：房间 + 房型，给客房管理页用
CREATE OR REPLACE VIEW v_room_status AS
SELECT r.room_no     AS 房号,
       r.floor_no    AS 楼层,
       t.type_name   AS 房型,
       t.price       AS 单价,
       r.room_status AS 状态,
       r.note        AS 备注
FROM room r
JOIN room_type t ON r.type_id = t.type_id
ORDER BY r.room_no;


-- 入住率视图：首页仪表盘四个卡片用
CREATE OR REPLACE VIEW v_occupancy AS
SELECT COUNT(*)                   AS 总房间数,
       SUM(room_status = '已入住') AS 已入住,
       SUM(room_status = '空闲')   AS 空闲,
       SUM(room_status = '待清扫') AS 待清扫,
       SUM(room_status = '维修')   AS 维修,
       ROUND(SUM(room_status = '已入住') / COUNT(*) * 100, 1) AS 入住率
FROM room;


-- 营收视图：报表页用。只统计已退房的入住单，没结账的不算收入。
-- 晚数按实际离店日期算（至少 1 晚），单价取入住单上记下的开房时价格。
-- 在住客人到目前为止的账单不在这里：那需要知道“现在”，由应用的领域层计算。
CREATE OR REPLACE VIEW v_revenue AS
SELECT c.checkin_id          AS 入住单号,
       c.room_no             AS 房号,
       g.guest_name          AS 客人,
       t.type_name           AS 房型,
       c.checkin_time        AS 入住时间,
       c.actual_leave        AS 离店时间,
       c.room_price          AS 单价,
       GREATEST(DATEDIFF(c.actual_leave, c.checkin_time), 1) AS 晚数,
       c.room_price * GREATEST(DATEDIFF(c.actual_leave, c.checkin_time), 1) AS 房费,
       IFNULL(SUM(ch.amount), 0) AS 消费,
       c.room_price * GREATEST(DATEDIFF(c.actual_leave, c.checkin_time), 1)
         + IFNULL(SUM(ch.amount), 0) AS 合计
FROM check_in c
JOIN guest g        ON c.guest_id = g.guest_id
JOIN room r         ON c.room_no  = r.room_no
JOIN room_type t    ON r.type_id  = t.type_id
LEFT JOIN charge ch ON ch.checkin_id = c.checkin_id
WHERE c.ci_status = '已退房'
GROUP BY c.checkin_id, c.room_no, g.guest_name, t.type_name,
         c.checkin_time, c.actual_leave, c.room_price
ORDER BY c.checkin_id DESC;


-- ------------------------------------------------------------
-- 三、存储过程：退房结算
-- ------------------------------------------------------------

DROP PROCEDURE IF EXISTS sp_checkout;

DELIMITER $$

-- 退房结算。应用程序的账单在领域层计算，不调用本过程；
-- 它是数据库层面独立可用的退房方式，可在 SQL 客户端里直接调用。
-- p_now 是退房时刻，由调用者给出；本过程不自己取当前时间。
-- 成功时 p_msg 为 '退房成功'，各项金额分别返回；
-- 失败时 p_msg 说明原因，其余输出为 NULL。
-- p_balance = 押金 - 合计：正数是应退给客人的，负数是客人还要补的。
CREATE PROCEDURE sp_checkout(
    IN  p_checkin_id INT,
    IN  p_now        DATETIME,
    OUT p_nights     INT,
    OUT p_room_fee   DECIMAL(10,2),
    OUT p_charges    DECIMAL(10,2),
    OUT p_total      DECIMAL(10,2),
    OUT p_deposit    DECIMAL(8,2),
    OUT p_balance    DECIMAL(10,2),
    OUT p_msg        VARCHAR(200)
)
BEGIN
    DECLARE v_status  VARCHAR(10);
    DECLARE v_room    VARCHAR(10);
    DECLARE v_price   DECIMAL(8,2);
    DECLARE v_checkin DATETIME;

    -- 任何 SQL 异常都回滚，保证退房要么全成功、要么全不变
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        SET p_nights = NULL, p_room_fee = NULL, p_charges = NULL,
            p_total = NULL, p_deposit = NULL, p_balance = NULL;
        SET p_msg = '结算失败，已回滚';
    END;

    SET p_nights = NULL, p_room_fee = NULL, p_charges = NULL,
        p_total = NULL, p_deposit = NULL, p_balance = NULL;

    START TRANSACTION;

    -- 单价用入住单上记下的开房时价格，不再去查房型表
    SELECT c.ci_status, c.room_no, c.room_price, c.deposit, c.checkin_time,
           GREATEST(DATEDIFF(p_now, c.checkin_time), 1)
      INTO v_status, v_room, v_price, p_deposit, v_checkin, p_nights
      FROM check_in c
     WHERE c.checkin_id = p_checkin_id
       FOR UPDATE;

    IF v_status IS NULL THEN
        SET p_nights = NULL, p_deposit = NULL;
        SET p_msg = CONCAT('入住单 ', p_checkin_id, ' 不存在');
        ROLLBACK;
    ELSEIF v_status <> '在住' THEN
        SET p_nights = NULL, p_deposit = NULL;
        SET p_msg = CONCAT('该单状态为「', v_status, '」，不能退房');
        ROLLBACK;
    ELSEIF p_now IS NULL OR p_now < v_checkin THEN
        SET p_nights = NULL, p_deposit = NULL;
        SET p_msg = '退房时刻不能为空，也不能早于入住时间';
        ROLLBACK;
    ELSE
        SET p_room_fee = v_price * p_nights;
        SELECT IFNULL(SUM(amount), 0) INTO p_charges
          FROM charge WHERE checkin_id = p_checkin_id;
        SET p_total   = p_room_fee + p_charges;
        SET p_balance = p_deposit - p_total;

        UPDATE check_in SET actual_leave = p_now, ci_status = '已退房'
         WHERE checkin_id = p_checkin_id;
        UPDATE room SET room_status = '待清扫' WHERE room_no = v_room;

        COMMIT;
        SET p_msg = '退房成功';
    END IF;
END$$

DELIMITER ;


-- ------------------------------------------------------------
-- 四、触发器：同一房间不能重复开房
-- ------------------------------------------------------------

DROP TRIGGER IF EXISTS trg_checkin_no_double;

DELIMITER $$

CREATE TRIGGER trg_checkin_no_double
BEFORE INSERT ON check_in
FOR EACH ROW
BEGIN
    IF NEW.ci_status = '在住' AND EXISTS (
        SELECT 1 FROM check_in
         WHERE room_no = NEW.room_no AND ci_status = '在住'
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = '该房间已有在住客人，不能重复开房';
    END IF;
END$$

DELIMITER ;


-- ------------------------------------------------------------
-- 自检：确认 7 表 + 3 视图都在
-- ------------------------------------------------------------
SELECT TABLE_NAME AS 对象, TABLE_TYPE AS 类型
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = 'hotel_manage'
ORDER BY TABLE_TYPE, TABLE_NAME;