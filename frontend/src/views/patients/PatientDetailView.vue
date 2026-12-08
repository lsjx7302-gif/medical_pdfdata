<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getPatient } from '@/api/clinical'
import { listReviews } from '@/api/review'
import { errorMessage } from '@/api/client'
import { formatDateTime } from '@/domain/display'
import {
  abnormalLabs,
  bloodPressurePoints,
  bloodPressureTypeShort,
  diagnosisProblems,
  isAbnormalLevel,
  labDisplayName,
  labDisplayValue,
  labFlagTone,
  labValueClass,
  latestBloodPressure
} from '@/domain/patientSummary'
import {
  reviewSeverityLabel,
  reviewSeverityType,
  reviewStatusLabel,
  reviewStatusType,
  reviewTaskTypeLabel
} from '@/domain/review'
import type { Row } from '@/api/types'
import ClinicalTable from '@/components/ClinicalTable.vue'
import ClinicalCrudDialog from '@/components/ClinicalCrudDialog.vue'
import BloodPressureList from '@/components/BloodPressureList.vue'
import BloodPressureTrend from '@/components/BloodPressureTrend.vue'
import { usePermission } from '@/composables/usePermission'

const route = useRoute()
const router = useRouter()
const { can } = usePermission()
const patientId = computed(() => String(route.params.patientId ?? ''))
const detail = ref<Record<string, unknown> | null>(null)
const recentReviews = ref<Row[]>([])
const openReviewTotal = ref(0)
const claimedReviewTotal = ref(0)
const loading = ref(false)
const error = ref('')
const editorVisible = ref(false)

const patient = computed(
  () => (detail.value?.patient ?? {}) as Record<string, unknown>
)
const visits = computed(() => (detail.value?.visits ?? []) as Row[])
const reportRows = computed(
  () => (detail.value?.report_rows ?? {}) as Record<string, Row[]>
)
const counts = computed(
  () => (detail.value?.counts ?? {}) as Record<string, number>
)

const bpPoints = computed(() =>
  bloodPressurePoints(reportRows.value.blood_pressure ?? [])
)
const latestBp = computed(() => latestBloodPressure(bpPoints.value))
const allBpSameDate = computed(() => {
  const dates = new Set(
    bpPoints.value.map((point) => (point.time || point.timeLabel).slice(0, 10))
  )
  return bpPoints.value.length > 1 && dates.size <= 1
})
const bpUseList = computed(
  () => bpPoints.value.length <= 1 || allBpSameDate.value
)
const bpCardTitle = computed(() => {
  if (allBpSameDate.value) {
    return '同日血压'
  }
  return bpUseList.value ? '血压记录' : '血压趋势'
})
const latestBpLabel = computed(() => {
  const point = latestBp.value
  if (!point) {
    return ''
  }
  const type = bloodPressureTypeShort(point.measurementType)
  if (bpUseList.value) {
    return `${type} ${point.systolic}/${point.diastolic} mmHg`
  }
  return `最近 ${point.systolic}/${point.diastolic} mmHg · ${type}`
})
const abnormalLabRows = computed(() =>
  abnormalLabs(reportRows.value.lab_result ?? [])
)
const diagnoses = computed(() =>
  diagnosisProblems(reportRows.value.diagnosis ?? [])
)
const diagnosisPreview = computed(() => diagnoses.value.slice(0, 8))
const abnormalLabPreview = computed(() => abnormalLabRows.value.slice(0, 6))
const pendingReviewCount = computed(
  () => openReviewTotal.value + claimedReviewTotal.value
)

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    detail.value = await getPatient(patientId.value)
  } catch (requestError) {
    error.value = errorMessage(requestError)
    detail.value = null
  } finally {
    loading.value = false
  }
  await loadReviews()
}

async function loadReviews(): Promise<void> {
  const [recent, open, claimed] = await Promise.allSettled([
    listReviews({ patientId: patientId.value, limit: 5, offset: 0 }),
    listReviews({
      patientId: patientId.value,
      status: 'OPEN',
      limit: 1,
      offset: 0
    }),
    listReviews({
      patientId: patientId.value,
      status: 'CLAIMED',
      limit: 1,
      offset: 0
    })
  ])
  recentReviews.value = recent.status === 'fulfilled' ? recent.value.items : []
  openReviewTotal.value =
    open.status === 'fulfilled' ? open.value.total : 0
  claimedReviewTotal.value =
    claimed.status === 'fulfilled' ? claimed.value.total : 0
}

function openVisit(row: Row): void {
  if (row.visit_id) {
    router.push(`/visits/${encodeURIComponent(String(row.visit_id))}`)
  }
}

function openReview(row: Row): void {
  if (row.id !== undefined && row.id !== null) {
    router.push(`/reviews/${row.id}`)
  }
}

function visitTimeLabel(row: Row): string {
  return formatDateTime(row.first_event_time || row.created_at)
}

function bpTagType(level: unknown): 'success' | 'warning' | 'danger' | 'info' {
  if (!isAbnormalLevel(level)) {
    return 'success'
  }
  const value = String(level)
  if (value.includes('危急')) {
    return 'danger'
  }
  if (value.includes('低')) {
    return 'info'
  }
  return 'warning'
}

function diagnosisLabel(value: string): string {
  const normalized = value.toLowerCase()
  if (normalized === 'confirmed' || value.includes('确诊')) {
    return '确诊'
  }
  if (normalized === 'suspected' || value.includes('疑似')) {
    return '疑似'
  }
  if (normalized.includes('consultation') || value.includes('会诊')) {
    return '会诊'
  }
  return value
}

function diagnosisTagType(
  value: string
): 'success' | 'warning' | 'info' | 'danger' {
  const label = diagnosisLabel(value)
  if (label === '确诊') {
    return 'success'
  }
  if (label === '疑似') {
    return 'warning'
  }
  return 'info'
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="detail-header">
      <el-button @click="router.push('/patients')">返回患者列表</el-button>
      <el-tag type="info">患者临床首页</el-tag>
    </div>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
    />

    <template v-if="detail">
      <el-card class="patient-hero">
        <div class="patient-hero-main">
          <div>
            <h2 class="patient-name">
              {{ patient.masked_name || '未命名患者' }}
            </h2>
            <div class="patient-meta">
              <el-tag size="small">{{ patient.gender || '—' }}</el-tag>
              <el-tag size="small" type="info">
                {{ patient.age || '—' }}
              </el-tag>
              <span>住院号 {{ patient.masked_identifier || '—' }}</span>
              <span>建档 {{ formatDateTime(patient.created_at) }}</span>
            </div>
          </div>
          <el-button
            v-if="can('patient.edit')"
            type="primary"
            plain
            size="small"
            @click="editorVisible = true"
          >
            编辑患者
          </el-button>
        </div>
      </el-card>

      <div class="mini-stat-grid section-gap">
        <el-card shadow="never" class="mini-stat">
          <div class="mini-stat-label">住院次数</div>
          <div class="mini-stat-value">{{ counts.visits ?? 0 }}</div>
        </el-card>
        <el-card shadow="never" class="mini-stat">
          <div class="mini-stat-label">血压记录</div>
          <div class="mini-stat-value">{{ bpPoints.length }}</div>
        </el-card>
        <el-card shadow="never" class="mini-stat">
          <div class="mini-stat-label">诊断记录</div>
          <div class="mini-stat-value">{{ diagnoses.length }}</div>
        </el-card>
        <el-card shadow="never" class="mini-stat">
          <div class="mini-stat-label">异常检验</div>
          <div
            class="mini-stat-value"
            :class="{ 'is-danger': abnormalLabRows.length > 0 }"
          >
            {{ abnormalLabRows.length }}
          </div>
        </el-card>
        <el-card shadow="never" class="mini-stat">
          <div class="mini-stat-label">待处理审核</div>
          <div
            class="mini-stat-value"
            :class="{ 'is-danger': pendingReviewCount > 0 }"
          >
            {{ pendingReviewCount }}
          </div>
        </el-card>
      </div>

      <el-row :gutter="16" class="section-gap">
        <el-col :xs="24" :lg="15">
          <el-card>
            <template #header>
              <div class="card-header">
                <span>住院时间线</span>
                <span class="muted-text">{{ visits.length }} 次住院</span>
              </div>
            </template>
            <el-empty
              v-if="!visits.length"
              description="暂无住院记录"
              :image-size="60"
            />
            <el-timeline v-else>
              <el-timeline-item
                v-for="visit in visits"
                :key="String(visit.visit_id)"
                :timestamp="visitTimeLabel(visit)"
                placement="top"
              >
                <div
                  class="timeline-card clickable-row"
                  @click="openVisit(visit)"
                >
                  <div class="timeline-title">
                    {{ visit.department || '住院记录' }}
                  </div>
                  <div class="timeline-meta">
                    <span>事件 {{ visit.event_count ?? 0 }}</span>
                    <span>血压 {{ visit.blood_pressure_count ?? 0 }}</span>
                    <span>诊断 {{ visit.diagnosis_count ?? 0 }}</span>
                  </div>
                  <div
                    v-if="visit.last_event_time"
                    class="muted-text"
                  >
                    最近记录 {{ formatDateTime(visit.last_event_time) }}
                  </div>
                </div>
              </el-timeline-item>
            </el-timeline>
          </el-card>

          <el-card class="section-gap">
            <template #header>
              <div class="card-header">
                <span>{{ bpCardTitle }}</span>
                <el-tag
                  v-if="latestBp"
                  size="small"
                  :type="bpTagType(latestBp.abnormalLevel)"
                >
                  {{ latestBpLabel }}
                </el-tag>
                <span v-else class="muted-text">暂无血压记录</span>
              </div>
            </template>
            <BloodPressureList v-if="bpUseList" :points="bpPoints" />
            <BloodPressureTrend v-else :points="bpPoints" />
          </el-card>

          <el-card class="section-gap">
            <template #header>
              <div class="card-header">
                <span>诊断问题列表</span>
                <span class="muted-text">共 {{ diagnoses.length }} 条</span>
              </div>
            </template>
            <el-empty
              v-if="!diagnoses.length"
              description="暂无诊断记录"
              :image-size="60"
            />
            <ul v-else class="problem-list">
              <li
                v-for="problem in diagnosisPreview"
                :key="`${problem.name}-${problem.time}`"
                class="problem-item"
              >
                <div class="problem-main">
                  <span class="problem-name">{{ problem.name }}</span>
                  <el-tag
                    v-if="problem.certainty"
                    size="small"
                    :type="diagnosisTagType(problem.certainty)"
                  >
                    {{ diagnosisLabel(problem.certainty) }}
                  </el-tag>
                  <span
                    v-if="problem.department"
                    class="muted-text"
                  >
                    {{ problem.department }}
                  </span>
                  <span class="muted-text">{{ problem.timeLabel }}</span>
                </div>
                <div
                  v-if="problem.icd11Title && problem.icd11Title !== '未匹配'"
                  class="muted-text"
                >
                  ICD-11：{{ problem.icd11Title }}
                </div>
              </li>
            </ul>
            <p
              v-if="diagnoses.length > diagnosisPreview.length"
              class="muted-text"
            >
              还有 {{ diagnoses.length - diagnosisPreview.length }} 条，完整列表见下方数据明细。
            </p>
          </el-card>
        </el-col>

        <el-col :xs="24" :lg="9">
          <el-card>
            <template #header>
              <div class="card-header">
                <span>异常检验</span>
                <span class="muted-text">
                  {{ abnormalLabRows.length }} 条
                </span>
              </div>
            </template>
            <el-empty
              v-if="!abnormalLabRows.length"
              description="暂无异常检验"
              :image-size="60"
            />
            <div v-else>
              <div
                v-for="(lab, index) in abnormalLabPreview"
                :key="`lab-${index}`"
                class="lab-item"
              >
                <div class="lab-main">
                  <span class="lab-name">{{ labDisplayName(lab) }}</span>
                  <el-tag
                    size="small"
                    :type="labFlagTone(lab.abnormal_flag)"
                  >
                    {{ lab.abnormal_flag || '异常' }}
                  </el-tag>
                </div>
                <div class="lab-value">
                  <strong :class="labValueClass(lab)">
                    {{ labDisplayValue(lab) }}
                  </strong>
                  <span v-if="lab.unit">{{ lab.unit }}</span>
                  <span
                    v-if="lab.reference_range"
                    class="muted-text"
                  >
                    参考 {{ lab.reference_range }}
                  </span>
                </div>
                <div class="muted-text">
                  {{ formatDateTime(lab.measurement_time, lab.time_precision) }}
                  <template v-if="lab.specimen"> · {{ lab.specimen }}</template>
                </div>
              </div>
              <p
                v-if="abnormalLabRows.length > abnormalLabPreview.length"
                class="muted-text"
              >
                还有 {{ abnormalLabRows.length - abnormalLabPreview.length }} 条，完整列表见下方数据明细。
              </p>
            </div>
          </el-card>

          <el-card class="section-gap">
            <template #header>
              <div class="card-header">
                <span>最近审核</span>
                <span class="muted-text">
                  待处理 {{ pendingReviewCount }}
                </span>
              </div>
            </template>
            <el-empty
              v-if="!recentReviews.length"
              description="暂无审核任务"
              :image-size="60"
            />
            <div
              v-for="task in recentReviews"
              :key="String(task.id)"
              class="review-item clickable-row"
              @click="openReview(task)"
            >
              <div class="review-main">
                <el-tag
                  size="small"
                  :type="reviewStatusType(task.status)"
                >
                  {{ reviewStatusLabel(task.status) }}
                </el-tag>
                <span class="review-type">
                  {{ reviewTaskTypeLabel(task.task_type) }}
                </span>
                <el-tag
                  v-if="task.severity"
                  size="small"
                  :type="reviewSeverityType(task.severity)"
                >
                  {{ reviewSeverityLabel(task.severity) }}
                </el-tag>
              </div>
              <div class="review-title">
                {{ task.title || '审核任务' }}
              </div>
              <div class="muted-text">
                {{ formatDateTime(task.created_at) }}
              </div>
            </div>
          </el-card>
        </el-col>
      </el-row>

      <el-card class="section-gap">
        <template #header>数据明细</template>
        <el-collapse>
          <el-collapse-item name="report-rows">
            <template #title>
              报表行（血压 {{ reportRows.blood_pressure?.length ?? 0 }} /
              诊断 {{ reportRows.diagnosis?.length ?? 0 }} /
              检验 {{ reportRows.lab_result?.length ?? 0 }}）
            </template>
            <el-tabs>
              <el-tab-pane label="血压">
                <ClinicalTable
                  :rows="reportRows.blood_pressure ?? []"
                  entity="bpReport"
                />
              </el-tab-pane>
              <el-tab-pane label="诊断">
                <ClinicalTable
                  :rows="reportRows.diagnosis ?? []"
                  entity="diagnosisReport"
                />
              </el-tab-pane>
              <el-tab-pane label="检验">
                <ClinicalTable
                  :rows="reportRows.lab_result ?? []"
                  entity="labReport"
                />
              </el-tab-pane>
            </el-tabs>
          </el-collapse-item>
          <el-collapse-item name="technical">
            <template #title>技术信息</template>
            <el-descriptions :column="2" border>
              <el-descriptions-item label="患者编号">
                {{ patientId }}
              </el-descriptions-item>
              <el-descriptions-item label="建档时间">
                {{ formatDateTime(patient.created_at) }}
              </el-descriptions-item>
              <el-descriptions-item label="更新时间">
                {{ formatDateTime(patient.updated_at) }}
              </el-descriptions-item>
              <el-descriptions-item label="报表行">
                血压 {{ counts.blood_pressure ?? 0 }} /
                诊断 {{ counts.diagnosis ?? 0 }} /
                检验 {{ counts.lab_result ?? 0 }}
              </el-descriptions-item>
            </el-descriptions>
          </el-collapse-item>
        </el-collapse>
      </el-card>
    </template>

    <ClinicalCrudDialog
      v-model="editorVisible"
      entity-type="PATIENT"
      mode="edit"
      :row="patient"
      :patient-id="patientId"
      @saved="load"
    />
  </div>
</template>
