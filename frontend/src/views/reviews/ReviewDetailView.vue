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
  correctionOperations,
  parseJsonValue,
  ruleCodes
} from '@/domain/correction'

const route = useRoute()
const router = useRouter()
const { can } = usePermission()

const reviewId = computed(() => Number(route.params.reviewId))
const context = ref<ReviewContext | null>(null)
const loading = ref(false)
const actionLoading = ref(false)
const error = ref('')
const comment = ref('')
const resolution = ref('CONFIRMED_OK')
const showCorrection = ref(false)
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
const entityType = computed(() => String(task.value.entity_type ?? ''))
const fields = computed(() => correctionFields(entityType.value))
const operations = computed(() => correctionOperations(entityType.value))
const status = computed(() => String(task.value.status ?? ''))
const isOpen = computed(
  () => status.value === 'OPEN' || status.value === 'CLAIMED'
)
const canWrite = computed(() => can('review.write'))
const rules = computed(() => ruleCodes(task.value.rule_codes))
const detail = computed(() => parseJsonValue(task.value.detail_json))
const detailText = computed(() => {
  if (detail.value === null || detail.value === undefined) {
    return ''
  }
  return typeof detail.value === 'string'
    ? detail.value
    : JSON.stringify(detail.value, null, 2)
})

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

watch(showCorrection, (enabled) => {
  resolution.value = enabled ? 'CORRECTION_APPLIED' : 'CONFIRMED_OK'
})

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

async function resolve(): Promise<void> {
  if (!isOpen.value) {
    return
  }
  let correction: ReviewCorrection | undefined
  if (showCorrection.value) {
    const payload = buildCorrectionPayload(
      entityType.value, values, operation.value
    )
    if (operation.value !== 'DELETE' && Object.keys(payload).length === 0) {
      ElMessage.warning('请填写至少一个修正字段，或选择删除操作')
      return
    }
    correction = {
      operation: operation.value,
      payload,
      comment: comment.value || undefined
    }
  }

  actionLoading.value = true
  try {
    await resolveReview(reviewId.value, {
      resolution: resolution.value
        || (showCorrection.value ? 'CORRECTION_APPLIED' : 'CONFIRMED_OK'),
      comment: comment.value,
      correction
    })
    ElMessage.success(
      showCorrection.value ? '修正已提交，重建完成后生效' : '审核已提交'
    )
    showCorrection.value = false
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
        inputPlaceholder: '可选'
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
    router.push(`/patients/${encodeURIComponent(String(patient.value.patient_id))}`)
  }
}

function openVisit(): void {
  if (visit.value.visit_id) {
    router.push(`/visits/${encodeURIComponent(String(visit.value.visit_id))}`)
  }
}

function statusType(status: unknown): '' | 'success' | 'info' | 'warning' | 'danger' {
  switch (String(status ?? '')) {
    case 'RESOLVED':
      return 'success'
    case 'CLAIMED':
      return 'warning'
    case 'DISMISSED':
    case 'AUTO_RESOLVED':
      return 'info'
    default:
      return ''
  }
}

function severityType(severity: unknown): '' | 'success' | 'info' | 'warning' | 'danger' {
  switch (String(severity ?? '')) {
    case 'HIGH':
      return 'danger'
    case 'MEDIUM':
      return 'warning'
    default:
      return 'info'
  }
}

function archiveAvailable(): boolean {
  return Boolean(archive.value?.available)
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="detail-header">
      <el-button @click="router.push('/reviews')">返回审核队列</el-button>
      <el-tag type="info">#{{ task.id }}</el-tag>
    </div>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
    />

    <template v-if="context">
      <el-card>
        <template #header>任务信息</template>
        <el-descriptions :column="3" border>
          <el-descriptions-item label="ID">{{ task.id }}</el-descriptions-item>
          <el-descriptions-item label="任务类型">{{ task.task_type }}</el-descriptions-item>
          <el-descriptions-item label="实体">
            {{ task.entity_type }} / {{ task.entity_key }}
          </el-descriptions-item>
          <el-descriptions-item label="严重度">
            <el-tag :type="severityType(task.severity)" size="small">
              {{ task.severity }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag :type="statusType(task.status)" size="small">
              {{ task.status }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="优先级">{{ task.priority }}</el-descriptions-item>
          <el-descriptions-item label="认领人">{{ task.assigned_to ?? '-' }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ task.created_at }}</el-descriptions-item>
          <el-descriptions-item label="解决结论">{{ task.resolution ?? '-' }}</el-descriptions-item>
        </el-descriptions>
        <h3 class="section-gap">{{ task.title }}</h3>
        <div class="rule-tags">
          <el-tag v-for="rule in rules" :key="rule" size="small" class="rule-tag">
            {{ rule }}
          </el-tag>
        </div>
      </el-card>

      <div class="detail-grid section-gap">
        <el-card>
          <template #header>患者</template>
          <el-descriptions :column="1" border>
            <el-descriptions-item label="患者编号">
              <el-link type="primary" @click="openPatient">
                {{ patient.patient_id }}
              </el-link>
            </el-descriptions-item>
            <el-descriptions-item label="姓名">{{ patient.masked_name ?? '-' }}</el-descriptions-item>
            <el-descriptions-item label="住院号">{{ patient.masked_identifier ?? '-' }}</el-descriptions-item>
          </el-descriptions>
        </el-card>
        <el-card>
          <template #header>住院</template>
          <el-descriptions :column="1" border>
            <el-descriptions-item label="住院编号">
              <el-link type="primary" @click="openVisit">
                {{ visit.visit_id ?? '-' }}
              </el-link>
            </el-descriptions-item>
            <el-descriptions-item label="创建时间">{{ visit.created_at ?? '-' }}</el-descriptions-item>
          </el-descriptions>
        </el-card>
        <el-card>
          <template #header>归档</template>
          <el-descriptions :column="1" border>
            <el-descriptions-item label="可用">{{ archiveAvailable() ? '是' : '否' }}</el-descriptions-item>
            <el-descriptions-item label="归档时间">{{ archive?.created_at ?? '-' }}</el-descriptions-item>
            <el-descriptions-item label="保留天数">{{ archive?.retention_days ?? '-' }}</el-descriptions-item>
          </el-descriptions>
        </el-card>
      </div>

      <el-card class="section-gap">
        <template #header>临床上下文</template>
        <template v-if="entityType === 'DIAGNOSIS_ICD11'">
          <JsonTable :rows="diagnosisInfos" />
        </template>
        <template v-else>
          <JsonTable :rows="clinicalRows" />
        </template>
      </el-card>

      <el-card class="section-gap">
        <template #header>任务证据</template>
        <pre class="json-preview">{{ detailText }}</pre>
      </el-card>

      <el-card v-if="canWrite" class="section-gap">
        <template #header>审核操作</template>
        <el-form label-position="top">
          <el-form-item label="解决结论">
            <el-select
              v-model="resolution"
              allow-create
              filterable
              style="width: 280px"
            >
              <el-option label="确认无误 (CONFIRMED_OK)" value="CONFIRMED_OK" />
              <el-option label="已修正 (CORRECTION_APPLIED)" value="CORRECTION_APPLIED" />
              <el-option label="驳回 (REJECTED)" value="REJECTED" />
              <el-option label="跳过 (SKIPPED)" value="SKIPPED" />
            </el-select>
          </el-form-item>
          <el-form-item label="备注">
            <el-input v-model="comment" type="textarea" :rows="2" placeholder="可选" />
          </el-form-item>
          <el-form-item>
            <el-checkbox v-model="showCorrection">附带人工修正并重建</el-checkbox>
          </el-form-item>

          <template v-if="showCorrection">
            <el-form-item label="修正操作">
              <el-select v-model="operation" style="width: 160px">
                <el-option v-for="op in operations" :key="op" :label="op" :value="op" />
              </el-select>
            </el-form-item>
            <el-alert
              v-if="operation === 'DELETE'"
              title="删除操作不需要填写字段；提交后会抑制该记录并重建。"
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
                  style="width: 280px"
                >
                  <el-option
                    v-for="option in field.options ?? []"
                    :key="option"
                    :label="option"
                    :value="option"
                  />
                </el-select>
                <el-input
                  v-else-if="field.type === 'textarea'"
                  v-model="values[field.key]"
                  type="textarea"
                  :rows="2"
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
          </template>

          <div class="action-row">
            <el-button
              v-if="isOpen"
              type="warning"
              :loading="actionLoading"
              @click="claim"
            >
              认领
            </el-button>
            <el-button
              v-if="isOpen"
              type="primary"
              :loading="actionLoading"
              @click="resolve"
            >
              {{ showCorrection ? '提交修正并重建' : '提交审核' }}
            </el-button>
            <el-button
              v-if="isOpen"
              type="danger"
              plain
              :loading="actionLoading"
              @click="promptAction('dismiss')"
            >
              驳回
            </el-button>
            <el-button
              v-if="!isOpen"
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
        </el-form>
      </el-card>

      <el-alert
        v-else
        class="section-gap"
        type="info"
        :closable="false"
        title="当前角色只读，不能执行审核操作。"
      />
    </template>
  </div>
</template>
