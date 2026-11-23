<script setup lang="ts">
import { useRoute, useRouter } from 'vue-router'

const route = useRoute()
const router = useRouter()
</script>

<template>
  <el-card>
    <el-empty :description="`${route.meta.title || '该模块'} 尚未开放`">
      <template #description>
        <div>
          <p>{{ route.meta.description }}</p>
          <p v-if="route.meta.milestone" class="muted-text">
            计划里程碑：{{ route.meta.milestone }}
          </p>
        </div>
      </template>
      <el-button type="primary" plain @click="router.push('/dashboard')">
        返回工作台
      </el-button>
    </el-empty>
  </el-card>
</template>
