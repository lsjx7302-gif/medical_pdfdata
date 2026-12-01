<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import {
  ElMessage,
  type FormInstance,
  type FormRules
} from 'element-plus'
import {
  getRebuildJob,
  listRebuildJobs,
  rebuildVisit,
  type RebuildJob
} from '@/api/rebuild'
import { errorMessage } from '@/api/client'
import { usePermission } from '@/composables/usePermission'

const pageSize = 20
const { can } = usePermission()
const canWrite = computed(() => can('rebuild.write'))

const rows = ref<RebuildJob[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const error = ref('')

const filters = reactive({
  visitId: '',
  status: ''
})

const statusOptions = ['RUNNING', 'SUCCESS', 'FAILED']

const STATUS_LABELS: Record<string, string> = {
  RUNNING: '运行中',
  SUCCESS: '成功',
  FAILED: '失败'
}

function blankToUndefined(value: string): string | undefined {
  return value.trim() ? value.trim() : undefined
}

function statusLabel(value: unknown): string {
  return STATUS_LABELS[String(value ?? '')] ?? String(value ?? '')
}

function statusTagType(
  value: unknown
): 'success' | 'warning' | 'danger' | 'info' {
  switch (String(value ?? '')) {
    case 'SUCCESS':
      return 'success'
    case 'RUNNING':
      return 'warning'
    case 'FAILED':
      return 'danger'
    default:
      return 'info'
  }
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

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const data = await listRebuildJobs({
      visitId: blankToUndefined(filters.visitId),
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

function search(): void {
  page.value = 1
  void load()
}

function resetFilters(): void {
  filters.visitId = ''
  filters.status = ''
  search()
}

function changePage(nextPage: number): void {
  page.value = nextPage
  void load()
}

const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref<RebuildJob | null>(null)

async function openDetail(row: RebuildJob): Promise<void> {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = row
  try {
    detail.value = await getRebuildJob(row.id)
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    detailLoading.value = false
  }
}

const createVisible = ref(false)
const creating = ref(false)
const createFormRef = ref<FormInstance>()
const createForm = reactive({
  visitId: '',
  comment: ''
})
const createRules: FormRules = {
  visitId: [
    { required: true, message: '请输入住院编号', trigger: 'blur' }
  ]
}

function openCreate(): void {
  createForm.visitId = filters.visitId.trim()
  createForm.comment = ''
  createVisible.value = true
}

async function submitCreate(): Promise<void> {
  if (!createFormRef.value) {
    return
  }
  const valid = await createFormRef.value.validate().catch(() => false)
  if (!valid) {
    return
  }
  creating.value = true
  try {
    const job = await rebuildVisit(
      createForm.visitId.trim(),
      createForm.comment.trim() || undefined
    )
    ElMessage.success('重建完成')
    createVisible.value = false
    await load()
    await openDetail(job)
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    creating.value = false
  }
}

onMounted(load)
</script>

<template>
  <el-card>
    <template #header>
      <div class="card-header">
        <span>
          重建管理
          <span class="muted-text">共 {{ total }} 条</span>
        </span>
        <div class="action-row" style="margin-top: 0">
          <el-button size="small" :loading="loading" @click="load">
            刷新
          </el-button>
          <el-button
            v-if="canWrite"
            type="primary"
            size="small"
            @click="openCreate"
          >
            新建重建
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

    <el-form inline class="filter-bar" @submit.prevent="search">
      <el-form-item label="住院">
        <el-input
          v-model="filters.visitId"
          clearable
          placeholder="住院编号"
          style="width: 220px"
        />
      </el-form-item>
      <el-form-item label="状态">
        <el-select
          v-model="filters.status"
          clearable
          placeholder="全部"
          style="width: 130px"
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
        <el-button @click="resetFilters">重置</el-button>
      </el-form-item>
    </el-form>

    <el-table v-loading="loading" :data="rows">
      <el-table-column
        prop="id"
        label="任务 ID"
        min-width="240"
        show-overflow-tooltip
      />
      <el-table-column prop="visit_id" label="住院" min-width="150" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="statusTagType(row.status)" size="small">
            {{ statusLabel(row.status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="source" label="来源" width="90" />
      <el-table-column label="应用/孤儿" width="110">
        <template #default="{ row }">
          {{ row.applied_count ?? '—' }} / {{ row.orphan_count ?? '—' }}
        </template>
      </el-table-column>
      <el-table-column
        prop="error_message"
        label="错误信息"
        min-width="180"
        show-overflow-tooltip
      >
        <template #default="{ row }">
          {{ row.error_message || '—' }}
        </template>
      </el-table-column>
      <el-table-column label="开始时间" min-width="170">
        <template #default="{ row }">
          {{ formatTime(row.started_at) }}
        </template>
      </el-table-column>
      <el-table-column label="结束时间" min-width="170">
        <template #default="{ row }">
          {{ formatTime(row.finished_at) }}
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
        <el-empty description="没有匹配的重建任务" :image-size="80" />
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

  <el-dialog
    v-model="createVisible"
    title="新建重建"
    width="480px"
    destroy-on-close
    :close-on-click-modal="false"
  >
    <el-form
      ref="createFormRef"
      :model="createForm"
      :rules="createRules"
      label-width="90px"
    >
      <el-form-item label="住院编号" prop="visitId">
        <el-input
          v-model="createForm.visitId"
          placeholder="例如 V-99D2E0C1EB"
        />
      </el-form-item>
      <el-form-item label="备注">
        <el-input
          v-model="createForm.comment"
          type="textarea"
          :rows="2"
          placeholder="可选，写入 rebuild_job 与审计"
        />
      </el-form-item>
      <el-alert type="info" :closable="false" show-icon>
        重建是同步操作，可能需要几十秒；请确保 Python 服务在线。
      </el-alert>
    </el-form>
    <template #footer>
      <el-button @click="createVisible = false">取消</el-button>
      <el-button type="primary" :loading="creating" @click="submitCreate">
        开始重建
      </el-button>
    </template>
  </el-dialog>

  <el-drawer v-model="detailVisible" title="重建任务详情" size="600px">
    <div v-loading="detailLoading">
      <el-alert
        v-if="detail?.status === 'FAILED' && detail.error_message"
        :title="detail.error_message"
        type="error"
        show-icon
        :closable="false"
        class="section-gap"
      />
      <el-descriptions v-if="detail" :column="1" border>
        <el-descriptions-item label="任务 ID">
          {{ detail.id }}
        </el-descriptions-item>
        <el-descriptions-item label="住院编号">
          {{ detail.visit_id }}
        </el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="statusTagType(detail.status)" size="small">
            {{ statusLabel(detail.status) }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="来源">
          {{ detail.source || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="覆盖版本">
          {{ detail.overlay_revision ?? '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="应用 / 孤儿">
          {{ detail.applied_count ?? '—' }} / {{ detail.orphan_count ?? '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="错误码">
          {{ detail.error_code || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="开始时间">
          {{ formatTime(detail.started_at) }}
        </el-descriptions-item>
        <el-descriptions-item label="结束时间">
          {{ formatTime(detail.finished_at) }}
        </el-descriptions-item>
        <el-descriptions-item label="创建时间">
          {{ formatTime(detail.created_at) }}
        </el-descriptions-item>
      </el-descriptions>

      <h4 class="drawer-title">执行结果</h4>
      <pre class="json-preview">{{ formatJson(detail?.result) }}</pre>
    </div>
  </el-drawer>
</template>
