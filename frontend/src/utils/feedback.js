import { ElMessage, ElMessageBox } from 'element-plus'

/**
 * 执行一次接口调用。失败时把后端返回的中文提示显示出来，页面不用各自写 try/catch。
 * 返回 { ok, data }。
 */
export async function attempt(fn, successMessage) {
  try {
    const data = await fn()
    if (successMessage) ElMessage.success(successMessage)
    return { ok: true, data }
  } catch (e) {
    ElMessage.error({ message: e.message || '操作失败', duration: 5000, showClose: true })
    return { ok: false }
  }
}

export async function confirm(message, title = '请确认') {
  try {
    await ElMessageBox.confirm(message, title, { type: 'warning', confirmButtonText: '确定', cancelButtonText: '取消' })
    return true
  } catch {
    return false
  }
}

/** 弹出输入框，取消时返回 null */
export async function prompt(message, title, options = {}) {
  try {
    const { value } = await ElMessageBox.prompt(message, title, {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      ...options,
    })
    return value ?? ''
  } catch {
    return null
  }
}
