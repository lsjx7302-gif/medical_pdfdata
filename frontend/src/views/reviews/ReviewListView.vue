<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  getReviewStats,
  listReviews,
  syncReviews
} from '@/api/review'
import { errorMessage } from '@/api/client'
import { formatDateTime } from '@/domain/display'
import type { ReviewStats, Row } from '@/api/types'
import { usePermission } from '@/composables/usePermission'

const pageSize = 20
const router = useRouter()
const { can } = usePermission()

const filters = reactive({
  status: '',
  taskType: '',
  patientId: '',
  visitId: ''
})
const rows = ref<Row[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const syncing = ref(false)
const error = ref('')
const stats = ref<ReviewStats | null>(null)

const statusOptions = [
  'OPEN',
  'CLAIMED',
  'RESOLVED',
  'DISMISSED',
  'AUTO_RESOLVED'
]
const taskTypeOptions = [
  'BP_REVIEW',
  'DIAGNOSIS_REVIEW',
  'LAB_REVIEW',
  'EVENT_REVIEW',
  'DIAGNOSIS_ICD11'
]

const STATUS_LABELS: Record<string, string> = {
  OPEN: '待处理',
  CLAIMED: '已认领',
  RESOLVED: '已解决',
  DISMISSED: '已驳回',
  AUTO_RESOLVED: '自动解决'
}

const TASK_TYPE_LABELS: Record<string, string> = {
  BP_REVIEW: '血压复核',
  DIAGNOSIS_REVIEW: '诊断复核',
  LAB_REVIEW: '检验复核',
  EVENT_REVIEW: '事件复核',
  DIAGNOSIS_ICD11: '诊断编码'
}

const SEVERITY_LABELS: Record<string, string> = {
  HIGH: '高危',
  MEDIUM: '中危',
  LOW: '低危'
}

const ENTITY_LABELS: Record<string, string> = {
  BP: '血压',
  DIAGNOSIS: '诊断',
  LAB: '检验',
  EVENT: '事件',
  PATIENT: '患者'
}

function entityLabel(value: unknown): string {
  return ENTITY_LABELS[String(value ?? '')] ?? String(value ?? '')
}

function statusLabel(value: unknown): string {
  return STATUS_LABELS[String(value ?? '')] ?? String(value ?? '')
}

function taskTypeLabel(value: unknown): string {
  return TASK_TYPE_LABELS[String(value ?? '')] ?? String(value ?? '')
}

function severityLabel(value: unknown): string {
  return SEVERITY_LABELS[String(value ?? '')] ?? String(value ?? '')
}

function blankToUndefined(value: string): string | undefined {
  return value.trim() ? value.trim() : undefined
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const data = await listReviews({
      status: blankToUndefined(filters.status),
      taskType: blankToUndefined(filters.taskType),
      patientId: blankToUndefined(filters.patientId),
      visitId: blankToUndefined(filters.visitId),
      limit: pageSize,
      offset: (page.value - 1) * pageSize
    })
    rows.value = data.items
    total.value = data.total
  } catch (requestError) {
    error.value = errorMessage(requestError)
  } finally {
    loading.value = false
  }
}

async function loadStats(): Promise<void> {
  try {
    stats.value = await getReviewStats()
  } catch {
    stats.value = null
  }
}

function search(): void {
  page.value = 1
  void load()
  void loadStats()
}

function resetFilters(): void {
  filters.status = ''
  filters.taskType = ''
  filters.patientId = ''
  filters.visitId = ''
  search()
}

function changePage(nextPage: number): void {
  page.value = nextPage
  void load()
}

function openReview(row: Row): void {
  if (row.id !== undefined && row.id !== null) {
    router.push(`/reviews/${row.id}`)
  }
}

async function sync(): Promise<void> {
  syncing.value = true
  try {
    const result = await syncReviews()
    ElMessage.success(
      `同步完成：扫描 ${result.tasksSeen ?? 0} 条，自动关闭 `
        + `${result.autoResolved ?? 0} 条，当前未结 ${result.openTasks ?? 0} 条`
    )
    await Promise.all([load(), loadStats()])
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    syncing.value = false
  }
}

function statusType(status: unknown): '' | 'success' | 'info' | 'warning' | 'danger' {
  switch (String(status ?? '')) {
    case 'RESOLVED':
      return 'success'
    case 'CLAIMED':
      return 'warning'
    case 'DISMISSED':
      return 'info'
    case 'AUTO_RESOLVED':
      return 'info'
    default:
      return ''
  }
}

function severityType(severity: unknown): '' | 'success' | 'info' | 'warning' | 'danger' {
  switch (String(severity ?? '')) {
    case 'HIGH':
      return 'danger'
    case 'MEDIUM':
      return 'warning'
    default:
      return 'info'
  }
}

function statusCount(key: string): number {
  return stats.value?.by_status?.[key] ?? 0
}

function severityCount(key: string): number {
  return stats.value?.by_severity?.[key] ?? 0
}

onMounted(() => {
  void load()
  void loadStats()
})
</script>

<template>
  <el-card>
    <template #header>
      <div class="card-header">
        <span>审核队列</span>
        <el-button
          v-if="can('review.sync')"
          type="primary"
          :loading="syncing"
          @click="sync"
        >
          同步审核任务
        </el-button>
      </div>
    </template>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
    />

    <div class="review-stats">
      <el-card shadow="never">
        <el-statistic title="任务总数" :value="stats?.total ?? 0" />
      </el-card>
      <el-card shadow="never">
        <el-statistic
          title="待处理"
          :value="statusCount('OPEN') + statusCount('CLAIMED')"
        />
      </el-card>
      <el-card shadow="never">
        <el-statistic title="高危" :value="severityCount('HIGH')" />
      </el-card>
      <el-card shadow="never">
        <el-statistic title="已解决" :value="statusCount('RESOLVED')" />
      </el-card>
    </div>

    <el-form inline class="filter-bar" @submit.prevent="search">
      <el-form-item label="状态">
        <el-select v-model="filters.status" clearable placeholder="全部" style="width: 130px">
          <el-option
            v-for="option in statusOptions"
            :key="option"
            :label="option"
            :value="option"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="任务类型">
        <el-select v-model="filters.taskType" clearable placeholder="全部" style="width: 170px">
          <el-option
            v-for="option in taskTypeOptions"
            :key="option"
            :label="option"
            :value="option"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="患者">
        <el-input v-model="filters.patientId" placeholder="患者编号" clearable />
      </el-form-item>
      <el-form-item label="住院">
        <el-input v-model="filters.visitId" placeholder="住院编号" clearable />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="search">查询</el-button>
        <el-button @click="resetFilters">重置</el-button>
      </el-form-item>
    </el-form>

    <el-table
      v-loading="loading"
      :data="rows"
      row-class-name="clickable-row"
      @row-click="openReview"
    >
      <el-table-column label="任务类型" width="160">
        <template #default="{ row }">
          {{ taskTypeLabel(row.task_type) }}
        </template>
      </el-table-column>
      <el-table-column label="实体" width="100">
        <template #default="{ row }">
          {{ entityLabel(row.entity_type) }}
        </template>
      </el-table-column>
      <el-table-column label="严重度" width="100">
        <template #default="{ row }">
          <el-tag :type="severityType(row.severity)" size="small">
            {{ severityLabel(row.severity) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="120">
        <template #default="{ row }">
          <el-tag :type="statusType(row.status)" size="small">
            {{ statusLabel(row.status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="title" label="标题" min-width="240" />
      <el-table-column prop="patient_id" label="患者" width="140" />
      <el-table-column prop="visit_id" label="住院" width="140" />
      <el-table-column label="创建时间" min-width="170">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
    </el-table>

    <el-pagination
      class="pager"
      background
      layout="total, prev, pager, next"
      :total="total"
      :page-size="pageSize"
      :current-page="page"
      @current-change="changePage"
    />
  </el-card>
</template>
