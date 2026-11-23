<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { getDashboardSummary } from '@/api/dashboard'
import { errorMessage } from '@/api/client'
import type { DashboardSummary } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { usePermission } from '@/composables/usePermission'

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
  <div>
    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
      class="section-gap"
    />

    <el-card v-loading="loading">
      <div class="detail-header">
        <div>
          <div class="page-title">
            {{ auth.user?.displayName || auth.user?.username }}，欢迎回来
          </div>
          <div class="muted-text">
            这里是医疗数据管理工作台。权限边界以管理员分配的角色为准。
          </div>
        </div>
      </div>

      <div class="stat-grid">
        <el-card shadow="never">
          <el-statistic title="患者数" :value="stats.patients" />
        </el-card>
        <el-card shadow="never">
          <el-statistic title="住院数" :value="stats.visits" />
        </el-card>
        <el-card shadow="never">
          <el-statistic title="待处理审核任务" :value="stats.reviews" />
        </el-card>
        <el-card shadow="never">
          <el-statistic title="待确认术语" :value="stats.terminology" />
        </el-card>
      </div>

      <p v-if="summary" class="muted-text section-gap">
        重建任务：运行中 {{ summary.running_rebuild_jobs }} / 失败
        {{ summary.failed_rebuild_jobs }}。
        抽取历史接口尚未接入（P1 BE-10）。
      </p>

      <div class="section-gap">
        <el-button
          v-if="can('patient.read')"
          type="primary"
          plain
          @click="router.push('/patients')"
        >
          查看患者
        </el-button>
        <el-button
          v-if="can('review.read')"
          plain
          @click="router.push('/reviews')"
        >
          进入审核工作台
        </el-button>
        <el-button
          v-if="can('extraction.write')"
          plain
          @click="router.push('/extractions')"
        >
          上传病历
        </el-button>
      </div>
    </el-card>
  </div>
</template>
