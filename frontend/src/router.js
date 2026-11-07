import { createRouter, createWebHistory } from 'vue-router'
import { useAuth } from './stores/auth'

const routes = [
  { path: '/dang-nhap', component: () => import('./views/Login.vue'), meta: { public: true } },
  { path: '/', component: () => import('./views/Dashboard.vue'), meta: { title: 'Tổng quan' } },
  { path: '/ban-do', component: () => import('./views/MapView.vue'), meta: { title: 'Bản đồ tra cứu', full: true } },
  { path: '/nguon', component: () => import('./views/Sources.vue'), meta: { title: 'Nguồn dữ liệu' } },
  { path: '/nguon/:id', component: () => import('./views/SourceDetail.vue'), meta: { title: 'Chi tiết nguồn', parent: '/nguon' } },
  { path: '/dot-khao-sat', component: () => import('./views/Surveys.vue'), meta: { title: 'Đợt khảo sát' } },
  { path: '/nhap', component: () => import('./views/Import.vue'), meta: { title: 'Nhập dữ liệu', editor: true } },
]
const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach(async (to) => {
  const auth = useAuth()
  await auth.restore()
  if (!to.meta.public && !auth.user) return '/dang-nhap'
  if (to.meta.editor && !auth.isEditor) return '/'
})
export default router
