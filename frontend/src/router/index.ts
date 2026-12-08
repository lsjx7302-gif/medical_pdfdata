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
import VisitReportView from '@/views/visits/VisitReportView.vue'
import VisitSourceView from '@/views/visits/VisitSourceView.vue'
import ExtractionListView from '@/views/extractions/ExtractionListView.vue'
import ExtractionDetailView from '@/views/extractions/ExtractionDetailView.vue'
import SystemStatusView from '@/views/system/SystemStatusView.vue'
import ReviewListView from '@/views/reviews/ReviewListView.vue'
import ReviewDetailView from '@/views/reviews/ReviewDetailView.vue'
import UserListView from '@/views/users/UserListView.vue'
import ManualChangeListView from '@/views/manualchanges/ManualChangeListView.vue'
import RebuildListView from '@/views/rebuilds/RebuildListView.vue'
import AuditLogListView from '@/views/audit/AuditLogListView.vue'
import TerminologyReviewListView from '@/views/terminology/TerminologyReviewListView.vue'
import ConceptLibraryView from '@/views/terminology/ConceptLibraryView.vue'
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
        path: 'visits/:visitId/report',
        component: VisitReportView,
        meta: { title: '病历摘要报告', action: 'visit.read' }
      },
      {
        path: 'visits/:visitId/source',
        component: VisitSourceView,
        meta: { title: '原文/PDF 对照', action: 'artifact.download' }
      },
      {
        path: 'extractions',
        component: ExtractionListView,
        meta: { title: '抽取管理', action: 'extraction.read' }
      },
      {
        path: 'extractions/:jobId',
        component: ExtractionDetailView,
        meta: { title: '抽取任务详情', action: 'extraction.read' }
      },
      {
        path: 'reviews',
        component: ReviewListView,
        meta: { title: '审核工作台', action: 'review.read' }
      },
      {
        path: 'reviews/:reviewId',
        component: ReviewDetailView,
        meta: { title: '审核任务详情', action: 'review.read' }
      },
      {
        path: 'manual-changes',
        component: ManualChangeListView,
        meta: { title: '修正管理', action: 'manualchange.read' }
      },
      {
        path: 'rebuilds',
        component: RebuildListView,
        meta: { title: '重建管理', action: 'rebuild.read' }
      },
      {
        path: 'terminology/reviews',
        component: TerminologyReviewListView,
        meta: { title: '术语审核', action: 'terminology.read' }
      },
      {
        path: 'terminology/concepts',
        component: ConceptLibraryView,
        meta: { title: '概念库', action: 'terminology.read' }
      },
      {
        path: 'users',
        component: UserListView,
        meta: { title: '用户管理', action: 'user.manage' }
      },
      {
        path: 'audit',
        component: AuditLogListView,
        meta: { title: '审计日志', action: 'audit.read' }
      },
      {
        path: 'system',
        component: SystemStatusView,
        meta: { title: '系统状态', action: 'system.read' }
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
