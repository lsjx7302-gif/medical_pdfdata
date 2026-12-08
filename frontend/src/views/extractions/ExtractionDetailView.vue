<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getExtraction } from '@/api/extractions'
import { errorMessage } from '@/api/client'
import { formatDateTime } from '@/domain/display'
import {
  extractionCounts,
  extractionDuration,
  extractionStatusLabel,
  extractionStatusType,
  formatFileSize
} from '@/domain/extraction'
import type { Row } from '@/api/types'

const route = useRoute()
const router = useRouter()
const jobId = computed(() => String(route.params.jobId ?? ''))
const job = ref<Row | null>(null)
const loading = ref(false)
const error = ref('')

const summary = computed<Record<string, unknown>>(() => {
  const value = job.value?.summary
  return value && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {}
})
const counts = computed(() => extractionCounts(summary.value))
const appliedCount = computed(() =>
  Array.isArray(summary.value.applied_change_ids)
    ? summary.value.applied_change_ids.length
    : 0
)
const orphanCount = computed(() =>
  Array.isArray(summary.value.orphan_change_ids)
    ? summary.value.orphan_change_ids.length
    : 0
)
const warnings = computed(() =>
  Array.isArray(summary.value.warnings)
    ? summary.value.warnings.map((warning) => String(warning))
    : []
)
const summaryText = computed(() => JSON.stringify(summary.value, null, 2))
const patientId = computed(() => String(job.value?.patient_id ?? ''))
const visitId = computed(() => String(job.value?.visit_id ?? ''))
const maskedName = computed(() => String(job.value?.masked_name ?? ''))
const maskedIdentifier = computed(() =>
  String(job.value?.masked_identifier ?? '')
)
const modeLabel = computed(() => {
  switch (String(job.value?.mode ?? '')) {
    case 'fast':
      return '快速'
    case 'accurate':
      return '精确'
    default:
      return '默认'
  }
})
const bpLlmLabel = computed(() => {
  const value = job.value?.bp_llm
  if (value === null || value === undefined || value === '') {
    return '默认'
  }
  return Number(value) === 1 || value === true ? '开启' : '关闭'
})
const duration = computed(() =>
  job.value ? extractionDuration(job.value) : '—'
)

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    job.value = await getExtraction(jobId.value)
  } catch (requestError) {
    error.value = errorMessage(requestError)
    job.value = null
  } finally {
    loading.value = false
  }
}

function openPatient(): void {
  if (patientId.value) {
    router.push(`/patients/${encodeURIComponent(patientId.value)}`)
  }
}

function openVisit(): void {
  if (visitId.value) {
    router.push(`/visits/${encodeURIComponent(visitId.value)}`)
  }
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="detail-header">
      <el-button @click="router.push('/extractions')">
        返回抽取历史
      </el-button>
      <el-tag
        v-if="job"
        size="small"
        :type="extractionStatusType(job.status)"
      >
        {{ extractionStatusLabel(job.status) }}
      </el-tag>
    </div>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
    />

    <template v-if="job">
      <el-card class="review-hero">
        <div class="patient-hero-main">
          <div>
            <h2 class="patient-name">
              {{ job.file_name || '抽取任务' }}
            </h2>
            <div class="patient-meta">
              <el-tag size="small">
                {{ extractionStatusLabel(job.status) }}
              </el-tag>
              <span>{{ modeLabel }}模式</span>
              <span>血压 LLM：{{ bpLlmLabel }}</span>
              <span v-if="maskedName">患者 {{ maskedName }}</span>
              <span v-if="maskedIdentifier">
                住院号 {{ maskedIdentifier }}
              </span>
              <span>{{ formatDateTime(job.created_at) }}</span>
            </div>
          </div>
          <div class="action-row" style="margin-top: 0">
            <el-button
              v-if="patientId"
              size="small"
              @click="openPatient"
            >
              查看患者
            </el-button>
            <el-button
              v-if="visitId"
              size="small"
              @click="openVisit"
            >
              查看住院
            </el-button>
          </div>
        </div>
      </el-card>

      <el-alert
        v-if="job.status === 'FAILED'"
        class="section-gap"
        type="error"
        show-icon
        :closable="false"
        :title="job.error_message || '抽取失败'"
      />
      <el-alert
        v-else-if="job.status === 'RUNNING'"
        class="section-gap"
        type="warning"
        show-icon
        :closable="false"
        title="抽取任务正在运行，完成后刷新查看结果。"
      />

      <div class="mini-stat-grid section-gap">
        <el-card shadow="never" class="mini-stat">
          <div class="mini-stat-label">血压报表行</div>
          <div class="mini-stat-value">{{ counts.blood_pressure }}</div>
        </el-card>
        <el-card shadow="never" class="mini-stat">
          <div class="mini-stat-label">诊断报表行</div>
          <div class="mini-stat-value">{{ counts.diagnosis }}</div>
        </el-card>
        <el-card shadow="never" class="mini-stat">
          <div class="mini-stat-label">检验报表行</div>
          <div class="mini-stat-value">{{ counts.lab_result }}</div>
        </el-card>
        <el-card shadow="never" class="mini-stat">
          <div class="mini-stat-label">总览报表行</div>
          <div class="mini-stat-value">{{ counts.summary }}</div>
        </el-card>
      </div>

      <el-card class="section-gap">
        <template #header>任务信息</template>
        <el-descriptions :column="2" border>
          <el-descriptions-item label="文件大小">
            {{ formatFileSize(job.file_size) }}
          </el-descriptions-item>
          <el-descriptions-item label="抽取模式">
            {{ modeLabel }}
          </el-descriptions-item>
          <el-descriptions-item label="血压 LLM">
            {{ bpLlmLabel }}
          </el-descriptions-item>
          <el-descriptions-item label="请求人">
            {{ job.requested_by_name || '—' }}
          </el-descriptions-item>
          <el-descriptions-item label="开始时间">
            {{ formatDateTime(job.started_at) }}
          </el-descriptions-item>
          <el-descriptions-item label="结束时间">
            {{ formatDateTime(job.finished_at) }}
          </el-descriptions-item>
          <el-descriptions-item label="耗时">
            {{ duration }}
          </el-descriptions-item>
          <el-descriptions-item label="修正应用/孤儿">
            {{ appliedCount }} / {{ orphanCount }}
          </el-descriptions-item>
          <el-descriptions-item label="覆盖修订" :span="2">
            {{ summary.overlay_revision ?? '—' }}
          </el-descriptions-item>
        </el-descriptions>

        <template v-if="warnings.length">
          <h3 class="drawer-title">提示</h3>
          <div class="rule-tags">
            <el-tag
              v-for="warning in warnings"
              :key="warning"
              size="small"
              type="warning"
            >
              {{ warning }}
            </el-tag>
          </div>
        </template>
      </el-card>

      <el-card class="section-gap">
        <el-collapse>
          <el-collapse-item name="technical" title="技术信息">
            <el-descriptions :column="2" border>
              <el-descriptions-item label="任务 ID">
                {{ job.id }}
              </el-descriptions-item>
              <el-descriptions-item label="患者编号">
                {{ patientId || '—' }}
              </el-descriptions-item>
              <el-descriptions-item label="住院编号">
                {{ visitId || '—' }}
              </el-descriptions-item>
              <el-descriptions-item label="错误信息">
                {{ job.error_message || '—' }}
              </el-descriptions-item>
            </el-descriptions>
            <h3 class="drawer-title">结果摘要 JSON</h3>
            <pre class="json-preview">{{ summaryText }}</pre>
          </el-collapse-item>
        </el-collapse>
      </el-card>
    </template>
  </div>
</template>
