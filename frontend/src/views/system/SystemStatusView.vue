<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { getSystemStatus, type SystemStatus } from '@/api/system'
import { errorMessage } from '@/api/client'
import { formatDateTime } from '@/domain/display'
import {
  formatUptime,
  systemStatusLabel,
  systemStatusType
} from '@/domain/system'

const status = ref<SystemStatus | null>(null)
const loading = ref(false)
const error = ref('')

const java = computed<Record<string, unknown>>(
  () => status.value?.java ?? {}
)
const database = computed<Record<string, unknown>>(
  () => status.value?.database ?? {}
)
const python = computed<Record<string, unknown>>(
  () => status.value?.python ?? {}
)
const icd11 = computed<Record<string, unknown>>(
  () => status.value?.icd11 ?? {}
)
const config = computed<Record<string, unknown>>(
  () => status.value?.config ?? {}
)
const checkedAt = computed(() => formatDateTime(status.value?.checked_at))
const overallStatus = computed(() => status.value?.status ?? 'unknown')
const overallLabel = computed(() => systemStatusLabel(overallStatus.value))
const alertType = computed<'success' | 'warning' | 'error'>(() => {
  switch (overallStatus.value) {
    case 'ok':
      return 'success'
    case 'degraded':
      return 'warning'
    default:
      return 'error'
  }
})
const pythonError = computed(() => text(python.value.error, ''))
const icdError = computed(() => text(icd11.value.error, ''))
const statelessLabel = computed(() => {
  const value = python.value.stateless
  if (value === true || value === 1 || value === 'true') {
    return '是'
  }
  if (value === false || value === 0 || value === 'false') {
    return '否'
  }
  return '—'
})

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    status.value = await getSystemStatus()
  } catch (requestError) {
    error.value = errorMessage(requestError)
  } finally {
    loading.value = false
  }
}

function text(value: unknown, fallback = '—'): string {
  if (value === null || value === undefined || value === '') {
    return fallback
  }
  return String(value)
}

function statusLabel(value: unknown): string {
  return value === null || value === undefined || value === ''
    ? '未知'
    : systemStatusLabel(value)
}

function latencyLabel(value: unknown): string {
  const number = Number(value)
  return Number.isFinite(number) ? `${number} ms` : '—'
}

function checkedViaLabel(value: unknown): string {
  return value === 'python_readiness' ? 'Python 就绪检查' : text(value)
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>系统状态</span>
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
      />

      <template v-if="status">
        <el-alert
          :type="alertType"
          :title="`系统整体状态：${overallLabel}`"
          :description="`检查时间：${checkedAt}。各组件独立检查，单项异常不影响其他状态展示。`"
          show-icon
          :closable="false"
        />

        <div class="detail-grid section-gap">
          <el-card>
            <template #header>
              <div class="card-header">
                <span>Java 管理后端</span>
                <el-tag
                  size="small"
                  :type="systemStatusType(java.status)"
                >
                  {{ statusLabel(java.status) }}
                </el-tag>
              </div>
            </template>
            <el-descriptions :column="1" border>
              <el-descriptions-item label="版本">
                {{ text(java.version) }}
              </el-descriptions-item>
              <el-descriptions-item label="运行时长">
                {{ formatUptime(java.uptime_seconds) }}
              </el-descriptions-item>
              <el-descriptions-item label="当前时间">
                {{ formatDateTime(java.time) }}
              </el-descriptions-item>
              <el-descriptions-item label="时区">
                {{ text(java.timezone) }}
              </el-descriptions-item>
            </el-descriptions>
          </el-card>

          <el-card>
            <template #header>
              <div class="card-header">
                <span>MySQL 数据库</span>
                <el-tag
                  size="small"
                  :type="systemStatusType(database.status)"
                >
                  {{ statusLabel(database.status) }}
                </el-tag>
              </div>
            </template>
            <el-descriptions :column="1" border>
              <el-descriptions-item label="版本">
                {{ text(database.version) }}
              </el-descriptions-item>
              <el-descriptions-item label="响应延迟">
                {{ latencyLabel(database.latency_ms) }}
              </el-descriptions-item>
            </el-descriptions>
            <el-alert
              v-if="database.error"
              class="section-gap"
              type="error"
              :title="String(database.error)"
              :closable="false"
              show-icon
            />
          </el-card>

          <el-card>
            <template #header>
              <div class="card-header">
                <span>Python 抽取服务</span>
                <el-tag
                  size="small"
                  :type="systemStatusType(python.status)"
                >
                  {{ statusLabel(python.status) }}
                </el-tag>
              </div>
            </template>
            <el-descriptions :column="1" border>
              <el-descriptions-item label="版本">
                {{ text(python.version) }}
              </el-descriptions-item>
              <el-descriptions-item label="契约版本">
                {{ text(python.contract_version) }}
              </el-descriptions-item>
              <el-descriptions-item label="Stateless">
                {{ statelessLabel }}
              </el-descriptions-item>
              <el-descriptions-item label="数据库">
                {{ statusLabel(python.database) }}
              </el-descriptions-item>
              <el-descriptions-item label="ICD-11">
                {{ statusLabel(python.icd_api) }}
              </el-descriptions-item>
            </el-descriptions>
            <el-alert
              v-if="pythonError"
              class="section-gap"
              type="error"
              :title="pythonError"
              :closable="false"
              show-icon
            />
          </el-card>

          <el-card>
            <template #header>
              <div class="card-header">
                <span>ICD-11 服务</span>
                <el-tag
                  size="small"
                  :type="systemStatusType(icd11.status)"
                >
                  {{ statusLabel(icd11.status) }}
                </el-tag>
              </div>
            </template>
            <el-descriptions :column="1" border>
              <el-descriptions-item label="检查方式">
                {{ checkedViaLabel(icd11.checked_via) }}
              </el-descriptions-item>
            </el-descriptions>
            <el-alert
              v-if="icdError"
              class="section-gap"
              type="warning"
              :title="icdError"
              :closable="false"
              show-icon
            />
            <p class="muted-text section-gap">
              ICD-11 状态由 Python 就绪检查返回；不可用时疾病类术语不会自动通过。
            </p>
          </el-card>

          <el-card>
            <template #header>运行配置</template>
            <el-descriptions :column="1" border>
              <el-descriptions-item label="应用版本">
                {{ text(config.app_version) }}
              </el-descriptions-item>
              <el-descriptions-item label="全文归档保留">
                {{ text(config.archive_retention_days) }} 天
              </el-descriptions-item>
              <el-descriptions-item label="JWT 有效期">
                {{ formatUptime(config.jwt_ttl_seconds) }}
              </el-descriptions-item>
            </el-descriptions>
          </el-card>
        </div>
      </template>

      <el-empty
        v-else-if="!loading && !error"
        description="暂无系统状态数据"
        :image-size="60"
      />
    </el-card>
  </div>
</template>
