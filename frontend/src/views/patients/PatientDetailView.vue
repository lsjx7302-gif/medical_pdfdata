<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getPatient } from '@/api/clinical'
import { errorMessage } from '@/api/client'
import { formatDateTime } from '@/domain/display'
import type { Row } from '@/api/types'
import ClinicalTable from '@/components/ClinicalTable.vue'
import ClinicalCrudDialog from '@/components/ClinicalCrudDialog.vue'
import { usePermission } from '@/composables/usePermission'

const route = useRoute()
const router = useRouter()
const { can } = usePermission()
const patientId = computed(() => String(route.params.patientId ?? ''))
const detail = ref<Record<string, unknown> | null>(null)
const loading = ref(false)
const error = ref('')
const editorVisible = ref(false)

const patient = computed(
  () => (detail.value?.patient ?? {}) as Record<string, unknown>
)
const visits = computed(() => (detail.value?.visits ?? []) as Row[])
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
    detail.value = await getPatient(patientId.value)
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

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="detail-header">
      <el-button @click="router.push('/patients')">返回患者列表</el-button>
      <el-tag type="info">{{ patientId }}</el-tag>
    </div>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
    />

    <el-card v-if="detail">
      <template #header>
        <div class="card-header">
          <span>患者信息</span>
          <el-button
            v-if="can('patient.edit')"
            type="primary"
            plain
            size="small"
            @click="editorVisible = true"
          >
            编辑患者
          </el-button>
        </div>
      </template>
      <el-descriptions :column="3" border>
        <el-descriptions-item label="姓名">
          {{ patient.masked_name }}
        </el-descriptions-item>
        <el-descriptions-item label="住院号">
          {{ patient.masked_identifier }}
        </el-descriptions-item>
        <el-descriptions-item label="性别">
          {{ patient.gender }}
        </el-descriptions-item>
        <el-descriptions-item label="年龄">
          {{ patient.age }}
        </el-descriptions-item>
        <el-descriptions-item label="创建时间">
          {{ formatDateTime(patient.created_at) }}
        </el-descriptions-item>
      </el-descriptions>

      <p class="muted-text section-gap">
        报表行：血压 {{ counts.blood_pressure ?? 0 }} /
        诊断 {{ counts.diagnosis ?? 0 }} /
        检验 {{ counts.lab_result ?? 0 }}
      </p>
    </el-card>

    <el-card v-if="detail" class="section-gap">
      <template #header>住院记录</template>
      <el-table
        :data="visits"
        size="small"
        border
        row-class-name="clickable-row"
        @row-click="openVisit"
      >
        <el-table-column prop="visit_id" label="住院编号" min-width="180" />
        <el-table-column label="创建时间" min-width="180">
          <template #default="{ row }">
            {{ formatDateTime(row.created_at) }}
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card v-if="detail" class="section-gap">
      <template #header>报表行</template>
      <el-tabs>
        <el-tab-pane label="血压">
          <ClinicalTable
            :rows="reportRows.blood_pressure ?? []"
            entity="bpReport"
          />
        </el-tab-pane>
        <el-tab-pane label="诊断">
          <ClinicalTable
            :rows="reportRows.diagnosis ?? []"
            entity="diagnosisReport"
          />
        </el-tab-pane>
        <el-tab-pane label="检验">
          <ClinicalTable
            :rows="reportRows.lab_result ?? []"
            entity="labReport"
          />
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <ClinicalCrudDialog
      v-model="editorVisible"
      entity-type="PATIENT"
      mode="edit"
      :row="patient"
      :patient-id="patientId"
      @saved="load"
    />
  </div>
</template>
