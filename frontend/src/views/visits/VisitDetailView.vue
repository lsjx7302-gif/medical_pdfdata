<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getVisit } from '@/api/clinical'
import { errorMessage } from '@/api/client'
import type { Row } from '@/api/types'
import JsonTable from '@/components/JsonTable.vue'

const route = useRoute()
const router = useRouter()
const visitId = computed(() => String(route.params.visitId ?? ''))
const detail = ref<Record<string, unknown> | null>(null)
const loading = ref(false)
const error = ref('')

const patient = computed(
  () => (detail.value?.patient ?? {}) as Record<string, unknown>
)
const events = computed(() => (detail.value?.events ?? []) as Row[])
const bloodPressure = computed(
  () => (detail.value?.blood_pressure ?? []) as Row[]
)
const diagnosis = computed(() => (detail.value?.diagnosis ?? []) as Row[])
const reportRows = computed(
  () => (detail.value?.report_rows ?? {}) as Record<string, Row[]>
)
const counts = computed(
  () => (detail.value?.counts ?? {}) as Record<string, number>
)

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    detail.value = await getVisit(visitId.value)
  } catch (requestError) {
    error.value = errorMessage(requestError)
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="detail-header">
      <el-button @click="router.push('/visits')">返回住院列表</el-button>
      <el-tag type="info">{{ visitId }}</el-tag>
    </div>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
    />

    <el-card v-if="detail">
      <template #header>住院概览</template>
      <el-descriptions :column="3" border>
        <el-descriptions-item label="住院编号">
          {{ visitId }}
        </el-descriptions-item>
        <el-descriptions-item label="患者编号">
          {{ patient.patient_id }}
        </el-descriptions-item>
        <el-descriptions-item label="患者姓名">
          {{ patient.masked_name }}
        </el-descriptions-item>
      </el-descriptions>
      <p class="muted-text section-gap">
        事件 {{ counts.events ?? 0 }} / 血压 {{ counts.blood_pressure ?? 0 }} /
        诊断 {{ counts.diagnosis ?? 0 }} / 检验 {{ counts.lab_result ?? 0 }}
      </p>
    </el-card>

    <el-card v-if="detail" class="section-gap">
      <template #header>临床数据</template>
      <el-tabs>
        <el-tab-pane label="事件">
          <JsonTable :rows="events" />
        </el-tab-pane>
        <el-tab-pane label="血压">
          <JsonTable :rows="bloodPressure" />
        </el-tab-pane>
        <el-tab-pane label="诊断">
          <JsonTable :rows="diagnosis" />
        </el-tab-pane>
        <el-tab-pane label="报表行">
          <el-tabs tab-position="left">
            <el-tab-pane label="血压">
              <JsonTable :rows="reportRows.blood_pressure ?? []" />
            </el-tab-pane>
            <el-tab-pane label="诊断">
              <JsonTable :rows="reportRows.diagnosis ?? []" />
            </el-tab-pane>
            <el-tab-pane label="检验">
              <JsonTable :rows="reportRows.lab_result ?? []" />
            </el-tab-pane>
          </el-tabs>
        </el-tab-pane>
      </el-tabs>
    </el-card>
  </div>
</template>
