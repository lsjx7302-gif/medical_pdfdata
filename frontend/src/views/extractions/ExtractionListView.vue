<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import type { UploadFile } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import {
  listExtractions,
  uploadExtraction
} from '@/api/extractions'
import { errorMessage } from '@/api/client'
import { formatDateTime } from '@/domain/display'
import {
  extractionCounts,
  extractionDuration,
  extractionStatusLabel,
  extractionStatusType
} from '@/domain/extraction'
import type { Row } from '@/api/types'
import { usePermission } from '@/composables/usePermission'

const pageSize = 20
const router = useRouter()
const { can } = usePermission()

const filters = reactive({ status: '', q: '' })
const rows = ref<Row[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const error = ref('')
const statusOptions = ['RUNNING', 'SUCCEEDED', 'FAILED']

const uploadVisible = ref(false)
const uploadKey = ref(0)
const selectedFile = ref<File | null>(null)
const uploading = ref(false)
const uploadError = ref('')
const uploadResult = ref<Row | null>(null)

const uploadCounts = computed(() => extractionCounts(uploadResult.value))
const uploadJobId = computed(() =>
  String(uploadResult.value?.job_id ?? '')
)
const uploadPatientId = computed(() =>
  String(uploadResult.value?.patient_id ?? '')
)
const uploadVisitId = computed(() =>
  String(uploadResult.value?.visit_id ?? '')
)
const uploadMaskedName = computed(() =>
  String(uploadResult.value?.masked_name ?? '')
)
const uploadMaskedIdentifier = computed(() =>
  String(uploadResult.value?.masked_identifier ?? '')
)

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const data = await listExtractions({
      status: filters.status || undefined,
      q: filters.q.trim() || undefined,
      limit: pageSize,
      offset: (page.value - 1) * pageSize
    })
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

function resetFilters(): void {
  filters.status = ''
  filters.q = ''
  search()
}

function changePage(nextPage: number): void {
  page.value = nextPage
  void load()
}

function openJob(row: Row): void {
  if (row.id) {
    router.push(`/extractions/${encodeURIComponent(String(row.id))}`)
  }
}

function countsText(row: Row): string {
  if (!row.summary) {
    return '—'
  }
  const counts = extractionCounts(row.summary)
  return `血压 ${counts.blood_pressure} / 诊断 ${counts.diagnosis} / 检验 ${counts.lab_result}`
}

function openUpload(): void {
  uploadVisible.value = true
  uploadResult.value = null
  uploadError.value = ''
  selectedFile.value = null
  uploadKey.value += 1
}

function handleFileChange(file: UploadFile): void {
  selectedFile.value = file.raw ?? null
  uploadError.value = ''
}

function handleRemove(): void {
  selectedFile.value = null
}

async function submitUpload(): Promise<void> {
  if (!selectedFile.value) {
    ElMessage.warning('请选择要抽取的 PDF 文件')
    return
  }
  uploading.value = true
  uploadError.value = ''
  try {
    uploadResult.value = await uploadExtraction(selectedFile.value, {
      mode: 'accurate'
    })
    ElMessage.success('抽取完成，临床数据已写入')
    await load()
  } catch (requestError) {
    uploadError.value = errorMessage(requestError)
  } finally {
    uploading.value = false
  }
}

function closeUpload(): void {
  uploadVisible.value = false
}

function openResultPatient(): void {
  if (uploadPatientId.value) {
    router.push(
      `/patients/${encodeURIComponent(uploadPatientId.value)}`
    )
  }
}

function openResultVisit(): void {
  if (uploadVisitId.value) {
    router.push(`/visits/${encodeURIComponent(uploadVisitId.value)}`)
  }
}

function openResultJob(): void {
  if (uploadJobId.value) {
    router.push(
      `/extractions/${encodeURIComponent(uploadJobId.value)}`
    )
  }
}

onMounted(load)
</script>

<template>
  <el-card>
    <template #header>
      <div class="card-header">
        <span>抽取管理</span>
        <el-button
          v-if="can('extraction.write')"
          type="primary"
          @click="openUpload"
        >
          上传 PDF
        </el-button>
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
      <el-form-item label="状态">
        <el-select
          v-model="filters.status"
          clearable
          placeholder="全部"
          style="width: 130px"
        >
          <el-option label="全部" value="" />
          <el-option
            v-for="option in statusOptions"
            :key="option"
            :label="extractionStatusLabel(option)"
            :value="option"
          />
        </el-select>
      </el-form-item>
      <el-form-item label="文件">
        <el-input
          v-model="filters.q"
          clearable
          placeholder="文件名关键词"
          style="width: 220px"
          @keyup.enter="search"
        />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="search">查询</el-button>
        <el-button @click="resetFilters">重置</el-button>
      </el-form-item>
    </el-form>

    <el-table
      v-loading="loading"
      :data="rows"
      row-class-name="clickable-row"
      @row-click="openJob"
    >
      <el-table-column
        prop="file_name"
        label="文件"
        min-width="200"
        show-overflow-tooltip
      />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag
            size="small"
            :type="extractionStatusType(row.status)"
          >
            {{ extractionStatusLabel(row.status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="患者姓名" width="110">
        <template #default="{ row }">
          {{ row.masked_name || '—' }}
        </template>
      </el-table-column>
      <el-table-column label="住院号" width="120">
        <template #default="{ row }">
          {{ row.masked_identifier || '—' }}
        </template>
      </el-table-column>
      <el-table-column label="结果" min-width="220">
        <template #default="{ row }">
          {{ countsText(row) }}
        </template>
      </el-table-column>
      <el-table-column label="耗时" width="100">
        <template #default="{ row }">
          {{ extractionDuration(row) }}
        </template>
      </el-table-column>
      <el-table-column label="创建时间" min-width="170">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="90" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click.stop="openJob(row)">
            查看
          </el-button>
        </template>
      </el-table-column>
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

  <el-dialog
    v-model="uploadVisible"
    title="上传 PDF 抽取"
    width="580px"
    :close-on-click-modal="!uploading"
    :close-on-press-escape="!uploading"
  >
    <template v-if="!uploadResult">
      <el-upload
        :key="uploadKey"
        drag
        :auto-upload="false"
        :limit="1"
        accept=".pdf"
        :disabled="uploading"
        :on-change="handleFileChange"
        :on-remove="handleRemove"
      >
        <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
        <div class="el-upload__text">
          拖拽 PDF 到此处，或<em>点击选择</em>
        </div>
        <template #tip>
          <div class="el-upload__tip">
            仅支持 PDF，默认上限 50MB；抽取完成后 Java 写入临床表。
          </div>
        </template>
      </el-upload>

      <el-form label-position="top" class="section-gap">
        <el-form-item label="抽取模式">
          <el-tag type="success">精确</el-tag>
          <span class="muted" style="margin-left: 8px">
            医疗数据固定使用精确模式：逐段做规则校验并补全，优先保证诊断和血压不遗漏
          </span>
        </el-form-item>
      </el-form>

      <el-alert
        v-if="uploadError"
        :title="uploadError"
        type="error"
        show-icon
        :closable="false"
      />

      <div class="action-row">
        <el-button
          type="primary"
          :loading="uploading"
          :disabled="!selectedFile"
          @click="submitUpload"
        >
          开始抽取
        </el-button>
        <el-button :disabled="uploading" @click="closeUpload">取消</el-button>
      </div>
    </template>

    <template v-else>
      <el-result
        icon="success"
        title="抽取完成"
        :sub-title="`文件：${uploadResult.file_name ?? '—'}`"
      />
      <el-descriptions :column="2" border>
        <el-descriptions-item label="患者姓名">
          {{ uploadMaskedName || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="住院号">
          {{ uploadMaskedIdentifier || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="血压">
          {{ uploadCounts.blood_pressure }}
        </el-descriptions-item>
        <el-descriptions-item label="诊断">
          {{ uploadCounts.diagnosis }}
        </el-descriptions-item>
        <el-descriptions-item label="检验">
          {{ uploadCounts.lab_result }}
        </el-descriptions-item>
        <el-descriptions-item label="报表行">
          {{ uploadCounts.summary }}
        </el-descriptions-item>
      </el-descriptions>
      <div class="action-row">
        <el-button
          v-if="uploadVisitId"
          type="primary"
          @click="openResultVisit"
        >
          查看住院
        </el-button>
        <el-button v-if="uploadPatientId" @click="openResultPatient">
          查看患者
        </el-button>
        <el-button v-if="uploadJobId" @click="openResultJob">
          抽取详情
        </el-button>
        <el-button @click="closeUpload">关闭</el-button>
      </div>
      <p class="muted-text">
        临床数据已写入；如需医护复核，请到审核工作台同步任务。
      </p>
    </template>
  </el-dialog>
</template>
