<script setup lang="ts">
import { computed } from 'vue'
import type { Row } from '@/api/types'

const props = withDefaults(
  defineProps<{
    rows: Row[]
    maxHeight?: number
    actions?: boolean
  }>(),
  { maxHeight: 420, actions: false }
)

const columns = computed(() => {
  const first = props.rows[0]
  return first ? Object.keys(first) : []
})

function display(value: unknown): string {
  if (value === null || value === undefined) {
    return ''
  }
  if (typeof value === 'object') {
    return JSON.stringify(value)
  }
  return String(value)
}
</script>

<template>
  <el-table :data="rows" :max-height="maxHeight" size="small" border>
    <el-table-column
      v-for="key in columns"
      :key="key"
      :label="key"
      min-width="140"
    >
      <template #default="{ row }">
        {{ display(row[key]) }}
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
