<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  fetchVisitSourcePdf,
  getVisit,
  getVisitSourceText,
  type VisitSourceText
} from '@/api/clinical'
import { blobErrorMessage, errorMessage } from '@/api/client'
import { formatDateTime } from '@/domain/display'
import { buildEvidenceSegments } from '@/domain/reviewWorkbench'
import { sourceSnippets, type SourceSnippet } from '@/domain/sourcePreview'
import type { Row } from '@/api/types'

const route = useRoute()
const router = useRouter()
const visitId = computed(() => String(route.params.visitId ?? ''))
const detail = ref<Row | null>(null)
const source = ref<VisitSourceText | null>(null)
const sourceError = ref('')
const loading = ref(false)
const error = ref('')
const pdfUrl = ref('')
const pdfError = ref('')
const pdfLoading = ref(false)
const activeTab = ref('pdf')
const selectedKey = ref('')
const searchText = ref('')

const patient = computed<Row>(
  () => (detail.value?.patient ?? {}) as Row
)
const reportRows = computed<Record<string, Row[]>>(
  () => (detail.value?.report_rows ?? {}) as Record<string, Row[]>
)
const snippets = computed(() => sourceSnippets(reportRows.value))
const selectedSnippet = computed(
  () => snippets.value.find((snippet) => snippet.key === selectedKey.value) ?? null
)
const sourceAvailable = computed(() => Boolean(source.value?.available))
const sourceSegments = computed(() =>
  sourceAvailable.value
    ? buildEvidenceSegments(source.value?.raw_text ?? '', [
        selectedSnippet.value?.snippet ?? '',
        searchText.value
      ])
    : []
)
const pdfFileName = computed(() => `${visitId.value}-source.pdf`)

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
  await Promise.allSettled([loadSourceText(), loadPdf()])
  if (!pdfUrl.value && sourceAvailable.value) {
    activeTab.value = 'text'
  }
}

async function loadSourceText(): Promise<void> {
  try {
    source.value = await getVisitSourceText(visitId.value)
  } catch (requestError) {
    sourceError.value = errorMessage(requestError)
    source.value = null
  }
}

async function loadPdf(): Promise<void> {
  pdfLoading.value = true
  pdfError.value = ''
  try {
    const blob = await fetchVisitSourcePdf(visitId.value)
    pdfUrl.value = URL.createObjectURL(blob)
  } catch (requestError) {
    pdfError.value = await blobErrorMessage(requestError)
  } finally {
    pdfLoading.value = false
  }
}

function selectSnippet(snippet: SourceSnippet): void {
  selectedKey.value = snippet.key
  if (sourceAvailable.value) {
    activeTab.value = 'text'
  }
}

function snippetRowClass({
  row
}: {
  row: SourceSnippet
}): string {
  return row.key === selectedKey.value
    ? 'clickable-row selected-row'
    : 'clickable-row'
}

function openPdfWindow(): void {
  if (pdfUrl.value) {
    window.open(pdfUrl.value, '_blank')
  }
}

function downloadPdf(): void {
  if (!pdfUrl.value) {
    return
  }
  const link = document.createElement('a')
  link.href = pdfUrl.value
  link.download = pdfFileName.value
  link.click()
}

function openReport(): void {
  router.push(`/visits/${encodeURIComponent(visitId.value)}/report`)
}

onMounted(load)

onBeforeUnmount(() => {
  if (pdfUrl.value) {
    URL.revokeObjectURL(pdfUrl.value)
  }
})
</script>

<template>
  <div v-loading="loading">
    <div class="detail-header">
      <el-button @click="router.push(`/visits/${visitId}`)">
        返回住院详情
      </el-button>
      <div class="action-row" style="margin-top: 0">
        <el-button @click="openReport">报告预览</el-button>
        <el-tag type="info">原文 / PDF 对照</el-tag>
      </div>
    </div>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
    />

    <template v-if="detail">
      <el-card>
        <div class="card-header">
          <div>
            <span class="patient-name">
              {{ patient.masked_name || '未命名患者' }}
            </span>
            <div class="patient-meta">
              <span v-if="patient.masked_identifier">
                住院号 {{ patient.masked_identifier }}
              </span>
              <span v-if="patient.gender">{{ patient.gender }}</span>
              <span v-if="patient.age">{{ patient.age }}</span>
            </div>
          </div>
          <span class="muted-text">
            原文和 PDF 仅 REVIEWER / ADMIN 可见
          </span>
        </div>
      </el-card>

      <el-card class="section-gap">
        <template #header>
          <div class="card-header">
            <span>抽取片段对照</span>
            <span class="muted-text">
              共 {{ snippets.length }} 条；点击片段可在原文中定位
            </span>
          </div>
        </template>
        <el-table
          :data="snippets"
          size="small"
          border
          max-height="280"
          :row-class-name="snippetRowClass"
          @row-click="selectSnippet"
        >
          <el-table-column prop="type" label="类型" width="80" />
          <el-table-column
            prop="name"
            label="名称"
            min-width="160"
            show-overflow-tooltip
          />
          <el-table-column
            prop="snippet"
            label="原文片段"
            min-width="320"
            show-overflow-tooltip
          />
          <el-table-column label="时间" width="150">
            <template #default="{ row }">
              {{ row.time }}
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无抽取片段" :image-size="60" />
          </template>
        </el-table>
      </el-card>

      <el-card class="section-gap">
        <el-tabs v-model="activeTab">
          <el-tab-pane label="PDF 原文" name="pdf">
            <div class="tab-toolbar">
              <span class="muted-text">
                原始 PDF 属于上游输入，仅在文件仍存在时可预览。
              </span>
              <div class="action-row" style="margin-top: 0">
                <el-button
                  size="small"
                  :disabled="!pdfUrl"
                  @click="openPdfWindow"
                >
                  新窗口打开
                </el-button>
                <el-button
                  size="small"
                  :disabled="!pdfUrl"
                  @click="downloadPdf"
                >
                  下载 PDF
                </el-button>
              </div>
            </div>

            <div v-if="pdfLoading" v-loading="pdfLoading" class="pdf-placeholder">
              正在加载 PDF…
            </div>
            <template v-else-if="pdfUrl">
              <iframe
                class="source-pdf"
                :src="pdfUrl"
                :title="`住院 ${visitId} 原始 PDF`"
              />
              <p class="muted-text">
                PDF 由浏览器内置阅读器打开；如显示空白，请使用“新窗口打开”或下载后查看。
              </p>
            </template>
            <el-alert
              v-else
              type="info"
              :closable="false"
              :title="pdfError || '原始 PDF 不可用'"
              show-icon
            />
          </el-tab-pane>

          <el-tab-pane label="文本原文" name="text">
            <div class="tab-toolbar">
              <el-input
                v-model="searchText"
                size="small"
                clearable
                placeholder="在原文中搜索"
                style="width: 240px"
              />
              <span v-if="source" class="muted-text">
                归档时间 {{ formatDateTime(source?.created_at) }} ·
                保留 {{ source?.retention_days }} 天
              </span>
            </div>

            <div v-if="sourceAvailable" class="evidence-text source-text">
              <template
                v-for="(segment, index) in sourceSegments"
                :key="index"
              >
                <mark v-if="segment.match" class="evidence-mark">
                  {{ segment.text }}
                </mark>
                <template v-else>{{ segment.text }}</template>
              </template>
            </div>
            <el-alert
              v-else
              type="info"
              :closable="false"
              show-icon
              :title="
                sourceError ||
                  '归档原文不可用或已过期（默认保留 7 天）；可用 PDF 原文对照。'
              "
            />
          </el-tab-pane>
        </el-tabs>
      </el-card>
    </template>
  </div>
</template>
