<script setup lang="ts">
import { computed } from 'vue'
import type { Row } from '@/api/types'
import { formatCell } from '@/domain/display'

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
    { key: 'event_type', label: '类型', width: 130 },
    { key: 'event_title', label: '标题', minWidth: 180 },
    { key: 'department', label: '科室', width: 100 },
    { key: 'doctor', label: '医生', width: 90 },
    { key: 'time_precision', label: '时间精度', width: 90 },
    { key: 'page_start', label: '起始页', width: 75 }
  ],
  bp: [
    { key: 'measurement_time', label: '测量时间', width: 150 },
    { key: 'systolic', label: '收缩压', width: 80 },
    { key: 'diastolic', label: '舒张压', width: 80 },
    { key: 'unit', label: '单位', width: 70 },
    { key: 'measurement_type', label: '测量类型', width: 110 },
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
    { key: 'blood_pressure_value', label: '血压值', width: 120 },
    { key: 'abnormal_level', label: '异常等级', width: 90 },
    { key: 'related_diagnosis', label: '相关诊断', minWidth: 220 },
    { key: 'measurement_type', label: '测量类型', width: 120 },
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

const props = withDefaults(
  defineProps<{
    rows: Row[]
    entity: ClinicalEntity
    maxHeight?: number
    actions?: boolean
  }>(),
  { maxHeight: 460, actions: false }
)

const columns = computed(() => COLUMNS[props.entity] ?? [])
</script>

<template>
  <el-table
    :data="rows"
    :max-height="maxHeight"
    size="small"
    border
  >
    <el-table-column
      v-for="column in columns"
      :key="column.key"
      :label="column.label"
      :width="column.width"
      :min-width="column.minWidth"
      show-overflow-tooltip
    >
      <template #default="{ row }">
        {{ formatCell(column.key, row[column.key]) }}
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
      <el-empty description="暂无数据" :image-size="60" />
    </template>
  </el-table>
</template>
