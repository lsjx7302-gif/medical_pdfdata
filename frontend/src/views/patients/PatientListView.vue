<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import { listPatients } from '@/api/clinical'
import { errorMessage } from '@/api/client'
import { formatDateTime } from '@/domain/display'
import type { Row } from '@/api/types'

const pageSize = 20
const router = useRouter()
const rows = ref<Row[]>([])
const total = ref(0)
const page = ref(1)
const keyword = ref('')
const loading = ref(false)
const error = ref('')

const emptyText = computed(() =>
  keyword.value.trim() ? '没有找到匹配的患者' : '暂无患者数据'
)

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const data = await listPatients(
      pageSize,
      (page.value - 1) * pageSize,
      keyword.value
    )
    rows.value = data.items
    total.value = data.total
  } catch (requestError) {
    error.value = errorMessage(requestError)
  } finally {
    loading.value = false
  }
}

function search(): void {
  page.value = 1
  void load()
}

function resetSearch(): void {
  keyword.value = ''
  page.value = 1
  void load()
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

    <el-form inline class="filter-bar" @submit.prevent="search">
      <el-form-item label="查找患者">
        <el-input
          v-model="keyword"
          clearable
          placeholder="姓名 / 住院号 / 患者编号"
          style="width: 280px"
          @keyup.enter="search"
        >
          <template #prefix>
            <el-icon><Search /></el-icon>
          </template>
        </el-input>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="search">搜索</el-button>
        <el-button @click="resetSearch">重置</el-button>
      </el-form-item>
    </el-form>

    <el-table
      v-loading="loading"
      :data="rows"
      :empty-text="emptyText"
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
  </el-card>
</template>
