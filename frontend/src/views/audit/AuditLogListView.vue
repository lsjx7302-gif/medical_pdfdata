<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { listAuditLogs, type AuditLog } from '@/api/audit'
import { errorMessage } from '@/api/client'

const pageSize = 20

const rows = ref<AuditLog[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const error = ref('')

const filters = reactive({
  action: '',
  entityType: '',
  entityKey: '',
  patientId: '',
  visitId: ''
})

const ENTITY_LABELS: Record<string, string> = {
  BP: '血压',
  DIAGNOSIS: '诊断',
  LAB: '检验',
  EVENT: '事件',
  PATIENT: '患者',
  APP_USER: '用户',
  VISIT: '住院',
  REVIEW_TASK: '审核任务',
  MANUAL_CHANGE: '修正',
  TERMINOLOGY: '术语'
}

function blankToUndefined(value: string): string | undefined {
  return value.trim() ? value.trim() : undefined
}

function entityLabel(value: unknown): string {
  const key = String(value ?? '')
  return ENTITY_LABELS[key] ?? key
}

function actionTagType(
  action: unknown
): 'success' | 'warning' | 'danger' | 'info' {
  const value = String(action ?? '')
  if (
    value.includes('DELETE') ||
    value.includes('RETIRE') ||
    value.includes('REJECT') ||
    value.includes('DISMISS')
  ) {
    return 'danger'
  }
  if (
    value.includes('UPDATE') ||
    value.includes('RESET') ||
    value.includes('REOPEN')
  ) {
    return 'warning'
  }
  if (
    value.includes('CREATE') ||
    value.includes('REAPPLY') ||
    value.includes('RESOLVE') ||
    value.includes('SUCCESS')
  ) {
    return 'success'
  }
  return 'info'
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
    const data = await listAuditLogs({
      action: blankToUndefined(filters.action),
      entityType: blankToUndefined(filters.entityType),
      entityKey: blankToUndefined(filters.entityKey),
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
  filters.action = ''
  filters.entityType = ''
  filters.entityKey = ''
  filters.patientId = ''
  filters.visitId = ''
  search()
}

function changePage(nextPage: number): void {
  page.value = nextPage
  void load()
}

const detailVisible = ref(false)
const detail = ref<AuditLog | null>(null)

function openDetail(row: AuditLog): void {
  detail.value = row
  detailVisible.value = true
}

onMounted(load)
</script>

<template>
  <el-card>
    <template #header>
      <div class="card-header">
        <span>
          审计日志
          <span class="muted-text">共 {{ total }} 条</span>
        </span>
        <el-button size="small" :loading="loading" @click="load">
          刷新
        </el-button>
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
      <el-form-item label="动作">
        <el-input
          v-model="filters.action"
          clearable
          placeholder="如 MANUAL_CHANGE_CREATE"
          style="width: 220px"
        />
      </el-form-item>
      <el-form-item label="实体类型">
        <el-input
          v-model="filters.entityType"
          clearable
          placeholder="如 BP / APP_USER"
          style="width: 160px"
        />
      </el-form-item>
      <el-form-item label="实体键">
        <el-input
          v-model="filters.entityKey"
          clearable
          placeholder="实体键"
          style="width: 180px"
        />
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
      <el-table-column label="时间" min-width="170">
        <template #default="{ row }">
          {{ formatTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column prop="actor_name" label="操作人" width="120">
        <template #default="{ row }">
          {{ row.actor_name || '—' }}
        </template>
      </el-table-column>
      <el-table-column label="动作" min-width="210">
        <template #default="{ row }">
          <el-tag :type="actionTagType(row.action)" size="small">
            {{ row.action }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="实体" width="110">
        <template #default="{ row }">
          {{ entityLabel(row.entity_type) }}
        </template>
      </el-table-column>
      <el-table-column
        prop="entity_key"
        label="实体键"
        min-width="200"
        show-overflow-tooltip
      />
      <el-table-column prop="patient_id" label="患者" min-width="140" />
      <el-table-column prop="visit_id" label="住院" min-width="150" />
      <el-table-column prop="ip" label="IP" width="130" />
      <el-table-column label="操作" width="90" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openDetail(row)">
            详情
          </el-button>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="没有匹配的审计日志" :image-size="80" />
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

  <el-drawer v-model="detailVisible" title="审计详情" size="600px">
    <el-descriptions v-if="detail" :column="1" border>
      <el-descriptions-item label="ID">
        {{ detail.id }}
      </el-descriptions-item>
      <el-descriptions-item label="时间">
        {{ formatTime(detail.created_at) }}
      </el-descriptions-item>
      <el-descriptions-item label="操作人">
        {{ detail.actor_name || '—' }}
        <span v-if="detail.actor_id" class="muted-text">
          （ID {{ detail.actor_id }}）
        </span>
      </el-descriptions-item>
      <el-descriptions-item label="动作">
        <el-tag :type="actionTagType(detail.action)" size="small">
          {{ detail.action }}
        </el-tag>
      </el-descriptions-item>
      <el-descriptions-item label="实体类型">
        {{ entityLabel(detail.entity_type) }}
      </el-descriptions-item>
      <el-descriptions-item label="实体键">
        {{ detail.entity_key || '—' }}
      </el-descriptions-item>
      <el-descriptions-item label="患者编号">
        {{ detail.patient_id || '—' }}
      </el-descriptions-item>
      <el-descriptions-item label="住院编号">
        {{ detail.visit_id || '—' }}
      </el-descriptions-item>
      <el-descriptions-item label="请求 ID">
        {{ detail.request_id || '—' }}
      </el-descriptions-item>
      <el-descriptions-item label="IP">
        {{ detail.ip || '—' }}
      </el-descriptions-item>
    </el-descriptions>

    <h4 class="drawer-title">变更前</h4>
    <pre class="json-preview">{{ formatJson(detail?.before) }}</pre>

    <h4 class="drawer-title">变更后</h4>
    <pre class="json-preview">{{ formatJson(detail?.after) }}</pre>
  </el-drawer>
</template>
