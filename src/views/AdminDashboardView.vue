<template>
  <div class="admin-dashboard">
    <div class="dashboard-header">
      <h1 class="dashboard-title">Admin 数据看板</h1>
      <p class="dashboard-subtitle">查看所有用户的数据概览与明细</p>
    </div>

    <!-- Overview Cards -->
    <div class="overview-cards">
      <div class="overview-card">
        <div class="card-label">总用户数</div>
        <div class="card-value">{{ overview.users }}</div>
        <div class="card-extra">活跃 {{ overview.activeUsers }}</div>
      </div>
      <div class="overview-card">
        <div class="card-label">文档总数</div>
        <div class="card-value">{{ overview.documents }}</div>
      </div>
      <div class="overview-card">
        <div class="card-label">任务总数</div>
        <div class="card-value">{{ overview.tasks }}</div>
      </div>
      <div class="overview-card">
        <div class="card-label">Agent 会话数</div>
        <div class="card-value">{{ overview.agentSessions }}</div>
      </div>
    </div>

    <!-- Tabs -->
    <el-tabs v-model="activeTab" type="border-card" class="dashboard-tabs">
      <el-tab-pane label="文档" name="documents">
        <div class="table-toolbar">
          <el-input
            v-model="docSearch"
            placeholder="搜索文件名/用户名"
            size="small"
            clearable
            style="width: 220px"
            @keyup.enter="handleDocFilterChange"
            @clear="handleDocFilterChange"
          />
          <el-divider direction="vertical" />
          <el-select
            v-model="docFilters.username"
            placeholder="所属用户"
            size="small"
            clearable
            :teleported="true"
            style="width: 140px"
            @change="handleDocFilterChange"
          >
            <el-option label="全部用户" value="" />
            <el-option
              v-for="u in filterOptions.users"
              :key="u.id"
              :label="u.username"
              :value="u.username"
            />
          </el-select>
          <el-select
            v-model="docFilters.source"
            placeholder="来源"
            size="small"
            clearable
            :teleported="true"
            style="width: 140px"
            @change="handleDocFilterChange"
          >
            <el-option label="全部来源" value="" />
            <el-option
              v-for="s in filterOptions.sources"
              :key="s"
              :label="s"
              :value="s"
            />
          </el-select>
          <el-select
            v-model="docFilters.timeRange"
            placeholder="创建时间"
            size="small"
            clearable
            :teleported="true"
            style="width: 140px"
            @change="handleDocFilterChange"
          >
            <el-option
              v-for="opt in timeRangeOptions"
              :key="opt.value"
              :label="opt.label"
              :value="opt.value"
            />
          </el-select>
          <el-button type="primary" size="small" :icon="Search" @click="handleDocFilterChange">搜索</el-button>
        </div>
        <el-table :data="documents.items" border size="small" v-loading="loadingDocs" style="width: 100%">
          <el-table-column prop="filename" label="文件名" min-width="180" />
          <el-table-column prop="fileType" label="类型" width="90" />
          <el-table-column prop="fileSize" label="大小" width="100">
            <template #default="{ row }">{{ formatSize(row.fileSize) }}</template>
          </el-table-column>
          <el-table-column prop="username" label="所属用户" width="120" />
          <el-table-column prop="source" label="来源" width="120" />
          <el-table-column prop="isParsed" label="已解析" width="80">
            <template #default="{ row }">
              <el-tag :type="row.isParsed ? 'success' : 'info'" size="small">{{ row.isParsed ? '是' : '否' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="createdAt" label="创建时间" width="170">
            <template #default="{ row }">{{ formatDate(row.createdAt) }}</template>
          </el-table-column>
        </el-table>
        <el-pagination
          v-model:current-page="docPage"
          v-model:page-size="docLimit"
          :total="documents.total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          style="margin-top: 12px; justify-content: flex-end"
          @change="loadDocuments"
        />
      </el-tab-pane>

      <el-tab-pane label="任务" name="tasks">
        <div class="table-toolbar">
          <el-input
            v-model="taskSearch"
            placeholder="搜索用户名/文件名"
            size="small"
            clearable
            style="width: 220px"
            @keyup.enter="handleTaskFilterChange"
            @clear="handleTaskFilterChange"
          />
          <el-divider direction="vertical" />
          <el-select
            v-model="taskFilters.username"
            placeholder="所属用户"
            size="small"
            clearable
            :teleported="true"
            style="width: 140px"
            @change="handleTaskFilterChange"
          >
            <el-option label="全部用户" value="" />
            <el-option
              v-for="u in filterOptions.users"
              :key="u.id"
              :label="u.username"
              :value="u.username"
            />
          </el-select>
          <el-select
            v-model="taskFilters.status"
            placeholder="状态"
            size="small"
            clearable
            :teleported="true"
            style="width: 120px"
            @change="handleTaskFilterChange"
          >
            <el-option label="全部状态" value="" />
            <el-option
              v-for="s in filterOptions.taskStatuses"
              :key="s"
              :label="s"
              :value="s"
            />
          </el-select>
          <el-select
            v-model="taskFilters.type"
            placeholder="类型"
            size="small"
            clearable
            :teleported="true"
            style="width: 120px"
            @change="handleTaskFilterChange"
          >
            <el-option label="全部类型" value="" />
            <el-option
              v-for="t in filterOptions.taskTypes"
              :key="t"
              :label="t"
              :value="t"
            />
          </el-select>
          <el-select
            v-model="taskFilters.timeRange"
            placeholder="创建时间"
            size="small"
            clearable
            :teleported="true"
            style="width: 140px"
            @change="handleTaskFilterChange"
          >
            <el-option
              v-for="opt in timeRangeOptions"
              :key="opt.value"
              :label="opt.label"
              :value="opt.value"
            />
          </el-select>
          <el-button type="primary" size="small" :icon="Search" @click="handleTaskFilterChange">搜索</el-button>
        </div>
        <el-table :data="tasks.items" border size="small" v-loading="loadingTasks" style="width: 100%">
          <el-table-column prop="type" label="类型" width="100" />
          <el-table-column prop="status" label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="statusType(row.status)" size="small">{{ row.status }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="progress" label="进度" width="120">
            <template #default="{ row }">
              <el-progress :percentage="row.progress" :show-text="true" />
            </template>
          </el-table-column>
          <el-table-column prop="username" label="所属用户" width="120" />
          <el-table-column prop="documentName" label="关联文档" min-width="160" />
          <el-table-column prop="modelUsed" label="使用模型" width="120" />
          <el-table-column prop="createdAt" label="创建时间" width="170">
            <template #default="{ row }">{{ formatDate(row.createdAt) }}</template>
          </el-table-column>
        </el-table>
        <el-pagination
          v-model:current-page="taskPage"
          v-model:page-size="taskLimit"
          :total="tasks.total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          style="margin-top: 12px; justify-content: flex-end"
          @change="loadTasks"
        />
      </el-tab-pane>

      <el-tab-pane label="Agent 会话" name="sessions">
        <div class="table-toolbar">
          <el-input
            v-model="sessionSearch"
            placeholder="搜索会话标题/用户名"
            size="small"
            clearable
            style="width: 220px"
            @keyup.enter="handleSessionFilterChange"
            @clear="handleSessionFilterChange"
          />
          <el-divider direction="vertical" />
          <el-select
            v-model="sessionFilters.username"
            placeholder="所属用户"
            size="small"
            clearable
            :teleported="true"
            style="width: 140px"
            @change="handleSessionFilterChange"
          >
            <el-option label="全部用户" value="" />
            <el-option
              v-for="u in filterOptions.users"
              :key="u.id"
              :label="u.username"
              :value="u.username"
            />
          </el-select>
          <el-select
            v-model="sessionFilters.timeRange"
            placeholder="创建时间"
            size="small"
            clearable
            :teleported="true"
            style="width: 140px"
            @change="handleSessionFilterChange"
          >
            <el-option
              v-for="opt in timeRangeOptions"
              :key="opt.value"
              :label="opt.label"
              :value="opt.value"
            />
          </el-select>
          <el-button type="primary" size="small" :icon="Search" @click="handleSessionFilterChange">搜索</el-button>
        </div>
        <el-table :data="sessions.items" border size="small" v-loading="loadingSessions" style="width: 100%">
          <el-table-column prop="title" label="会话标题" min-width="200" />
          <el-table-column prop="username" label="所属用户" width="120" />
          <el-table-column prop="messageCount" label="消息数" width="90" />
          <el-table-column prop="updatedAt" label="更新时间" width="170">
            <template #default="{ row }">{{ formatDate(row.updatedAt) }}</template>
          </el-table-column>
          <el-table-column prop="createdAt" label="创建时间" width="170">
            <template #default="{ row }">{{ formatDate(row.createdAt) }}</template>
          </el-table-column>
        </el-table>
        <el-pagination
          v-model:current-page="sessionPage"
          v-model:page-size="sessionLimit"
          :total="sessions.total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          style="margin-top: 12px; justify-content: flex-end"
          @change="loadSessions"
        />
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue';
import { Search } from '@element-plus/icons-vue';
import { adminApi } from '@/api/admin';
import { ElMessage } from 'element-plus';
import type { AdminFilterOptions } from '@/api/admin';

const activeTab = ref('documents');
const overview = ref({ users: 0, activeUsers: 0, documents: 0, tasks: 0, agentSessions: 0 });

const docSearch = ref('');
const docPage = ref(1);
const docLimit = ref(20);
const documents = ref({ items: [], total: 0, page: 1, limit: 20 });
const loadingDocs = ref(false);

const taskSearch = ref('');
const taskPage = ref(1);
const taskLimit = ref(20);
const tasks = ref({ items: [], total: 0, page: 1, limit: 20 });
const loadingTasks = ref(false);

const sessionSearch = ref('');
const sessionPage = ref(1);
const sessionLimit = ref(20);
const sessions = ref({ items: [], total: 0, page: 1, limit: 20 });
const loadingSessions = ref(false);

const filterOptions = ref<AdminFilterOptions>({
  users: [],
  sources: [],
  fileTypes: [],
  taskStatuses: [],
  taskTypes: [],
});

const docFilters = ref({
  username: '',
  source: '',
  timeRange: '',
});

const taskFilters = ref({
  username: '',
  status: '',
  type: '',
  timeRange: '',
});

const sessionFilters = ref({
  username: '',
  timeRange: '',
});

const timeRangeOptions = [
  { label: '全部时间', value: '' },
  { label: '今天', value: 'today' },
  { label: '最近7天', value: '7d' },
  { label: '最近30天', value: '30d' },
];

function getTimeRangeDates(value: string): { createdAfter?: string; createdBefore?: string } {
  if (!value) return {};
  const now = new Date();
  if (value === 'today') {
    const start = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(), 0, 0, 0, 0));
    return { createdAfter: start.toISOString(), createdBefore: now.toISOString() };
  }
  const days = value === '7d' ? 7 : value === '30d' ? 30 : 0;
  if (!days) return {};
  const start = new Date(now.getTime() - days * 24 * 60 * 60 * 1000);
  return { createdAfter: start.toISOString(), createdBefore: now.toISOString() };
}

async function loadFilterOptions() {
  try {
    filterOptions.value = await adminApi.getFilterOptions();
  } catch (e: any) {
    ElMessage.error(e.message || '加载筛选项失败');
  }
}

async function loadOverview() {
  try {
    overview.value = await adminApi.getOverview();
  } catch (e: any) {
    ElMessage.error(e.message || '加载概览失败');
  }
}

function buildDocParams() {
  const params: any = {
    search: docSearch.value || undefined,
    page: docPage.value,
    limit: docLimit.value,
  };
  if (docFilters.value.username) params.username = docFilters.value.username;
  if (docFilters.value.source) params.source = docFilters.value.source;
  const dates = getTimeRangeDates(docFilters.value.timeRange);
  if (dates.createdAfter) params.createdAfter = dates.createdAfter;
  if (dates.createdBefore) params.createdBefore = dates.createdBefore;
  return params;
}

async function loadDocuments() {
  loadingDocs.value = true;
  try {
    documents.value = await adminApi.listDocuments(buildDocParams());
  } catch (e: any) {
    ElMessage.error(e.message || '加载文档失败');
  } finally {
    loadingDocs.value = false;
  }
}

function handleDocFilterChange() {
  docPage.value = 1;
  loadDocuments();
}

function buildTaskParams() {
  const params: any = {
    search: taskSearch.value || undefined,
    page: taskPage.value,
    limit: taskLimit.value,
  };
  if (taskFilters.value.username) params.username = taskFilters.value.username;
  if (taskFilters.value.status) params.status = taskFilters.value.status;
  if (taskFilters.value.type) params.type = taskFilters.value.type;
  const dates = getTimeRangeDates(taskFilters.value.timeRange);
  if (dates.createdAfter) params.createdAfter = dates.createdAfter;
  if (dates.createdBefore) params.createdBefore = dates.createdBefore;
  return params;
}

async function loadTasks() {
  loadingTasks.value = true;
  try {
    tasks.value = await adminApi.listTasks(buildTaskParams());
  } catch (e: any) {
    ElMessage.error(e.message || '加载任务失败');
  } finally {
    loadingTasks.value = false;
  }
}

function handleTaskFilterChange() {
  taskPage.value = 1;
  loadTasks();
}

function buildSessionParams() {
  const params: any = {
    search: sessionSearch.value || undefined,
    page: sessionPage.value,
    limit: sessionLimit.value,
  };
  if (sessionFilters.value.username) params.username = sessionFilters.value.username;
  const dates = getTimeRangeDates(sessionFilters.value.timeRange);
  if (dates.createdAfter) params.createdAfter = dates.createdAfter;
  if (dates.createdBefore) params.createdBefore = dates.createdBefore;
  return params;
}

async function loadSessions() {
  loadingSessions.value = true;
  try {
    sessions.value = await adminApi.listAgentSessions(buildSessionParams());
  } catch (e: any) {
    ElMessage.error(e.message || '加载会话失败');
  } finally {
    loadingSessions.value = false;
  }
}

function handleSessionFilterChange() {
  sessionPage.value = 1;
  loadSessions();
}

function formatDate(value: string) {
  if (!value) return '-';
  const d = new Date(value);
  return d.toLocaleString('zh-CN', { hour12: false });
}

function formatSize(bytes: number) {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
}

function statusType(status: string) {
  switch (status) {
    case 'completed': return 'success';
    case 'running': return 'primary';
    case 'failed': return 'danger';
    case 'cancelled': return 'warning';
    default: return 'info';
  }
}

onMounted(() => {
  loadFilterOptions();
  loadOverview();
  loadDocuments();
  loadTasks();
  loadSessions();
});
</script>

<style scoped>
.admin-dashboard {
  padding: 24px;
  height: 100%;
  overflow-y: auto;
  background: #f3f4f6;
}

.dashboard-header {
  margin-bottom: 20px;
}

.dashboard-title {
  font-size: 24px;
  font-weight: 600;
  margin: 0;
  color: #111827;
}

.dashboard-subtitle {
  margin: 6px 0 0;
  color: #6b7280;
  font-size: 14px;
}

.overview-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 16px;
  margin-bottom: 24px;
}

.overview-card {
  background: var(--bg-1);
  border-radius: var(--r-md);
  padding: 16px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
}

.card-label {
  font-size: 14px;
  color: #6b7280;
  margin-bottom: 8px;
}

.card-value {
  font-size: 28px;
  font-weight: 700;
  color: #111827;
}

.card-extra {
  font-size: 12px;
  color: var(--green);
  margin-top: 4px;
}

.table-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}

.dashboard-tabs :deep(.el-tabs__content) {
  background: var(--bg-1);
  padding: 16px;
  border-radius: 0 0 8px 8px;
}
</style>
