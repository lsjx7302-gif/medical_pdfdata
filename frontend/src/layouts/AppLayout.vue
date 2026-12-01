<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowDown, DataAnalysis, Expand, Fold } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { usePermission } from '@/composables/usePermission'
import { navigation, type NavItem } from '@/navigation'
import { ROLE_LABELS } from '@/auth/permissions'
import { errorMessage } from '@/api/client'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const { can } = usePermission()

const collapsed = ref(false)

const items = computed<NavItem[]>(() =>
  navigation
    .map((item) => ({
      ...item,
      children: item.children?.filter((child) => can(child.action))
    }))
    .filter((item) =>
      item.children ? item.children.length > 0 : can(item.action)
    )
)

const roleLabel = computed(() =>
  auth.user ? ROLE_LABELS[auth.user.role] : ''
)
const displayName = computed(
  () => auth.user?.displayName || auth.user?.username || '用户'
)
const avatarText = computed(() =>
  displayName.value.slice(0, 1).toUpperCase()
)
const asideWidth = computed(() =>
  collapsed.value ? '64px' : '224px'
)

function trailFor(path: string): string[] {
  for (const item of navigation) {
    if (path === item.path) {
      return [item.title]
    }
    if (item.children) {
      const child = item.children.find(
        (candidate) =>
          path === candidate.path || path.startsWith(`${candidate.path}/`)
      )
      if (child) {
        return [item.title, child.title]
      }
    }
    if (path.startsWith(`${item.path}/`)) {
      return [item.title]
    }
  }
  return []
}

const breadcrumbs = computed<string[]>(() => {
  const title = String(route.meta.title ?? '')
  const trail = trailFor(route.path)
  if (trail.length === 0) {
    return title ? [title] : []
  }
  if (trail[trail.length - 1] === title) {
    return trail
  }
  return title ? [...trail, title] : trail
})

let media: MediaQueryList | null = null

function syncCollapsed(event: MediaQueryList | MediaQueryListEvent): void {
  if (event.matches) {
    collapsed.value = true
  }
}

onMounted(() => {
  media = window.matchMedia('(max-width: 900px)')
  syncCollapsed(media)
  media.addEventListener('change', syncCollapsed)
})

onUnmounted(() => {
  media?.removeEventListener('change', syncCollapsed)
})

async function logout(): Promise<void> {
  try {
    await auth.logout()
    await router.push('/login')
  } catch (error) {
    ElMessage.error(errorMessage(error))
  }
}
</script>

<template>
  <el-container class="app-shell">
    <el-aside
      :width="asideWidth"
      class="app-aside"
      :class="{ 'is-collapsed': collapsed }"
    >
      <div class="brand">
        <span class="brand-mark">
          <el-icon><DataAnalysis /></el-icon>
        </span>
        <span v-show="!collapsed" class="brand-text">医疗数据管理</span>
      </div>
      <el-menu
        :default-active="route.path"
        :collapse="collapsed"
        :collapse-transition="false"
        router
        class="app-menu"
      >
        <template v-for="item in items" :key="item.path">
          <el-sub-menu v-if="item.children" :index="item.path">
            <template #title>
              <el-icon><component :is="item.icon" /></el-icon>
              <span>{{ item.title }}</span>
            </template>
            <el-menu-item
              v-for="child in item.children"
              :key="child.path"
              :index="child.path"
            >
              {{ child.title }}
            </el-menu-item>
          </el-sub-menu>
          <el-menu-item v-else :index="item.path">
            <el-icon><component :is="item.icon" /></el-icon>
            <span>{{ item.title }}</span>
          </el-menu-item>
        </template>
      </el-menu>
      <div v-show="!collapsed" class="aside-footer">医疗数据管理控制台</div>
    </el-aside>

    <el-container>
      <el-header class="app-header">
        <div class="header-left">
          <el-tooltip
            :content="collapsed ? '展开菜单' : '收起菜单'"
            placement="bottom"
          >
            <el-button
              text
              aria-label="切换菜单"
              class="collapse-button"
              :icon="collapsed ? Expand : Fold"
              @click="collapsed = !collapsed"
            />
          </el-tooltip>
          <el-breadcrumb separator="/" class="header-breadcrumb">
            <el-breadcrumb-item
              v-for="(crumb, index) in breadcrumbs"
              :key="`${crumb}-${index}`"
            >
              {{ crumb }}
            </el-breadcrumb-item>
          </el-breadcrumb>
        </div>
        <el-dropdown trigger="click">
          <span class="user-chip">
            <el-avatar :size="30" class="avatar">{{ avatarText }}</el-avatar>
            <span class="user-meta">
              <span class="user-name">{{ displayName }}</span>
              <span class="user-role">{{ roleLabel }}</span>
            </span>
            <el-icon class="user-caret"><ArrowDown /></el-icon>
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item disabled>{{ roleLabel }}</el-dropdown-item>
              <el-dropdown-item divided @click="logout">
                退出登录
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </el-header>
      <el-main class="app-main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>
