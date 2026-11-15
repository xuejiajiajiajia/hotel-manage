// 占位数据，内容取自 sql/default_data.sql 和 sql/demo_data.sql。
// createDb(today) 按给定的“今天”生成一份全新的数据：日期都按它前后偏移，哪天打开都不会过期。
// 占位后端（server.js）用它建“真实数据”；推演副本是那份数据在创建时刻的拷贝。
// 数据只存在内存里：页面上的操作会改动它，刷新页面后恢复初始状态。

import { addDays } from '../utils/date'

export function createDb(T) {
  const d = (offset) => addDays(T, offset)
  const dt = (offset, hm) => `${d(offset)} ${hm}:00`

  const roomTypes = [
    { type_id: 1, type_name: '标准间', bed_count: 2, max_guests: 2, price: 288, description: '两张1.2米单人床' },
    { type_id: 2, type_name: '大床房', bed_count: 1, max_guests: 2, price: 358, description: '一张1.8米大床' },
    { type_id: 3, type_name: '双床房', bed_count: 2, max_guests: 3, price: 328, description: '两张1.2米床，可加床' },
    { type_id: 4, type_name: '豪华套房', bed_count: 2, max_guests: 4, price: 688, description: '一室一厅，含会客区' },
  ]

  const rooms = [
    { room_no: '301', floor_no: 3, type_id: 1, room_status: '空闲', note: null },
    { room_no: '302', floor_no: 3, type_id: 1, room_status: '已入住', note: null },
    { room_no: '303', floor_no: 3, type_id: 1, room_status: '待清扫', note: '客人刚退房' },
    { room_no: '304', floor_no: 3, type_id: 3, room_status: '已入住', note: null },
    { room_no: '305', floor_no: 3, type_id: 3, room_status: '维修', note: '空调故障，报修中' },
    { room_no: '501', floor_no: 5, type_id: 2, room_status: '已入住', note: null },
    { room_no: '502', floor_no: 5, type_id: 2, room_status: '空闲', note: null },
    { room_no: '503', floor_no: 5, type_id: 2, room_status: '空闲', note: null },
    { room_no: '801', floor_no: 8, type_id: 4, room_status: '空闲', note: null },
    { room_no: '802', floor_no: 8, type_id: 4, room_status: '已入住', note: null },
  ]

  const guests = [
    { guest_id: 1, id_card: '440101199001011234', guest_name: '张三', gender: '男', phone: '13800000001', member_level: '金卡' },
    { guest_id: 2, id_card: '440101199202022345', guest_name: '李四', gender: '女', phone: '13800000002', member_level: '普通' },
    { guest_id: 3, id_card: '440101199303033456', guest_name: '王五', gender: '男', phone: '13800000003', member_level: '银卡' },
    { guest_id: 4, id_card: '440101199404044567', guest_name: '赵六', gender: '女', phone: '13800000004', member_level: '普通' },
    { guest_id: 5, id_card: '440101199505055678', guest_name: '孙七', gender: '男', phone: '13800000005', member_level: '金卡' },
    { guest_id: 6, id_card: '440101199606066789', guest_name: '周八', gender: '女', phone: '13800000006', member_level: '普通' },
    { guest_id: 7, id_card: '440101199707077890', guest_name: '吴九', gender: '男', phone: '13800000007', member_level: '普通' },
    { guest_id: 8, id_card: null, guest_name: 'John Smith', gender: '男', phone: '13900000008', member_level: '普通' },
  ]

  // 密码只用于占位登录。真实后端只存哈希，也不会把密码返回给前端。
  const users = [
    { user_id: 1, account: 'admin', password: 'admin123', real_name: '系统管理员', role: '管理员' },
    { user_id: 2, account: 'front01', password: '123456', real_name: '前台小王', role: '前台' },
    { user_id: 3, account: 'front02', password: '123456', real_name: '前台小李', role: '前台' },
  ]

  const reservations = [
    { res_id: 1, guest_id: 3, type_id: 1, arrive_date: d(4), leave_date: d(6), room_count: 2, opened_count: 0, status: '已预订' },
    { res_id: 2, guest_id: 4, type_id: 2, arrive_date: d(2), leave_date: d(3), room_count: 1, opened_count: 0, status: '已预订' },
    { res_id: 3, guest_id: 5, type_id: 4, arrive_date: d(9), leave_date: d(11), room_count: 1, opened_count: 0, status: '已预订' },
    { res_id: 4, guest_id: 6, type_id: 1, arrive_date: d(-6), leave_date: d(-5), room_count: 1, opened_count: 0, status: '已取消' },
    // 今天抵店、订了 2 间大床房：用来演示“办理入住时一次选多间房”
    { res_id: 5, guest_id: 7, type_id: 2, arrive_date: d(0), leave_date: d(2), room_count: 2, opened_count: 0, status: '已预订' },
  ]

  let chargeSeq = 0
  const charge = (item_name, amount, charge_time) => ({ charge_id: ++chargeSeq, item_name, amount, charge_time })

  const stays = [
    {
      stay_id: 1, guest_id: 1, room_no: '302', operator_id: 2, res_id: null, room_price: 288,
      checkin_time: dt(-2, '14:20'), expect_leave: d(1), actual_leave: null, deposit: 500, status: '在住',
      charges: [charge('迷你吧-矿泉水', 5, dt(-2, '21:30')), charge('洗衣服务', 30, dt(-1, '10:05'))],
    },
    {
      stay_id: 2, guest_id: 2, room_no: '304', operator_id: 2, res_id: null, room_price: 328,
      checkin_time: dt(-1, '09:10'), expect_leave: d(0), actual_leave: null, deposit: 300, status: '在住',
      charges: [charge('餐厅午餐', 88, dt(-1, '12:40'))],
    },
    {
      // 预计昨天离店但还没退房：演示“超期未退”
      stay_id: 3, guest_id: 5, room_no: '501', operator_id: 3, res_id: null, room_price: 358,
      checkin_time: dt(-4, '18:00'), expect_leave: d(-1), actual_leave: null, deposit: 800, status: '在住',
      charges: [charge('温泉门票', 200, dt(-3, '16:00')), charge('洗衣服务', 45, dt(-2, '09:20'))],
    },
    {
      stay_id: 4, guest_id: 8, room_no: '802', operator_id: 3, res_id: null, room_price: 688,
      checkin_time: dt(-3, '20:30'), expect_leave: d(4), actual_leave: null, deposit: 1000, status: '在住',
      charges: [charge('迷你吧-红酒', 168, dt(-3, '22:10'))],
    },
    {
      stay_id: 5, guest_id: 3, room_no: '303', operator_id: 2, res_id: null, room_price: 288,
      checkin_time: dt(-8, '15:00'), expect_leave: d(-6), actual_leave: dt(-6, '11:30'), deposit: 400, status: '已退房',
      charges: [charge('餐厅晚餐', 120, dt(-8, '19:00')), charge('洗衣服务', 25, dt(-7, '08:30'))],
    },
  ]

  // 再补一些已退房的历史入住单，让营收报表有内容可看：[房号, 客人, 入住偏移, 退房偏移, 消费]
  const history = [
    ['301', 1, -13, -11, [['餐厅晚餐', 136]]],
    ['502', 4, -12, -11, []],
    ['801', 6, -11, -9, [['迷你吧-红酒', 168], ['洗衣服务', 40]]],
    ['304', 7, -10, -8, [['餐厅午餐', 76]]],
    ['503', 1, -9, -7, [['温泉门票', 200]]],
    ['301', 4, -7, -5, [['迷你吧-矿泉水', 10]]],
    ['802', 2, -6, -4, [['餐厅晚餐', 258], ['洗衣服务', 30]]],
    ['502', 6, -5, -3, []],
    ['801', 3, -4, -2, [['温泉门票', 400]]],
    ['503', 7, -3, -1, [['餐厅午餐', 92]]],
    ['303', 6, -2, 0, [['洗衣服务', 30]]],
  ]
  for (const [room_no, guest_id, inOffset, outOffset, items] of history) {
    const room = rooms.find((r) => r.room_no === room_no)
    stays.push({
      stay_id: stays.length + 1, guest_id, room_no, operator_id: 2 + (stays.length % 2), res_id: null,
      room_price: roomTypes.find((t) => t.type_id === room.type_id).price,
      checkin_time: dt(inOffset, '15:10'), expect_leave: d(outOffset),
      actual_leave: dt(outOffset, outOffset === 0 ? '09:40' : '11:20'),
      deposit: 500, status: '已退房',
      charges: items.map(([name, amount]) => charge(name, amount, dt(inOffset, '19:30'))),
    })
  }

  return {
    roomTypes, rooms, guests, users, reservations, stays,
    // 各表下一个自增编号
    seq: {
      type_id: roomTypes.length,
      guest_id: guests.length,
      user_id: users.length,
      res_id: reservations.length,
      stay_id: stays.length,
      charge_id: chargeSeq,
    },
  }
}
