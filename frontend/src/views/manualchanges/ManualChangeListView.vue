<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  getManualChange,
  listManualChanges,
  reapplyManualChange,
  retireManualChange,
  type ManualChange
} from '@/api/manualChanges'
import { errorMessage } from '@/api/client'
import { usePermission } from '@/composables/usePermission'

const pageSize = 20
const { can } = usePermission()
const canWrite = computed(() => can('manualchange.write'))

const rows = ref<ManualChange[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const error = ref('')
const actionId = ref<number | null>(null)

const filters = reactive({
  status: '',
  entityType: '',
  patientId: '',
  visitId: ''
})

const statusOptions = ['ACTIVE', 'ORPHANED', 'RETIRED']
const entityTypeOptions = ['BP', 'DIAGNOSIS', 'LAB', 'EVENT', 'PATIENT']

const STATUS_LABELS: Record<string, string> = {
  ACTIVE: '生效中',
  ORPHANED: '孤儿',
  RETIRED: '已退役'
}

const ENTITY_LABELS: Record<string, string> = {
  BP: '血压',
  DIAGNOSIS: '诊断',
  LAB: '检验',
  EVENT: '事件',
  PATIENT: '患者'
}

const OPERATION_LABELS: Record<string, string> = {
  UPSERT: '修改',
  DELETE: '删除',
  APPEND: '新增'
}

function blankToUndefined(value: string): string | undefined {
  return value.trim() ? value.trim() : undefined
}

function statusLabel(value: unknown): string {
  return STATUS_LABELS[String(value ?? '')] ?? String(value ?? '')
}

function entityLabel(value: unknown): string {
  return ENTITY_LABELS[String(value ?? '')] ?? String(value ?? '')
}

function operationLabel(value: unknown): string {
  return OPERATION_LABELS[String(value ?? '')] ?? String(value ?? '')
}

function statusTagType(
  value: unknown
): 'success' | 'warning' | 'danger' | 'info' {
  switch (String(value ?? '')) {
    case 'ACTIVE':
      return 'success'
    case 'ORPHANED':
      return 'danger'
    default:
      return 'info'
  }
}

function entityTagType(
  value: unknown
): 'success' | 'warning' | 'danger' | 'info' {
  switch (String(value ?? '')) {
    case 'DIAGNOSIS':
      return 'warning'
    case 'LAB':
      return 'success'
    case 'PATIENT':
      return 'danger'
    default:
      return 'info'
  }
}

function operationTagType(
  value: unknown
): 'success' | 'warning' | 'danger' | 'info' {
  switch (String(value ?? '')) {
    case 'APPEND':
      return 'success'
    case 'DELETE':
      return 'danger'
    default:
      return 'warning'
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
    const data = await listManualChanges({
      status: blankToUndefined(filters.status),
      entityType: blankToUndefined(filters.entityType),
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

function search(): void {
  page.value = 1
  void load()
}

function resetFilters(): void {
  filters.status = ''
  filters.entityType = ''
  filters.patientId = ''
  filters.visitId = ''
  search()
}

function onlyStatus(status: string): void {
  filters.status = status
  search()
}

function changePage(nextPage: number): void {
  page.value = nextPage
  void load()
}

const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref<ManualChange | null>(null)

async function openDetail(row: ManualChange): Promise<void> {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = row
  try {
    detail.value = await getManualChange(row.id)
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    detailLoading.value = false
  }
}

async function refreshDetail(id: number): Promise<void> {
  if (detail.value?.id !== id) {
    return
  }
  try {
    detail.value = await getManualChange(id)
  } catch {
    detail.value = null
  }
}

async function retire(row: ManualChange): Promise<void> {
  try {
    await ElMessageBox.confirm(
      '退役后该修正不再参与重建；已生成的数据需要重建后才会更新。',
      '退役修正',
      {
        type: 'warning',
        confirmButtonText: '退役',
        cancelButtonText: '取消'
      }
    )
  } catch {
    return
  }
  actionId.value = row.id
  try {
    await retireManualChange(row.id)
    ElMessage.success('已退役，重建后生效')
    await load()
    await refreshDetail(row.id)
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    actionId.value = null
  }
}

async function reapply(row: ManualChange): Promise<void> {
  try {
    await ElMessageBox.confirm(
      '恢复为生效状态后，需要重建对应住院才会应用到数据。',
      '恢复修正',
      {
        type: 'warning',
        confirmButtonText: '恢复',
        cancelButtonText: '取消'
      }
    )
  } catch {
    return
  }
  actionId.value = row.id
  try {
    await reapplyManualChange(row.id)
    ElMessage.success('已恢复，重建后生效')
    await load()
    await refreshDetail(row.id)
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    actionId.value = null
  }
}

onMounted(load)
</script>

<template>
  <el-card>
    <template #header>
      <div class="card-header">
        <span>
          修正管理
          <span class="muted-text">共 {{ total }} 条</span>
        </span>
        <div class="action-row" style="margin-top: 0">
          <el-button size="small" @click="onlyStatus('ACTIVE')">
            只看活跃
          </el-button>
          <el-button size="small" @click="onlyStatus('ORPHANED')">
            只看孤儿
          </el-button>
          <el-button size="small" :loading="loading" @click="load">
            刷新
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
      <el-form-item label="类型">
        <el-select
          v-model="filters.entityType"
          clearable
          placeholder="全部"
          style="width: 130px"
        >
          <el-option
            v-for="entityType in entityTypeOptions"
            :key="entityType"
            :label="entityLabel(entityType)"
            :value="entityType"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="患者">
        <el-input
          v-model="filters.patientId"
          clearable
          placeholder="患者编号"
        />
      </el-form-item>
      <el-form-item label="住院">
        <el-input
          v-model="filters.visitId"
          clearable
          placeholder="住院编号"
        />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="search">查询</el-button>
        <el-button @click="resetFilters">重置</el-button>
      </el-form-item>
    </el-form>

    <el-table v-loading="loading" :data="rows">
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column label="类型" width="100">
        <template #default="{ row }">
          <el-tag :type="entityTagType(row.entity_type)" size="small">
            {{ entityLabel(row.entity_type) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="90">
        <template #default="{ row }">
          <el-tag :type="operationTagType(row.operation)" size="small">
            {{ operationLabel(row.operation) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="statusTagType(row.status)" size="small">
            {{ statusLabel(row.status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="patient_id" label="患者" min-width="140" />
      <el-table-column prop="visit_id" label="住院" min-width="150" />
      <el-table-column
        prop="entity_key"
        label="实体键"
        min-width="220"
        show-overflow-tooltip
      />
      <el-table-column
        prop="comment_text"
        label="备注"
        min-width="160"
        show-overflow-tooltip
      >
        <template #default="{ row }">
          {{ row.comment_text || '—' }}
        </template>
      </el-table-column>
      <el-table-column label="更新时间" min-width="170">
        <template #default="{ row }">
          {{ formatTime(row.updated_at) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="190" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openDetail(row)">
            详情
          </el-button>
          <el-button
            v-if="canWrite && row.status !== 'RETIRED'"
            link
            type="warning"
            size="small"
            :loading="actionId === row.id"
            @click="retire(row)"
          >
            退役
          </el-button>
          <el-button
            v-if="canWrite && row.status === 'RETIRED'"
            link
            type="success"
            size="small"
            :loading="actionId === row.id"
            @click="reapply(row)"
          >
            恢复
          </el-button>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="没有匹配的修正记录" :image-size="80" />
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

  <el-drawer v-model="detailVisible" title="修正详情" size="600px">
    <div v-loading="detailLoading">
      <el-descriptions v-if="detail" :column="1" border>
        <el-descriptions-item label="ID">
          {{ detail.id }}
        </el-descriptions-item>
        <el-descriptions-item label="实体类型">
          {{ entityLabel(detail.entity_type) }}
        </el-descriptions-item>
        <el-descriptions-item label="操作">
          {{ operationLabel(detail.operation) }}
        </el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="statusTagType(detail.status)" size="small">
            {{ statusLabel(detail.status) }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="实体键">
          {{ detail.entity_key }}
        </el-descriptions-item>
        <el-descriptions-item label="患者编号">
          {{ detail.patient_id || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="住院编号">
          {{ detail.visit_id || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="文件名">
          {{ detail.file_name || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="备注">
          {{ detail.comment_text || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="版本">
          {{ detail.revision ?? '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="创建时间">
          {{ formatTime(detail.created_at) }}
        </el-descriptions-item>
        <el-descriptions-item label="更新时间">
          {{ formatTime(detail.updated_at) }}
        </el-descriptions-item>
        <el-descriptions-item label="孤儿时间">
          {{ formatTime(detail.orphan_since) }}
        </el-descriptions-item>
        <el-descriptions-item label="最后应用">
          {{ formatTime(detail.last_applied_at) }}
        </el-descriptions-item>
      </el-descriptions>

      <h4 class="drawer-title">修改内容</h4>
      <pre class="json-preview">{{ formatJson(detail?.payload) }}</pre>

      <template v-if="detail?.identity">
        <h4 class="drawer-title">匹配标识</h4>
        <pre class="json-preview">{{ formatJson(detail.identity) }}</pre>
      </template>

      <div v-if="canWrite && detail" class="action-row">
        <el-button
          v-if="detail.status !== 'RETIRED'"
          type="warning"
          :loading="actionId === detail.id"
          @click="retire(detail)"
        >
          退役
        </el-button>
        <el-button
          v-else
          type="success"
          :loading="actionId === detail.id"
          @click="reapply(detail)"
        >
          恢复
        </el-button>
      </div>
    </div>
  </el-drawer>
</template>
