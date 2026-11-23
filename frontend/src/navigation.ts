import type { Component } from 'vue'
import {
  Checked,
  Collection,
  DataAnalysis,
  Document,
  EditPen,
  Monitor,
  Refresh,
  Setting,
  Tickets,
  UploadFilled,
  User
} from '@element-plus/icons-vue'
import type { Action } from '@/auth/permissions'

export interface NavItem {
  path: string
  title: string
  icon: Component
  action: Action
  children?: NavItem[]
}

export const navigation: NavItem[] = [
  {
    path: '/dashboard',
    title: '工作台',
    icon: DataAnalysis,
    action: 'dashboard.read'
  },
  {
    path: '/patients',
    title: '患者管理',
    icon: User,
    action: 'patient.read'
  },
  {
    path: '/visits',
    title: '住院管理',
    icon: Tickets,
    action: 'visit.read'
  },
  {
    path: '/extractions',
    title: '抽取管理',
    icon: UploadFilled,
    action: 'extraction.read'
  },
  {
    path: '/reviews',
    title: '审核工作台',
    icon: Checked,
    action: 'review.read'
  },
  {
    path: '/manual-changes',
    title: '修正管理',
    icon: EditPen,
    action: 'manualchange.read'
  },
  {
    path: '/rebuilds',
    title: '重建管理',
    icon: Refresh,
    action: 'rebuild.read'
  },
  {
    path: '/terminology',
    title: '术语管理',
    icon: Collection,
    action: 'terminology.read',
    children: [
      {
        path: '/terminology/reviews',
        title: '术语审核',
        icon: Collection,
        action: 'terminology.read'
      },
      {
        path: '/terminology/concepts',
        title: '概念库',
        icon: Collection,
        action: 'terminology.read'
      },
      {
        path: '/terminology/catalog',
        title: '目录导入',
        icon: Collection,
        action: 'catalog.import'
      }
    ]
  },
  {
    path: '/users',
    title: '用户管理',
    icon: Setting,
    action: 'user.manage'
  },
  {
    path: '/audit',
    title: '审计日志',
    icon: Document,
    action: 'audit.read'
  },
  {
    path: '/system',
    title: '系统状态',
    icon: Monitor,
    action: 'system.read'
  }
]
