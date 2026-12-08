<script setup lang="ts">
import { computed, markRaw, onMounted, reactive, ref, type Component } from 'vue'
import { useRouter } from 'vue-router'
import { Checked, Collection, Tickets, User } from '@element-plus/icons-vue'
import { getDashboardSummary } from '@/api/dashboard'
import { errorMessage } from '@/api/client'
import type { DashboardSummary } from '@/api/types'
import type { Action } from '@/auth/permissions'
import { useAuthStore } from '@/stores/auth'
import { usePermission } from '@/composables/usePermission'

interface StatCard {
  key: string
  title: string
  value: number
  icon: Component
  tone: 'blue' | 'teal' | 'amber' | 'rose'
  action: Action
  to: string
}

const auth = useAuthStore()
const router = useRouter()
const { can } = usePermission()

const loading = ref(true)
const error = ref('')
const summary = ref<DashboardSummary | null>(null)
const stats = reactive({
  patients: 0,
  visits: 0,
  reviews: 0,
  terminology: 0
})

const displayName = computed(
  () => auth.user?.displayName || auth.user?.username || '用户'
)

const today = computed(() =>
  new Date().toLocaleDateString('zh-CN', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    weekday: 'long'
  })
)

const statCards = computed<StatCard[]>(() => [
  {
    key: 'patients',
    title: '患者总数',
    value: stats.patients,
    icon: markRaw(User),
    tone: 'blue',
    action: 'patient.read',
    to: '/patients'
  },
  {
    key: 'visits',
    title: '住院记录',
    value: stats.visits,
    icon: markRaw(Tickets),
    tone: 'teal',
    action: 'visit.read',
    to: '/visits'
  },
  {
    key: 'reviews',
    title: '待处理审核',
    value: stats.reviews,
    icon: markRaw(Checked),
    tone: 'amber',
    action: 'review.read',
    to: '/reviews'
  },
  {
    key: 'terminology',
    title: '待审核术语',
    value: stats.terminology,
    icon: markRaw(Collection),
    tone: 'rose',
    action: 'terminology.read',
    to: '/terminology/reviews'
  }
])

function openCard(card: StatCard): void {
  if (can(card.action)) {
    void router.push(card.to)
  }
}

onMounted(async () => {
  try {
    summary.value = await getDashboardSummary()
    stats.patients = summary.value.patients
    stats.visits = summary.value.visits
    stats.reviews = summary.value.open_review_tasks
    stats.terminology =
      summary.value.pending_terminology_reviews +
      summary.value.pending_confirmation_terminology
  } catch (requestError) {
    error.value = errorMessage(requestError)
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div v-loading="loading">
    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
      class="section-gap"
    />

    <el-card class="welcome-banner" shadow="never">
      <h2 class="welcome-title">{{ displayName }}，欢迎回来</h2>
      <p class="welcome-sub">
        {{ today }} · 这里是医疗数据管理工作台，权限边界以管理员分配的角色为准。
      </p>
      <div class="welcome-actions">
        <el-button
          v-if="can('patient.read')"
          @click="router.push('/patients')"
        >
          查看患者
        </el-button>
        <el-button
          v-if="can('review.read')"
          @click="router.push('/reviews')"
        >
          进入审核工作台
        </el-button>
        <el-button
          v-if="can('extraction.write')"
          @click="router.push('/extractions')"
        >
          上传病历
        </el-button>
      </div>
    </el-card>

    <div class="stat-grid section-gap">
      <el-card
        v-for="card in statCards"
        :key="card.key"
        shadow="hover"
        class="stat-card"
        :class="{ 'is-clickable': can(card.action) }"
        @click="openCard(card)"
      >
        <div class="stat-content">
          <div class="stat-icon" :class="card.tone">
            <el-icon><component :is="card.icon" /></el-icon>
          </div>
          <el-statistic
            class="stat-body"
            :title="card.title"
            :value="card.value"
          />
        </div>
      </el-card>
    </div>

    <div v-if="summary" class="mini-stat-grid section-gap">
      <el-card shadow="never" class="mini-stat">
        <div class="mini-stat-label">重建任务 · 运行中</div>
        <div class="mini-stat-value">
          {{ summary.running_rebuild_jobs }}
        </div>
      </el-card>
      <el-card shadow="never" class="mini-stat">
        <div class="mini-stat-label">重建任务 · 失败</div>
        <div
          class="mini-stat-value"
          :class="{ 'is-danger': summary.failed_rebuild_jobs > 0 }"
        >
          {{ summary.failed_rebuild_jobs }}
        </div>
      </el-card>
      <el-card shadow="never" class="mini-stat">
        <div class="mini-stat-label">抽取任务 · 运行中</div>
        <div class="mini-stat-value">
          {{ summary.running_extraction_jobs }}
        </div>
      </el-card>
      <el-card shadow="never" class="mini-stat">
        <div class="mini-stat-label">抽取任务 · 失败</div>
        <div
          class="mini-stat-value"
          :class="{ 'is-danger': summary.failed_extraction_jobs > 0 }"
        >
          {{ summary.failed_extraction_jobs }}
        </div>
      </el-card>
    </div>
  </div>
</template>
