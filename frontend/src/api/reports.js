import { get } from './http'

/**
 * 营收报表（对应视图 v_revenue），按退房日期统计。只统计已退房结算的入住单，在住的不算收入。
 * 返回 {
 *   summary: { stay_count, nights, room_fee, charges, total },
 *   by_day:  [{ date, room_fee, charges, total }],
 *   by_type: [{ type_id, type_name, stay_count, nights, room_fee, charges, total }]
 * }
 */
/**
 * 在住客人的预计收入：按“如果现在退房”的账单估算，还没结账，不计入营收。
 * 返回 { stay_count, room_fee, charges, total }
 */
export const getInHouseEstimate = () => get('/api/reports/in-house-estimate')

export const getRevenue = (fromDate, toDate) => get('/api/reports/revenue', { from: fromDate, to: toDate })
