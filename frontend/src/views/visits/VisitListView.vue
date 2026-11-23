<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { listVisits } from '@/api/clinical'
import { errorMessage } from '@/api/client'
import type { Row } from '@/api/types'

const pageSize = 20
const router = useRouter()
const rows = ref<Row[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const error = ref('')

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const data = await listVisits(pageSize, (page.value - 1) * pageSize)
    rows.value = data.items
    total.value = data.total
  } catch (requestError) {
    error.value = errorMessage(requestError)
  } finally {
    loading.value = false
  }
}

function openVisit(row: Row): void {
  if (row.visit_id) {
    router.push(`/visits/${encodeURIComponent(String(row.visit_id))}`)
  }
}

function changePage(nextPage: number): void {
  page.value = nextPage
  void load()
}

onMounted(load)
</script>

<template>
  <el-card>
    <template #header>
      <div class="card-header">
        <span>住院列表</span>
        <el-button size="small" @click="load">刷新</el-button>
      </div>
    </template>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
    />

    <el-table
      v-loading="loading"
      :data="rows"
      row-class-name="clickable-row"
      @row-click="openVisit"
    >
      <el-table-column prop="visit_id" label="住院编号" min-width="180" />
      <el-table-column prop="created_at" label="创建时间" min-width="180" />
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
</template>
