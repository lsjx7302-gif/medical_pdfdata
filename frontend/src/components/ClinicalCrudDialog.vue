<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import {
  correctionFields,
  type CorrectionField
} from '@/domain/correction'
import { saveClinicalRow } from '@/api/crud'
import { errorMessage } from '@/api/client'
import type { Row } from '@/api/types'

const props = defineProps<{
  modelValue: boolean
  entityType: string
  mode: 'create' | 'edit'
  row?: Row | null
  visitId?: string
  patientId?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  saved: []
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value)
})

const entityLabel = computed(() => {
  switch (props.entityType) {
    case 'BP':
      return '血压'
    case 'DIAGNOSIS':
      return '诊断'
    case 'LAB':
      return '检验'
    case 'EVENT':
      return '事件'
    case 'PATIENT':
      return '患者'
    default:
      return '记录'
  }
})

const title = computed(
  () => `${props.mode === 'create' ? '新增' : '编辑'}${entityLabel.value}`
)

const fields = computed<CorrectionField[]>(() => {
  const base = correctionFields(props.entityType)
  if (props.entityType !== 'DIAGNOSIS') {
    return base
  }
  return base.map((field) =>
    field.key === 'diagnosis_code'
      ? { ...field, key: 'icd11_code', label: 'ICD-11 编码' }
      : field
  )
})

const requiredKeys = computed<string[]>(() => {
  if (props.mode !== 'create') {
    return []
  }
  switch (props.entityType) {
    case 'BP':
      return ['systolic', 'diastolic']
    case 'DIAGNOSIS':
      return ['normalized_diagnosis']
    case 'LAB':
      return ['item_name', 'value']
    default:
      return []
  }
})

const rules = computed<FormRules>(() => {
  const result: FormRules = {}
  for (const field of fields.value) {
    if (requiredKeys.value.includes(field.key)) {
      result[field.key] = [
        {
          required: true,
          message: `请填写${field.label}`,
          trigger: 'blur'
        }
      ]
    }
  }
  return result
})

const note = computed(() => {
  if (props.entityType === 'PATIENT') {
    return '保存后会写入 manual_change，并同步重建该患者的全部住院。'
  }
  if (props.entityType === 'EVENT') {
    return '保存后会写入 manual_change 并同步重建当前住院；事件暂不支持新增。'
  }
  return '保存后会写入 manual_change 并同步重建当前住院，报表和 artifact 会立即更新。'
})

const formRef = ref<FormInstance>()
const saving = ref(false)
const comment = ref('')
const values = reactive<Record<string, string>>({})

function formatInitial(value: unknown): string {
  if (value === null || value === undefined) {
    return ''
  }
  const text = String(value)
  if (text.includes('T')) {
    return text.replace('T', ' ').replace(/\.\d+$/, '')
  }
  return text
}

function reset(): void {
  for (const key of Object.keys(values)) {
    delete values[key]
  }
  for (const field of fields.value) {
    values[field.key] =
      props.mode === 'edit' && props.row
        ? formatInitial(props.row[field.key])
        : ''
  }
  comment.value = ''
  formRef.value?.clearValidate()
}

watch(
  () => [props.modelValue, props.entityType, props.mode, props.row],
  () => {
    if (props.modelValue) {
      reset()
    }
  },
  { immediate: true }
)

function buildPayload(): Record<string, string> {
  const payload: Record<string, string> = {}
  for (const field of fields.value) {
    const value = values[field.key]?.trim()
    if (value) {
      payload[field.key] = value
    }
  }
  return payload
}

async function submit(): Promise<void> {
  if (!formRef.value) {
    return
  }
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) {
    return
  }
  const payload = buildPayload()
  if (Object.keys(payload).length === 0) {
    ElMessage.warning('请至少填写一个字段')
    return
  }
  saving.value = true
  try {
    await saveClinicalRow({
      entityType: props.entityType,
      mode: props.mode,
      row: props.row,
      visitId: props.visitId,
      patientId: props.patientId,
      payload,
      comment: comment.value.trim() || undefined
    })
    ElMessage.success(
      props.mode === 'create' ? '已新增并同步重建' : '已保存并同步重建'
    )
    emit('saved')
    visible.value = false
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <el-dialog
    v-model="visible"
    :title="title"
    width="520px"
    destroy-on-close
    :close-on-click-modal="false"
  >
    <el-form
      ref="formRef"
      :model="values"
      :rules="rules"
      label-width="110px"
    >
      <el-form-item
        v-for="field in fields"
        :key="field.key"
        :label="field.label"
        :prop="field.key"
      >
        <el-select
          v-if="field.type === 'select'"
          v-model="values[field.key]"
          clearable
          style="width: 100%"
        >
          <el-option
            v-for="option in field.options"
            :key="option"
            :label="option"
            :value="option"
          />
        </el-select>
        <el-input
          v-else-if="field.type === 'textarea'"
          v-model="values[field.key]"
          type="textarea"
          :rows="3"
          :placeholder="field.placeholder"
        />
        <el-input
          v-else
          v-model="values[field.key]"
          clearable
          :placeholder="field.placeholder"
        />
      </el-form-item>
      <el-form-item label="修改备注">
        <el-input
          v-model="comment"
          type="textarea"
          :rows="2"
          placeholder="可选，写入 manual_change 和审计日志"
        />
      </el-form-item>
      <el-alert type="info" :closable="false" show-icon>
        {{ note }}留空的字段不会被修改。
      </el-alert>
    </el-form>
    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="submit">
        保存
      </el-button>
    </template>
  </el-dialog>
</template>
