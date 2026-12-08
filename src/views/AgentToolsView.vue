<template>
  <div class="agent-tools-view">
    <div class="page-header">
      <div>
        <h2>Agent 工具管理</h2>
        <p class="subtitle">模板化、自然语言创建、Skill 化描述</p>
      </div>
      <div class="header-actions">
        <el-button @click="showImportDialog = true">导入工具</el-button>
        <el-button type="primary" @click="openCreateDialog">新增工具</el-button>
      </div>
    </div>

    <!-- 自然语言创建入口 -->
    <div class="nl2tool-bar">
      <el-input
        v-model="nl2toolQuery"
        placeholder="告诉我你想要什么工具，例如：‘帮我审查合同里的违约风险’"
        clearable
        @keyup.enter="runNl2Tool"
      >
        <template #append>
          <el-button type="primary" @click="runNl2Tool" :loading="nl2toolLoading">
            生成工具
          </el-button>
        </template>
      </el-input>
    </div>

    <!-- 筛选栏 -->
    <div class="filter-bar">
      <el-input
        v-model="searchQuery"
        placeholder="搜索工具名称/描述"
        clearable
        style="width: 260px"
      />
      <el-select v-model="filterDomain" placeholder="按领域筛选" clearable style="width: 160px">
        <el-option v-for="d in domains" :key="d" :label="d" :value="d" />
      </el-select>
      <el-select v-model="filterScope" placeholder="按作用域筛选" clearable style="width: 150px">
        <el-option label="通用工具" value="general" />
        <el-option label="本体专属" value="ontology" />
      </el-select>
      <el-select v-model="viewMode" style="width: 120px">
        <el-option label="卡片视图" value="card" />
        <el-option label="列表视图" value="list" />
      </el-select>
      <el-button @click="loadTools">刷新</el-button>
    </div>

    <!-- 卡片视图 -->
    <div v-if="viewMode === 'card'" class="tool-cards">
      <el-card
        v-for="tool in paginatedTools"
        :key="tool.tool_id"
        class="tool-card"
        shadow="hover"
        :style="{ borderTop: `3px solid ${tool.color || 'var(--teal)'}` }"
      >
        <div class="tool-card-header">
          <DynamicIcon :name="tool.icon" :size="24" :color="tool.color || 'var(--teal)'" />
          <div class="tool-card-title">
            <h4>{{ tool.name }}</h4>
            <el-tag v-if="tool.is_builtin" type="warning" size="small">内置</el-tag>
            <el-tag v-else type="info" size="small">自定义</el-tag>
            <el-tag v-if="tool.scope === 'ontology'" type="success" size="small">本体专属</el-tag>
          </div>
        </div>
        <p class="tool-card-desc">{{ tool.description }}</p>
        <div class="tool-card-meta">
          <span><el-icon><DynamicIcon name="Star" /></el-icon> {{ tool.priority }}</span>
          <span><el-icon><DynamicIcon name="Pointer" /></el-icon> {{ tool.usage_count || 0 }} 次调用</span>
          <span>{{ tool.domain || '通用' }}</span>
          <span v-if="tool.scope === 'ontology' && tool.bound_ontology" :title="tool.bound_ontology">
            归属: {{ nsTail(tool.bound_ontology) }}
          </span>
        </div>
        <div class="tool-card-actions">
          <el-button link type="primary" @click="openEditDialog(tool)">编辑</el-button>
          <el-button link :disabled="!tool.is_clonable" @click="openCloneDialog(tool)">克隆</el-button>
          <el-button link type="success" @click="openSandbox(tool)">测试</el-button>
          <el-dropdown>
            <el-button link>更多<el-icon><ArrowDown /></el-icon></el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item @click="exportTool(tool, 'json')">导出 JSON</el-dropdown-item>
                <el-dropdown-item @click="exportTool(tool, 'markdown')">导出 Markdown</el-dropdown-item>
                <el-dropdown-item divided :disabled="tool.is_builtin" @click="handleDelete(tool)">
                  <span style="color: var(--el-color-danger)">删除</span>
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </el-card>
    </div>

    <!-- 列表视图 -->
    <el-table v-else :data="paginatedTools" v-loading="loading" border>
      <el-table-column prop="tool_id" label="工具编码" width="160" />
      <el-table-column prop="name" label="工具名称" width="140" />
      <el-table-column prop="domain" label="领域" width="100" />
      <el-table-column label="作用域" width="100">
        <template #default="{ row }">
          <el-tag v-if="row.scope === 'ontology'" type="success" size="small">本体专属</el-tag>
          <el-tag v-else type="info" size="small">通用</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="description" label="描述" show-overflow-tooltip />
      <el-table-column prop="implementation_type" label="实现类型" width="110" />
      <el-table-column prop="status" label="状态" width="90">
        <template #default="{ row }">
          <el-tag :type="row.status === 'active' ? 'success' : 'info'">
            {{ row.status === 'active' ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="priority" label="优先级" width="80" />
      <el-table-column prop="usage_count" label="调用次数" width="90" />
      <el-table-column label="操作" width="220" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openEditDialog(row)">编辑</el-button>
          <el-button link :disabled="!row.is_clonable" @click="openCloneDialog(row)">克隆</el-button>
          <el-button link type="success" @click="openSandbox(row)">测试</el-button>
          <el-button link type="danger" :disabled="row.is_builtin" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 新增/编辑对话框 -->
    <el-dialog v-model="dialogVisible" :title="isEdit ? '编辑工具' : '新增工具'" width="760px" destroy-on-close>
      <el-steps v-if="!isEdit" :active="step" finish-status="success" simple style="margin-bottom: 20px">
        <el-step title="选择模板" />
        <el-step title="填写配置" />
        <el-step title="确认保存" />
      </el-steps>

      <!-- 步骤1：模板选择 -->
      <div v-if="!isEdit && step === 0" class="template-gallery">
        <el-row :gutter="16">
          <el-col :span="8" v-for="t in templates" :key="t.template_id">
            <el-card class="template-card" shadow="hover" @click="selectTemplate(t)">
              <DynamicIcon :name="t.icon" :size="28" :color="t.color || 'var(--teal)'" />
              <h4>{{ t.name }}</h4>
              <p>{{ t.description }}</p>
              <el-tag size="small">{{ t.category }}</el-tag>
            </el-card>
          </el-col>
          <el-col :span="8">
            <el-card class="template-card template-empty" shadow="hover" @click="step = 1">
              <DynamicIcon name="Plus" :size="28" />
              <h4>从空白开始</h4>
              <p>不依赖模板，完全自定义</p>
            </el-card>
          </el-col>
        </el-row>
      </div>

      <!-- 步骤2：表单 -->
      <ToolForm
        v-else
        v-model="form"
        :is-edit="isEdit"
        :available-task-types="availableTaskTypes"
        ref="toolFormRef"
      />

      <template #footer>
        <el-button v-if="!isEdit && step > 0" @click="step--">上一步</el-button>
        <el-button v-if="!isEdit && step === 0" @click="dialogVisible = false">取消</el-button>
        <el-button v-if="!isEdit && step === 0" type="primary" @click="step = 1">从空白开始</el-button>
        <el-button v-if="!isEdit && step === 1" @click="dialogVisible = false">取消</el-button>
        <el-button v-if="step === 1 || isEdit" type="primary" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>

    <!-- 克隆对话框 -->
    <el-dialog v-model="cloneDialogVisible" title="克隆工具" width="420px">
      <el-form :model="cloneForm" label-width="100px">
        <el-form-item label="原工具">
          <span>{{ cloneForm.sourceName }}</span>
        </el-form-item>
        <el-form-item label="新工具编码">
          <el-input v-model="cloneForm.newToolId" placeholder="如 contract-risk-review-v2" />
        </el-form-item>
        <el-form-item label="新工具名称">
          <el-input v-model="cloneForm.newName" placeholder="可选，默认添加(副本)" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="cloneDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitClone">克隆</el-button>
      </template>
    </el-dialog>

    <!-- 导入对话框 -->
    <el-dialog v-model="showImportDialog" title="导入工具" width="600px">
      <el-tabs v-model="importTab">
        <el-tab-pane label="JSON" name="json">
          <el-input v-model="importJson" type="textarea" :rows="10" placeholder='粘贴工具 JSON 或 Markdown 内容' />
        </el-tab-pane>
      </el-tabs>
      <template #footer>
        <el-button @click="showImportDialog = false">取消</el-button>
        <el-button type="primary" @click="submitImport">导入</el-button>
      </template>
    </el-dialog>

    <!-- 调用沙盒 -->
    <el-dialog v-model="sandboxVisible" :title="`测试工具：${sandboxTool?.name}`" width="700px">
      <div v-if="sandboxTool" class="sandbox-body">
        <el-alert type="info" :closable="false" show-icon>
          <template #title>
            模型路由：<b>{{ sandboxTool.task_type || 'chat' }}</b> → {{ resolvedModelName || '自动解析' }}
          </template>
        </el-alert>
        <el-form label-width="120px" class="sandbox-form">
          <el-form-item v-for="(prop, key) in (sandboxTool.parameters as any)?.properties" :key="key" :label="key">
            <el-input v-model="sandboxParams[key]" :placeholder="prop.description" />
          </el-form-item>
        </el-form>
        <el-button type="primary" @click="runSandbox" :loading="sandboxLoading">执行测试</el-button>
        <div v-if="sandboxResult !== null" class="sandbox-result">
          <h4>执行结果</h4>
          <pre>{{ JSON.stringify(sandboxResult, null, 2) }}</pre>
        </div>
      </div>
    </el-dialog>

    <!-- 分页 -->
    <div v-if="filteredTools.length > pageSize" class="pagination-bar">
      <el-pagination
        v-model:current-page="currentPage"
        :page-size="pageSize"
        :total="filteredTools.length"
        layout="total, prev, pager, next"
        background
        small
      />
    </div>

    <!-- 匹配测试 -->
    <div class="match-test">
      <h3>匹配测试</h3>
      <el-input
        v-model="testQuery"
        placeholder="输入用户问题，测试会命中哪些工具"
        clearable
        style="width: 400px"
      />
      <el-button type="primary" @click="runMatchTest">测试匹配</el-button>
      <el-table v-if="matchResults.length > 0" :data="matchResults" size="small" class="match-table">
        <el-table-column prop="tool_id" label="工具编码" />
        <el-table-column prop="name" label="工具名称" />
        <el-table-column prop="description" label="描述" show-overflow-tooltip />
        <el-table-column prop="score" label="匹配分" width="90" />
        <el-table-column prop="match_reason" label="命中原因" show-overflow-tooltip />
      </el-table>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowDown } from '@element-plus/icons-vue'
import ToolForm from '@/components/agent-tools/ToolForm.vue'
import DynamicIcon from '@/components/agent-tools/DynamicIcon.vue'
import {
  listAgentTools,
  createAgentTool,
  updateAgentTool,
  deleteAgentTool,
  matchAgentTools,
  testAgentTool,
  listToolTemplates,
  getToolTemplate,
  generateTool,
  cloneAgentTool,
  importAgentTool,
  exportAgentTool,
  type AgentTool,
  type ToolCreateRequest,
  type ToolTemplate,
  type MatchResult,
} from '@/api/agent_tools'
import { modelsApi } from '@/api/models'

const loading = ref(false)
const tools = ref<AgentTool[]>([])
const templates = ref<ToolTemplate[]>([])
const searchQuery = ref('')
const filterDomain = ref('')
const filterScope = ref('')
const viewMode = ref<'card' | 'list'>('card')
const pageSize = 6
const currentPage = ref(1)
const availableTaskTypes = ref<string[]>([])

const dialogVisible = ref(false)
const isEdit = ref(false)
const step = ref(0)
const toolFormRef = ref<InstanceType<typeof ToolForm>>()

const defaultForm = (): ToolCreateRequest => ({
  tool_id: '',
  name: '',
  domain: '',
  sub_domain: '',
  tags: [],
  trigger_keywords: '',
  trigger_patterns: [],
  description: '',
  when_to_use: '',
  examples: [],
  variables: [],
  instructions: '',
  implementation_type: 'prompt',
  model_override: '',
  task_type: '',
  auto_create_route: true,
  parameters: { type: 'object', properties: {}, required: [] },
  response_schema: { type: 'object', properties: {}, required: [] },
  runtime_config: {},
  status: 'active',
  priority: 10,
  version: '1.0.0',
  owner_role: 'admin',
  is_clonable: true,
  icon: 'Tools',
  color: 'var(--teal)',
})

const form = ref<ToolCreateRequest>(defaultForm())

const domains = computed(() => {
  const set = new Set(tools.value.map(t => t.domain).filter(Boolean))
  return Array.from(set)
})

const filteredTools = computed(() => {
  return tools.value.filter(t => {
    const matchSearch = !searchQuery.value
      || t.name.includes(searchQuery.value)
      || t.description.includes(searchQuery.value)
      || t.tool_id.includes(searchQuery.value)
    const matchDomain = !filterDomain.value || t.domain === filterDomain.value
    const matchScope = !filterScope.value || (t.scope || 'general') === filterScope.value
    return matchSearch && matchDomain && matchScope
  })
})

/** 从命名空间 IRI 提取尾段用于展示归属本体 */
function nsTail(ns?: string): string {
  if (!ns) return '-'
  if (ns.includes('#')) return ns.split('#').pop() || ns
  return ns.split('/').filter(Boolean).pop() || ns
}

const paginatedTools = computed(() => {
  const start = (currentPage.value - 1) * pageSize
  return filteredTools.value.slice(start, start + pageSize)
})

async function loadTools() {
  loading.value = true
  currentPage.value = 1
  try {
    const [toolList, templateList, taskTypes] = await Promise.all([
      listAgentTools(),
      listToolTemplates().catch(() => []),
      modelsApi.getRouteTaskTypes().catch(() => []),
    ])
    tools.value = toolList
    templates.value = templateList
    availableTaskTypes.value = taskTypes
  } finally {
    loading.value = false
  }
}

function openCreateDialog() {
  isEdit.value = false
  step.value = 0
  form.value = defaultForm()
  dialogVisible.value = true
}

async function selectTemplate(t: ToolTemplate) {
  try {
    const detail = await getToolTemplate(t.template_id)
    form.value = { ...defaultForm(), ...detail.tool, auto_create_route: true }
    step.value = 1
  } catch (e: any) {
    ElMessage.error('加载模板失败')
  }
}

function openEditDialog(tool: AgentTool) {
  isEdit.value = true
  step.value = 1
  form.value = {
    tool_id: tool.tool_id,
    name: tool.name,
    domain: tool.domain,
    sub_domain: tool.sub_domain,
    tags: tool.tags || [],
    trigger_keywords: tool.trigger_keywords,
    trigger_patterns: tool.trigger_patterns || [],
    description: tool.description,
    when_to_use: tool.when_to_use || '',
    examples: tool.examples || [],
    variables: tool.variables || [],
    instructions: tool.instructions || '',
    implementation_type: tool.implementation_type,
    model_override: tool.model_override || '',
    task_type: tool.task_type || '',
    auto_create_route: false,
    parameters: tool.parameters,
    response_schema: tool.response_schema,
    runtime_config: tool.runtime_config,
    status: tool.status,
    priority: tool.priority,
    version: tool.version,
    owner_role: tool.owner_role,
    is_clonable: tool.is_clonable ?? true,
    icon: tool.icon || 'Tools',
    color: tool.color || 'var(--teal)',
  }
  dialogVisible.value = true
}

async function submitForm() {
  const valid = await toolFormRef.value?.validate()
  if (!valid) return

  try {
    if (isEdit.value) {
      const { tool_id, ...updateData } = form.value
      await updateAgentTool(tool_id, updateData)
      ElMessage.success('更新成功')
    } else {
      await createAgentTool(form.value)
      ElMessage.success('创建成功')
    }
    dialogVisible.value = false
    await loadTools()
  } catch {
    // 错误已在 interceptor 中提示
  }
}

async function handleDelete(tool: AgentTool) {
  try {
    await ElMessageBox.confirm(`确定删除工具 ${tool.name} 吗？`, '提示', { type: 'warning' })
    await deleteAgentTool(tool.tool_id)
    ElMessage.success('删除成功')
    await loadTools()
  } catch (e: any) {
    if (e !== 'cancel') {
      // 错误已在 interceptor 中提示
    }
  }
}

// 克隆
const cloneDialogVisible = ref(false)
const cloneForm = ref({ sourceToolId: '', sourceName: '', newToolId: '', newName: '' })

function openCloneDialog(tool: AgentTool) {
  cloneForm.value = {
    sourceToolId: tool.tool_id,
    sourceName: tool.name,
    newToolId: `${tool.tool_id}-copy`,
    newName: `${tool.name} (副本)`,
  }
  cloneDialogVisible.value = true
}

async function submitClone() {
  try {
    await cloneAgentTool(cloneForm.value.sourceToolId, cloneForm.value.newToolId, cloneForm.value.newName)
    ElMessage.success('克隆成功')
    cloneDialogVisible.value = false
    await loadTools()
  } catch {
    // error handled by interceptor
  }
}

// 导入
const showImportDialog = ref(false)
const importTab = ref('json')
const importJson = ref('')

async function submitImport() {
  try {
    let data: any
    const raw = importJson.value.trim()
    // 尝试解析 Markdown 代码块
    const jsonMatch = raw.match(/```(?:json)?\s*([\s\S]*?)\s*```/)
    data = JSON.parse(jsonMatch ? jsonMatch[1] : raw)
    await importAgentTool(data)
    ElMessage.success('导入成功')
    showImportDialog.value = false
    importJson.value = ''
    await loadTools()
  } catch (e: any) {
    ElMessage.error(`导入失败: ${e.message}`)
  }
}

// 导出
async function exportTool(tool: AgentTool, format: 'json' | 'markdown') {
  try {
    const result = await exportAgentTool(tool.tool_id, format)
    const blob = new Blob([result.content], { type: format === 'json' ? 'application/json' : 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${tool.tool_id}.${format === 'json' ? 'json' : 'md'}`
    a.click()
    URL.revokeObjectURL(url)
  } catch {
    // error handled by interceptor
  }
}

// 调用沙盒
const sandboxVisible = ref(false)
const sandboxTool = ref<AgentTool | null>(null)
const sandboxParams = ref<Record<string, any>>({})
const sandboxResult = ref<any>(null)
const sandboxLoading = ref(false)
const resolvedModelName = ref('')

function openSandbox(tool: AgentTool) {
  sandboxTool.value = tool
  sandboxParams.value = {}
  sandboxResult.value = null
  resolvedModelName.value = tool.model_override || tool.task_type || 'chat'
  sandboxVisible.value = true
}

async function runSandbox() {
  if (!sandboxTool.value) return
  sandboxLoading.value = true
  try {
    sandboxResult.value = await testAgentTool(sandboxTool.value.tool_id, sandboxParams.value)
  } catch {
    sandboxResult.value = null
  } finally {
    sandboxLoading.value = false
  }
}

// 匹配测试
const testQuery = ref('')
const matchResults = ref<MatchResult[]>([])

async function runMatchTest() {
  if (!testQuery.value.trim()) {
    ElMessage.warning('请输入测试问题')
    return
  }
  try {
    matchResults.value = await matchAgentTools({ query: testQuery.value, top_k: 5 })
  } catch {
    matchResults.value = []
  }
}

// NL2Tool
const nl2toolQuery = ref('')
const nl2toolLoading = ref(false)

async function runNl2Tool() {
  if (!nl2toolQuery.value.trim()) {
    ElMessage.warning('请输入工具需求描述')
    return
  }
  nl2toolLoading.value = true
  try {
    const suggestion = await generateTool({ description: nl2toolQuery.value })
    form.value = { ...defaultForm(), ...suggestion, auto_create_route: true }
    isEdit.value = false
    step.value = 1
    dialogVisible.value = true
    nl2toolQuery.value = ''
  } catch {
    // error handled by interceptor
  } finally {
    nl2toolLoading.value = false
  }
}

// 搜索/筛选/视图变化时重置页码
watch([searchQuery, filterDomain, filterScope, viewMode], () => {
  currentPage.value = 1
})

onMounted(() => {
  loadTools()
})
</script>

<style scoped>
.agent-tools-view {
  padding: 24px;
  max-width: 1280px;
  margin: 0 auto;
}
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}
.page-header h2 {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
}
.subtitle {
  margin: 4px 0 0 0;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
.header-actions {
  display: flex;
  gap: 12px;
}
.nl2tool-bar {
  margin-bottom: 20px;
}
.filter-bar {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
}
.tool-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}
.tool-card {
  transition: transform 0.2s;
}
.tool-card:hover {
  transform: translateY(-2px);
}
.tool-card-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
}
.tool-card-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
}
.tool-card-title h4 {
  margin: 0;
}
.tool-card-desc {
  color: var(--el-text-color-regular);
  font-size: 13px;
  margin: 0 0 8px 0;
  min-height: 32px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.tool-card-meta {
  display: flex;
  gap: 16px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-bottom: 8px;
}
.tool-card-meta span {
  display: flex;
  align-items: center;
  gap: 4px;
}
.tool-card-actions {
  display: flex;
  gap: 8px;
}
.pagination-bar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 24px;
}
.template-gallery {
  max-height: 600px;
  overflow-y: auto;
}
.template-card {
  margin-bottom: 16px;
  cursor: pointer;
  text-align: center;
  transition: transform 0.2s;
}
.template-card:hover {
  transform: translateY(-2px);
}
.template-card h4 {
  margin: 8px 0;
}
.template-card p {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-bottom: 8px;
  min-height: 32px;
}
.template-empty {
  border-style: dashed;
}
.match-test {
  margin-top: 40px;
  padding-top: 24px;
  border-top: 1px solid var(--el-border-color);
}
.match-test h3 {
  margin: 0 0 16px 0;
  font-size: 16px;
}
.sandbox-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.sandbox-form {
  margin-top: 8px;
}
.sandbox-result {
  background: var(--el-fill-color-light);
  padding: 12px;
  border-radius: 4px;
}
.sandbox-result pre {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-all;
}
</style>
