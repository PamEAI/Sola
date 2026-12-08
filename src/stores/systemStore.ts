import { defineStore } from 'pinia';
import { ref } from 'vue';
import { systemApi } from '../api/system.js';
import type { SystemStatus } from '../api/system.js';

export const useSystemStore = defineStore('system', () => {
  // State
  const status = ref<SystemStatus | null>(null);
  const models = ref<any[]>([]);
  const loading = ref(false);

  // Actions
  async function fetchStatus() {
    try {
      const result = await systemApi.getStatus();
      status.value = result;
      if (result.models) {
        models.value = result.models;
      }
    } catch {
      // Silent fail for background polling
    }
  }

  async function fetchModels() {
    try {
      // Models will be fetched through models API
      // This is a placeholder for now
    } catch {
      // Silent fail
    }
  }

  return {
    status,
    models,
    loading,
    fetchStatus,
    fetchModels,
  };
});
