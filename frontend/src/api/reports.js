import { get } from './http'

/**
 * 营收报表（对应视图 v_revenue），按退房日期统计。
 * 返回 {
 *   summary: { stay_count, nights, room_fee, charges, total },
 *   by_day:  [{ date, room_fee, charges, total }],
 *   by_type: [{ type_id, type_name, stay_count, nights, room_fee, charges, total }]
 * }
 */
export const getRevenue = (fromDate, toDate) => get('/api/reports/revenue', { from: fromDate, to: toDate })
