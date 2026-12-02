<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { listPatients } from '@/api/clinical'
import { errorMessage } from '@/api/client'
import { formatDateTime } from '@/domain/display'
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
    const data = await listPatients(pageSize, (page.value - 1) * pageSize)
    rows.value = data.items
    total.value = data.total
  } catch (requestError) {
    error.value = errorMessage(requestError)
  } finally {
    loading.value = false
  }
}

function openPatient(row: Row): void {
  if (row.patient_id) {
    router.push(`/patients/${encodeURIComponent(String(row.patient_id))}`)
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
        <span>患者列表</span>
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
      @row-click="openPatient"
    >
      <el-table-column prop="masked_name" label="姓名" width="120" />
      <el-table-column prop="masked_identifier" label="住院号" width="140" />
      <el-table-column prop="gender" label="性别" width="80" />
      <el-table-column prop="age" label="年龄" width="100" />
      <el-table-column label="创建时间" min-width="180">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column prop="patient_id" label="患者编号" min-width="180" />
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
    <p class="muted-text">按患者编号/姓名搜索将在 BE-14 完成后接入。</p>
  </el-card>
</template>
