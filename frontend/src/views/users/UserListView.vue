<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import {
  ElMessage,
  ElMessageBox,
  type FormInstance,
  type FormRules
} from 'element-plus'
import {
  createUser,
  listUsers,
  resetUserPassword,
  updateUser,
  type UserSummary
} from '@/api/users'
import { errorMessage } from '@/api/client'
import { ROLE_LABELS } from '@/auth/permissions'
import type { Role } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { usePermission } from '@/composables/usePermission'

const auth = useAuthStore()
const { can } = usePermission()

const roleOptions: Role[] = ['VIEWER', 'REVIEWER', 'ADMIN']

const users = ref<UserSummary[]>([])
const loading = ref(false)
const error = ref('')
const filters = reactive({
  keyword: '',
  role: '' as '' | Role
})

const filteredUsers = computed(() => {
  const keyword = filters.keyword.trim().toLowerCase()
  return users.value.filter((user) => {
    if (filters.role && user.role !== filters.role) {
      return false
    }
    if (!keyword) {
      return true
    }
    return (
      user.username.toLowerCase().includes(keyword) ||
      (user.displayName ?? '').toLowerCase().includes(keyword)
    )
  })
})

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    users.value = await listUsers()
  } catch (requestError) {
    error.value = errorMessage(requestError)
  } finally {
    loading.value = false
  }
}

function roleTagType(
  role: unknown
): 'success' | 'warning' | 'danger' | 'info' {
  switch (String(role ?? '')) {
    case 'ADMIN':
      return 'danger'
    case 'REVIEWER':
      return 'warning'
    default:
      return 'info'
  }
}

function roleLabel(role: unknown): string {
  return ROLE_LABELS[role as Role] ?? String(role ?? '')
}

function formatTime(value: string | null | undefined): string {
  if (!value) {
    return '—'
  }
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return date.toLocaleString('zh-CN', { hour12: false })
}

/* ---------- 新建用户 ---------- */

const createVisible = ref(false)
const creating = ref(false)
const createFormRef = ref<FormInstance>()
const createForm = reactive({
  username: '',
  displayName: '',
  password: '',
  role: 'VIEWER' as Role
})
const createRules: FormRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { max: 64, message: '用户名最多 64 个字符', trigger: 'blur' }
  ],
  displayName: [
    { max: 100, message: '显示名最多 100 个字符', trigger: 'blur' }
  ],
  password: [
    { required: true, message: '请输入初始密码', trigger: 'blur' },
    { min: 8, max: 100, message: '密码长度需为 8–100 位', trigger: 'blur' }
  ],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }]
}

function openCreate(): void {
  createForm.username = ''
  createForm.displayName = ''
  createForm.password = ''
  createForm.role = 'VIEWER'
  createVisible.value = true
}

async function submitCreate(): Promise<void> {
  if (!createFormRef.value) {
    return
  }
  const valid = await createFormRef.value.validate().catch(() => false)
  if (!valid) {
    return
  }
  creating.value = true
  try {
    await createUser({
      username: createForm.username.trim(),
      displayName: createForm.displayName.trim() || undefined,
      password: createForm.password,
      role: createForm.role
    })
    ElMessage.success('用户已创建')
    createVisible.value = false
    await load()
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    creating.value = false
  }
}

/* ---------- 编辑用户 ---------- */

const editVisible = ref(false)
const editing = ref(false)
const editFormRef = ref<FormInstance>()
const editTarget = ref<UserSummary | null>(null)
const editForm = reactive({
  displayName: '',
  role: 'VIEWER' as Role
})
const editRules: FormRules = {
  displayName: [
    { max: 100, message: '显示名最多 100 个字符', trigger: 'blur' }
  ],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }]
}

function openEdit(user: UserSummary): void {
  editTarget.value = user
  editForm.displayName = user.displayName ?? ''
  editForm.role = user.role
  editVisible.value = true
}

async function submitEdit(): Promise<void> {
  if (!editTarget.value || !editFormRef.value) {
    return
  }
  const valid = await editFormRef.value.validate().catch(() => false)
  if (!valid) {
    return
  }
  editing.value = true
  try {
    await updateUser(editTarget.value.id, {
      displayName: editForm.displayName.trim(),
      role: editForm.role
    })
    ElMessage.success('用户信息已更新')
    editVisible.value = false
    await load()
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    editing.value = false
  }
}

/* ---------- 启用 / 停用 ---------- */

const togglingId = ref<number | null>(null)

async function changeEnabled(
  user: UserSummary,
  value: unknown
): Promise<void> {
  const enabled = Boolean(value)
  if (!enabled) {
    try {
      await ElMessageBox.confirm(
        `确定停用用户「${user.username}」吗？停用后该用户将无法登录。`,
        '停用用户',
        {
          type: 'warning',
          confirmButtonText: '停用',
          cancelButtonText: '取消'
        }
      )
    } catch {
      return
    }
  }
  togglingId.value = user.id
  try {
    const updated = await updateUser(user.id, { enabled })
    const index = users.value.findIndex((item) => item.id === user.id)
    if (index >= 0) {
      users.value[index] = updated
    }
    ElMessage.success(enabled ? '用户已启用' : '用户已停用')
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    togglingId.value = null
  }
}

/* ---------- 重置密码 ---------- */

const resetVisible = ref(false)
const resetting = ref(false)
const resetFormRef = ref<FormInstance>()
const resetTarget = ref<UserSummary | null>(null)
const resetForm = reactive({
  password: '',
  confirm: ''
})
const resetRules: FormRules = {
  password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 8, max: 100, message: '密码长度需为 8–100 位', trigger: 'blur' }
  ],
  confirm: [
    { required: true, message: '请再次输入新密码', trigger: 'blur' },
    {
      validator: (_rule, value, callback) => {
        if (value !== resetForm.password) {
          callback(new Error('两次输入的密码不一致'))
        } else {
          callback()
        }
      },
      trigger: 'blur'
    }
  ]
}

function openReset(user: UserSummary): void {
  resetTarget.value = user
  resetForm.password = ''
  resetForm.confirm = ''
  resetVisible.value = true
}

async function submitReset(): Promise<void> {
  if (!resetTarget.value || !resetFormRef.value) {
    return
  }
  const valid = await resetFormRef.value.validate().catch(() => false)
  if (!valid) {
    return
  }
  resetting.value = true
  try {
    await resetUserPassword(resetTarget.value.id, resetForm.password)
    ElMessage.success('密码已重置，请将新密码线下告知用户')
    resetVisible.value = false
  } catch (requestError) {
    ElMessage.error(errorMessage(requestError))
  } finally {
    resetting.value = false
  }
}

onMounted(load)
</script>

<template>
  <el-card>
    <template #header>
      <div class="card-header">
        <span>
          用户管理
          <span class="muted-text">共 {{ filteredUsers.length }} 个账号</span>
        </span>
        <div class="action-row" style="margin-top: 0">
          <el-button :loading="loading" @click="load">刷新</el-button>
          <el-button
            v-if="can('user.manage')"
            type="primary"
            @click="openCreate"
          >
            新建用户
          </el-button>
        </div>
      </div>
    </template>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
      class="section-gap"
    />

    <el-form inline class="filter-bar">
      <el-form-item label="搜索">
        <el-input
          v-model="filters.keyword"
          clearable
          placeholder="用户名 / 显示名"
          style="width: 220px"
        />
      </el-form-item>
      <el-form-item label="角色">
        <el-select
          v-model="filters.role"
          clearable
          placeholder="全部"
          style="width: 140px"
        >
          <el-option
            v-for="role in roleOptions"
            :key="role"
            :label="ROLE_LABELS[role]"
            :value="role"
          />
        </el-select>
      </el-form-item>
    </el-form>

    <el-table v-loading="loading" :data="filteredUsers">
      <el-table-column prop="username" label="用户名" min-width="150" />
      <el-table-column label="显示名" min-width="150">
        <template #default="{ row }">
          {{ row.displayName || '—' }}
        </template>
      </el-table-column>
      <el-table-column label="角色" width="110">
        <template #default="{ row }">
          <el-tag :type="roleTagType(row.role)" size="small">
            {{ roleLabel(row.role) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-switch
            :model-value="row.enabled"
            :loading="togglingId === row.id"
            :disabled="row.id === auth.user?.id"
            @change="changeEnabled(row, $event)"
          />
        </template>
      </el-table-column>
      <el-table-column label="最近登录" min-width="170">
        <template #default="{ row }">
          {{ formatTime(row.lastLoginAt) }}
        </template>
      </el-table-column>
      <el-table-column label="创建时间" min-width="170">
        <template #default="{ row }">
          {{ formatTime(row.createdAt) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="180" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openEdit(row)">
            编辑
          </el-button>
          <el-button link type="warning" size="small" @click="openReset(row)">
            重置密码
          </el-button>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="没有匹配的用户" :image-size="80" />
      </template>
    </el-table>
  </el-card>

  <el-dialog
    v-model="createVisible"
    title="新建用户"
    width="480px"
    destroy-on-close
    :close-on-click-modal="false"
  >
    <el-form
      ref="createFormRef"
      :model="createForm"
      :rules="createRules"
      label-width="90px"
    >
      <el-form-item label="用户名" prop="username">
        <el-input
          v-model="createForm.username"
          maxlength="64"
          placeholder="登录用户名"
        />
      </el-form-item>
      <el-form-item label="显示名" prop="displayName">
        <el-input
          v-model="createForm.displayName"
          maxlength="100"
          placeholder="可选，例如：张三"
        />
      </el-form-item>
      <el-form-item label="初始密码" prop="password">
        <el-input
          v-model="createForm.password"
          type="password"
          show-password
          maxlength="100"
          placeholder="至少 8 位"
        />
      </el-form-item>
      <el-form-item label="角色" prop="role">
        <el-select v-model="createForm.role" style="width: 100%">
          <el-option
            v-for="role in roleOptions"
            :key="role"
            :label="ROLE_LABELS[role]"
            :value="role"
          />
        </el-select>
      </el-form-item>
      <el-alert type="info" :closable="false" show-icon>
        初始密码需要管理员线下告知用户；当前版本暂不支持用户自助改密（BE-13）。
      </el-alert>
    </el-form>
    <template #footer>
      <el-button @click="createVisible = false">取消</el-button>
      <el-button type="primary" :loading="creating" @click="submitCreate">
        创建
      </el-button>
    </template>
  </el-dialog>

  <el-dialog
    v-model="editVisible"
    title="编辑用户"
    width="460px"
    destroy-on-close
    :close-on-click-modal="false"
  >
    <el-form
      ref="editFormRef"
      :model="editForm"
      :rules="editRules"
      label-width="90px"
    >
      <el-form-item label="用户名">
        <el-input :model-value="editTarget?.username" disabled />
      </el-form-item>
      <el-form-item label="显示名" prop="displayName">
        <el-input
          v-model="editForm.displayName"
          maxlength="100"
          placeholder="留空则清除显示名"
        />
      </el-form-item>
      <el-form-item label="角色" prop="role">
        <el-select v-model="editForm.role" style="width: 100%">
          <el-option
            v-for="role in roleOptions"
            :key="role"
            :label="ROLE_LABELS[role]"
            :value="role"
          />
        </el-select>
      </el-form-item>
      <el-alert type="info" :closable="false" show-icon>
        不能停用或降级最后一个启用的管理员；也不能停用自己的账号。
      </el-alert>
    </el-form>
    <template #footer>
      <el-button @click="editVisible = false">取消</el-button>
      <el-button type="primary" :loading="editing" @click="submitEdit">
        保存
      </el-button>
    </template>
  </el-dialog>

  <el-dialog
    v-model="resetVisible"
    title="重置密码"
    width="440px"
    destroy-on-close
    :close-on-click-modal="false"
  >
    <p class="muted-text">
      为用户「{{ resetTarget?.username }}」设置新密码，保存后立即生效。
    </p>
    <el-form
      ref="resetFormRef"
      :model="resetForm"
      :rules="resetRules"
      label-width="90px"
    >
      <el-form-item label="新密码" prop="password">
        <el-input
          v-model="resetForm.password"
          type="password"
          show-password
          maxlength="100"
          placeholder="至少 8 位"
        />
      </el-form-item>
      <el-form-item label="确认密码" prop="confirm">
        <el-input
          v-model="resetForm.confirm"
          type="password"
          show-password
          maxlength="100"
          placeholder="再次输入新密码"
        />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="resetVisible = false">取消</el-button>
      <el-button type="primary" :loading="resetting" @click="submitReset">
        重置密码
      </el-button>
    </template>
  </el-dialog>
</template>
