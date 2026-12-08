<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  claimReview,
  commentReview,
  dismissReview,
  getReviewContext,
  reopenReview,
  resolveReview
} from '@/api/review'
import type { ReviewContext, ReviewCorrection } from '@/api/review'
import { errorMessage } from '@/api/client'
import type { Row } from '@/api/types'
import { usePermission } from '@/composables/usePermission'
import JsonTable from '@/components/JsonTable.vue'
import {
  buildCorrectionPayload,
  correctionFields,
  correctionOperationLabel,
  correctionOperations,
  ruleCodes
} from '@/domain/correction'
import {
  reviewEntityLabel,
  reviewRuleLabel,
  reviewSeverityLabel,
  reviewSeverityType,
  reviewStatusLabel,
  reviewStatusType,
  reviewTaskTypeLabel
} from '@/domain/review'
import {
  buildCompareRows,
  buildEvidenceSegments,
  parseReviewDetail,
  reviewEvidenceText,
  reviewHighlightTerms,
  splitDiagnosisNames
} from '@/domain/reviewWorkbench'
import { formatCell, formatDateTime } from '@/domain/display'

const route = useRoute()
const router = useRouter()
const { can } = usePermission()

const reviewId = computed(() => Number(route.params.reviewId))
const context = ref<ReviewContext | null>(null)
const loading = ref(false)
const actionLoading = ref(false)
const error = ref('')
const comment = ref('')
const correctionVisible = ref(false)
const operation = ref('UPSERT')
const values = reactive<Record<string, string>>({})

const task = computed<Row>(() => context.value?.task ?? {})
const patient = computed<Row>(() => context.value?.patient ?? {})
const visit = computed<Row>(() => context.value?.visit ?? {})
const clinicalRow = computed<Row | null>(
  () => context.value?.clinical_row ?? null
)
const clinicalRows = computed<Row[]>(() =>
  clinicalRow.value ? [clinicalRow.value] : []
)
const archive = computed<Row | null>(() => context.value?.archive ?? null)
const diagnosisInfos = computed<Row[]>(
  () => context.value?.diagnosis_infos ?? []
)
const taskType = computed(() => String(task.value.task_type ?? ''))
const entityType = computed(() => String(task.value.entity_type ?? ''))
const fields = computed(() => correctionFields(entityType.value))
const operations = computed(() => correctionOperations(entityType.value))
const status = computed(() => String(task.value.status ?? ''))
const isOpen = computed(
  () => status.value === 'OPEN' || status.value === 'CLAIMED'
)
const canWrite = computed(() => can('review.write'))
const isIcdTask = computed(() => taskType.value === 'DIAGNOSIS_ICD11')
const detail = computed(() => parseReviewDetail(task.value.detail_json))
const rules = computed(() => ruleCodes(task.value.rule_codes))
const ruleReasons = computed(() => [
  ...new Set(rules.value.map((rule) => reviewRuleLabel(rule)))
])
const detailText = computed(() => JSON.stringify(detail.value, null, 2))
const evidenceText = computed(() =>
  reviewEvidenceText(taskType.value, detail.value, clinicalRow.value ?? {})
)
const highlightTerms = computed(() =>
  reviewHighlightTerms(taskType.value, detail.value, clinicalRow.value ?? {})
)
const evidenceSegments = computed(() =>
  buildEvidenceSegments(evidenceText.value, highlightTerms.value)
)
const compareRows = computed(() =>
  buildCompareRows(taskType.value, detail.value, clinicalRow.value ?? {})
)
const diagnosisNames = computed(() => splitDiagnosisNames(detail.value.names))
const icdRows = computed(() => {
  const rows = [...diagnosisInfos.value]
  rows.sort(
    (left, right) =>
      Number(isMissingIcd(left)) - Number(isMissingIcd(right))
  )
  return rows
})
const pageNumber = computed(() => {
  const value =
    detail.value.page_number ??
    clinicalRow.value?.page_number ??
    clinicalRow.value?.page_start
  return value === null || value === undefined || value === ''
    ? ''
    : String(value)
})
const department = computed(() =>
  String(
    detail.value.department ?? clinicalRow.value?.department ?? ''
  ).trim()
)
const archiveAvailable = computed(() => Boolean(archive.value?.available))

watch(
  fields,
  () => {
    for (const key of Object.keys(values)) {
      delete values[key]
    }
    for (const field of fields.value) {
      values[field.key] = ''
    }
  },
  { immediate: true }
)

watch(
  operations,
  (ops) => {
    if (!ops.includes(operation.value)) {
      operation.value = ops[0] ?? 'UPSERT'
    }
  },
  { immediate: true }
)

function isMissingIcd(row: Row): boolean {
  const code = String(row.icd11_code ?? '').trim()
  return !code || code === '未匹配'
}

function icdDiagnosisType(row: Row): string {
  const value = String(row.diagnosis_type ?? '')
  const labels: Record<string, string> = {
    confirmed: '确诊',
    suspected: '疑似',
    consultation_diagnosis: '会诊诊断'
  }
  return labels[value] ?? formatCell('diagnosis_type', value)
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    context.value = await getReviewContext(reviewId.value)
  } catch (requestError) {
    error.value = errorMessage(requestError)
  } finally {
    loading.value = false
  }
}

async function claim(): Promise<void> {
  actionLoading.value = true
  try {
    await claimReview(reviewId.value)
    ElMessage.success('已认领任务')
    await load()
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    actionLoading.value = false
  }
}

async function confirmOk(): Promise<void> {
  if (!isOpen.value) {
    return
  }
  actionLoading.value = true
  try {
    await resolveReview(reviewId.value, {
      resolution: 'CONFIRMED_OK',
      comment: comment.value
    })
    ElMessage.success('已确认无误')
    comment.value = ''
    await load()
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    actionLoading.value = false
  }
}

async function submitCorrection(): Promise<void> {
  const payload = buildCorrectionPayload(
    entityType.value,
    values,
    operation.value
  )
  if (
    operation.value !== 'DELETE' &&
    Object.keys(payload).length === 0
  ) {
    ElMessage.warning('请填写至少一个修正字段，或选择删除操作')
    return
  }
  const correction: ReviewCorrection = {
    operation: operation.value,
    payload,
    comment: comment.value || undefined
  }
  actionLoading.value = true
  try {
    await resolveReview(reviewId.value, {
      resolution: 'CORRECTION_APPLIED',
      comment: comment.value,
      correction
    })
    ElMessage.success('修正已提交，重建完成后生效')
    correctionVisible.value = false
    comment.value = ''
    await load()
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    actionLoading.value = false
  }
}

async function promptAction(
  kind: 'dismiss' | 'reopen' | 'comment'
): Promise<void> {
  const config = {
    dismiss: ['驳回任务', '请输入驳回理由'],
    reopen: ['重新打开', '请输入重新打开的原因'],
    comment: ['添加备注', '请输入备注']
  }[kind]
  try {
    const { value } = await ElMessageBox.prompt(
      config[1],
      config[0],
      {
        inputType: 'textarea',
        inputValue: comment.value,
        inputPlaceholder: kind === 'dismiss' ? '请填写驳回理由' : '可选',
        inputValidator:
          kind === 'dismiss'
            ? (input: string) =>
                Boolean(input && input.trim()) || '请填写驳回理由'
            : undefined
      }
    )
    actionLoading.value = true
    if (kind === 'dismiss') {
      await dismissReview(reviewId.value, value ?? '')
    } else if (kind === 'reopen') {
      await reopenReview(reviewId.value, value ?? '')
    } else {
      await commentReview(reviewId.value, value ?? '')
    }
    ElMessage.success('操作成功')
    await load()
  } catch (promptError) {
    if (promptError !== 'cancel' && promptError !== 'close') {
      ElMessage.error(errorMessage(promptError))
    }
  } finally {
    actionLoading.value = false
  }
}

function openPatient(): void {
  if (patient.value.patient_id) {
    router.push(
      `/patients/${encodeURIComponent(String(patient.value.patient_id))}`
    )
  }
}

function openVisit(): void {
  if (visit.value.visit_id) {
    router.push(`/visits/${encodeURIComponent(String(visit.value.visit_id))}`)
  }
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="detail-header">
      <el-button @click="router.push('/reviews')">返回审核队列</el-button>
      <div class="action-row" style="margin-top: 0">
        <el-tag :type="reviewStatusType(task.status)" size="small">
          {{ reviewStatusLabel(task.status) }}
        </el-tag>
        <el-tag :type="reviewSeverityType(task.severity)" size="small">
          {{ reviewSeverityLabel(task.severity) }}
        </el-tag>
      </div>
    </div>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
    />

    <template v-if="context">
      <el-card class="review-hero">
        <div class="patient-hero-main">
          <div>
            <h2 class="patient-name">
              {{ task.title || reviewTaskTypeLabel(task.task_type) }}
            </h2>
            <div class="patient-meta">
              <el-tag size="small">
                {{ reviewTaskTypeLabel(task.task_type) }}
              </el-tag>
              <span v-if="patient.masked_name">
                {{ patient.masked_name }}
              </span>
              <span v-if="patient.masked_identifier">
                住院号 {{ patient.masked_identifier }}
              </span>
              <span v-if="department">{{ department }}</span>
              <span v-if="visit.created_at">
                住院记录 {{ formatDateTime(visit.created_at) }}
              </span>
              <el-tag
                v-if="archive"
                size="small"
                :type="archiveAvailable ? 'success' : 'info'"
              >
                {{ archiveAvailable ? '归档可用' : '归档不可用' }}
              </el-tag>
            </div>
          </div>
          <div class="action-row" style="margin-top: 0">
            <el-button
              v-if="patient.patient_id"
              size="small"
              @click="openPatient"
            >
              查看患者
            </el-button>
            <el-button
              v-if="visit.visit_id"
              size="small"
              @click="openVisit"
            >
              查看住院
            </el-button>
          </div>
        </div>
      </el-card>

      <el-row :gutter="16" class="section-gap">
        <el-col :xs="24" :lg="14">
          <el-card>
            <template #header>
              <div class="card-header">
                <span>原文证据</span>
                <span v-if="pageNumber" class="muted-text">
                  第 {{ pageNumber }} 页
                </span>
              </div>
            </template>

            <template v-if="isIcdTask">
              <p class="muted-text">
                该任务为患者级 ICD-11 未匹配汇总，没有单条原文片段。
              </p>
              <div class="rule-tags">
                <el-tag
                  v-for="name in diagnosisNames"
                  :key="name"
                  size="small"
                >
                  {{ name }}
                </el-tag>
              </div>
              <el-table
                v-if="icdRows.length"
                :data="icdRows"
                size="small"
                border
                max-height="340"
                class="section-gap"
              >
                <el-table-column
                  prop="disease_name"
                  label="诊断名称"
                  min-width="160"
                />
                <el-table-column label="ICD-11" min-width="180">
                  <template #default="{ row }">
                    <el-tag
                      v-if="!isMissingIcd(row)"
                      size="small"
                      type="success"
                    >
                      {{ row.icd11_title || row.icd11_code }}
                    </el-tag>
                    <el-tag v-else size="small" type="warning">
                      未匹配
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="诊断类型" width="120">
                  <template #default="{ row }">
                    {{ icdDiagnosisType(row) }}
                  </template>
                </el-table-column>
                <el-table-column label="诊断时间" width="150">
                  <template #default="{ row }">
                    {{ formatDateTime(row.diagnosis_time, row.time_precision) }}
                  </template>
                </el-table-column>
              </el-table>
            </template>

            <template v-else-if="evidenceText">
              <div class="evidence-text">
                <template
                  v-for="(segment, index) in evidenceSegments"
                  :key="index"
                >
                  <mark v-if="segment.match" class="evidence-mark">
                    {{ segment.text }}
                  </mark>
                  <template v-else>{{ segment.text }}</template>
                </template>
              </div>
              <p class="muted-text section-gap">
                原文片段来自抽取结果，完整原文以住院归档为准。
              </p>
            </template>

            <el-alert
              v-else
              type="info"
              :closable="false"
              title="该任务没有可用的原文片段，请结合右侧当前值和审核原因判断。"
            />
          </el-card>
        </el-col>

        <el-col :xs="24" :lg="10">
          <el-card>
            <template #header>
              <div class="card-header">
                <span>当前值 vs 审核建议</span>
                <span class="muted-text">
                  {{ reviewEntityLabel(task.entity_type) }}
                </span>
              </div>
            </template>

            <table v-if="compareRows.length" class="compare-table">
              <thead>
                <tr>
                  <th>字段</th>
                  <th>当前值</th>
                  <th>审核建议</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="row in compareRows"
                  :key="row.key"
                  :class="{ 'is-attention': row.attention }"
                >
                  <td class="compare-label">{{ row.label }}</td>
                  <td class="compare-current">{{ row.current || '—' }}</td>
                  <td class="compare-suggested">{{ row.suggested }}</td>
                </tr>
              </tbody>
            </table>
            <el-empty
              v-else
              description="暂无对比字段"
              :image-size="60"
            />

            <div v-if="ruleReasons.length" class="section-gap">
              <div class="muted-text">审核原因</div>
              <div class="rule-tags">
                <el-tag
                  v-for="reason in ruleReasons"
                  :key="reason"
                  size="small"
                  type="warning"
                  class="rule-tag"
                >
                  {{ reason }}
                </el-tag>
              </div>
            </div>
          </el-card>
        </el-col>
      </el-row>

      <el-card class="section-gap">
        <template #header>
          <div class="card-header">
            <span>审核操作</span>
            <span v-if="!isOpen" class="muted-text">任务已结束</span>
          </div>
        </template>

        <template v-if="canWrite && isOpen">
          <el-form label-position="top">
            <el-form-item label="审核备注（可选）">
              <el-input
                v-model="comment"
                type="textarea"
                :rows="2"
                placeholder="填写确认依据、修正说明或驳回理由"
              />
            </el-form-item>
            <div class="action-row">
              <el-button
                v-if="status === 'OPEN'"
                type="warning"
                :loading="actionLoading"
                @click="claim"
              >
                认领
              </el-button>
              <el-button
                type="primary"
                :loading="actionLoading"
                @click="confirmOk"
              >
                确认无误
              </el-button>
              <el-button
                v-if="!isIcdTask"
                type="warning"
                plain
                :loading="actionLoading"
                @click="correctionVisible = true"
              >
                修正并通过
              </el-button>
              <el-button
                type="danger"
                plain
                :loading="actionLoading"
                @click="promptAction('dismiss')"
              >
                驳回
              </el-button>
              <el-button
                :loading="actionLoading"
                @click="promptAction('comment')"
              >
                添加备注
              </el-button>
            </div>
          </el-form>
        </template>

        <el-alert
          v-else-if="canWrite && !isOpen"
          type="info"
          :closable="false"
          title="任务已结束，如需继续处理请先重新打开。"
        />
        <el-alert
          v-else
          type="info"
          :closable="false"
          title="当前角色只读，不能执行审核操作。"
        />

        <div v-if="!isOpen" class="action-row">
          <el-button
            type="warning"
            plain
            :loading="actionLoading"
            @click="promptAction('reopen')"
          >
            重新打开
          </el-button>
          <el-button
            :loading="actionLoading"
            @click="promptAction('comment')"
          >
            添加备注
          </el-button>
        </div>

        <el-descriptions
          v-if="!isOpen && task.resolution"
          :column="2"
          border
          class="section-gap"
        >
          <el-descriptions-item label="处理结论">
            {{ task.resolution }}
          </el-descriptions-item>
          <el-descriptions-item label="处理时间">
            {{ formatDateTime(task.resolved_at) }}
          </el-descriptions-item>
          <el-descriptions-item label="处理备注" :span="2">
            {{ task.comment_text || '—' }}
          </el-descriptions-item>
        </el-descriptions>
      </el-card>

      <el-card class="section-gap">
        <el-collapse>
          <el-collapse-item name="technical" title="技术信息">
            <el-descriptions :column="2" border>
              <el-descriptions-item label="任务 ID">
                {{ task.id }}
              </el-descriptions-item>
              <el-descriptions-item label="实体">
                {{ task.entity_type }} / {{ task.entity_key }}
              </el-descriptions-item>
              <el-descriptions-item label="优先级">
                {{ task.priority }}
              </el-descriptions-item>
              <el-descriptions-item label="认领人">
                {{ task.assigned_to ?? '—' }}
              </el-descriptions-item>
              <el-descriptions-item label="创建时间">
                {{ formatDateTime(task.created_at) }}
              </el-descriptions-item>
              <el-descriptions-item label="更新时间">
                {{ formatDateTime(task.updated_at) }}
              </el-descriptions-item>
              <el-descriptions-item label="规则代码" :span="2">
                <el-tag
                  v-for="rule in rules"
                  :key="rule"
                  size="small"
                  class="rule-tag"
                >
                  {{ rule }}
                </el-tag>
              </el-descriptions-item>
            </el-descriptions>

            <h3 class="drawer-title">任务 detail_json</h3>
            <pre class="json-preview">{{ detailText }}</pre>

            <h3 class="drawer-title">临床行</h3>
            <JsonTable v-if="clinicalRows.length" :rows="clinicalRows" />
            <p v-else class="muted-text">无匹配临床行。</p>

            <template v-if="isIcdTask">
              <h3 class="drawer-title">诊断报表行</h3>
              <JsonTable :rows="diagnosisInfos" />
            </template>
          </el-collapse-item>
        </el-collapse>
      </el-card>

      <el-drawer
        v-model="correctionVisible"
        title="修正并重建"
        size="480px"
      >
        <el-form label-position="top">
          <el-form-item label="修正操作">
            <el-select v-model="operation" style="width: 100%">
              <el-option
                v-for="op in operations"
                :key="op"
                :label="correctionOperationLabel(op)"
                :value="op"
              />
            </el-select>
          </el-form-item>

          <el-alert
            v-if="operation === 'DELETE'"
            title="删除不需要填写字段；提交后会抑制该记录并重建。"
            type="info"
            :closable="false"
          />
          <template v-else>
            <el-form-item
              v-for="field in fields"
              :key="field.key"
              :label="field.label"
            >
              <el-select
                v-if="field.type === 'select'"
                v-model="values[field.key]"
                clearable
                style="width: 100%"
              >
                <el-option
                  v-for="option in field.options ?? []"
                  :key="option"
                  :label="formatCell(field.key, option)"
                  :value="option"
                />
              </el-select>
              <el-input
                v-else-if="field.type === 'textarea'"
                v-model="values[field.key]"
                type="textarea"
                :rows="3"
              />
              <el-input
                v-else
                v-model="values[field.key]"
                :placeholder="field.placeholder ?? ''"
              />
            </el-form-item>
            <el-alert
              v-if="fields.length === 0"
              title="该任务类型不提供行级修正字段，请直接提交结论或通过术语/数据管理修正。"
              type="warning"
              :closable="false"
            />
          </template>

          <el-form-item label="修正说明（可选）">
            <el-input v-model="comment" type="textarea" :rows="2" />
          </el-form-item>

          <div class="action-row">
            <el-button
              type="primary"
              :loading="actionLoading"
              @click="submitCorrection"
            >
              提交修正并重建
            </el-button>
            <el-button @click="correctionVisible = false">取消</el-button>
          </div>
        </el-form>
      </el-drawer>
    </template>
  </div>
</template>
