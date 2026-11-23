<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { usePermission } from '@/composables/usePermission'
import { navigation, type NavItem } from '@/navigation'
import { ROLE_LABELS } from '@/auth/permissions'
import { errorMessage } from '@/api/client'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const { can } = usePermission()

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
  () => auth.user?.displayName || auth.user?.username || ''
)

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
    <el-aside width="220px" class="app-aside">
      <div class="brand">医疗数据管理</div>
      <el-menu :default-active="route.path" router class="app-menu">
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
    </el-aside>

    <el-container>
      <el-header class="app-header">
        <div class="page-title">{{ route.meta.title || '' }}</div>
        <el-dropdown>
          <span class="user-chip">
            {{ displayName }}
            <el-tag size="small" type="info">{{ roleLabel }}</el-tag>
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item @click="logout">退出登录</el-dropdown-item>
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
