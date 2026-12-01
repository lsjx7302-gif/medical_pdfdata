<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { importTerminologyCatalog } from '@/api/terminology'
import { errorMessage } from '@/api/client'
import { usePermission } from '@/composables/usePermission'

const { can } = usePermission()
const canImport = computed(() => can('catalog.import'))
const importing = ref(false)
const result = ref<Record<string, unknown> | null>(null)

function formatJson(value: unknown): string {
  if (value === null || value === undefined) {
    return '—'
  }
  return JSON.stringify(value, null, 2)
}

async function importCatalog(): Promise<void> {
  if (!canImport.value) {
    return
  }
  try {
    await ElMessageBox.confirm(
      '从 Python 导出完整术语目录并导入管理库；重复导入是幂等的，可能耗时数十秒。',
      '导入术语目录',
      {
        type: 'warning',
        confirmButtonText: '开始导入',
        cancelButtonText: '取消'
      }
    )
  } catch {
    return
  }
  importing.value = true
  try {
    result.value = await importTerminologyCatalog()
    ElMessage.success('术语目录导入完成')
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    importing.value = false
  }
}
</script>

<template>
  <el-card>
    <template #header>
      <div class="card-header">
        <span>术语目录导入</span>
        <el-button
          v-if="canImport"
          type="primary"
          :loading="importing"
          @click="importCatalog"
        >
          执行导入
        </el-button>
      </div>
    </template>

    <el-alert type="info" :closable="false" show-icon>
      导入会从 Python 服务读取完整术语目录并写入管理库；需要 Python 服务在线。
      当前目录版本状态接口待 BE-15，导入结果以返回 JSON 为准。
    </el-alert>

    <h4 class="drawer-title">导入结果</h4>
    <pre class="json-preview">{{ formatJson(result) }}</pre>
  </el-card>
</template>
