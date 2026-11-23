<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { listPatients, listVisits } from '@/api/clinical'
import { getReviewStats } from '@/api/review'
import { getTerminologyStats } from '@/api/terminology'
import { errorMessage } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import { usePermission } from '@/composables/usePermission'

const auth = useAuthStore()
const router = useRouter()
const { can } = usePermission()

const loading = ref(true)
const error = ref('')
const stats = reactive({
  patients: 0,
  visits: 0,
  reviews: 0,
  terminology: 0
})

function sumValues(values?: Record<string, number>): number {
  return values
    ? Object.values(values).reduce((total, value) => total + value, 0)
    : 0
}

onMounted(async () => {
  const results = await Promise.allSettled([
    listPatients(1, 0),
    listVisits(1, 0),
    getReviewStats(),
    getTerminologyStats()
  ])
  if (results[0].status === 'fulfilled') {
    stats.patients = results[0].value.total
  }
  if (results[1].status === 'fulfilled') {
    stats.visits = results[1].value.total
  }
  if (results[2].status === 'fulfilled') {
    stats.reviews =
      results[2].value.total ?? sumValues(results[2].value.by_status)
  }
  if (results[3].status === 'fulfilled') {
    stats.terminology =
      (results[3].value.pending ?? 0) +
      (results[3].value.pending_confirmation ?? 0)
  }
  const rejected = results.find(
    (result): result is PromiseRejectedResult => result.status === 'rejected'
  )
  if (rejected) {
    error.value = errorMessage(rejected.reason)
  }
  loading.value = false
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
          <el-statistic title="审核任务" :value="stats.reviews" />
        </el-card>
        <el-card shadow="never">
          <el-statistic title="待确认术语" :value="stats.terminology" />
        </el-card>
      </div>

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

      <p class="muted-text section-gap">
        更多统计（抽取趋势、重建失败、术语分布）将在 P1 接入 dashboard summary 接口。
      </p>
    </el-card>
  </div>
</template>
