<template>
  <div class="app-container">
    <AppLayout v-if="!isPublicRoute" />
    <router-view v-else />
  </div>
</template>

<script setup lang="ts">
import { onMounted, computed } from 'vue'
import { useRoute } from 'vue-router'
import AppLayout from '@/components/layout/AppLayout.vue'
import { useWebSocket } from '@/composables/useWebSocket'
import { useSettingsStore } from '@/stores/settings'
import { systemApi } from '@/api/system'

const route = useRoute()
const { connect } = useWebSocket()
const settingsStore = useSettingsStore()

const isPublicRoute = computed(() => !!route.meta.public)

async function syncServerConfig() {
  const token = localStorage.getItem('sola_token')
  if (!token) return
  try {
    const config = await systemApi.getConfig()
    if (config?.defaultChatModel) {
      settingsStore.setOllamaConfig({
        host: config.ollamaHost || settingsStore.ollamaConfig.host,
        model: config.defaultChatModel,
      })
    }
  } catch (error) {
    console.warn('Failed to sync server config:', error)
  }
}

onMounted(() => {
  connect()
  syncServerConfig()
})
</script>

<style scoped>
.app-container {
  width: 100vw;
  height: 100vh;
  overflow: hidden;
}
</style>
