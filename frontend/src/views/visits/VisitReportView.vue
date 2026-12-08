<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getVisit } from '@/api/clinical'
import { errorMessage } from '@/api/client'
import { formatCell, formatDateTime } from '@/domain/display'
import { labFlagTone } from '@/domain/patientSummary'
import type { Row } from '@/api/types'
import { usePermission } from '@/composables/usePermission'

const route = useRoute()
const router = useRouter()
const { can } = usePermission()
const visitId = computed(() => String(route.params.visitId ?? ''))
const detail = ref<Record<string, unknown> | null>(null)
const loading = ref(false)
const error = ref('')

const patient = computed(
  () => (detail.value?.patient ?? {}) as Record<string, unknown>
)
const events = computed(() => (detail.value?.events ?? []) as Row[])
const reportRows = computed(
  () => (detail.value?.report_rows ?? {}) as Record<string, Row[]>
)
const bpRows = computed(() => reportRows.value.blood_pressure ?? [])
const diagnosisRows = computed(() => reportRows.value.diagnosis ?? [])
const labRows = computed(() => reportRows.value.lab_result ?? [])
const department = computed(() => {
  const row = events.value.find(
    (event) => String(event.department ?? '').trim() !== ''
  )
  return row ? String(row.department) : '—'
})
const visitRange = computed(() => {
  const times = events.value
    .map((event) => String(event.event_start_time ?? ''))
    .filter(Boolean)
    .sort()
  if (!times.length) {
    return '—'
  }
  return `${formatDateTime(times[0])} 至 ${formatDateTime(
    times[times.length - 1]
  )}`
})
const generatedAt = computed(() =>
  new Date().toLocaleString('zh-CN', { hour12: false })
)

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
}

function printPage(): void {
  window.print()
}

function openSource(): void {
  router.push(`/visits/${encodeURIComponent(visitId.value)}/source`)
}

function bpClass(level: unknown): string {
  const value = String(level ?? '')
  if (value.includes('危急')) {
    return 'is-abnormal'
  }
  if (value && value !== '正常') {
    return 'is-warning'
  }
  return ''
}

function labClass(row: Row): string {
  const tone = labFlagTone(row.abnormal_flag)
  if (tone === 'danger') {
    return 'is-abnormal'
  }
  if (tone === 'warning') {
    return 'is-warning'
  }
  return ''
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="detail-header no-print">
      <el-button @click="router.push(`/visits/${visitId}`)">
        返回住院详情
      </el-button>
      <div class="action-row" style="margin-top: 0">
        <el-button v-if="can('artifact.download')" @click="openSource">
          原文/PDF 对照
        </el-button>
        <el-button type="primary" @click="printPage">
          打印 / 另存为 PDF
        </el-button>
      </div>
    </div>

    <el-alert
      v-if="error"
      class="no-print"
      :title="error"
      type="error"
      show-icon
      :closable="false"
    />

    <div v-if="detail" class="report-paper">
      <header class="report-header">
        <div>
          <h1>病历摘要报告</h1>
          <p class="report-subtitle">
            医疗 PDF 病历结构化与管理系统
          </p>
        </div>
        <div class="report-generated">
          生成时间：{{ generatedAt }}
        </div>
      </header>

      <section class="report-patient">
        <div>
          <span>患者姓名</span>
          <strong>{{ patient.masked_name || '—' }}</strong>
        </div>
        <div>
          <span>性别</span>
          <strong>{{ patient.gender || '—' }}</strong>
        </div>
        <div>
          <span>年龄</span>
          <strong>{{ patient.age || '—' }}</strong>
        </div>
        <div>
          <span>住院号</span>
          <strong>{{ patient.masked_identifier || '—' }}</strong>
        </div>
        <div>
          <span>科室</span>
          <strong>{{ department }}</strong>
        </div>
        <div>
          <span>记录跨度</span>
          <strong>{{ visitRange }}</strong>
        </div>
      </section>

      <section class="report-section">
        <h2>一、血压记录</h2>
        <table v-if="bpRows.length" class="report-table">
          <colgroup>
            <col style="width: 120px" />
            <col style="width: 110px" />
            <col style="width: 90px" />
            <col style="width: 140px" />
            <col style="width: 100px" />
          </colgroup>
          <thead>
            <tr>
              <th>检测时间</th>
              <th>血压值</th>
              <th>异常等级</th>
              <th>测量类型</th>
              <th>复核状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, index) in bpRows" :key="`bp-${index}`">
              <td>{{ formatDateTime(row.detection_time, row.time_precision) }}</td>
              <td :class="bpClass(row.abnormal_level)">
                {{ row.blood_pressure_value || '—' }}
              </td>
              <td :class="bpClass(row.abnormal_level)">
                {{ row.abnormal_level || '—' }}
              </td>
              <td>{{ formatCell('measurement_type', row.measurement_type) }}</td>
              <td>{{ row.review_status || '—' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="muted-text">暂无血压记录。</p>
      </section>

      <section class="report-section">
        <h2>二、诊断</h2>
        <table v-if="diagnosisRows.length" class="report-table">
          <colgroup>
            <col style="width: 110px" />
            <col style="width: 30%" />
            <col style="width: 34%" />
            <col style="width: 90px" />
            <col style="width: 70px" />
          </colgroup>
          <thead>
            <tr>
              <th>诊断时间</th>
              <th>疾病名称</th>
              <th>ICD-11 名称</th>
              <th>诊断类型</th>
              <th>确定性</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, index) in diagnosisRows" :key="`dx-${index}`">
              <td>{{ formatDateTime(row.diagnosis_time, row.time_precision) }}</td>
              <td>{{ row.disease_name || '—' }}</td>
              <td>{{ row.icd11_title || '未匹配' }}</td>
              <td>{{ formatCell('diagnosis_type', row.diagnosis_type) }}</td>
              <td>{{ formatCell('certainty', row.certainty) }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="muted-text">暂无诊断记录。</p>
      </section>

      <section class="report-section">
        <h2>三、检验</h2>
        <table v-if="labRows.length" class="report-table">
          <colgroup>
            <col style="width: 110px" />
            <col style="width: 16%" />
            <col style="width: 80px" />
            <col style="width: 70px" />
            <col style="width: 16%" />
            <col style="width: 60px" />
            <col style="width: 70px" />
          </colgroup>
          <thead>
            <tr>
              <th>检测时间</th>
              <th>项目</th>
              <th>结果</th>
              <th>单位</th>
              <th>参考范围</th>
              <th>异常</th>
              <th>标本</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, index) in labRows" :key="`lab-${index}`">
              <td>{{ formatDateTime(row.measurement_time, row.time_precision) }}</td>
              <td>{{ row.item_name || '—' }}</td>
              <td :class="labClass(row)">{{ row.value || '—' }}</td>
              <td>{{ row.unit || '—' }}</td>
              <td>{{ row.reference_range || '—' }}</td>
              <td :class="labClass(row)">{{ row.abnormal_flag || '—' }}</td>
              <td>{{ row.specimen || '—' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="muted-text">暂无检验记录。</p>
      </section>

      <footer class="report-footer">
        <p>
          本报告由系统自动生成，仅用于数据核对，不作为正式医疗文书。
          检验按患者维度展示；报告行与 JSON/CSV artifact 同源。
        </p>
      </footer>
    </div>
  </div>
</template>
