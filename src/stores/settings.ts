import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { SystemStatus } from '@/types'

export const useSettingsStore = defineStore('settings', () => {
  // State
  const sidebarCollapsed = ref(false)
  const systemStatus = ref<SystemStatus>({
    llmConnected: false,
    modelLoaded: false,
    modelName: 'qwen3.5:4b',
    device: 'cpu'
  })
  const ollamaConfig = ref({
    host: 'http://localhost:11434',
    model: 'qwen3.5:4b',
    temperature: 1.0,
    topK: 20,
    topP: 0.95
  })

  // Actions
  function toggleSidebar() {
    sidebarCollapsed.value = !sidebarCollapsed.value
  }

  function setSystemStatus(status: SystemStatus) {
    systemStatus.value = status
  }

  function setOllamaConfig(config: Partial<typeof ollamaConfig.value>) {
    ollamaConfig.value = { ...ollamaConfig.value, ...config }
  }

  return {
    sidebarCollapsed,
    systemStatus,
    ollamaConfig,
    toggleSidebar,
    setSystemStatus,
    setOllamaConfig
  }
}, {
  persist: {
    key: 'settings-store',
    paths: ['sidebarCollapsed', 'ollamaConfig']
  }
})
