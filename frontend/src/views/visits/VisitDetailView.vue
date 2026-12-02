<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowDown } from '@element-plus/icons-vue'
import {
  downloadVisitArtifact,
  downloadVisitCsv,
  getVisit,
  getVisitLabs,
  type ArtifactName
} from '@/api/clinical'
import { deleteClinicalRow } from '@/api/crud'
import { blobErrorMessage, errorMessage } from '@/api/client'
import type { Row } from '@/api/types'
import ClinicalTable from '@/components/ClinicalTable.vue'
import ClinicalCrudDialog from '@/components/ClinicalCrudDialog.vue'
import { saveBlob } from '@/utils/download'
import { usePermission } from '@/composables/usePermission'

const route = useRoute()
const router = useRouter()
const { can } = usePermission()
const visitId = computed(() => String(route.params.visitId ?? ''))
const detail = ref<Record<string, unknown> | null>(null)
const labs = ref<Row[]>([])
const loading = ref(false)
const downloading = ref(false)
const removing = ref(false)
const error = ref('')

const patient = computed(
  () => (detail.value?.patient ?? {}) as Record<string, unknown>
)
const patientId = computed(() => String(patient.value.patient_id ?? ''))
const events = computed(() => (detail.value?.events ?? []) as Row[])
const bloodPressure = computed(
  () => (detail.value?.blood_pressure ?? []) as Row[]
)
const showNoise = ref(false)
const diagnosisRows = computed(
  () => (detail.value?.diagnosis ?? []) as Row[]
)
const noiseDiagnosisCount = computed(
  () =>
    diagnosisRows.value.filter((row) => isTruthyFlag(row.is_noise)).length
)
const diagnosis = computed(() =>
  showNoise.value
    ? diagnosisRows.value
    : diagnosisRows.value.filter((row) => !isTruthyFlag(row.is_noise))
)
const reportRows = computed(
  () => (detail.value?.report_rows ?? {}) as Record<string, Row[]>
)
const counts = computed(
  () => (detail.value?.counts ?? {}) as Record<string, number>
)

const editorVisible = ref(false)
const editorMode = ref<'create' | 'edit'>('edit')
const editorEntity = ref('BP')
const editorRow = ref<Row | null>(null)

const entityLabels: Record<string, string> = {
  BP: '血压',
  DIAGNOSIS: '诊断',
  LAB: '检验',
  EVENT: '事件'
}

function entityLabel(entityType: string): string {
  return entityLabels[entityType] ?? '记录'
}

function isTruthyFlag(value: unknown): boolean {
  return value === true || Number(value) === 1 || String(value) === 'true'
}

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
  await loadLabs()
}

async function loadLabs(): Promise<void> {
  try {
    labs.value = await getVisitLabs(visitId.value)
  } catch {
    labs.value = []
  }
}

async function downloadArtifact(
  command: string | number | object
): Promise<void> {
  const name = String(command)
  downloading.value = true
  try {
    const file =
      name === 'csv'
        ? await downloadVisitCsv(visitId.value)
        : await downloadVisitArtifact(visitId.value, name as ArtifactName)
    saveBlob(file.blob, file.fileName)
    ElMessage.success('归档下载已开始')
  } catch (requestError) {
    ElMessage.error(await blobErrorMessage(requestError))
  } finally {
    downloading.value = false
  }
}

function openCreate(entityType: string): void {
  editorEntity.value = entityType
  editorMode.value = 'create'
  editorRow.value = null
  editorVisible.value = true
}

function openEdit(entityType: string, row: Row): void {
  editorEntity.value = entityType
  editorMode.value = 'edit'
  editorRow.value = row
  editorVisible.value = true
}

async function removeRow(entityType: string, row: Row): Promise<void> {
  const label = entityLabel(entityType)
  try {
    await ElMessageBox.confirm(
      `确定删除这条${label}吗？删除会写入 manual_change 并同步重建。`,
      `删除${label}`,
      {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消'
      }
    )
  } catch {
    return
  }
  removing.value = true
  try {
    await deleteClinicalRow(entityType, row)
    ElMessage.success(`${label}已删除，重建完成后生效`)
    await load()
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    removing.value = false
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
      <template #header>
        <div class="card-header">
          <span>住院概览</span>
          <div class="action-row" style="margin-top: 0">
            <el-button
              v-if="patientId"
              @click="
                router.push(`/patients/${encodeURIComponent(patientId)}`)
              "
            >
              查看患者
            </el-button>
            <el-dropdown
              v-if="can('artifact.download')"
              trigger="click"
              @command="downloadArtifact"
            >
              <el-button type="primary" plain :loading="downloading">
                下载归档
                <el-icon class="el-icon--right"><ArrowDown /></el-icon>
              </el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="json">
                    完整 JSON
                  </el-dropdown-item>
                  <el-dropdown-item command="report_rows">
                    报表行 JSON
                  </el-dropdown-item>
                  <el-dropdown-item command="raw">
                    原始抽取 JSON
                  </el-dropdown-item>
                  <el-dropdown-item command="raw_original">
                    修正前原始 JSON
                  </el-dropdown-item>
                  <el-dropdown-item command="csv" divided>
                    CSV 压缩包（Excel）
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </div>
      </template>
      <el-descriptions :column="3" border>
        <el-descriptions-item label="患者姓名">
          {{ patient.masked_name || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="住院号">
          {{ patient.masked_identifier || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="性别">
          {{ patient.gender || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="年龄">
          {{ patient.age || '—' }}
        </el-descriptions-item>
      </el-descriptions>
      <p class="muted-text section-gap">
        事件 {{ counts.events ?? 0 }} / 血压 {{ counts.blood_pressure ?? 0 }} /
        诊断 {{ counts.diagnosis ?? 0 }} / 检验 {{ counts.lab_result ?? 0 }}
      </p>
      <p class="muted-text">
        归档来自最近一次抽取或重建；没有归档时下载会给出提示。
      </p>
    </el-card>

    <el-card v-if="detail" class="section-gap">
      <template #header>临床数据</template>
      <el-tabs>
        <el-tab-pane label="事件">
          <div class="tab-toolbar">
            <span class="muted-text">事件暂不支持新增，仅可编辑或删除。</span>
          </div>
          <ClinicalTable
            :rows="events"
            entity="event"
            :actions="can('clinical.write')"
          >
            <template #actions="{ row }">
              <el-button
                link
                type="primary"
                size="small"
                @click="openEdit('EVENT', row)"
              >
                编辑
              </el-button>
              <el-button
                link
                type="danger"
                size="small"
                :disabled="removing"
                @click="removeRow('EVENT', row)"
              >
                删除
              </el-button>
            </template>
          </ClinicalTable>
        </el-tab-pane>
        <el-tab-pane label="血压">
          <div v-if="can('clinical.write')" class="tab-toolbar">
            <el-button
              type="primary"
              plain
              size="small"
              @click="openCreate('BP')"
            >
              新增血压
            </el-button>
          </div>
          <ClinicalTable
            :rows="bloodPressure"
            entity="bp"
            :actions="can('clinical.write')"
          >
            <template #actions="{ row }">
              <el-button
                link
                type="primary"
                size="small"
                @click="openEdit('BP', row)"
              >
                编辑
              </el-button>
              <el-button
                link
                type="danger"
                size="small"
                :disabled="removing"
                @click="removeRow('BP', row)"
              >
                删除
              </el-button>
            </template>
          </ClinicalTable>
        </el-tab-pane>
        <el-tab-pane label="诊断">
          <div class="tab-toolbar">
            <el-checkbox v-model="showNoise">
              显示噪声诊断（{{ noiseDiagnosisCount }}）
            </el-checkbox>
            <el-button
              v-if="can('clinical.write')"
              type="primary"
              plain
              size="small"
              @click="openCreate('DIAGNOSIS')"
            >
              新增诊断
            </el-button>
          </div>
          <ClinicalTable
            :rows="diagnosis"
            entity="diagnosis"
            :actions="can('clinical.write')"
          >
            <template #actions="{ row }">
              <el-button
                link
                type="primary"
                size="small"
                @click="openEdit('DIAGNOSIS', row)"
              >
                编辑
              </el-button>
              <el-button
                link
                type="danger"
                size="small"
                :disabled="removing"
                @click="removeRow('DIAGNOSIS', row)"
              >
                删除
              </el-button>
            </template>
          </ClinicalTable>
        </el-tab-pane>
        <el-tab-pane :label="`检验 (${labs.length})`">
          <div class="tab-toolbar">
            <span class="muted-text">
              检验按患者维度展示，修改会影响该患者的所有住院。
            </span>
            <el-button
              v-if="can('clinical.write')"
              type="primary"
              plain
              size="small"
              @click="openCreate('LAB')"
            >
              新增检验
            </el-button>
          </div>
          <ClinicalTable
            :rows="labs"
            entity="lab"
            :actions="can('clinical.write')"
          >
            <template #actions="{ row }">
              <el-button
                link
                type="primary"
                size="small"
                @click="openEdit('LAB', row)"
              >
                编辑
              </el-button>
              <el-button
                link
                type="danger"
                size="small"
                :disabled="removing"
                @click="removeRow('LAB', row)"
              >
                删除
              </el-button>
            </template>
          </ClinicalTable>
        </el-tab-pane>
        <el-tab-pane label="报表行">
          <el-tabs tab-position="left">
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
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <ClinicalCrudDialog
      v-model="editorVisible"
      :entity-type="editorEntity"
      :mode="editorMode"
      :row="editorRow"
      :visit-id="visitId"
      :patient-id="patientId"
      @saved="load"
    />
  </div>
</template>
