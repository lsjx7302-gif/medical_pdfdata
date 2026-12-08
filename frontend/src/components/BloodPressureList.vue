<script setup lang="ts">
import { computed } from 'vue'
import type { BloodPressurePoint } from '@/domain/patientSummary'

const props = defineProps<{
  points: BloodPressurePoint[]
}>()

const rows = computed(() =>
  [...props.points].sort((a, b) => b.time.localeCompare(a.time))
)
const hasMultipleTypes = computed(
  () => new Set(props.points.map((point) => point.measurementType)).size > 1
)

function typeTagType(
  value: string
): '' | 'primary' | 'warning' | 'info' {
  if (value.includes('全天')) {
    return 'primary'
  }
  if (value.includes('日间')) {
    return 'warning'
  }
  if (value.includes('夜间')) {
    return 'info'
  }
  return ''
}

function levelTagType(
  value: string
): 'success' | 'warning' | 'danger' | 'info' {
  if (value.includes('危急')) {
    return 'danger'
  }
  if (value.includes('正常')) {
    return 'success'
  }
  if (value.includes('高') || value.includes('低')) {
    return 'warning'
  }
  return 'info'
}
</script>

<template>
  <div class="bp-list">
    <p v-if="hasMultipleTypes" class="bp-list-note">
      同一天的全天 / 日间 / 夜间平均值来自同一次动态血压监测，不是重复识别。
    </p>
    <el-table
      :data="rows"
      size="small"
      border
      max-height="320"
    >
      <el-table-column
        prop="timeLabel"
        label="时间"
        width="140"
      />
      <el-table-column
        label="测量类型"
        width="160"
      >
        <template #default="{ row }">
          <el-tag
            size="small"
            :type="typeTagType(row.measurementType)"
          >
            {{ row.measurementType || '未标注' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column
        label="血压"
        width="120"
      >
        <template #default="{ row }">
          <strong>{{ row.systolic }}/{{ row.diastolic }}</strong>
          <span class="bp-list-unit">mmHg</span>
        </template>
      </el-table-column>
      <el-table-column
        label="异常等级"
        width="100"
      >
        <template #default="{ row }">
          <el-tag
            v-if="row.abnormalLevel"
            size="small"
            :type="levelTagType(row.abnormalLevel)"
          >
            {{ row.abnormalLevel }}
          </el-tag>
          <span v-else>—</span>
        </template>
      </el-table-column>
      <el-table-column
        label="复核状态"
        min-width="100"
      >
        <template #default="{ row }">
          {{ row.reviewStatus || '—' }}
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<style scoped>
.bp-list-note {
  margin: 0 0 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.5;
}

.bp-list-unit {
  margin-left: 4px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>
