<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  enqueueAutoApproved,
  getTerminologyReview,
  getTerminologyStats,
  listTerminologyReviews,
  resolveTerminologyReview,
  searchTerminologyConcepts,
  type TerminologyConcept,
  type TerminologyResolveStatus,
  type TerminologyReview
} from '@/api/terminology'
import { errorMessage } from '@/api/client'
import type { TerminologyStats } from '@/api/types'
import { usePermission } from '@/composables/usePermission'

const pageSize = 20
const { can } = usePermission()
const canWrite = computed(() => can('terminology.write'))
const canEnqueue = computed(() => can('terminology.enqueue'))

const rows = ref<TerminologyReview[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const error = ref('')
const stats = ref<TerminologyStats | null>(null)
const enqueuing = ref(false)

const filters = reactive({ status: '' })
const statusOptions = [
  'pending',
  'pending_confirmation',
  'approved',
  'corrected',
  'rejected',
  'superseded'
]

const STATUS_LABELS: Record<string, string> = {
  pending: '待审核',
  pending_confirmation: '待确认',
  approved: '已通过',
  corrected: '已纠正',
  rejected: '已拒绝',
  superseded: '已废弃'
}

const TERM_TYPE_LABELS: Record<string, string> = {
  disease: '疾病',
  laboratory: '检验',
  symptom: '症状',
  sign: '体征',
  procedure: '操作',
  medication: '药物'
}

function blankToUndefined(value: string): string | undefined {
  return value.trim() ? value.trim() : undefined
}

function statusLabel(value: unknown): string {
  return STATUS_LABELS[String(value ?? '')] ?? String(value ?? '')
}

function termTypeLabel(value: unknown): string {
  return TERM_TYPE_LABELS[String(value ?? '')] ?? String(value ?? '')
}

function statusTagType(
  value: unknown
): 'success' | 'warning' | 'danger' | 'info' {
  switch (String(value ?? '')) {
    case 'approved':
    case 'corrected':
      return 'success'
    case 'pending':
      return 'warning'
    case 'rejected':
      return 'danger'
    default:
      return 'info'
  }
}

function confidencePercent(value: unknown): string {
  if (value === null || value === undefined || value === '') {
    return '—'
  }
  const number = Number(value)
  if (Number.isNaN(number)) {
    return String(value)
  }
  return `${(number * 100).toFixed(1)}%`
}

function formatTime(value: unknown): string {
  if (value === null || value === undefined || value === '') {
    return '—'
  }
  const date = new Date(String(value))
  if (Number.isNaN(date.getTime())) {
    return String(value)
  }
  return date.toLocaleString('zh-CN', { hour12: false })
}

function formatJson(value: unknown): string {
  if (value === null || value === undefined) {
    return '—'
  }
  if (typeof value === 'string') {
    try {
      return JSON.stringify(JSON.parse(value), null, 2)
    } catch {
      return value
    }
  }
  return JSON.stringify(value, null, 2)
}

function statusCount(key: string): number {
  return stats.value?.by_status?.[key] ?? 0
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const data = await listTerminologyReviews({
      status: blankToUndefined(filters.status),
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
    stats.value = await getTerminologyStats()
  } catch {
    stats.value = null
  }
}

function search(): void {
  page.value = 1
  void load()
}

function changePage(nextPage: number): void {
  page.value = nextPage
  void load()
}

async function enqueue(): Promise<void> {
  if (!canEnqueue.value) {
    return
  }
  try {
    await ElMessageBox.confirm(
      '把当前自动通过但尚未人工确认的术语加入待确认队列；已入队或已学习的术语会跳过。',
      '入队自动通过术语',
      {
        type: 'info',
        confirmButtonText: '入队',
        cancelButtonText: '取消'
      }
    )
  } catch {
    return
  }
  enqueuing.value = true
  try {
    const result = await enqueueAutoApproved()
    ElMessage.success(
      `扫描 ${result.scanned ?? 0} 条，新入队 ${result.enqueued ?? 0} 条`
    )
    await Promise.all([load(), loadStats()])
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    enqueuing.value = false
  }
}

const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref<TerminologyReview | null>(null)

const isOpen = computed(
  () =>
    detail.value?.review_status === 'pending' ||
    detail.value?.review_status === 'pending_confirmation'
)

const resolveStatus = ref<TerminologyResolveStatus>('approved')
const resolveConceptId = ref('')
const resolveComment = ref('')
const resolving = ref(false)
const conceptLoading = ref(false)
const conceptOptions = ref<TerminologyConcept[]>([])

async function searchConcepts(keyword: string): Promise<void> {
  conceptLoading.value = true
  try {
    conceptOptions.value = await searchTerminologyConcepts(keyword, 20)
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    conceptLoading.value = false
  }
}

async function openDetail(row: TerminologyReview): Promise<void> {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = row
  resolveStatus.value = 'approved'
  resolveConceptId.value = row.current_concept_id ?? ''
  resolveComment.value = ''
  try {
    detail.value = await getTerminologyReview(row.review_id)
    resolveConceptId.value = detail.value.current_concept_id ?? ''
    if (isOpen.value) {
      void searchConcepts('')
    }
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    detailLoading.value = false
  }
}

async function submitResolve(): Promise<void> {
  if (!detail.value) {
    return
  }
  if (resolveStatus.value !== 'rejected' && !resolveConceptId.value) {
    ElMessage.warning('通过或纠正时必须选择一个标准概念')
    return
  }
  resolving.value = true
  try {
    await resolveTerminologyReview(detail.value.review_id, {
      status: resolveStatus.value,
      conceptId: resolveConceptId.value || undefined,
      comment: resolveComment.value.trim() || undefined
    })
    ElMessage.success('术语审核结论已保存并写入学习表')
    detailVisible.value = false
    await Promise.all([load(), loadStats()])
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    resolving.value = false
  }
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
        <span>
          术语审核
          <span class="muted-text">共 {{ total }} 条待处理</span>
        </span>
        <div class="action-row" style="margin-top: 0">
          <el-button size="small" :loading="loading" @click="load">
            刷新
          </el-button>
          <el-button
            v-if="canEnqueue"
            type="primary"
            size="small"
            :loading="enqueuing"
            @click="enqueue"
          >
            入队自动通过术语
          </el-button>
        </div>
      </div>
    </template>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
      class="section-gap"
    />

    <div class="review-stats">
      <el-card shadow="never">
        <el-statistic title="待审核" :value="stats?.pending ?? 0" />
      </el-card>
      <el-card shadow="never">
        <el-statistic
          title="待确认"
          :value="stats?.pending_confirmation ?? 0"
        />
      </el-card>
      <el-card shadow="never">
        <el-statistic
          title="待确认术语"
          :value="stats?.pending_distinct_terms ?? 0"
        />
      </el-card>
      <el-card shadow="never">
        <el-statistic title="已学习" :value="stats?.learned ?? 0" />
      </el-card>
    </div>

    <el-form inline class="filter-bar" @submit.prevent="search">
      <el-form-item label="状态">
        <el-select
          v-model="filters.status"
          clearable
          placeholder="全部待处理"
          style="width: 180px"
        >
          <el-option
            v-for="status in statusOptions"
            :key="status"
            :label="statusLabel(status)"
            :value="status"
          />
        </el-select>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="search">查询</el-button>
        <el-button @click="filters.status = ''; search()">重置</el-button>
      </el-form-item>
      <el-form-item>
        <span class="muted-text">
          已通过 {{ statusCount('approved') }} / 已纠正
          {{ statusCount('corrected') }} / 已拒绝
          {{ statusCount('rejected') }} / 已废弃
          {{ statusCount('superseded') }}
        </span>
      </el-form-item>
    </el-form>

    <el-table v-loading="loading" :data="rows">
      <el-table-column prop="review_id" label="ID" width="80" />
      <el-table-column
        prop="raw_term"
        label="术语"
        min-width="180"
        show-overflow-tooltip
      />
      <el-table-column
        prop="normalized_term"
        label="标准化名称"
        min-width="180"
        show-overflow-tooltip
      />
      <el-table-column label="类型" width="90">
        <template #default="{ row }">
          {{ termTypeLabel(row.term_type) }}
        </template>
      </el-table-column>
      <el-table-column label="置信度" width="100">
        <template #default="{ row }">
          {{ confidencePercent(row.confidence) }}
        </template>
      </el-table-column>
      <el-table-column
        prop="current_concept_id"
        label="当前概念"
        min-width="150"
        show-overflow-tooltip
      >
        <template #default="{ row }">
          {{ row.current_concept_id || '—' }}
        </template>
      </el-table-column>
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag :type="statusTagType(row.review_status)" size="small">
            {{ statusLabel(row.review_status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="patient_id" label="患者" min-width="140">
        <template #default="{ row }">
          {{ row.patient_id || '—' }}
        </template>
      </el-table-column>
      <el-table-column label="创建时间" min-width="170">
        <template #default="{ row }">
          {{ formatTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="90" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openDetail(row)">
            详情
          </el-button>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="没有匹配的术语审核任务" :image-size="80" />
      </template>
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

  <el-drawer v-model="detailVisible" title="术语审核详情" size="640px">
    <div v-loading="detailLoading">
      <el-descriptions v-if="detail" :column="1" border>
        <el-descriptions-item label="审核 ID">
          {{ detail.review_id }}
        </el-descriptions-item>
        <el-descriptions-item label="术语">
          {{ detail.raw_term || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="标准化名称">
          {{ detail.normalized_term || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="类型">
          {{ termTypeLabel(detail.term_type) }}
        </el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="statusTagType(detail.review_status)" size="small">
            {{ statusLabel(detail.review_status) }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="置信度">
          {{ confidencePercent(detail.confidence) }}
        </el-descriptions-item>
        <el-descriptions-item label="当前概念">
          {{ detail.current_concept_id || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="映射决策">
          {{ detail.mapping_decision || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="术语版本">
          {{ detail.terminology_version || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="患者编号">
          {{ detail.patient_id || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="来源字段">
          {{ detail.source_field || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="创建时间">
          {{ formatTime(detail.created_at) }}
        </el-descriptions-item>
      </el-descriptions>

      <h4 class="drawer-title">匹配候选</h4>
      <pre class="json-preview">{{ formatJson(detail?.candidates) }}</pre>

      <h4 class="drawer-title">ICD-11 选择</h4>
      <pre class="json-preview">{{ formatJson(detail?.icd11_selected) }}</pre>

      <template v-if="canWrite && isOpen">
        <h4 class="drawer-title">审核结论</h4>
        <el-form label-width="100px">
          <el-form-item label="结论">
            <el-radio-group v-model="resolveStatus">
              <el-radio-button value="approved">通过</el-radio-button>
              <el-radio-button value="corrected">纠正</el-radio-button>
              <el-radio-button value="rejected">拒绝</el-radio-button>
            </el-radio-group>
          </el-form-item>
          <el-form-item
            v-if="resolveStatus !== 'rejected'"
            label="标准概念"
          >
            <el-select
              v-model="resolveConceptId"
              filterable
              remote
              clearable
              :remote-method="searchConcepts"
              :loading="conceptLoading"
              placeholder="搜索标准概念名称或 ID"
              style="width: 100%"
            >
              <el-option
                v-for="concept in conceptOptions"
                :key="concept.concept_id"
                :label="`${concept.preferred_name} · ${concept.concept_id}`"
                :value="concept.concept_id"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="备注">
            <el-input
              v-model="resolveComment"
              type="textarea"
              :rows="2"
              placeholder="可选，写入术语审核记录和审计"
            />
          </el-form-item>
          <el-button
            type="primary"
            :loading="resolving"
            @click="submitResolve"
          >
            保存结论
          </el-button>
        </el-form>
      </template>
    </div>
  </el-drawer>
</template>
