<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { Row } from '@/api/types'
import { formatCell } from '@/domain/display'
import {
  isAbnormalLab,
  isAbnormalLevel,
  labFlagTone
} from '@/domain/patientSummary'

export type ClinicalEntity =
  | 'event'
  | 'bp'
  | 'diagnosis'
  | 'lab'
  | 'bpReport'
  | 'diagnosisReport'
  | 'labReport'

interface ColumnDef {
  key: string
  label: string
  width?: number
  minWidth?: number
}

const COLUMNS: Record<ClinicalEntity, ColumnDef[]> = {
  event: [
    { key: 'event_start_time', label: '时间', width: 150 },
    { key: 'event_type', label: '事件', minWidth: 240 },
    { key: 'department', label: '科室', width: 100 },
    { key: 'doctor', label: '医生', width: 90 },
    { key: 'time_precision', label: '时间精度', width: 90 },
    { key: 'page_start', label: '起始页', width: 75 }
  ],
  bp: [
    { key: 'measurement_time', label: '测量时间', width: 150 },
    { key: 'measurement_type', label: '测量类型', width: 130 },
    { key: 'systolic', label: '收缩压', width: 80 },
    { key: 'diastolic', label: '舒张压', width: 80 },
    { key: 'unit', label: '单位', width: 70 },
    { key: 'department', label: '科室', width: 100 },
    { key: 'event_type', label: '事件类型', width: 110 },
    { key: 'review_status', label: '复核状态', width: 100 },
    { key: 'is_manually_corrected', label: '人工修正', width: 90 }
  ],
  diagnosis: [
    { key: 'diagnosis_time_text', label: '诊断时间', width: 150 },
    { key: 'normalized_diagnosis', label: '诊断名称', minWidth: 220 },
    { key: 'diagnosis_status', label: '状态', width: 90 },
    { key: 'diagnosis_type', label: '类型', width: 120 },
    { key: 'department', label: '科室', width: 100 },
    { key: 'time_precision', label: '时间精度', width: 90 },
    { key: 'evidence_text', label: '诊断依据', minWidth: 200 },
    { key: 'is_noise', label: '噪声', width: 70 }
  ],
  lab: [
    { key: 'measurement_time', label: '检测时间', width: 150 },
    { key: 'item_name', label: '项目', minWidth: 140 },
    { key: 'value', label: '结果', width: 90 },
    { key: 'unit', label: '单位', width: 80 },
    { key: 'reference_range', label: '参考范围', minWidth: 140 },
    { key: 'abnormal_flag', label: '异常', width: 80 },
    { key: 'specimen', label: '标本', width: 90 }
  ],
  bpReport: [
    { key: 'detection_time', label: '检测时间', width: 150 },
    { key: 'measurement_type', label: '测量类型', width: 140 },
    { key: 'blood_pressure_value', label: '血压值', width: 120 },
    { key: 'abnormal_level', label: '异常等级', width: 90 },
    { key: 'related_diagnosis', label: '相关诊断', minWidth: 220 },
    { key: 'treatment_stage', label: '治疗阶段', width: 100 },
    { key: 'time_precision', label: '时间精度', width: 90 },
    { key: 'review_status', label: '复核状态', width: 100 }
  ],
  diagnosisReport: [
    { key: 'diagnosis_time', label: '诊断时间', width: 150 },
    { key: 'disease_name', label: '疾病名称', minWidth: 200 },
    { key: 'icd11_title', label: 'ICD-11 诊断', minWidth: 200 },
    { key: 'department', label: '科室', width: 100 },
    { key: 'diagnosis_type', label: '诊断类型', width: 120 },
    { key: 'certainty', label: '确定性', width: 90 },
    { key: 'diagnosis_basis', label: '诊断依据', minWidth: 200 }
  ],
  labReport: [
    { key: 'measurement_time', label: '检测时间', width: 150 },
    { key: 'item_name', label: '项目', minWidth: 140 },
    { key: 'value', label: '结果', width: 90 },
    { key: 'unit', label: '单位', width: 80 },
    { key: 'reference_range', label: '参考范围', minWidth: 140 },
    { key: 'abnormal_flag', label: '异常', width: 80 },
    { key: 'specimen', label: '标本', width: 90 }
  ]
}

const ENTITY_NAMES: Record<ClinicalEntity, string> = {
  event: '事件',
  bp: '血压',
  diagnosis: '诊断',
  lab: '检验',
  bpReport: '血压报表行',
  diagnosisReport: '诊断报表行',
  labReport: '检验报表行'
}

const EXTRA_LABELS: Record<string, string> = {
  event_title: '事件标题'
}

const LONG_TEXT_KEYS = new Set([
  'raw_text',
  'source_text',
  'evidence_text',
  'diagnosis_basis'
])

const props = withDefaults(
  defineProps<{
    rows: Row[]
    entity: ClinicalEntity
    maxHeight?: number
    actions?: boolean
    filterable?: boolean
    pageSize?: number
    showDetail?: boolean
    hideEmptyColumns?: boolean
  }>(),
  {
    maxHeight: 460,
    actions: false,
    filterable: true,
    pageSize: 20,
    showDetail: true,
    hideEmptyColumns: true
  }
)

const page = ref(1)
const keyword = ref('')
const onlyAbnormal = ref(false)
const statusFilter = ref('')
const eventTypeFilter = ref('')
const detailVisible = ref(false)
const detailRow = ref<Row | null>(null)

const columns = computed(() => COLUMNS[props.entity] ?? [])
const displayColumns = computed(() =>
  props.hideEmptyColumns
    ? columns.value.filter((column) =>
        props.rows.some((row) => hasValue(row, column.key))
      )
    : columns.value
)
const statusKey = computed(() => {
  switch (props.entity) {
    case 'bp':
      return 'review_status'
    case 'diagnosis':
      return 'diagnosis_status'
    case 'diagnosisReport':
      return 'certainty'
    default:
      return ''
  }
})
const statusOptions = computed(() =>
  distinctValues(props.rows, statusKey.value)
)
const eventTypeOptions = computed(() =>
  props.entity === 'event'
    ? distinctValues(props.rows, 'event_type')
    : []
)
const abnormalFilterable = computed(() =>
  ['lab', 'labReport', 'bpReport'].includes(props.entity)
)
const searchKeys = computed(() => [
  ...displayColumns.value.map((column) => column.key),
  ...(props.entity === 'event' ? ['event_title'] : [])
])

const filteredRows = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  return props.rows.filter((row) => {
    if (
      abnormalFilterable.value &&
      onlyAbnormal.value &&
      !isAbnormalRow(row)
    ) {
      return false
    }
    if (
      statusKey.value &&
      statusFilter.value &&
      String(row[statusKey.value] ?? '') !== statusFilter.value
    ) {
      return false
    }
    if (
      props.entity === 'event' &&
      eventTypeFilter.value &&
      String(row.event_type ?? '') !== eventTypeFilter.value
    ) {
      return false
    }
    if (
      term &&
      !searchKeys.value.some((key) =>
        String(row[key] ?? '').toLowerCase().includes(term)
      )
    ) {
      return false
    }
    return true
  })
})
const pagedRows = computed(() => {
  const start = (page.value - 1) * props.pageSize
  return filteredRows.value.slice(start, start + props.pageSize)
})
const hasFilters = computed(
  () =>
    Boolean(keyword.value.trim()) ||
    onlyAbnormal.value ||
    Boolean(statusFilter.value) ||
    Boolean(eventTypeFilter.value)
)
const emptyText = computed(() =>
  hasFilters.value ? '没有匹配的数据' : '暂无数据'
)
const searchPlaceholder = computed(() => {
  switch (props.entity) {
    case 'event':
      return '搜索事件标题/科室'
    case 'diagnosis':
    case 'diagnosisReport':
      return '搜索诊断名称'
    case 'lab':
    case 'labReport':
      return '搜索检验项目'
    default:
      return '搜索血压记录'
  }
})
const detailTitle = computed(
  () => `${ENTITY_NAMES[props.entity] ?? '记录'}详情`
)
const detailMainFields = computed(() => {
  if (!detailRow.value) {
    return []
  }
  const keys = displayColumns.value.map((column) => column.key)
  if (props.entity === 'event') {
    keys.push('event_title')
  }
  return [...new Set(keys)].map((key) => ({
    key,
    label: fieldLabel(key),
    value: formatCell(
      key,
      detailRow.value?.[key],
      detailRow.value?.time_precision
    )
  }))
})
const detailLongTextFields = computed(() => {
  if (!detailRow.value) {
    return []
  }
  return Object.entries(detailRow.value)
    .filter(
      ([key, value]) =>
        LONG_TEXT_KEYS.has(key) && String(value ?? '').trim() !== ''
    )
    .map(([key, value]) => ({
      key,
      label:
        key === 'raw_text'
          ? '原文'
          : key === 'source_text'
            ? '来源原文'
            : key === 'evidence_text' || key === 'diagnosis_basis'
              ? '诊断依据'
              : key,
      value: String(value)
    }))
})
const detailTechnicalFields = computed(() => {
  if (!detailRow.value) {
    return []
  }
  const mainKeys = new Set(detailMainFields.value.map((field) => field.key))
  return Object.entries(detailRow.value)
    .filter(
      ([key]) => !mainKeys.has(key) && !LONG_TEXT_KEYS.has(key)
    )
    .map(([key, value]) => ({
      key,
      label: key,
      value: formatCell(key, value, detailRow.value?.time_precision)
    }))
})

watch(
  [() => props.rows, keyword, onlyAbnormal, statusFilter, eventTypeFilter],
  () => {
    page.value = 1
  }
)

watch(
  () => props.entity,
  () => {
    resetFilters()
    detailVisible.value = false
    detailRow.value = null
  }
)

function hasValue(row: Row, key: string): boolean {
  const value = row[key]
  return value !== null && value !== undefined && value !== ''
}

function distinctValues(rows: Row[], key: string): string[] {
  if (!key) {
    return []
  }
  return [
    ...new Set(
      rows
        .map((row) => String(row[key] ?? '').trim())
        .filter(Boolean)
    )
  ].sort()
}

function isAbnormalRow(row: Row): boolean {
  if (props.entity === 'lab' || props.entity === 'labReport') {
    return isAbnormalLab(row)
  }
  if (props.entity === 'bpReport') {
    return isAbnormalLevel(row.abnormal_level)
  }
  return true
}

function resetFilters(): void {
  keyword.value = ''
  onlyAbnormal.value = false
  statusFilter.value = ''
  eventTypeFilter.value = ''
  page.value = 1
}

function changePage(nextPage: number): void {
  page.value = nextPage
}

function handleRowClick(
  row: Row,
  _column: unknown,
  event: Event
): void {
  if (!props.showDetail) {
    return
  }
  const target = event.target as HTMLElement | null
  if (target?.closest('button')) {
    return
  }
  detailRow.value = row
  detailVisible.value = true
}

function eventTypeLabel(value: unknown): string {
  return formatCell('event_type', value)
}

function eventTitle(row: Row): string {
  const title = String(row.event_title ?? '').trim()
  return !title || title === eventTypeLabel(row.event_type) ? '' : title
}

function bpTypeTagType(
  value: unknown
): '' | 'primary' | 'warning' | 'info' {
  const type = String(value ?? '')
  if (type.includes('全天')) {
    return 'primary'
  }
  if (type.includes('日间')) {
    return 'warning'
  }
  if (type.includes('夜间')) {
    return 'info'
  }
  return ''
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

function cellClass(key: string, row: Row): string {
  if (!hasValue(row, key)) {
    return 'is-empty'
  }
  if (props.entity === 'lab' || props.entity === 'labReport') {
    if (key === 'value' || key === 'abnormal_flag') {
      return toneClass(labFlagTone(row.abnormal_flag))
    }
  }
  if (props.entity === 'bpReport') {
    if (key === 'blood_pressure_value' || key === 'abnormal_level') {
      const level = String(row.abnormal_level ?? '')
      if (level.includes('危急')) {
        return 'is-abnormal'
      }
      if (level && level !== '正常') {
        return 'is-warning'
      }
    }
  }
  if (props.entity === 'bp' && key === 'review_status') {
    const status = String(row[key] ?? '')
    if (status.includes('待复核') || status.includes('推定')) {
      return 'is-warning'
    }
  }
  if (
    (props.entity === 'diagnosis' || props.entity === 'diagnosisReport') &&
    (key === 'diagnosis_status' || key === 'certainty')
  ) {
    const label = formatCell(key, row[key])
    if (label === '疑似') {
      return 'is-warning'
    }
    if (label === '否定' || label === '排除') {
      return 'is-abnormal'
    }
  }
  return ''
}

function toneClass(tone: 'danger' | 'warning' | 'info'): string {
  if (tone === 'danger') {
    return 'is-abnormal'
  }
  if (tone === 'warning') {
    return 'is-warning'
  }
  return ''
}

function fieldLabel(key: string): string {
  return (
    COLUMNS[props.entity]?.find((column) => column.key === key)?.label ??
    EXTRA_LABELS[key] ??
    key
  )
}
</script>

<template>
  <div class="clinical-table">
    <div v-if="filterable && rows.length" class="clinical-table-toolbar">
      <el-input
        v-model="keyword"
        size="small"
        clearable
        :placeholder="searchPlaceholder"
        style="width: 200px"
      />
      <el-checkbox
        v-if="abnormalFilterable"
        v-model="onlyAbnormal"
        size="small"
      >
        只看异常
      </el-checkbox>
      <el-select
        v-if="statusOptions.length"
        v-model="statusFilter"
        size="small"
        placeholder="全部状态"
        style="width: 150px"
      >
        <el-option label="全部状态" value="" />
        <el-option
          v-for="option in statusOptions"
          :key="option"
          :label="formatCell(statusKey, option)"
          :value="option"
        />
      </el-select>
      <el-select
        v-if="eventTypeOptions.length"
        v-model="eventTypeFilter"
        size="small"
        placeholder="全部事件类型"
        style="width: 170px"
      >
        <el-option label="全部事件类型" value="" />
        <el-option
          v-for="option in eventTypeOptions"
          :key="option"
          :label="eventTypeLabel(option)"
          :value="option"
        />
      </el-select>
      <el-button size="small" @click="resetFilters">重置</el-button>
      <span v-if="showDetail" class="muted-text table-hint">
        点击行查看完整字段
      </span>
    </div>

    <el-table
      :data="pagedRows"
      :max-height="maxHeight"
      size="small"
      border
      :row-class-name="showDetail ? 'clickable-row' : ''"
      @row-click="handleRowClick"
    >
      <el-table-column
        v-for="column in displayColumns"
        :key="column.key"
        :label="column.label"
        :width="column.width"
        :min-width="column.minWidth"
        show-overflow-tooltip
      >
        <template #default="{ row }">
          <template
            v-if="entity === 'event' && column.key === 'event_type'"
          >
            <el-tag size="small" :type="eventTagType(row.event_type)">
              {{ eventTypeLabel(row.event_type) }}
            </el-tag>
            <span v-if="eventTitle(row)" class="event-inline-title">
              {{ eventTitle(row) }}
            </span>
          </template>
          <template
            v-else-if="
              (entity === 'bp' || entity === 'bpReport') &&
              column.key === 'measurement_type'
            "
          >
            <el-tag
              size="small"
              :type="bpTypeTagType(row.measurement_type)"
            >
              {{ row.measurement_type || '未标注' }}
            </el-tag>
          </template>
          <span v-else :class="cellClass(column.key, row)">
            {{ formatCell(column.key, row[column.key], row.time_precision) }}
          </span>
        </template>
      </el-table-column>
      <el-table-column
        v-if="actions && $slots.actions"
        label="操作"
        width="150"
        fixed="right"
      >
        <template #default="{ row }">
          <slot name="actions" :row="row" />
        </template>
      </el-table-column>
      <template #empty>
        <el-empty :description="emptyText" :image-size="60" />
      </template>
    </el-table>

    <el-pagination
      v-if="filteredRows.length > pageSize"
      class="pager clinical-table-pager"
      small
      background
      layout="total, prev, pager, next"
      :total="filteredRows.length"
      :page-size="pageSize"
      :current-page="page"
      @current-change="changePage"
    />

    <el-drawer
      v-model="detailVisible"
      :title="detailTitle"
      size="520px"
    >
      <template v-if="detailRow">
        <el-descriptions :column="1" border>
          <el-descriptions-item
            v-for="field in detailMainFields"
            :key="field.key"
            :label="field.label"
          >
            {{ field.value }}
          </el-descriptions-item>
        </el-descriptions>

        <template v-if="detailLongTextFields.length">
          <h3 class="drawer-title">原文片段</h3>
          <div
            v-for="field in detailLongTextFields"
            :key="field.key"
            class="section-gap"
          >
            <div class="muted-text">{{ field.label }}</div>
            <pre class="drawer-raw-text">{{ field.value }}</pre>
          </div>
        </template>

        <template v-if="detailTechnicalFields.length">
          <h3 class="drawer-title">技术字段</h3>
          <p class="muted-text">
            以下为 ID、来源位置、置信度等技术字段，仅供排查使用。
          </p>
          <el-descriptions :column="1" border>
            <el-descriptions-item
              v-for="field in detailTechnicalFields"
              :key="field.key"
              :label="field.label"
            >
              {{ field.value }}
            </el-descriptions-item>
          </el-descriptions>
        </template>
      </template>
    </el-drawer>
  </div>
</template>
