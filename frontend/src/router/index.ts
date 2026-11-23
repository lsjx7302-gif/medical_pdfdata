import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { roleCan, type Action } from '@/auth/permissions'
import { useAuthStore } from '@/stores/auth'
import AppLayout from '@/layouts/AppLayout.vue'
import LoginView from '@/views/auth/LoginView.vue'
import DashboardView from '@/views/dashboard/DashboardView.vue'
import PatientListView from '@/views/patients/PatientListView.vue'
import PatientDetailView from '@/views/patients/PatientDetailView.vue'
import VisitListView from '@/views/visits/VisitListView.vue'
import VisitDetailView from '@/views/visits/VisitDetailView.vue'
import PlaceholderView from '@/views/PlaceholderView.vue'
import ForbiddenView from '@/views/ForbiddenView.vue'

declare module 'vue-router' {
  interface RouteMeta {
    requiresAuth?: boolean
    title?: string
    description?: string
    milestone?: string
    action?: Action
  }
}

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    component: LoginView,
    meta: { requiresAuth: false, title: '登录' }
  },
  {
    path: '/',
    component: AppLayout,
    meta: { requiresAuth: true },
    children: [
      { path: '', redirect: '/dashboard' },
      {
        path: 'dashboard',
        component: DashboardView,
        meta: { title: '工作台', action: 'dashboard.read' }
      },
      {
        path: 'patients',
        component: PatientListView,
        meta: { title: '患者管理', action: 'patient.read' }
      },
      {
        path: 'patients/:patientId',
        component: PatientDetailView,
        meta: { title: '患者详情', action: 'patient.read' }
      },
      {
        path: 'visits',
        component: VisitListView,
        meta: { title: '住院管理', action: 'visit.read' }
      },
      {
        path: 'visits/:visitId',
        component: VisitDetailView,
        meta: { title: '住院详情', action: 'visit.read' }
      },
      {
        path: 'extractions',
        component: PlaceholderView,
        meta: {
          title: '抽取管理',
          description: '上传 PDF、查看抽取历史和结果。计划在 M3 交付。',
          milestone: 'M3',
          action: 'extraction.read'
        }
      },
      {
        path: 'reviews',
        component: PlaceholderView,
        meta: {
          title: '审核工作台',
          description: '审核队列、任务详情、认领/通过/驳回/修正。计划在 M2 交付。',
          milestone: 'M2',
          action: 'review.read'
        }
      },
      {
        path: 'reviews/:reviewId',
        component: PlaceholderView,
        meta: {
          title: '审核任务详情',
          description: '任务证据、关联临床行、修正与重建结果。计划在 M2 交付。',
          milestone: 'M2',
          action: 'review.read'
        }
      },
      {
        path: 'manual-changes',
        component: PlaceholderView,
        meta: {
          title: '修正管理',
          description: '人工修正列表、孤儿修正、退役与恢复。计划在 M3 交付。',
          milestone: 'M3',
          action: 'manualchange.read'
        }
      },
      {
        path: 'rebuilds',
        component: PlaceholderView,
        meta: {
          title: '重建管理',
          description: '重建任务历史与状态。计划在 M3 交付。',
          milestone: 'M3',
          action: 'rebuild.read'
        }
      },
      {
        path: 'terminology/reviews',
        component: PlaceholderView,
        meta: {
          title: '术语审核',
          description: '术语待审核队列、概念搜索与结论提交。计划在 M3 交付。',
          milestone: 'M3',
          action: 'terminology.read'
        }
      },
      {
        path: 'terminology/concepts',
        component: PlaceholderView,
        meta: {
          title: '概念库',
          description: '标准概念搜索与详情。计划在 M3 交付。',
          milestone: 'M3',
          action: 'terminology.read'
        }
      },
      {
        path: 'terminology/catalog',
        component: PlaceholderView,
        meta: {
          title: '术语目录导入',
          description: '从 Python 导入完整术语目录并查看当前版本。计划在 M3 交付。',
          milestone: 'M3',
          action: 'catalog.import'
        }
      },
      {
        path: 'users',
        component: PlaceholderView,
        meta: {
          title: '用户管理',
          description: '创建账号、分配角色、启停与重置密码。计划在 M2 交付。',
          milestone: 'M2',
          action: 'user.manage'
        }
      },
      {
        path: 'audit',
        component: PlaceholderView,
        meta: {
          title: '审计日志',
          description: '审计日志筛选与详情。计划在 M3 交付。',
          milestone: 'M3',
          action: 'audit.read'
        }
      },
      {
        path: 'system',
        component: PlaceholderView,
        meta: {
          title: '系统状态',
          description: 'Java/Python/数据库健康与版本。计划在 M3/P1 交付。',
          milestone: 'M3',
          action: 'system.read'
        }
      }
    ]
  },
  {
    path: '/forbidden',
    component: ForbiddenView,
    meta: { requiresAuth: true, title: '无权访问' }
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/dashboard'
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!auth.initialized) {
    await auth.bootstrap()
  }
  if (to.meta.requiresAuth !== false && !auth.isAuthenticated) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (to.meta.action && !roleCan(to.meta.action, auth.user?.role)) {
    return { path: '/forbidden' }
  }
  if (to.path === '/login' && auth.isAuthenticated) {
    return { path: '/dashboard' }
  }
  return true
})

export default router
