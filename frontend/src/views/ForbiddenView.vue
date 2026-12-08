<script setup lang="ts">
import { useRouter } from 'vue-router'

const router = useRouter()
</script>

<template>
  <el-result
    icon="warning"
    title="无权访问"
    sub-title="当前账号没有该页面的权限，请联系管理员调整角色。"
  >
    <template #extra>
      <el-button type="primary" @click="router.push('/dashboard')">
        返回工作台
      </el-button>
    </template>
  </el-result>
</template>
