<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowDown } from '@element-plus/icons-vue'
import {
  downloadVisitArtifact,
  downloadVisitCsv,
  getVisit,
  getVisitArchiveStatus,
  getVisitLabs,
  type ArtifactName,
  type VisitArchiveStatus
} from '@/api/clinical'
import { deleteClinicalRow } from '@/api/crud'
import { listReviews } from '@/api/review'
import { blobErrorMessage, errorMessage } from '@/api/client'
import { formatCell, formatDateTime } from '@/domain/display'
import {
  abnormalLabs,
  labDisplayName,
  labDisplayValue,
  labFlagTone,
  labValueClass,
  visitDiagnoses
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
import { saveBlob } from '@/utils/download'
import { usePermission } from '@/composables/usePermission'

const route = useRoute()
const router = useRouter()
const { can } = usePermission()
const visitId = computed(() => String(route.params.visitId ?? ''))
const detail = ref<Record<string, unknown> | null>(null)
const labs = ref<Row[]>([])
const archive = ref<VisitArchiveStatus | null>(null)
const recentReviews = ref<Row[]>([])
const openReviewTotal = ref(0)
const claimedReviewTotal = ref(0)
const loading = ref(false)
const downloading = ref(false)
const removing = ref(false)
const error = ref('')
const showNoise = ref(false)
const eventFilter = ref('')
const eventLimit = ref(6)

const patient = computed(
  () => (detail.value?.patient ?? {}) as Record<string, unknown>
)
const patientId = computed(() => String(patient.value.patient_id ?? ''))
const events = computed(() => (detail.value?.events ?? []) as Row[])
const bloodPressure = computed(
  () => (detail.value?.blood_pressure ?? []) as Row[]
)
const diagnosisRows = computed(
  () => (detail.value?.diagnosis ?? []) as Row[]
)
const diagnosis = computed(() =>
  showNoise.value
    ? diagnosisRows.value
    : diagnosisRows.value.filter((row) => !isTruthyFlag(row.is_noise))
)
const reportRows = computed(
  () => (detail.value?.report_rows ?? {}) as Record<string, Row[]>
)
const counts = computed(
  () => (detail.value?.counts ?? {}) as Record<string, number>
)

const diagnosisSummary = computed(() => visitDiagnoses(diagnosisRows.value))
const diagnosisPreview = computed(() => diagnosisSummary.value.slice(0, 8))
const abnormalLabRows = computed(() => abnormalLabs(labs.value))
const abnormalLabPreview = computed(() => abnormalLabRows.value.slice(0, 6))
const pendingReviewCount = computed(
  () => openReviewTotal.value + claimedReviewTotal.value
)
const archiveUnavailable = computed(
  () => archive.value !== null && !archive.value.available
)

const eventTimes = computed(() =>
  events.value
    .map((row) => String(row.event_start_time ?? ''))
    .filter(Boolean)
    .sort()
)
const recordRange = computed(() => {
  if (!eventTimes.value.length) {
    return '—'
  }
  return `${formatDateTime(eventTimes.value[0])} 至 ${formatDateTime(
    eventTimes.value[eventTimes.value.length - 1]
  )}`
})
const primaryDepartment = computed(() => {
  const row = events.value.find(
    (event) => String(event.department ?? '').trim() !== ''
  )
  return row ? String(row.department) : ''
})
const eventTypeOptions = computed(() => {
  const types = new Set(
    events.value
      .map((event) => String(event.event_type ?? ''))
      .filter(Boolean)
  )
  return [...types]
    .sort()
    .map((value) => ({ value, label: eventTypeLabel(value) }))
})
const filteredEvents = computed(() => {
  let rows = events.value
  if (eventFilter.value === '__key__') {
    rows = rows.filter(isKeyEvent)
  } else if (eventFilter.value) {
    rows = rows.filter(
      (event) => String(event.event_type ?? '') === eventFilter.value
    )
  }
  return [...rows].sort(compareEventTime)
})
const visibleEvents = computed(() =>
  filteredEvents.value.slice(0, eventLimit.value)
)
const hasMoreEvents = computed(
  () => filteredEvents.value.length > eventLimit.value
)

const editorVisible = ref(false)
const editorMode = ref<'create' | 'edit'>('edit')
const editorEntity = ref('BP')
const editorRow = ref<Row | null>(null)

const entityLabels: Record<string, string> = {
  BP: '血压',
  DIAGNOSIS: '诊断',
  LAB: '检验',
  EVENT: '事件'
}

const KEY_EVENT_TYPES = new Set([
  'admission_record',
  'discharge_record',
  'surgery',
  'operation',
  'imaging'
])

function isTruthyFlag(value: unknown): boolean {
  return value === true || Number(value) === 1 || String(value) === 'true'
}

function entityLabel(entityType: string): string {
  return entityLabels[entityType] ?? '记录'
}

function isKeyEvent(row: Row): boolean {
  const type = String(row.event_type ?? '')
  return KEY_EVENT_TYPES.has(type) || type.startsWith('consultation')
}

function compareEventTime(left: Row, right: Row): number {
  const leftTime = String(left.event_start_time ?? '')
  const rightTime = String(right.event_start_time ?? '')
  if (leftTime && rightTime) {
    return leftTime.localeCompare(rightTime)
  }
  if (leftTime) {
    return -1
  }
  if (rightTime) {
    return 1
  }
  return Number(left.source_start ?? 0) - Number(right.source_start ?? 0)
}

function eventTypeLabel(value: unknown): string {
  return formatCell('event_type', value)
}

function eventTagType(
  value: unknown
): '' | 'success' | 'warning' | 'danger' | 'info' {
  const type = String(value ?? '')
  if (type === 'admission_record') {
    return 'success'
  }
  if (type === 'discharge_record') {
    return 'info'
  }
  if (type.startsWith('consultation')) {
    return 'warning'
  }
  if (type === 'surgery' || type === 'operation') {
    return 'danger'
  }
  if (type === 'imaging' || type === 'lab') {
    return 'info'
  }
  return ''
}

function eventTimestamp(row: Row): string {
  return row.event_start_time
    ? formatDateTime(row.event_start_time)
    : '时间待确认'
}

function eventTitle(row: Row): string {
  const title = String(row.event_title ?? '').trim()
  const typeLabel = eventTypeLabel(row.event_type)
  // Many records use the section name as both type and title; showing both
  // would repeat the same words in the timeline.
  return !title || title === typeLabel ? '' : title
}

function diagnosisStatusLabel(value: unknown): string {
  return formatCell('diagnosis_status', value)
}

function diagnosisStatusType(
  value: unknown
): 'success' | 'warning' | 'danger' | 'info' {
  const label = diagnosisStatusLabel(value)
  if (label === '确诊') {
    return 'success'
  }
  if (label === '疑似') {
    return 'warning'
  }
  if (label === '否定' || label === '排除') {
    return 'danger'
  }
  return 'info'
}

function showMoreEvents(): void {
  eventLimit.value += 6
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    detail.value = await getVisit(visitId.value)
  } catch (requestError) {
    error.value = errorMessage(requestError)
    detail.value = null
  } finally {
    loading.value = false
  }
  await Promise.allSettled([loadLabs(), loadArchive(), loadReviews()])
}

async function loadLabs(): Promise<void> {
  try {
    labs.value = await getVisitLabs(visitId.value)
  } catch {
    labs.value = []
  }
}

async function loadArchive(): Promise<void> {
  try {
    archive.value = await getVisitArchiveStatus(visitId.value)
  } catch {
    archive.value = null
  }
}

async function loadReviews(): Promise<void> {
  const [recent, open, claimed] = await Promise.allSettled([
    listReviews({ visitId: visitId.value, limit: 5, offset: 0 }),
    listReviews({
      visitId: visitId.value,
      status: 'OPEN',
      limit: 1,
      offset: 0
    }),
    listReviews({
      visitId: visitId.value,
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

async function downloadArtifact(
  command: string | number | object
): Promise<void> {
  const name = String(command)
  downloading.value = true
  try {
    const file =
      name === 'csv'
        ? await downloadVisitCsv(visitId.value)
        : await downloadVisitArtifact(visitId.value, name as ArtifactName)
    saveBlob(file.blob, file.fileName)
    ElMessage.success('归档下载已开始')
  } catch (requestError) {
    ElMessage.error(await blobErrorMessage(requestError))
  } finally {
    downloading.value = false
  }
}

function openCreate(entityType: string): void {
  editorEntity.value = entityType
  editorMode.value = 'create'
  editorRow.value = null
  editorVisible.value = true
}

function openEdit(entityType: string, row: Row): void {
  editorEntity.value = entityType
  editorMode.value = 'edit'
  editorRow.value = row
  editorVisible.value = true
}

async function removeRow(entityType: string, row: Row): Promise<void> {
  const label = entityLabel(entityType)
  try {
    await ElMessageBox.confirm(
      `确定删除这条${label}吗？删除会写入 manual_change 并同步重建。`,
      `删除${label}`,
      {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消'
      }
    )
  } catch {
    return
  }
  removing.value = true
  try {
    await deleteClinicalRow(entityType, row)
    ElMessage.success(`${label}已删除，重建完成后生效`)
    await load()
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    removing.value = false
  }
}

watch(eventFilter, () => {
  eventLimit.value = 6
})

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="detail-header">
      <el-button @click="router.push('/visits')">返回住院列表</el-button>
      <el-tag type="info">住院临床视图</el-tag>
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
              <span v-if="primaryDepartment">{{ primaryDepartment }}</span>
              <span>记录跨度 {{ recordRange }}</span>
            </div>
            <div class="action-row">
              <el-button
                v-if="patientId"
                size="small"
                @click="
                  router.push(`/patients/${encodeURIComponent(patientId)}`)
                "
              >
                查看患者
              </el-button>
              <el-button
                size="small"
                @click="
                  router.push(
                    `/visits/${encodeURIComponent(visitId)}/report`
                  )
                "
              >
                报告预览
              </el-button>
              <el-button
                v-if="can('artifact.download')"
                size="small"
                @click="
                  router.push(
                    `/visits/${encodeURIComponent(visitId)}/source`
                  )
                "
              >
                原文/PDF 对照
              </el-button>
              <el-dropdown
                v-if="can('artifact.download')"
                trigger="click"
                :disabled="archiveUnavailable"
                @command="downloadArtifact"
              >
                <el-button
                  type="primary"
                  plain
                  size="small"
                  :loading="downloading"
                >
                  下载归档
                  <el-icon class="el-icon--right"><ArrowDown /></el-icon>
                </el-button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item command="json">
                      完整 JSON
                    </el-dropdown-item>
                    <el-dropdown-item command="report_rows">
                      报表行 JSON
                    </el-dropdown-item>
                    <el-dropdown-item command="raw">
                      原始抽取 JSON
                    </el-dropdown-item>
                    <el-dropdown-item command="raw_original">
                      修正前原始 JSON
                    </el-dropdown-item>
                    <el-dropdown-item command="csv" divided>
                      CSV 压缩包（Excel）
                    </el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
              <el-tag
                v-if="archive"
                size="small"
                :type="archive.available ? 'success' : 'info'"
              >
                {{
                  archive.available
                    ? `归档可用 · ${formatDateTime(archive.created_at)}`
                    : '归档不可用'
                }}
              </el-tag>
            </div>
          </div>
        </div>
      </el-card>

      <div class="mini-stat-grid section-gap">
        <el-card shadow="never" class="mini-stat">
          <div class="mini-stat-label">医疗事件</div>
          <div class="mini-stat-value">{{ events.length }}</div>
        </el-card>
        <el-card shadow="never" class="mini-stat">
          <div class="mini-stat-label">血压记录</div>
          <div class="mini-stat-value">{{ bloodPressure.length }}</div>
        </el-card>
        <el-card shadow="never" class="mini-stat">
          <div class="mini-stat-label">诊断</div>
          <div class="mini-stat-value">{{ diagnosisSummary.length }}</div>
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
                <span>事件时间线</span>
                <span class="muted-text">
                  {{ filteredEvents.length }} 条
                </span>
              </div>
            </template>
            <div class="tab-toolbar">
              <el-select
                v-model="eventFilter"
                size="small"
                placeholder="全部类型"
                style="width: 170px"
              >
                <el-option label="全部类型" value="" />
                <el-option label="关键节点" value="__key__" />
                <el-option
                  v-for="option in eventTypeOptions"
                  :key="option.value"
                  :label="option.label"
                  :value="option.value"
                />
              </el-select>
              <span class="muted-text">
                默认按记录时间排列，完整事件见下方数据明细。
              </span>
            </div>
            <el-empty
              v-if="!visibleEvents.length"
              description="暂无匹配事件"
              :image-size="60"
            />
            <el-timeline v-else>
              <el-timeline-item
                v-for="event in visibleEvents"
                :key="String(event.event_id)"
                :timestamp="eventTimestamp(event)"
                placement="top"
              >
                <div class="timeline-card">
                  <div class="timeline-title">
                    <el-tag
                      size="small"
                      :type="eventTagType(event.event_type)"
                    >
                      {{ eventTypeLabel(event.event_type) }}
                    </el-tag>
                    <span v-if="eventTitle(event)">
                      {{ eventTitle(event) }}
                    </span>
                  </div>
                  <div class="timeline-meta">
                    <span v-if="event.department">
                      {{ event.department }}
                    </span>
                    <span v-if="event.doctor">{{ event.doctor }}</span>
                    <span v-if="event.page_start">
                      第 {{ event.page_start }} 页
                    </span>
                  </div>
                </div>
              </el-timeline-item>
            </el-timeline>
            <el-button
              v-if="hasMoreEvents"
              size="small"
              @click="showMoreEvents"
            >
              显示更多（剩余
              {{ filteredEvents.length - visibleEvents.length }} 条）
            </el-button>
          </el-card>

          <el-card class="section-gap">
            <template #header>
              <div class="card-header">
                <span>诊断摘要</span>
                <span class="muted-text">
                  共 {{ diagnosisSummary.length }} 条
                </span>
              </div>
            </template>
            <el-empty
              v-if="!diagnosisSummary.length"
              description="暂无诊断记录"
              :image-size="60"
            />
            <ul v-else class="problem-list">
              <li
                v-for="item in diagnosisPreview"
                :key="`${item.name}-${item.time}`"
                class="problem-item"
              >
                <div class="problem-main">
                  <span class="problem-name">{{ item.name }}</span>
                  <el-tag
                    v-if="item.status"
                    size="small"
                    :type="diagnosisStatusType(item.status)"
                  >
                    {{ diagnosisStatusLabel(item.status) }}
                  </el-tag>
                  <span v-if="item.department" class="muted-text">
                    {{ item.department }}
                  </span>
                  <span class="muted-text">{{ item.timeLabel }}</span>
                </div>
              </li>
            </ul>
            <p
              v-if="diagnosisSummary.length > diagnosisPreview.length"
              class="muted-text"
            >
              还有
              {{ diagnosisSummary.length - diagnosisPreview.length }}
              条，完整列表见下方数据明细。
            </p>
          </el-card>
        </el-col>

        <el-col :xs="24" :lg="9">
          <el-card>
            <template #header>
              <div class="card-header">
                <span>异常检验</span>
                <span class="muted-text">
                  {{ abnormalLabRows.length }} / 共 {{ labs.length }} 条检验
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
                  <template v-if="lab.specimen">
                    · {{ lab.specimen }}
                  </template>
                </div>
              </div>
              <p
                v-if="abnormalLabRows.length > abnormalLabPreview.length"
                class="muted-text"
              >
                还有
                {{ abnormalLabRows.length - abnormalLabPreview.length }}
                条，完整列表见下方数据明细。
              </p>
              <p class="muted-text">检验按患者维度展示。</p>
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
              @click="
                router.push(`/reviews/${encodeURIComponent(String(task.id))}`)
              "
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
          <el-collapse-item name="facts">
            <template #title>事实层（可修正）</template>
            <el-tabs>
              <el-tab-pane label="事件">
                <div class="tab-toolbar">
                  <span class="muted-text">
                    事件暂不支持新增，仅可编辑或删除。
                  </span>
                </div>
                <ClinicalTable
                  :rows="events"
                  entity="event"
                  :actions="can('clinical.write')"
                >
                  <template #actions="{ row }">
                    <el-button
                      link
                      type="primary"
                      size="small"
                      @click="openEdit('EVENT', row)"
                    >
                      编辑
                    </el-button>
                    <el-button
                      link
                      type="danger"
                      size="small"
                      :disabled="removing"
                      @click="removeRow('EVENT', row)"
                    >
                      删除
                    </el-button>
                  </template>
                </ClinicalTable>
              </el-tab-pane>
              <el-tab-pane label="血压">
                <div v-if="can('clinical.write')" class="tab-toolbar">
                  <el-button
                    type="primary"
                    plain
                    size="small"
                    @click="openCreate('BP')"
                  >
                    新增血压
                  </el-button>
                </div>
                <ClinicalTable
                  :rows="bloodPressure"
                  entity="bp"
                  :actions="can('clinical.write')"
                >
                  <template #actions="{ row }">
                    <el-button
                      link
                      type="primary"
                      size="small"
                      @click="openEdit('BP', row)"
                    >
                      编辑
                    </el-button>
                    <el-button
                      link
                      type="danger"
                      size="small"
                      :disabled="removing"
                      @click="removeRow('BP', row)"
                    >
                      删除
                    </el-button>
                  </template>
                </ClinicalTable>
              </el-tab-pane>
              <el-tab-pane label="诊断">
                <div class="tab-toolbar">
                  <el-checkbox v-model="showNoise">
                    显示噪声诊断（{{ diagnosisRows.length - diagnosis.length }}）
                  </el-checkbox>
                  <el-button
                    v-if="can('clinical.write')"
                    type="primary"
                    plain
                    size="small"
                    @click="openCreate('DIAGNOSIS')"
                  >
                    新增诊断
                  </el-button>
                </div>
                <ClinicalTable
                  :rows="diagnosis"
                  entity="diagnosis"
                  :actions="can('clinical.write')"
                >
                  <template #actions="{ row }">
                    <el-button
                      link
                      type="primary"
                      size="small"
                      @click="openEdit('DIAGNOSIS', row)"
                    >
                      编辑
                    </el-button>
                    <el-button
                      link
                      type="danger"
                      size="small"
                      :disabled="removing"
                      @click="removeRow('DIAGNOSIS', row)"
                    >
                      删除
                    </el-button>
                  </template>
                </ClinicalTable>
              </el-tab-pane>
              <el-tab-pane :label="`检验 (${labs.length})`">
                <div class="tab-toolbar">
                  <span class="muted-text">
                    检验按患者维度展示，修改会影响该患者的所有住院。
                  </span>
                  <el-button
                    v-if="can('clinical.write')"
                    type="primary"
                    plain
                    size="small"
                    @click="openCreate('LAB')"
                  >
                    新增检验
                  </el-button>
                </div>
                <ClinicalTable
                  :rows="labs"
                  entity="lab"
                  :actions="can('clinical.write')"
                >
                  <template #actions="{ row }">
                    <el-button
                      link
                      type="primary"
                      size="small"
                      @click="openEdit('LAB', row)"
                    >
                      编辑
                    </el-button>
                    <el-button
                      link
                      type="danger"
                      size="small"
                      :disabled="removing"
                      @click="removeRow('LAB', row)"
                    >
                      删除
                    </el-button>
                  </template>
                </ClinicalTable>
              </el-tab-pane>
            </el-tabs>
          </el-collapse-item>
          <el-collapse-item name="reports">
            <template #title>报表行（患者维度）</template>
            <el-tabs tab-position="left">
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
              <el-descriptions-item label="住院编号">
                {{ visitId }}
              </el-descriptions-item>
              <el-descriptions-item label="患者编号">
                {{ patientId || '—' }}
              </el-descriptions-item>
              <el-descriptions-item label="归档状态">
                {{
                  archive
                    ? archive.available
                      ? '可用'
                      : '不可用'
                    : '—'
                }}
              </el-descriptions-item>
              <el-descriptions-item label="归档保留期">
                {{ archive ? `${archive.retention_days} 天` : '—' }}
              </el-descriptions-item>
              <el-descriptions-item label="记录数">
                事件 {{ counts.events ?? 0 }} /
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
      :entity-type="editorEntity"
      :mode="editorMode"
      :row="editorRow"
      :visit-id="visitId"
      :patient-id="patientId"
      @saved="load"
    />
  </div>
</template>
