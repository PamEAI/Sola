<template>
  <div class="settings-view">
    <!-- Header -->
    <div class="settings-header">
      <span class="header-title">模型配置</span>
      <div class="header-actions">
        <span v-if="lastError" class="error-hint">{{ lastError }}</span>
        <div
          class="refresh-btn"
          :class="{ loading: loading }"
          @click="loadData"
          title="刷新状态"
        >
          <el-icon :size="16"><Refresh /></el-icon>
        </div>
      </div>
    </div>

    <!-- Content -->
    <div class="settings-content">
      <!-- Left Column -->
      <div class="left-col">
        <!-- Service Card -->
        <div class="service-card">
          <div class="card-header">
            <span class="status-dot" :class="{ online: llmConnected }"></span>
            <span class="service-name">LLM 服务配置</span>
          </div>
          <div class="card-details">
            <div class="detail-item">
              服务地址:
              <el-input
                v-model="ollamaHostInput"
                size="small"
                style="width: 260px; margin-left: 8px;"
                placeholder="http://ollama:11434"
              />
            </div>
            <div class="detail-item">
              默认对话模型:
              <el-select
                v-model="settingsStore.ollamaConfig.model"
                size="small"
                style="width: 160px; margin-left: 8px;"
                filterable
                @change="onDefaultModelChange"
              >
                <el-option
                  v-for="m in chatModels"
                  :key="m.name"
                  :label="m.name"
                  :value="m.name"
                />
              </el-select>
            </div>
          </div>
          <div class="card-actions">
            <el-button type="primary" size="small" :loading="savingService" @click="saveServiceConfig">
              保存配置
            </el-button>
          </div>
        </div>

        <!-- Model Route Config Card -->
        <div class="route-config-card">
          <div class="card-section-title">
            模型路由配置
            <el-button
              type="primary"
              size="small"
              :loading="savingRoutes"
              @click="saveRoutes"
              style="margin-left: auto;"
            >
              保存配置
            </el-button>
          </div>
          <el-table :data="routeConfigs" border size="small" style="width: 100%; margin-top: 12px;">
            <el-table-column prop="taskType" label="工具类型" width="120">
              <template #default="{ row }">
                {{ taskTypeLabel(row.taskType) }}
              </template>
            </el-table-column>
            <el-table-column prop="primaryModel" label="主模型" width="180">
              <template #default="{ row }">
                <el-select v-model="row.primaryModel" size="small" filterable style="width: 100%;">
                  <el-option
                    v-for="m in availableModels"
                    :key="m.name"
                    :label="m.name"
                    :value="m.name"
                  />
                </el-select>
              </template>
            </el-table-column>
            <el-table-column prop="fallbackModel" label="备模型" width="180">
              <template #default="{ row }">
                <el-select v-model="row.fallbackModel" size="small" filterable clearable style="width: 100%;">
                  <el-option
                    v-for="m in availableModels"
                    :key="m.name"
                    :label="m.name"
                    :value="m.name"
                  />
                </el-select>
              </template>
            </el-table-column>
            <el-table-column prop="temperature" label="温度" width="100">
              <template #default="{ row }">
                <el-input-number v-model="row.temperature" size="small" :min="0" :max="2" :step="0.1" style="width: 80px;" />
              </template>
            </el-table-column>
          </el-table>
          <div class="route-hint">
            <el-icon :size="14" color="var(--orange)"><Warning /></el-icon>
            <span>提示：OpenAI 兼容端点不支持请求级上下文配置，大上下文模型需提前通过 Ollama Modelfile 设置。</span>
          </div>
        </div>
      </div>

      <!-- Right Column -->
      <div class="right-col">
        <!-- Available Models Card -->
        <div class="models-card">
          <div class="card-section-title">
            可用模型池
            <el-button type="primary" size="small" @click="showModelDialog = true" style="margin-left: auto;">
              添加模型
            </el-button>
          </div>
          <div class="model-list">
            <div v-for="model in availableModels" :key="model.id" class="model-item">
              <div class="model-icon">
                <el-icon :size="20" color="var(--teal)"><Cpu /></el-icon>
              </div>
              <div class="model-info">
                <div class="model-name">{{ model.name }}</div>
                <div class="model-desc">{{ model.baseUrl }}</div>
              </div>
              <div class="model-status" :class="modelStatusClass(model.id)">
                <el-icon v-if="modelStatus[model.id] === true" :size="14" color="var(--green)"><Check /></el-icon>
                <el-icon v-else-if="modelStatus[model.id] === false" :size="14" color="var(--red)"><Close /></el-icon>
                <el-icon v-else-if="modelStatus[model.id] === undefined && modelStatusLoading" :size="14" class="is-loading"><Loading /></el-icon>
                <span v-else class="status-dot-small unknown"></span>
              </div>
              <div class="model-actions">
                <el-button link size="small" :loading="testingId === model.id" @click="testModelById(model.id)">测试</el-button>
                <el-button link size="small" @click="editModel(model)">编辑</el-button>
                <el-button link size="small" type="danger" @click="deleteModel(model.id)">删除</el-button>
              </div>
            </div>
            <el-empty v-if="availableModels.length === 0" description="暂无可用模型，请添加" :image-size="60" />
          </div>
        </div>
      </div>
    </div>

    <!-- Add/Edit Model Dialog -->
    <el-dialog
      v-model="showModelDialog"
      :title="editingModel ? '编辑模型' : '添加模型'"
      width="500px"
      @closed="resetModelForm"
    >
      <el-form :model="modelForm" label-width="100px">
        <el-form-item label="模型名称" required>
          <el-input v-model="modelForm.name" placeholder="qwen3.5:9b" />
        </el-form-item>
        <el-form-item label="服务地址" required>
          <el-input v-model="modelForm.baseUrl" placeholder="http://localhost:11434/v1" />
        </el-form-item>
        <el-form-item label="API Key">
          <el-input v-model="modelForm.apiKey" type="password" show-password placeholder="留空保持不变；输入新值则更新" />
          <div v-if="editingModel?.apiKeyMasked" class="api-key-hint">
            当前密钥：{{ editingModel.apiKeyMasked }}
          </div>
        </el-form-item>
        <el-form-item label="自定义请求头">
          <el-input
            v-model="modelForm.extraHeaders"
            type="textarea"
            :rows="3"
            placeholder='JSON 格式，如 {"TSAK-Authorization": "应用密钥"}'
          />
          <div class="api-key-hint">留空表示无额外请求头；编辑时留空保持不变</div>
        </el-form-item>
        <el-form-item label="连通性">
          <el-tag v-if="testResult === true" type="success">连通</el-tag>
          <el-tag v-else-if="testResult === false" type="danger">不通</el-tag>
          <el-tag v-else type="info">未测试</el-tag>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showModelDialog = false">取消</el-button>
        <el-button :loading="testing" @click="testModelConnection">测试连通性</el-button>
        <el-button type="primary" :loading="savingModel" :disabled="testResult !== true" @click="saveModel">
          保存
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { Cpu, Refresh, Warning, Check, Close, Loading } from '@element-plus/icons-vue';
import { useSystemStore } from '../stores/systemStore.js';
import { useSettingsStore } from '../stores/settings.js';
import { systemApi } from '../api/system.js';
import { modelsApi, type ModelRouteConfig, type AvailableModel } from '../api/models.js';
import { ElMessage, ElMessageBox } from 'element-plus';

const systemStore = useSystemStore();
const settingsStore = useSettingsStore();

const config = ref({
  ollamaHost: 'http://localhost:11434',
  ollamaModel: 'qwen3.5:4b',
});

const loading = ref(false);
const lastError = ref('');
const savingRoutes = ref(false);
const savingService = ref(false);
const ollamaHostInput = ref('http://localhost:11434');
const routeConfigs = ref<ModelRouteConfig[]>([]);
const availableModels = ref<AvailableModel[]>([]);

const showModelDialog = ref(false);
const editingModel = ref<AvailableModel | null>(null);
const savingModel = ref(false);
const testing = ref(false);
const testResult = ref<boolean | null>(null);
const modelStatus = ref<Record<string, boolean | null>>({});
const modelForm = ref({
  name: '',
  baseUrl: 'http://localhost:11434/v1',
  apiKey: '',
  extraHeaders: '',
});

const llmConnected = computed(() => {
  return systemStore.status?.llm?.connected
    ?? settingsStore.systemStatus.llmConnected
    ?? false;
});

const chatModels = computed(() => availableModels.value);
const modelStatusLoading = ref(false);
const testingId = ref<string | null>(null);

function modelStatusClass(modelId: string) {
  const status = modelStatus.value[modelId];
  if (status === true) return 'online';
  if (status === false) return 'offline';
  return 'unknown';
}

async function testAllModels() {
  if (availableModels.value.length === 0) return;
  modelStatusLoading.value = true;
  try {
    await Promise.all(
      availableModels.value.map(async (model) => {
        try {
          const result = await modelsApi.testConnectionById(model.id);
          modelStatus.value[model.id] = result.ok === true;
        } catch {
          modelStatus.value[model.id] = false;
        }
      })
    );
  } finally {
    modelStatusLoading.value = false;
  }
}

async function testModelById(id: string) {
  testingId.value = id;
  try {
    const result = await modelsApi.testConnectionById(id);
    modelStatus.value[id] = result.ok === true;
    if (modelStatus.value[id]) {
      ElMessage.success('连通性测试通过');
    } else {
      ElMessage.error('连通性测试失败，请检查地址和 API Key');
    }
  } catch (error: any) {
    modelStatus.value[id] = false;
    ElMessage.error('测试失败: ' + (error.message || '无法连接'));
  } finally {
    testingId.value = null;
  }
}

const taskTypeMap = ref<Record<string, string>>({
  chat: '通用对话',
  parse: '文档解析',
  image_ocr: '图片OCR',
  image_understanding: '图片理解',
  extract: '信息提取',
  summarize: '摘要生成',
  code: '代码生成',
});

function taskTypeLabel(type: string): string {
  return taskTypeMap.value[type] || type;
}

function fetchWithTimeout<T>(promise: Promise<T>, ms: number, label: string): Promise<T> {
  return Promise.race([
    promise,
    new Promise<T>((_, reject) =>
      setTimeout(() => reject(new Error(`${label} 请求超时`)), ms)
    ),
  ]);
}

async function loadData() {
  if (loading.value) return;
  loading.value = true;
  lastError.value = '';

  try {
    const [statusResult, serverConfig] = await Promise.all([
      fetchWithTimeout(systemApi.getStatus(), 8000, '服务状态'),
      fetchWithTimeout(systemApi.getConfig(), 8000, '系统配置').catch(() => null),
    ]);
    systemStore.status = statusResult;

    // 优先使用服务端持久化的默认对话模型和 LLM 地址
    if (serverConfig?.defaultChatModel) {
      settingsStore.setOllamaConfig({
        host: serverConfig.ollamaHost || settingsStore.ollamaConfig.host,
        model: serverConfig.defaultChatModel,
      });
    }
    ollamaHostInput.value = serverConfig?.ollamaHost
      || statusResult.llm?.host
      || settingsStore.ollamaConfig.host
      || 'http://localhost:11434';
    // 如果当前默认对话模型在模型池中有自己的 baseUrl，优先同步该地址
    syncHostFromSelectedModel();
    settingsStore.setSystemStatus({
      llmConnected: statusResult.llm?.connected ?? false,
      modelLoaded: (statusResult.models?.length ?? 0) > 0,
      modelName: statusResult.models?.[0]?.name ?? '未加载',
      device: 'cpu',
    });
  } catch (error: any) {
    console.error('Status fetch failed:', error);
    lastError.value = error.message || '服务状态获取失败';
    ElMessage.warning(lastError.value);
  } finally {
    loading.value = false;
  }
}

function onDefaultModelChange(modelName: string) {
  const model = availableModels.value.find((m) => m.name === modelName);
  if (model?.baseUrl) {
    ollamaHostInput.value = model.baseUrl;
  }
}

function syncHostFromSelectedModel() {
  const model = availableModels.value.find((m) => m.name === settingsStore.ollamaConfig.model);
  if (model?.baseUrl) {
    ollamaHostInput.value = model.baseUrl;
  }
}

async function saveServiceConfig() {
  savingService.value = true;
  try {
    await systemApi.updateConfig({
      ollama_host: ollamaHostInput.value.trim(),
      default_chat_model: settingsStore.ollamaConfig.model,
    });
    settingsStore.setOllamaConfig({
      host: ollamaHostInput.value.trim(),
      model: settingsStore.ollamaConfig.model,
    });
    ElMessage.success('LLM 服务配置已保存');
    loadData();
  } catch (error: any) {
    console.error('Failed to save service config:', error);
    ElMessage.error('保存失败: ' + (error.message || '未知错误'));
  } finally {
    savingService.value = false;
  }
}

async function loadRoutes() {
  try {
    const [routes, models] = await Promise.all([
      modelsApi.getRoutes().catch(() => []),
      modelsApi.getAvailable().catch(() => []),
    ]);
    availableModels.value = models || [];
    testAllModels();

    // 动态收集后端返回的所有任务类型，把未在显示 Map 中的加入
    if (routes && routes.length > 0) {
      routes.forEach((r: ModelRouteConfig) => {
        if (r.taskType && !taskTypeMap.value[r.taskType]) {
          taskTypeMap.value[r.taskType] = r.taskType;
        }
      });
      routeConfigs.value = routes;
    } else {
      // 如果后端没有路由配置，初始化默认工具类型列表
      routeConfigs.value = Object.keys(taskTypeMap.value).map((taskType) => ({
        taskType,
        primaryModel: '',
        fallbackModel: '',
        temperature: 0.7,
      }));
    }
  } catch (error: any) {
    console.error('Failed to load routes:', error);
    ElMessage.error('模型路由配置加载失败');
  }
}

async function saveRoutes() {
  savingRoutes.value = true;
  try {
    await modelsApi.updateRoutes(routeConfigs.value);
    ElMessage.success('模型路由配置已保存');
  } catch (error: any) {
    console.error('Failed to save routes:', error);
    ElMessage.error('保存失败: ' + (error.message || '未知错误'));
  } finally {
    savingRoutes.value = false;
  }
}

function editModel(model: AvailableModel) {
  editingModel.value = model;
  modelForm.value = {
    name: model.name,
    baseUrl: model.baseUrl,
    apiKey: '',  // 不清空旧密钥，留空表示不修改
    extraHeaders: model.extraHeaders ? JSON.stringify(model.extraHeaders, null, 2) : '',
  };
  testResult.value = true;
  showModelDialog.value = true;
}

function resetModelForm() {
  editingModel.value = null;
  modelForm.value = { name: '', baseUrl: 'http://localhost:11434/v1', apiKey: '', extraHeaders: '' };
  testResult.value = null;
}

function parseExtraHeaders(raw: string): Record<string, string> | null | undefined {
  const trimmed = raw.trim();
  if (!trimmed) return undefined;
  try {
    const parsed = JSON.parse(trimmed);
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return parsed as Record<string, string>;
    }
    throw new Error('自定义请求头必须是 JSON 对象');
  } catch (e: any) {
    throw new Error('自定义请求头 JSON 格式错误：' + (e.message || e));
  }
}

async function testModelConnection() {
  testing.value = true;
  try {
    const extraHeaders = parseExtraHeaders(modelForm.value.extraHeaders);
    const result = await modelsApi.testConnection(
      modelForm.value.baseUrl,
      modelForm.value.apiKey,
      modelForm.value.name,
      extraHeaders,
    );
    testResult.value = result.ok === true;
    if (testResult.value) {
      ElMessage.success('连通性测试通过');
    } else {
      ElMessage.error('连通性测试失败，请检查地址、API Key 和自定义请求头');
    }
  } catch (error: any) {
    testResult.value = false;
    ElMessage.error('测试失败: ' + (error.message || '无法连接'));
  } finally {
    testing.value = false;
  }
}

async function saveModel() {
  if (!modelForm.value.name || !modelForm.value.baseUrl) {
    ElMessage.warning('请填写完整信息');
    return;
  }

  let extraHeaders: Record<string, string> | null | undefined;
  try {
    extraHeaders = parseExtraHeaders(modelForm.value.extraHeaders);
  } catch (e: any) {
    ElMessage.error(e.message || '自定义请求头格式错误');
    return;
  }

  savingModel.value = true;
  try {
    if (editingModel.value) {
      const payload: any = {
        name: modelForm.value.name,
        baseUrl: modelForm.value.baseUrl,
      };
      if (modelForm.value.apiKey.trim()) {
        payload.apiKey = modelForm.value.apiKey;
      }
      if (extraHeaders !== undefined) {
        payload.extraHeaders = extraHeaders;
      }
      await modelsApi.updateAvailable(editingModel.value.id, payload);
    } else {
      await modelsApi.createAvailable({
        name: modelForm.value.name,
        baseUrl: modelForm.value.baseUrl,
        apiKey: modelForm.value.apiKey,
        extraHeaders: extraHeaders || undefined,
        isActive: true,
      });
    }
    ElMessage.success('模型已保存');
    showModelDialog.value = false;
    await loadRoutes();
    await testAllModels();
  } catch (error: any) {
    console.error('Failed to save model:', error);
    ElMessage.error('保存失败: ' + (error.message || '未知错误'));
  } finally {
    savingModel.value = false;
  }
}

async function deleteModel(id: string) {
  try {
    await ElMessageBox.confirm('确定删除该模型配置吗？', '确认删除', { type: 'warning' });
    await modelsApi.deleteAvailable(id);
    ElMessage.success('已删除');
    await loadRoutes();
  } catch {
    // Cancelled
  }
}

onMounted(async () => {
  await Promise.all([loadData(), loadRoutes()]);
  syncHostFromSelectedModel();
});
</script>

<style scoped>
.settings-view {
  display: flex;
  flex-direction: column;
  height: 100%;
  overflow-y: auto;
}

.settings-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 56px;
  background: var(--bg-1);
  padding: 0 24px;
  border-bottom: 1px solid var(--gray-200);
  flex-shrink: 0;
}

.header-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--t1);
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.error-hint {
  font-size: 12px;
  color: var(--red);
}

.refresh-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: var(--r-md);
  background: var(--bg-3);
  color: var(--t3);
  cursor: pointer;
  transition: all 0.2s;
}

.refresh-btn:hover {
  background: var(--border-0);
  color: var(--t2);
}

.refresh-btn.loading :deep(.el-icon) {
  animation: spin 1s linear infinite;
}

.settings-content {
  display: flex;
  gap: 16px;
  padding: 24px;
  flex: 1;
}

.left-col {
  flex: 2;
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}

.right-col {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}

/* Service Card */
.service-card {
  background: var(--bg-1);
  border-radius: var(--r-lg);
  box-shadow: var(--shadow);
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.card-header {
  display: flex;
  align-items: center;
  gap: 12px;
}

.status-dot {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: var(--t4);
  flex-shrink: 0;
}

.status-dot.online {
  background: var(--green);
}

.service-name {
  font-size: 16px;
  font-weight: 600;
  color: var(--t1);
  flex: 1;
}

.status-badge {
  display: inline-flex;
  align-items: center;
  height: 24px;
  padding: 0 10px;
  border-radius: var(--r-lg);
  font-size: 12px;
  flex-shrink: 0;
}

.status-badge.online {
  color: var(--green-dim);
  background: #e6f7f5;
}

.status-badge.offline {
  color: var(--red);
  background: var(--error-bg);
}

.card-details {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.card-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
}

.detail-item {
  font-size: 13px;
  color: var(--t3);
}

.service-link {
  color: var(--teal);
  text-decoration: none;
  margin-left: 4px;
}

.service-link:hover {
  text-decoration: underline;
}

/* Route Config Card */
.route-config-card {
  background: var(--bg-1);
  border-radius: var(--r-lg);
  box-shadow: var(--shadow);
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.card-section-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--t1);
  display: flex;
  align-items: center;
}

.route-hint {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 8px;
  padding: 10px 12px;
  background: var(--warning-bg);
  border-radius: var(--r-md);
  font-size: 12px;
  color: var(--orange);
  line-height: 1.5;
}

/* Models Card */
.models-card {
  background: var(--bg-1);
  border-radius: var(--r-lg);
  box-shadow: var(--shadow);
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.model-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.model-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 14px;
  border-radius: var(--r-md);
  background: var(--bg-2);
}

.model-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: var(--r-md);
  background: #e6f7f5;
  flex-shrink: 0;
}

.model-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  min-width: 0;
}

.model-name {
  font-size: 14px;
  color: var(--t1);
  font-weight: 500;
}

.model-desc {
  font-size: 12px;
  color: var(--t3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.model-actions {
  display: flex;
  gap: 4px;
  flex-shrink: 0;
}

.model-status {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  flex-shrink: 0;
}

.model-status .is-loading {
  animation: spin 1s linear infinite;
}

.status-dot-small {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--t4);
}

.status-dot-small.unknown {
  background: var(--t4);
}

/* Animations */
@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.api-key-hint {
  font-size: 12px;
  color: var(--t4);
  margin-top: 4px;
}

/* Responsive */
@media (max-width: 1200px) {
  .settings-content {
    flex-direction: column;
  }
}
</style>
