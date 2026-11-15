import { createRouter, createWebHashHistory } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../stores/auth'
import { getClock } from '../api/clock'
import { clock } from '../clock'

// meta.admin 为 true 的页面只有管理员能进；meta.menu 决定是否出现在左侧菜单里
export const pages = [
  { path: '', name: 'dashboard', component: () => import('../views/DashboardView.vue'), meta: { title: '首页', icon: 'HomeFilled', menu: true } },
  { path: 'availability', name: 'availability', component: () => import('../views/AvailabilityView.vue'), meta: { title: '房量查询', icon: 'Calendar', menu: true } },
  { path: 'reservations', name: 'reservations', component: () => import('../views/ReservationsView.vue'), meta: { title: '预订管理', icon: 'Tickets', menu: true } },
  { path: 'stays', name: 'stays', component: () => import('../views/StaysView.vue'), meta: { title: '入住管理', icon: 'Key', menu: true } },
  { path: 'stays/:id', name: 'stay-detail', component: () => import('../views/StayDetailView.vue'), meta: { title: '入住单', active: 'stays' } },
  { path: 'guests', name: 'guests', component: () => import('../views/GuestsView.vue'), meta: { title: '客人管理', icon: 'User', menu: true } },
  { path: 'rooms', name: 'rooms', component: () => import('../views/RoomsView.vue'), meta: { title: '客房管理', icon: 'OfficeBuilding', menu: true, admin: true } },
  { path: 'revenue', name: 'revenue', component: () => import('../views/RevenueView.vue'), meta: { title: '营收报表', icon: 'TrendCharts', menu: true, admin: true } },
  { path: 'users', name: 'users', component: () => import('../views/UsersView.vue'), meta: { title: '操作员管理', icon: 'UserFilled', menu: true, admin: true } },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('../views/LoginView.vue'), meta: { public: true } },
    { path: '/', component: () => import('../layouts/MainLayout.vue'), children: pages },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  // 页面刚打开时先向后端要一次时间：之后各页面的“今天”和表单默认日期都靠它
  if (!clock.now) await getClock().catch(() => {})
  if (!auth.loaded) await auth.restore()
  if (to.meta.public) return auth.user && to.name === 'login' ? { name: 'dashboard' } : true
  if (!auth.user) return { name: 'login', query: to.fullPath === '/' ? {} : { redirect: to.fullPath } }
  if (to.meta.admin && !auth.isAdmin) {
    ElMessage.warning('该页面只有管理员可以访问')
    return { name: 'dashboard' }
  }
  return true
})

export default router
