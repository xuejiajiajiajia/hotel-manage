import { get } from './http'

/**
 * 各房型在一段日期内还能卖几间（取最紧张的一晚）。
 * excludeResId：修改某张预订时，不把它自己算进“已订”。
 * 返回 [{ type_id, type_name, price, remaining }]
 */
export const getRemainingByType = (arriveDate, leaveDate, excludeResId) =>
  get('/api/availability', { arrive_date: arriveDate, leave_date: leaveDate, exclude_res_id: excludeResId })

/** 某房型每一晚的房量。返回 [{ night, sellable, reserved, occupied, remaining }] */
export const getNightly = (typeId, arriveDate, leaveDate) =>
  get(`/api/availability/${typeId}/nightly`, { arrive_date: arriveDate, leave_date: leaveDate })
