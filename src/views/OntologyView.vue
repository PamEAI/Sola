<template>
  <div class="ontology-page">
    <h2>本体管理</h2>

    <el-card class="metrics-card" shadow="never">
      <template #header>
        <span>本体模块指标</span>
        <el-button link size="small" @click="loadMetrics">刷新</el-button>
      </template>
      <el-row :gutter="16">
        <el-col :span="6" v-for="(value, key) in metricItems" :key="key">
          <div class="metric-item">
            <div class="metric-value">{{ value }}</div>
            <div class="metric-label">{{ metricLabels[key] || key }}</div>
          </div>
        </el-col>
      </el-row>
    </el-card>

    <el-card class="ontology-list" shadow="never">
      <template #header>
        <div class="card-header">
          <span>本体列表</span>
          <el-button type="primary" size="small" @click="openCreateDialog">新建本体</el-button>
        </div>
      </template>
      <el-table :data="ontologies" style="width: 100%" highlight-current-row @row-click="selectOntology">
        <el-table-column prop="name" label="名称" />
        <el-table-column prop="namespace" label="命名空间" show-overflow-tooltip />
        <el-table-column prop="version" label="版本" width="90" />
        <el-table-column prop="status" label="状态" width="90" />
        <el-table-column label="操作" width="130" align="center">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openMaintainDialog(row)">自然语言维护</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-drawer v-model="detailDrawerVisible" :title="selectedOntology?.name || '本体详情'" size="50%">
      <el-tabs v-model="activeDrawerTab">
        <el-tab-pane label="流程步骤" name="steps">
          <div class="drawer-toolbar">
            <el-radio-group v-model="stepView" size="small">
              <el-radio-button label="timeline">时间线</el-radio-button>
              <el-radio-button label="flow">流程图</el-radio-button>
            </el-radio-group>
          </div>
          <el-timeline v-if="stepView === 'timeline'">
            <el-timeline-item
              v-for="step in steps"
              :key="step.step_name"
              :type="step.action === 'user_input' ? 'primary' : 'success'"
            >
              <p><strong>{{ step.description || step.step_name }}</strong></p>
              <p class="step-meta">动作: {{ step.action }} | 工具: {{ step.tool || '-' }}</p>
            </el-timeline-item>
          </el-timeline>
          <div v-else class="flow-chart">
            <el-steps direction="vertical" :active="steps.length" finish-status="success">
              <el-step
                v-for="(step, idx) in steps"
                :key="idx"
                :title="step.description || step.step_name"
                :description="`动作: ${step.action} | 工具: ${step.tool || '-'}`"
              />
            </el-steps>
          </div>
        </el-tab-pane>
        <el-tab-pane label="变更历史" name="changes">
          <el-timeline>
            <el-timeline-item
              v-for="change in changes"
              :key="change.id"
              :type="change.change_type === 'revert' ? 'warning' : 'info'"
            >
              <p><strong>{{ change.change_type }}</strong> · {{ formatTime(change.applied_at) }}</p>
              <p class="change-meta">
                ops: {{ change.change_detail?.operations?.length || 0 }}
                <span v-if="change.change_detail?.diff">
                  | +{{ change.change_detail.diff.added_count }} / -{{ change.change_detail.diff.removed_count }}
                </span>
              </p>
              <div class="change-actions">
                <el-button size="small" link @click="openChangeDetail(change)">查看详情</el-button>
                <el-button
                  v-if="change.change_type !== 'revert'"
                  size="small"
                  :loading="revertingId === change.id"
                  @click="handleRevert(change.id)"
                >
                  回退到此版本之前
                </el-button>
              </div>
            </el-timeline-item>
          </el-timeline>
          <el-empty v-if="changes.length === 0" description="暂无变更记录" />
        </el-tab-pane>
      </el-tabs>
    </el-drawer>

    <el-dialog
      v-model="maintainDialogVisible"
      :title="`自然语言维护${selectedOntology ? ' - ' + selectedOntology.name : ''}`"
      width="640px"
      :close-on-click-modal="false"
    >
      <el-input
        v-model="instruction"
        type="textarea"
        :rows="3"
        placeholder="例如：添加一个服务合同类型，继承自合同，并添加服务期限属性"
      />
      <div class="maintain-actions">
        <el-button type="primary" :loading="proposing" @click="handlePropose">生成变更提案</el-button>
      </div>

      <div v-if="proposal" class="proposal-panel">
        <h4>变更影响</h4>
        <ul>
          <li v-for="(item, idx) in proposal.affected" :key="idx">{{ item }}</li>
        </ul>
        <h4>Diff 摘要</h4>
        <p>新增三元组: {{ proposal.diff.added_count }}，删除三元组: {{ proposal.diff.removed_count }}</p>

        <el-collapse v-if="proposal.diff.added.length || proposal.diff.removed.length">
          <el-collapse-item title="新增三元组" v-if="proposal.diff.added.length">
            <pre class="diff-block diff-added">{{ proposal.diff.added.join('\n') }}</pre>
          </el-collapse-item>
          <el-collapse-item title="删除三元组" v-if="proposal.diff.removed.length">
            <pre class="diff-block diff-removed">{{ proposal.diff.removed.join('\n') }}</pre>
          </el-collapse-item>
        </el-collapse>

        <div class="proposal-actions">
          <el-button type="success" :loading="applying" @click="handleApply">确认应用</el-button>
          <el-button @click="proposal = null">取消</el-button>
        </div>
      </div>
    </el-dialog>

    <el-dialog
      v-model="createDialogVisible"
      title="新建本体"
      width="600px"
      :close-on-click-modal="false"
      @closed="resetCreateForm"
    >
      <el-form label-position="top">
        <el-form-item label="名称">
          <el-input v-model="createForm.name" placeholder="例如：财务审计" maxlength="100" show-word-limit />
        </el-form-item>
        <el-form-item label="命名空间（可选）">
          <el-input v-model="createForm.namespace" placeholder="留空自动生成 http://sola.local/ontology/..." />
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="createForm.description"
            type="textarea"
            :rows="2"
            placeholder="业务背景简述"
          />
        </el-form-item>
        <el-form-item label="流程要求">
          <el-input
            v-model="createForm.instruction"
            type="textarea"
            :rows="4"
            placeholder="例如：先解析上传的审计报告，再让用户选择审计维度（合规性/财务风险/内部控制），最后调用审计风险检查工具生成报告"
          />
        </el-form-item>
        <el-form-item label="复用工具（可选）">
          <el-select
            v-model="createForm.tool_ids"
            multiple
            filterable
            collapse-tags
            collapse-tags-tooltip
            placeholder="选择流程中优先复用的通用工具，生成时会注入给大模型参考"
            style="width: 100%"
          >
            <el-option
              v-for="t in availableTools"
              :key="t.tool_id"
              :label="`${t.name}（${t.tool_id}）`"
              :value="t.tool_id"
            >
              <span style="float: left">{{ t.name }}（{{ t.tool_id }}）</span>
              <span style="float: right; color: var(--el-text-color-secondary); font-size: 12px; max-width: 55%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap">{{ t.description }}</span>
            </el-option>
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="handleCreate">生成并保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="changeDrawerVisible" title="变更详情" size="60%">
      <div v-if="selectedChange" v-loading="compareLoading">
        <p><strong>类型：</strong>{{ selectedChange.change_type }}</p>
        <p><strong>时间：</strong>{{ formatTime(selectedChange.applied_at) }}</p>
        <p v-if="selectedChange.applied_by"><strong>操作人：</strong>{{ selectedChange.applied_by }}</p>

        <el-tabs>
          <el-tab-pane label="Diff">
            <h4>指令</h4>
            <p>{{ selectedChange.change_detail?.instruction || '-' }}</p>

            <h4>Operations</h4>
            <pre class="json-block">{{ JSON.stringify(selectedChange.change_detail?.operations || [], null, 2) }}</pre>

            <template v-if="selectedChange.change_detail?.diff">
              <h4>Diff</h4>
              <p>新增 {{ selectedChange.change_detail.diff.added_count }}，删除 {{ selectedChange.change_detail.diff.removed_count }}</p>
              <el-tabs v-if="selectedChange.change_detail.diff.added?.length || selectedChange.change_detail.diff.removed?.length">
                <el-tab-pane label="新增" v-if="selectedChange.change_detail.diff.added?.length">
                  <pre class="diff-block diff-added">{{ selectedChange.change_detail.diff.added.join('\n') }}</pre>
                </el-tab-pane>
                <el-tab-pane label="删除" v-if="selectedChange.change_detail.diff.removed?.length">
                  <pre class="diff-block diff-removed">{{ selectedChange.change_detail.diff.removed.join('\n') }}</pre>
                </el-tab-pane>
              </el-tabs>
            </template>
          </el-tab-pane>
          <el-tab-pane label="版本对比">
            <el-row :gutter="16" class="compare-row">
              <el-col :span="12">
                <h4>变更前 (before)</h4>
                <pre class="version-block">{{ beforeContent || '无内容' }}</pre>
              </el-col>
              <el-col :span="12">
                <h4>变更后 (after)</h4>
                <pre class="version-block">{{ afterContent || '无内容' }}</pre>
              </el-col>
            </el-row>
          </el-tab-pane>
        </el-tabs>
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ontologyApi } from '../api/ontology'
import { listAgentTools, type AgentTool } from '@/api/agent_tools'

interface OntologyItem {
  id: string
  name: string
  namespace: string
  version: string
  status: string
}

interface MetricsData {
  ontology_fsm_started_total?: number
  ontology_fsm_completed_total?: number
  ontology_fsm_failed_total?: number
  ontology_fsm_waiting_input_total?: number
  ontology_maintenance_proposed_total?: number
  ontology_maintenance_applied_total?: number
  ontology_maintenance_reverted_total?: number
  ontology_engine_cache_hits_total?: number
  ontology_engine_cache_loads_total?: number
}

const ontologies = ref<OntologyItem[]>([])
const selectedOntology = ref<OntologyItem | null>(null)
const steps = ref<any[]>([])
const changes = ref<any[]>([])
const instruction = ref('')
const proposing = ref(false)
const applying = ref(false)
const revertingId = ref<string | null>(null)
const proposal = ref<any>(null)
const createDialogVisible = ref(false)
const creating = ref(false)
const createForm = ref({
  name: '',
  namespace: '',
  description: '',
  instruction: '',
  tool_ids: [] as string[],
})
const availableTools = ref<AgentTool[]>([])

const metrics = ref<MetricsData>({})
const changeDrawerVisible = ref(false)
const selectedChange = ref<any>(null)
const stepView = ref<'timeline' | 'flow'>('timeline')
const beforeContent = ref('')
const afterContent = ref('')
const compareLoading = ref(false)
const detailDrawerVisible = ref(false)
const activeDrawerTab = ref<'steps' | 'changes'>('steps')
const maintainDialogVisible = ref(false)

const metricLabels: Record<string, string> = {
  ontology_fsm_started_total: 'FSM 启动',
  ontology_fsm_completed_total: 'FSM 完成',
  ontology_fsm_failed_total: 'FSM 失败',
  ontology_fsm_waiting_input_total: 'FSM 等待输入',
  ontology_maintenance_proposed_total: '变更提案',
  ontology_maintenance_applied_total: '变更应用',
  ontology_maintenance_reverted_total: '变更回退',
  ontology_engine_cache_hits_total: '引擎缓存命中',
  ontology_engine_cache_loads_total: '引擎缓存加载',
}

const metricItems = computed(() => {
  const result: Record<string, number> = {}
  Object.entries(metricLabels).forEach(([key, _label]) => {
    result[key] = (metrics.value as any)[key] ?? 0
  })
  return result
})

async function loadMetrics() {
  try {
    const res = await ontologyApi.metrics()
    metrics.value = res || {}
  } catch (e: any) {
    ElMessage.error(`加载指标失败: ${e.message}`)
  }
}

async function loadOntologies() {
  try {
    const res = await ontologyApi.list()
    ontologies.value = res || []
  } catch (e: any) {
    ElMessage.error(`加载本体失败: ${e.message}`)
  }
}

async function selectOntology(row: OntologyItem) {
  selectedOntology.value = row
  proposal.value = null
  activeDrawerTab.value = 'steps'
  detailDrawerVisible.value = true
  await Promise.all([loadSteps(row.id), loadChanges(row.id)])
}

function openMaintainDialog(row: OntologyItem) {
  selectedOntology.value = row
  maintainDialogVisible.value = true
}

async function loadSteps(ontologyId: string) {
  try {
    const res = await ontologyApi.getSteps(ontologyId)
    steps.value = res?.steps || []
  } catch (e: any) {
    ElMessage.error(`加载步骤失败: ${e.message}`)
  }
}

async function loadChanges(ontologyId: string) {
  try {
    const res = await ontologyApi.listChanges(ontologyId)
    changes.value = res || []
  } catch (e: any) {
    ElMessage.error(`加载变更历史失败: ${e.message}`)
  }
}

function openCreateDialog() {
  createDialogVisible.value = true
  if (availableTools.value.length === 0) {
    // 仅通用工具可复用；本体专属工具由各自本体 FSM 调用，不参与新本体生成
    listAgentTools()
      .then(list => {
        availableTools.value = list.filter(t => (t.scope || 'general') === 'general')
      })
      .catch(() => {})
  }
}

function resetCreateForm() {
  createForm.value = { name: '', namespace: '', description: '', instruction: '', tool_ids: [] }
}

async function handleCreate() {
  const { name, instruction } = createForm.value
  if (!name.trim() || !instruction.trim()) {
    ElMessage.warning('请填写名称和流程要求')
    return
  }
  creating.value = true
  try {
    const res = await ontologyApi.create({
      name: name.trim(),
      namespace: createForm.value.namespace.trim() || undefined,
      description: createForm.value.description.trim() || undefined,
      instruction: instruction.trim(),
      tool_ids: createForm.value.tool_ids.length ? createForm.value.tool_ids : undefined,
    })
    ElMessage.success('本体生成成功')
    createDialogVisible.value = false
    resetCreateForm()
    await loadOntologies()
    await loadMetrics()
    if (res?.id) {
      const newItem = ontologies.value.find(o => o.id === res.id)
      if (newItem) await selectOntology(newItem)
    }
  } catch (e: any) {
    ElMessage.error(`生成本体失败: ${e.message}`)
  } finally {
    creating.value = false
  }
}

async function handlePropose() {
  if (!selectedOntology.value || !instruction.value.trim()) return
  proposing.value = true
  try {
    const res = await ontologyApi.propose(selectedOntology.value.id, instruction.value.trim())
    proposal.value = res
    ElMessage.success('变更提案已生成')
  } catch (e: any) {
    ElMessage.error(`生成提案失败: ${e.message}`)
  } finally {
    proposing.value = false
  }
}

async function handleApply() {
  if (!selectedOntology.value || !proposal.value) return
  applying.value = true
  try {
    await ontologyApi.apply(selectedOntology.value.id, proposal.value.change_id)
    ElMessage.success('变更已应用')
    proposal.value = null
    instruction.value = ''
    maintainDialogVisible.value = false
    await loadOntologies()
    await loadMetrics()
    if (selectedOntology.value) {
      await Promise.all([loadSteps(selectedOntology.value.id), loadChanges(selectedOntology.value.id)])
    }
  } catch (e: any) {
    ElMessage.error(`应用变更失败: ${e.message}`)
  } finally {
    applying.value = false
  }
}

async function handleRevert(changeId: string) {
  if (!selectedOntology.value) return
  try {
    await ElMessageBox.confirm('确定要回退该变更吗？这会恢复应用该变更之前的备份版本。', '提示', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  revertingId.value = changeId
  try {
    await ontologyApi.revert(selectedOntology.value.id, changeId)
    ElMessage.success('已回退')
    await loadOntologies()
    await loadMetrics()
    if (selectedOntology.value) {
      await Promise.all([loadSteps(selectedOntology.value.id), loadChanges(selectedOntology.value.id)])
    }
  } catch (e: any) {
    ElMessage.error(`回退失败: ${e.message}`)
  } finally {
    revertingId.value = null
  }
}

async function openChangeDetail(change: any) {
  selectedChange.value = change
  changeDrawerVisible.value = true
  beforeContent.value = ''
  afterContent.value = ''
  if (!selectedOntology.value) return
  compareLoading.value = true
  try {
    const [beforeRes, afterRes] = await Promise.all([
      ontologyApi.getChangeContent(selectedOntology.value.id, change.id, 'before'),
      ontologyApi.getChangeContent(selectedOntology.value.id, change.id, 'after'),
    ])
    beforeContent.value = beforeRes.content || ''
    afterContent.value = afterRes.content || ''
  } catch (e: any) {
    ElMessage.error(`加载版本对比失败: ${e.message}`)
  } finally {
    compareLoading.value = false
  }
}

function formatTime(iso: string | undefined) {
  if (!iso) return '-'
  const d = new Date(iso)
  return d.toLocaleString()
}

onMounted(() => {
  loadOntologies()
  loadMetrics()
})
</script>

<style scoped>
.ontology-page {
  padding: 24px;
  max-width: 960px;
  margin: 0 auto;
}
.ontology-list,
.metrics-card {
  margin-bottom: 20px;
}
.metrics-card :deep(.el-card__header),
.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.drawer-toolbar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 12px;
}
.ontology-list :deep(.el-table__row) {
  cursor: pointer;
}
.metric-item {
  text-align: center;
  padding: 12px;
  background: #f8f9fa;
  border-radius: 8px;
}
.metric-value {
  font-size: 24px;
  font-weight: bold;
  color: rgb(0 191 165);
}
.metric-label {
  font-size: 12px;
  color: #666;
  margin-top: 4px;
}
.maintain-actions {
  margin-top: 12px;
  text-align: right;
}
.proposal-panel {
  margin-top: 16px;
  padding: 16px;
  background: #f8f9fa;
  border-radius: 8px;
}
.proposal-actions {
  margin-top: 16px;
}
.step-meta,
.change-meta {
  font-size: 12px;
  color: #666;
  margin: 4px 0 0;
}
.change-actions {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
.diff-block {
  background: #fff;
  border: 1px solid #eee;
  border-radius: 4px;
  padding: 12px;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 300px;
  overflow: auto;
}
.diff-added {
  border-left: 4px solid #67c23a;
}
.diff-removed {
  border-left: 4px solid #f56c6c;
}
.json-block {
  background: #282c34;
  color: #abb2bf;
  border-radius: 4px;
  padding: 12px;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 400px;
  overflow: auto;
}
.flow-chart {
  padding: 8px 0;
}
.flow-chart :deep(.el-step__title) {
  font-weight: 600;
}
.compare-row {
  margin-top: 8px;
}
.version-block {
  background: #f8f9fa;
  border: 1px solid #e4e7ed;
  border-radius: 4px;
  padding: 12px;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 500px;
  overflow: auto;
  margin-top: 8px;
}
</style>
