<template>
  <aside class="agent-panel">
    <!-- 标题栏 -->
    <div class="panel-header">
      <div class="panel-title">
        <el-icon color="#0d9488"><Monitor /></el-icon>
        <span>SOLA's Computer</span>
        <el-tag v-if="agentStore.flowWaiting" size="small" type="warning" effect="plain">⏸ 等待输入</el-tag>
        <el-tag v-else-if="agentStore.isCurrentSessionLoading" size="small" type="info" effect="plain">⏳ 运行中</el-tag>
      </div>
      <el-button text circle size="small" @click="agentStore.togglePanelOpen()">
        <el-icon><Close /></el-icon>
      </el-button>
    </div>

    <!-- 运行提示条 -->
    <div v-if="agentStore.isCurrentSessionLoading" class="running-bar">
      <span class="dot"></span>
      {{ runningHint }}
    </div>

    <!-- tab 切换 -->
    <div class="panel-tabs">
      <button v-for="t in tabs" :key="t.key" :class="['tab-btn', { active: viewTab === t.key }]" @click="viewTab = t.key">
        <el-icon><component :is="t.icon" /></el-icon>
        <span>{{ t.label }}</span>
      </button>
    </div>

    <!-- 内容区 -->
    <div class="panel-content">
      <!-- Tab1 用户上传文件 -->
      <div v-if="viewTab === 'files'" class="tab-body">
        <template v-if="uploadedFiles.length">
          <div v-for="f in uploadedFiles" :key="f.id" class="file-row" @click="openPreview(f.fileId || f.id, f.filename)">
            <el-icon color="#64748b"><Document /></el-icon>
            <span class="file-name" :title="f.filename">{{ f.filename }}</span>
            <el-tag v-if="isImage(f.filename)" size="small" type="success">图片</el-tag>
          </div>
        </template>
        <el-empty v-else description="本会话暂无上传文件" :image-size="60" />
      </div>

      <!-- Tab2 执行（工具时间线 + 详情 + 断点，原「清单」已并入） -->
      <div v-if="viewTab === 'execution'" class="tab-body">
        <div v-if="agentStore.flowWaiting" class="breakpoint-box">
          <div class="bp-title">⏸ 流程需要你确认：</div>
          <div class="bp-question">{{ agentStore.flowWaiting.question || '请补充信息' }}</div>
          <el-input
            v-model="breakpointInput"
            type="textarea"
            :rows="2"
            placeholder="输入内容后提交…"
          />
          <div class="bp-actions">
            <el-button type="primary" size="small" @click="submitBreakpoint">提交</el-button>
            <el-button v-if="agentStore.isCurrentSessionLoading" size="small" @click="agentStore.abort()">停止</el-button>
          </div>
        </div>

        <template v-if="timeline.length">
          <div
            v-for="item in timeline"
            :key="item.id"
            class="timeline-item"
            :class="{ active: executionStore.activeStepId === item.id || agentStore.activeToolCallId === item.id }"
            @click="selectItem(item)"
          >
            <span class="tl-status" :class="item.status">
              {{ item.status === 'success' ? '✓' : item.status === 'error' ? '✗' : item.status === 'calling' ? '●' : '○' }}
            </span>
            <span class="tl-name">{{ item.tool_name }}</span>
            <el-tag v-if="item.status === 'calling'" size="small" type="info" effect="plain">执行中</el-tag>
            <el-tag v-else-if="item.error" size="small" type="danger" effect="plain">失败</el-tag>
            <pre v-if="item.output && (item.id === (executionStore.activeStepId || agentStore.activeToolCallId))" class="exec-output">{{ truncate(item.output, 500) }}</pre>
            <div v-if="item.error && (item.id === (executionStore.activeStepId || agentStore.activeToolCallId))" class="exec-error">{{ truncate(item.error, 300) }}</div>
          </div>
        </template>
        <el-empty v-else description="暂无工具调用（Agent 未调用任何工具）" :image-size="60" />
      </div>

      <!-- Tab3 工作区文件树（自动关联当前会话的批处理作业） -->
      <div v-if="viewTab === 'workspace'" class="tab-body">
        <template v-if="sessionJobs.length">
          <div class="ws-jobs">
            <el-select v-model="activeJobId" size="small" placeholder="选择批处理作业" @change="onSelectJob">
              <el-option v-for="jid in sessionJobs" :key="jid" :label="`作业 ${jid.slice(0, 8)}`" :value="jid" />
            </el-select>
          </div>
        </template>
        <div v-else class="ws-hint">
          本会话还没有批处理作业。使用「解压压缩包 / 批量解析 / 批量提取」等工具后，
          工作区会自动展示其中的中间产物文件。
        </div>
        <div class="ws-input">
          <el-input v-model="jobId" placeholder="或手动输入 job_id" size="small" />
          <el-button type="primary" size="small" :loading="wsLoading" @click="loadWorkspace">加载</el-button>
        </div>
        <template v-if="tree">
          <div class="ws-stats" v-if="treeStats.total !== undefined">
            {{ treeStats.total }} 文件 · 已解析 {{ treeStats.parsed || 0 }} · 失败 {{ treeStats.failed || 0 }}
          </div>
          <div class="tree-view">
            <div v-for="n in tree.children || []" :key="n.path" class="tree-node" :style="{ paddingLeft: '8px' }">
              <div v-if="n.type === 'dir'" class="tree-dir">
                <el-icon><Folder /></el-icon> {{ n.name }}
              </div>
              <div v-else class="tree-file" @click="previewWorkspaceFile(n.path)">
                <el-icon><Document /></el-icon> {{ n.name }}
              </div>
              <div v-if="n.children && n.children.length" style="margin-left: 14px">
                <div v-for="c in n.children" :key="c.path" class="tree-node">
                  <div v-if="c.type === 'file'" class="tree-file" @click="previewWorkspaceFile(c.path)">
                    <el-icon><Document /></el-icon> {{ c.name }}
                  </div>
                </div>
              </div>
            </div>
          </div>
          <pre v-if="filePreview" class="file-preview">{{ filePreview }}</pre>
        </template>
        <el-empty v-else description="输入 job_id 加载工作区" :image-size="60" />
      </div>

      <!-- Tab5 产物 -->
      <div v-if="viewTab === 'artifacts'" class="tab-body">
        <template v-if="artifacts.length">
          <div v-for="a in artifacts" :key="a.url" class="artifact-row">
            <el-icon color="#059669"><Download /></el-icon>
            <a class="artifact-name" :href="downloadUrl(a.url)" target="_blank" rel="noopener">{{ a.name }}</a>
            <el-tag v-if="a.type" size="small" effect="plain">{{ a.type }}</el-tag>
          </div>
        </template>
        <el-empty v-else description="暂无生成文件" :image-size="60" />
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import {
  Monitor, Close, Document, Folder, Download,
  UploadFilled, Cpu, Files, Box,
} from '@element-plus/icons-vue'
import { useAgentStore } from '../../stores/agent.js'
import { useExecutionStore } from '../../stores/executionStore.js'
import { agentApi } from '../../api/agent.js'
import type { ArtifactData, TreeNode } from '../../types/index.js'

const agentStore = useAgentStore()
const executionStore = useExecutionStore()

const viewTab = ref<'files' | 'execution' | 'workspace' | 'artifacts'>('execution')
const tabs = [
  { key: 'files', label: '文件', icon: UploadFilled },
  { key: 'execution', label: '执行', icon: Cpu },
  { key: 'workspace', label: '工作区', icon: Box },
  { key: 'artifacts', label: '产物', icon: Files },
]

const runningHint = computed(() => {
  const msg = agentStore.currentMessages[agentStore.currentMessages.length - 1]
  if (msg?.type === 'tool_call') return `正在调用工具：${msg.data?.tool_name || '…'}`
  return '任务执行中…'
})

// Tab1 文件
const uploadedFiles = computed(() => agentStore.currentSession?.uploadedDocs || [])

// Tab2 执行（合并后的时间线列表）
const timeline = computed(() => executionStore.buildTimeline(agentStore.currentMessages))

function selectItem(item: any) {
  agentStore.activeToolCallId = item.id
  executionStore.setActive(item.id)
  viewTab.value = 'execution'
}

// Tab3 执行
const execSteps = computed(() => executionStore.steps)
const breakpointInput = ref('')
function submitBreakpoint() {
  if (!breakpointInput.value.trim()) return
  agentStore.sendMessage(breakpointInput.value.trim())
  breakpointInput.value = ''
}

// Tab3 工作区（自动关联当前会话的批处理作业）
const jobId = ref('')
const activeJobId = ref('')
const wsLoading = ref(false)
const tree = ref<TreeNode | null>(null)
const treeStats = ref<any>({})
const filePreview = ref('')

// 当前会话所有 tool_result 消息携带的 job_id（去重）
const sessionJobs = computed(() => {
  const ids = new Set<string>()
  for (const msg of agentStore.currentMessages) {
    if (msg?.job_id) ids.add(msg.job_id)
    else if (msg?.data?.result?.job_id) ids.add(msg.data.result.job_id)
  }
  return [...ids]
})

// 切换会话 / 出现新作业时自动加载第一个
watch(
  () => [agentStore.currentSessionId, sessionJobs.value.join(',')],
  () => {
    const first = sessionJobs.value[0]
    if (first && first !== activeJobId.value) {
      activeJobId.value = first
      jobId.value = first
      loadWorkspace()
    } else if (!sessionJobs.value.length) {
      tree.value = null
      filePreview.value = ''
    }
  },
  { immediate: false },
)

async function loadWorkspace() {
  const id = (jobId.value || activeJobId.value || '').trim()
  if (!id) return
  wsLoading.value = true
  filePreview.value = ''
  try {
    const data = await agentApi.workspaceTree(id)
    tree.value = data.tree
    treeStats.value = data.stats || {}
  } catch (e: any) {
    tree.value = null
    alert(e?.response?.data?.detail || '加载工作区失败')
  } finally {
    wsLoading.value = false
  }
}
function onSelectJob() {
  // 下拉选择优先：清空手动输入残留，避免加载错误的作业
  jobId.value = ''
  loadWorkspace()
}
async function previewWorkspaceFile(path: string) {
  // 与 loadWorkspace 一致：手动输入优先，未输入时回退下拉选择的作业
  const id = (jobId.value || activeJobId.value || '').trim()
  if (!id) {
    filePreview.value = '[未选择批处理作业]'
    return
  }
  try {
    const data = await agentApi.workspaceFilePreview(id, path)
    if (data.type === 'text') filePreview.value = data.content.slice(0, 4000)
    else if (data.type === 'image') filePreview.value = `[图片 ${data.mime}] ${path}`
  } catch {
    filePreview.value = '[预览失败]'
  }
}

// Tab5 产物（实时同步：本地聚合优先展示 + 与后端对账，消除 saveSession 落库竞态）
const artifacts = ref<ArtifactData[]>([])
const artifactsSignature = computed(() => {
  return agentStore.currentMessages
    .filter(m => m?.generated_files?.length)
    .map(m => (m.generated_files || []).map((f: any) => f.url).join('|'))
    .join(',')
})
// 从当前会话消息本地聚合产物（与后端 artifacts 端点聚合逻辑等价）；
// tool_result 到达即可展示，不等 saveSession 落库
function localArtifacts(): ArtifactData[] {
  const seen = new Set<string>()
  const out: ArtifactData[] = []
  for (const m of agentStore.currentMessages) {
    for (const f of (m.generated_files || []) as any[]) {
      const key = f.url || f.name
      if (key && !seen.has(key)) {
        seen.add(key)
        out.push(f)
      }
    }
  }
  return out
}
watch(
  () => [agentStore.currentSessionId, artifactsSignature.value],
  async () => {
    const id = agentStore.currentSessionId
    artifacts.value = []
    if (!id) return
    artifacts.value = localArtifacts()
    try {
      const remote = await agentApi.sessionArtifacts(id)
      const missing = artifacts.value.some(a => !remote.some(r => r.url === a.url))
      if (!missing) {
        artifacts.value = remote
      } else {
        // saveSession 的 PUT 尚未落库导致 GET 读到旧数据 → 延迟对账一次
        setTimeout(async () => {
          if (agentStore.currentSessionId !== id) return
          try {
            artifacts.value = await agentApi.sessionArtifacts(id)
          } catch { /* ignore */ }
        }, 600)
      }
    } catch { /* ignore */ }
  },
  { immediate: true },
)
function downloadUrl(url: string) {
  const token = localStorage.getItem('sola_token') || ''
  return url.includes('?') ? `${url}&t=${encodeURIComponent(token)}` : `${url}?t=${encodeURIComponent(token)}`
}

function isImage(name: string) {
  return /\.(png|jpe?g|gif|webp|bmp)$/i.test(name)
}
function truncate(s: string, n: number) {
  return s.length > n ? s.slice(0, n) + '…' : s
}
function openPreview(fileId: string, name: string) {
  const token = localStorage.getItem('sola_token') || ''
  window.open(`/api/v2/documents/${fileId}/preview?t=${encodeURIComponent(token)}`, '_blank')
}
</script>

<style scoped>
.agent-panel {
  width: 40%;
  min-width: 380px;
  border-left: 1px solid var(--border-0, #e5e7eb);
  background: #fff;
  display: flex;
  flex-direction: column;
  height: 100%;
  overflow: hidden;
}
.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  border-bottom: 1px solid var(--border-0, #e5e7eb);
  flex-shrink: 0;
}
.panel-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
}
.running-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  font-size: 12px;
  color: #0d9488;
  background: #f0fdfa;
  border-bottom: 1px solid #ccfbf1;
  flex-shrink: 0;
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #14b8a6;
  animation: pulse 1.2s infinite;
}
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }
.panel-tabs {
  display: flex;
  border-bottom: 1px solid var(--border-0, #e5e7eb);
  flex-shrink: 0;
}
.tab-btn {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 8px 0 6px;
  font-size: 11px;
  color: #64748b;
  background: none;
  border: none;
  cursor: pointer;
  border-bottom: 2px solid transparent;
}
.tab-btn.active { color: #0d9488; border-bottom-color: #0d9488; }
.panel-content { flex: 1; overflow-y: auto; padding: 12px; }
.tab-body { display: flex; flex-direction: column; gap: 8px; }
.file-row, .artifact-row {
  display: flex; align-items: center; gap: 8px;
  padding: 8px 10px; border: 1px solid var(--border-0, #e5e7eb);
  border-radius: 8px; cursor: pointer;
}
.file-row:hover, .artifact-row:hover { background: #f8fafc; }
.file-name, .artifact-name { flex: 1; font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.timeline-item {
  display: flex; align-items: center; gap: 8px;
  padding: 8px 10px; border: 1px solid var(--border-0, #e5e7eb);
  border-radius: 8px; cursor: pointer; font-size: 12px;
}
.timeline-item.active, .exec-step.active { border-color: #0d9488; background: #f0fdfa; }
.tl-status { width: 16px; text-align: center; font-weight: 700; }
.tl-status.success { color: #059669; }
.tl-status.error { color: #dc2626; }
.tl-status.calling { color: #0d9488; }
.tl-name, .exec-tool { font-weight: 600; }
.breakpoint-box {
  border: 1px dashed #f59e0b; background: #fffbeb;
  border-radius: 8px; padding: 12px; display: flex; flex-direction: column; gap: 8px;
}
.bp-title { font-weight: 600; font-size: 13px; }
.bp-question { font-size: 12px; color: #334155; }
.bp-submit { align-self: flex-end; }
.exec-step { border: 1px solid var(--border-0, #e5e7eb); border-radius: 8px; padding: 8px 10px; cursor: pointer; }
.exec-head { display: flex; align-items: center; gap: 8px; font-size: 12px; }
.exec-output, .file-preview {
  font-size: 11px; background: #f8fafc; border-radius: 6px;
  padding: 8px; max-height: 180px; overflow: auto; white-space: pre-wrap;
  margin: 6px 0 0;
}
.exec-error { color: #dc2626; font-size: 12px; margin-top: 4px; }
.ws-input { display: flex; gap: 8px; }
.ws-stats { font-size: 12px; color: #475569; }
.tree-node { font-size: 12px; }
.tree-dir, .tree-file { display: flex; align-items: center; gap: 6px; padding: 3px 4px; cursor: pointer; border-radius: 4px; }
.tree-dir { color: #0f172a; font-weight: 600; }
.tree-file:hover { background: #f1f5f9; }
</style>
