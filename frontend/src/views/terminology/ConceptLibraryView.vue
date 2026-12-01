<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  searchTerminologyConcepts,
  type TerminologyConcept
} from '@/api/terminology'
import { errorMessage } from '@/api/client'

const keyword = ref('')
const rows = ref<TerminologyConcept[]>([])
const loading = ref(false)
const error = ref('')

const TERM_TYPE_LABELS: Record<string, string> = {
  disease: '疾病',
  laboratory: '检验',
  symptom: '症状',
  sign: '体征',
  procedure: '操作',
  medication: '药物'
}

function termTypeLabel(value: unknown): string {
  return TERM_TYPE_LABELS[String(value ?? '')] ?? String(value ?? '')
}

async function search(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    rows.value = await searchTerminologyConcepts(keyword.value.trim(), 50)
  } catch (requestError) {
    error.value = errorMessage(requestError)
  } finally {
    loading.value = false
  }
}

async function copyConcept(conceptId: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(conceptId)
    ElMessage.success('已复制概念 ID')
  } catch {
    ElMessage.error('复制失败，请手动选择')
  }
}

onMounted(search)
</script>

<template>
  <el-card>
    <template #header>
      <div class="card-header">
        <span>
          概念库
          <span class="muted-text">共 {{ rows.length }} 条结果</span>
        </span>
        <el-button size="small" :loading="loading" @click="search">
          刷新
        </el-button>
      </div>
    </template>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
      class="section-gap"
    />

    <el-form inline class="filter-bar" @submit.prevent="search">
      <el-form-item label="搜索">
        <el-input
          v-model="keyword"
          clearable
          placeholder="概念名称或 ID"
          style="width: 300px"
        />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="search">查询</el-button>
      </el-form-item>
      <el-form-item>
        <span class="muted-text">
          术语学习列表和目录版本状态待 BE-12 / BE-15 接口。
        </span>
      </el-form-item>
    </el-form>

    <el-table v-loading="loading" :data="rows">
      <el-table-column
        prop="concept_id"
        label="概念 ID"
        min-width="180"
        show-overflow-tooltip
      />
      <el-table-column
        prop="preferred_name"
        label="标准名称"
        min-width="220"
        show-overflow-tooltip
      />
      <el-table-column label="类型" width="110">
        <template #default="{ row }">
          {{ termTypeLabel(row.term_type) }}
        </template>
      </el-table-column>
      <el-table-column
        prop="terminology_version"
        label="术语版本"
        min-width="140"
      />
      <el-table-column label="操作" width="110" fixed="right">
        <template #default="{ row }">
          <el-button
            link
            type="primary"
            size="small"
            @click="copyConcept(row.concept_id)"
          >
            复制 ID
          </el-button>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="没有匹配的标准概念" :image-size="80" />
      </template>
    </el-table>
  </el-card>
</template>
