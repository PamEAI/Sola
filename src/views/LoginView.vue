<template>
  <div class="min-h-screen flex items-center justify-center bg-gray-50">
    <div class="w-full max-w-md p-8 bg-white rounded-xl shadow-lg">
      <div class="text-center mb-8">
        <h1 class="text-2xl font-bold text-gray-900">SoLa</h1>
        <p class="text-gray-500 mt-2">智能文档助手</p>
        <p class="text-xs text-gray-400 mt-2">数据仅存储在本地，卸载后需重新注册</p>
      </div>

      <el-form :model="form" @submit.prevent="handleLogin">
        <el-form-item>
          <el-input
            v-model="form.username"
            placeholder="用户名"
            size="large"
            prefix-icon="User"
          />
        </el-form-item>

        <el-form-item>
          <el-input
            v-model="form.password"
            type="password"
            placeholder="密码"
            size="large"
            prefix-icon="Lock"
            show-password
            @keyup.enter="handleLogin"
          />
        </el-form-item>

        <el-form-item>
          <el-button
            type="primary"
            size="large"
            class="w-full"
            :loading="loading"
            @click="handleLogin"
          >
            登录
          </el-button>
        </el-form-item>
      </el-form>

      <div class="text-center mt-4">
        <router-link to="/register" class="text-blue-500 hover:text-blue-600 text-sm">
          还没有账号？立即注册
        </router-link>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { useAgentStore } from '@/stores/agent'
import { useSettingsStore } from '@/stores/settings'
import { authApi } from '@/api/auth'
import { systemApi } from '@/api/system'

const router = useRouter()
const authStore = useAuthStore()
const agentStore = useAgentStore()
const settingsStore = useSettingsStore()
const loading = ref(false)

onMounted(async () => {
  try {
    const res = await authApi.getSetupStatus()
    if (!res.data.hasUsers) {
      router.replace('/register')
    }
  } catch {
    // ignore network errors; let user stay on login page
  }
})

const form = reactive({
  username: '',
  password: '',
})

async function handleLogin() {
  if (!form.username || !form.password) {
    ElMessage.warning('请输入用户名和密码')
    return
  }

  loading.value = true
  try {
    await authStore.login(form.username, form.password)
    agentStore.resetStore()
    // 同步服务端默认模型配置，避免普通用户使用本地过期配置
    try {
      const config = await systemApi.getConfig()
      if (config?.defaultChatModel) {
        settingsStore.setOllamaConfig({
          host: config.ollamaHost || settingsStore.ollamaConfig.host,
          model: config.defaultChatModel,
        })
      }
    } catch (syncErr) {
      console.warn('Failed to sync server config after login:', syncErr)
    }
    ElMessage.success('登录成功')
    router.push('/agent')
  } catch (e: any) {
    ElMessage.error(e.message || '登录失败')
  } finally {
    loading.value = false
  }
}
</script>
