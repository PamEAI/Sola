<template>
  <div class="agent-layout">
    <!-- Session Sidebar -->
    <aside class="session-sidebar" :class="{ collapsed: sidebarCollapsed }">
      <!-- New Chat Button -->
      <div class="sidebar-new-chat">
        <button class="new-chat-btn" @click="createNewSession">
          <img src="../assets/images/创建新聊天.svg" alt="创建新聊天" />
        </button>
      </div>

      <!-- History Label -->
      <div class="sidebar-section-label">历史对话</div>

      <!-- Chat History List -->
      <nav class="session-list">
        <div
          v-for="session in agentStore.sortedSessions"
          :key="session.id"
          class="session-item"
          :class="{ active: session.id === agentStore.currentSessionId }"
          @click="agentStore.switchSession(session.id)"
        >
          <el-icon :size="14"><ChatDotRound /></el-icon>
          <span class="session-title">{{ session.title }}</span>
          <el-icon
            v-if="agentStore.loadingSessionId === session.id"
            :size="12"
            class="session-loading-icon"
          ><Loading /></el-icon>
          <el-icon
            v-else
            :size="12"
            class="delete-btn"
            @click.stop="deleteSession(session.id)"
          ><Close /></el-icon>
        </div>
      </nav>

      <!-- Sidebar Footer -->
      <div class="sidebar-footer">
        <div class="sidebar-footer-item" @click="toggleSidebar">
          <el-icon :size="14"><Menu /></el-icon>
          <span>{{ sidebarCollapsed ? '展开侧边栏' : '收起侧边栏' }}</span>
        </div>
      </div>
    </aside>

    <!-- Main Chat Area -->
    <main class="chat-main">
      <div class="chat-header">
        <div class="header-left">
          <div class="back-btn" @click="toggleSidebar" title="返回列表">
            <el-icon :size="16"><ArrowLeft /></el-icon>
          </div>
          <div class="header-title-wrap">
            <span class="header-title">{{ agentStore.currentSession?.title || 'SoLa 智能助手' }}</span>
            <span class="header-subtitle">{{ agentStore.currentMessages.length }} 条消息</span>
          </div>
        </div>
        <div class="header-tools">
          <div class="tool-btn" @click="agentStore.togglePanelOpen()" title="SOLA's Computer 工作区">
            <el-icon :size="14"><Monitor /></el-icon>
          </div>
          <div class="tool-btn" @click="showTools = true" title="可用工具">
            <el-icon :size="14"><Tools /></el-icon>
          </div>
          <div v-if="agentStore.isCurrentSessionLoading" class="tool-btn stop" @click="agentStore.abort(agentStore.currentSessionId || undefined)" title="停止生成">
            <el-icon :size="14"><VideoPause /></el-icon>
          </div>
          <div class="tool-btn" @click="clearCurrent" title="清空当前对话">
            <el-icon :size="14"><Delete /></el-icon>
          </div>
        </div>
      </div>

      <!-- 上下文预算预警条（第三阶段） -->
      <div v-if="agentStore.contextWarning" class="context-warning-bar">
        <el-alert
          :closable="false"
          show-icon
          :type="agentStore.contextWarning.level === 'critical' ? 'error' : 'warning'"
        >
          <template #title>
            <span class="context-warning-text">
              上下文即将用完（剩余 {{ agentStore.contextWarning.percent_left }}%，{{ agentStore.contextWarning.tokens }} / {{ agentStore.contextWarning.threshold }} token）
            </span>
          </template>
        </el-alert>
      </div>

      <div class="chat-messages" ref="messagesRef">
        <div v-if="agentStore.connectionWarning" class="connection-warning">
          <el-alert :title="agentStore.connectionWarning" type="warning" :closable="false" show-icon />
        </div>

        <div v-if="agentStore.currentMessages.length === 0" class="welcome-screen">
          <div class="welcome-logo">S</div>
          <h2>SoLa 智能文档助手</h2>
          <p>我可以帮你解析文档、提取信息、生成代码、理解图片...</p>
          <div class="quick-actions">
            <div
              v-for="action in quickActions"
              :key="action.text"
              class="quick-action-btn"
              @click="handleSend(action.text)"
            >
              {{ action.text }}
            </div>
          </div>
        </div>

        <div
          v-for="(msg, idx) in visibleMessages"
          :key="idx"
          class="message-row"
          :class="{
            [msg.role === 'tool' ? 'assistant' : msg.role]: true,
            'archived-row': msg.type === 'archived_boundary'
          }"
        >
          <!-- AI Avatar & Info -->
          <template v-if="(msg.role === 'assistant' || msg.role === 'tool') && msg.type !== 'compact_boundary' && msg.type !== 'archived_boundary'">
            <div class="message-avatar ai-avatar">S</div>
          </template>

          <div class="message-content">
            <!-- 压缩边界提示（上下文管理） -->
            <div v-if="msg.type === 'compact_boundary'" class="compact-boundary-card">
              <span>{{ msg.content }}</span>
            </div>

            <!-- 压缩前历史归档折叠条（方案 B：点击展开查看被压缩的原始对话） -->
            <div v-if="msg.type === 'archived_boundary'" class="archived-boundary-card" @click="toggleArchivedHistory(idx)">
              <el-icon :size="14"><FolderOpened /></el-icon>
              <span>{{ msg.content }}</span>
              <el-icon :size="12" class="archived-chevron" :class="{ expanded: archivedOpen === idx }"><ArrowDown /></el-icon>
            </div>
            <!-- 折叠展开面板：拉取后端归档并渲染原始消息 -->
            <div v-if="msg.type === 'archived_boundary' && archivedOpen === idx" class="archived-history-panel">
              <div v-if="archivedLoading" class="archived-loading">加载中...</div>
              <template v-else>
                <div v-if="archivedMessages.length === 0" class="archived-empty">暂无归档内容</div>
                <div v-for="(am, ai) in archivedMessages" :key="ai" class="archived-msg" :class="am.role">
                  <div class="archived-msg-header">
                    <span class="archived-msg-name">{{ am.role === 'user' ? '我' : 'Sola.AI' }}</span>
                  </div>
                  <div class="archived-msg-content">{{ am.content }}</div>
                </div>
              </template>
            </div>

            <!-- AI Header -->
            <div v-if="(msg.role === 'assistant' || msg.role === 'tool') && msg.type !== 'compact_boundary' && msg.type !== 'archived_boundary'" class="message-info ai-info">
              <span class="message-name">Sola.AI</span>
              <span class="message-time">{{ formatTime(msg.timestamp) }}</span>
            </div>

            <!-- User Header -->
            <div v-if="msg.role === 'user'" class="message-info user-info">
              <span class="message-time">{{ formatTime(msg.timestamp) }}</span>
              <span class="message-name">我</span>
            </div>

            <!-- 压缩摘要消息（上下文管理，特殊样式） -->
            <div v-if="msg.role === 'user' && msg.is_compact_summary" class="compact-summary-card">
              <div class="compact-summary-header">
                <el-icon :size="14"><Promotion /></el-icon>
                <span>历史摘要（较早对话已压缩）</span>
              </div>
              <MarkdownRenderer :content="msg.content" :editorId="`summary-${idx}`" />
            </div>

            <!-- User Message Bubble -->
            <div v-if="msg.role === 'user' && !msg.is_compact_summary" class="user-message-card">
              <div class="user-message-text">{{ msg.mainContent }}</div>
              <div v-if="msg.attachments && msg.attachments.length > 0" class="message-attachments">
                <div
                  v-for="att in msg.attachments"
                  :key="att.id"
                  class="file-attachment-card"
                  @click="openAttachmentPreview(att)"
                >
                  <div class="file-type-badge" :class="getFileTypeClass(att.name)">
                    {{ getFileTypeLabel(att.name) }}
                  </div>
                  <div class="file-attachment-meta">
                    <span class="file-attachment-name">{{ att.name }}</span>
                  </div>
                </div>
              </div>
            </div>

            <!-- AI Thinking Card -->
            <div v-if="(msg.role === 'assistant' || msg.role === 'tool') && msg.reasoningContent" class="thinking-card">
              <div class="thinking-header" @click="toggleThinkingExpanded(idx)">
                <div class="thinking-title">
                  <el-icon v-if="msg.isReasoning" class="spin-icon" :size="14"><Loading /></el-icon>
                  <el-icon v-else :size="14"><CircleCheck /></el-icon>
                  <span>{{ msg.isReasoning ? '深度思考中' : '深度思考' }}</span>
                </div>
                <div class="thinking-status" :class="{ active: !msg.isReasoning }">
                  {{ msg.isReasoning ? '思考中' : '已完成' }}
                </div>
                <el-icon class="expand-icon" :class="{ expanded: isThinkingExpanded(idx) }"><ArrowDown /></el-icon>
              </div>
              <div v-show="isThinkingExpanded(idx)" class="thinking-body">
                <pre>{{ msg.reasoningContent }}</pre>
              </div>
            </div>

            <!-- AI Tool Call Card -->
            <div v-if="msg.type === 'tool_call'" class="thinking-card">
              <div class="thinking-header" @click="toggleProcessExpanded(idx)">
                <div class="thinking-title">
                  <el-icon v-if="!hasToolResultFor(idx)" class="spin-icon" :size="14"><Loading /></el-icon>
                  <el-icon v-else :size="14" color="#22c55e"><CircleCheck /></el-icon>
                  <span>{{ msg.content }}</span>
                </div>
                <span v-if="hasToolResultFor(idx)" class="thinking-status">已完成</span>
                <el-icon class="expand-icon" :class="{ expanded: isProcessExpanded(idx) }"><ArrowDown /></el-icon>
              </div>
              <div v-show="isProcessExpanded(idx)" class="thinking-body">
                <pre><code>{{ JSON.stringify(msg.data, null, 2) || '无详细参数' }}</code></pre>
              </div>
            </div>

            <!-- AI Tool Result Card -->
            <div v-if="msg.type === 'tool_result'" class="thinking-card">
              <div class="thinking-header" @click="toggleProcessExpanded(idx)">
                <div class="thinking-title">
                  <el-icon :size="14" color="#22c55e"><CircleCheck /></el-icon>
                  <span>{{ toolResultTitle(msg.data?.method, msg.data?.tool) }} · 查看详情</span>
                </div>
                <el-icon class="expand-icon" :class="{ expanded: isProcessExpanded(idx) }"><ArrowDown /></el-icon>
              </div>
              <div v-show="isProcessExpanded(idx)" class="thinking-body tool-result">
                <div v-if="msg.data?.error" class="tool-result-error">
                  <el-icon :size="14" color="#ef4444"><Warning /></el-icon>
                  <span>{{ msg.data.error }}</span>
                </div>
                <!-- 大工具结果已落盘：展示 preview + 全文下载（上下文管理第一阶段） -->
                <div v-else-if="msg.preview_only" class="tool-result-preview">
                  <div class="tool-result-preview-label">
                    <el-icon :size="14"><Document /></el-icon>
                    <span>完整结果已归档（预览）</span>
                  </div>
                  <pre class="tool-result-preview-text">{{ getPreviewText(msg) }}</pre>
                  <a
                    v-if="msg.external_ref?.url"
                    :href="msg.external_ref.url + '?t=' + encodeURIComponent(authToken)"
                    class="gf-download-btn"
                    target="_blank"
                  >
                    <el-icon :size="14"><Download /></el-icon>
                    下载完整结果{{ msg.external_ref.size ? `（${formatFileSize(msg.external_ref.size)}）` : '' }}
                  </a>
                </div>
                <MarkdownRenderer
                  v-else-if="msg.data?.description"
                  :content="msg.data.description"
                  :editorId="`tool-desc-${msg.id}`"
                />
                <MarkdownRenderer
                  v-else-if="msg.data?.text"
                  :content="msg.data.text"
                  :editorId="`tool-text-${msg.id}`"
                />
                <MarkdownRenderer
                  v-else-if="msg.data?.markdown"
                  :content="msg.data.markdown"
                  :editorId="`tool-md-${msg.id}`"
                />
                <MarkdownRenderer
                  v-else-if="isMarkdownText(msg.data?.result?.text)"
                  :content="msg.data.result.text"
                  :editorId="`tool-result-${msg.id}`"
                />
                <div v-else-if="!msg.preview_only">
                  <pre><code>{{ JSON.stringify(msg.data, null, 2) }}</code></pre>
                </div>

                <!-- Generated files download buttons -->
                <div v-if="msg.generated_files && msg.generated_files.length > 0" class="generated-files-section">
                  <div class="generated-files-title">
                    <el-icon :size="14"><FolderOpened /></el-icon>
                    <span>生成文件 ({{ msg.generated_files.length }})</span>
                  </div>
                  <div
                    v-for="gf in msg.generated_files"
                    :key="gf.url"
                    class="generated-file-item"
                  >
                    <div class="gf-info">
                      <span class="gf-name">{{ gf.name }}</span>
                      <span class="gf-size">{{ formatFileSize(gf.size) }}</span>
                    </div>
                    <a
                      :href="gf.url + '?t=' + encodeURIComponent(authToken)"
                      class="gf-download-btn"
                      :download="gf.name"
                      target="_blank"
                    >
                      <el-icon :size="14"><Download /></el-icon>
                      下载
                    </a>
                  </div>
                </div>

                <!-- Tool result notice: files reported but not downloadable -->
                <div v-if="msg.notice" class="tool-result-notice">
                  <el-icon :size="14" color="#f59e0b"><Warning /></el-icon>
                  <span>{{ msg.notice }}</span>
                </div>
              </div>
            </div>

            <!-- AI Form Card (FSM user_input) -->
            <div v-if="msg.type === 'form'" class="form-card">
              <div class="form-question">{{ msg.data?.question || msg.content }}</div>
              <div v-if="msg.data?.form_type === 'select'" class="form-control">
                <el-select
                  v-model="formSelections[idx]"
                  placeholder="请选择"
                  style="width: 240px"
                  :disabled="submittedForms.has(idx)"
                >
                  <el-option
                    v-for="opt in msg.data?.options"
                    :key="opt.value"
                    :label="opt.label"
                    :value="opt.value"
                  />
                </el-select>
              </div>
              <div v-else class="form-control">
                <el-input
                  v-model="formInputs[idx]"
                  :placeholder="msg.data?.placeholder || '请输入'"
                  :disabled="submittedForms.has(idx)"
                  style="width: 240px"
                />
              </div>
              <div class="form-actions">
                <el-button
                  type="primary"
                  size="small"
                  :disabled="submittedForms.has(idx)"
                  @click="submitForm(idx)"
                >
                  {{ submittedForms.has(idx) ? '已提交' : '提交' }}
                </el-button>
              </div>
            </div>

            <!-- AI 压缩进行中消息（手动压缩，Sola 对话输出） -->
            <div v-if="msg.role === 'assistant' && msg.isCompacting" class="compacting-message">
              <el-icon class="spin-icon" :size="14"><Loading /></el-icon>
              <span>{{ msg.mainContent }}</span>
              <span class="compacting-dots"><span>.</span><span>.</span><span>.</span></span>
            </div>

            <!-- AI Text Message -->
            <div v-if="(msg.role === 'assistant' || msg.role === 'tool') && !msg.isCompacting && msg.mainContent && (msg.type === 'content' || msg.type === undefined)" class="ai-message-card">
              <div class="ai-message-text">
                <MarkdownRenderer :content="msg.mainContent" :editorId="`msg-${msg.id}`" />
              </div>
              <div v-if="msg.attachments && msg.attachments.length > 0" class="message-attachments">
                <div
                  v-for="att in msg.attachments"
                  :key="att.id"
                  class="file-attachment-card"
                  @click="openAttachmentPreview(att)"
                >
                  <div class="file-type-badge" :class="getFileTypeClass(att.name)">
                    {{ getFileTypeLabel(att.name) }}
                  </div>
                  <div class="file-attachment-meta">
                    <span class="file-attachment-name">{{ att.name }}</span>
                  </div>
                </div>
              </div>
              <div class="message-actions">
                <button class="action-btn" @click="copyMarkdown(msg.mainContent)">
                  <el-icon :size="13"><CopyDocument /></el-icon>
                  <span>复制</span>
                </button>
                <button class="action-btn" @click="downloadMarkdown(msg.mainContent, msg.id)">
                  <el-icon :size="13"><Download /></el-icon>
                  <span>下载</span>
                </button>
              </div>
            </div>
          </div>

          <!-- User Avatar -->
          <div v-if="msg.role === 'user'" class="message-avatar user-avatar">
            {{ authStore.username?.charAt(0)?.toUpperCase() || 'U' }}
          </div>
        </div>

        <!-- Thinking placeholder for current loading -->
        <div v-if="agentStore.isCurrentSessionLoading && lastMessageIsUser && !currentReasoningContent" class="message-row assistant">
          <div class="message-avatar ai-avatar">S</div>
          <div class="message-content">
            <div class="message-info ai-info">
              <span class="message-name">Sola.AI</span>
            </div>
            <div class="thinking-card">
              <div class="thinking-header" @click="thinkingExpanded = !thinkingExpanded">
                <div class="thinking-title">
                  <el-icon class="spin-icon" :size="14"><Loading /></el-icon>
                  <span>AI 正在思考中</span>
                </div>
                <div class="thinking-status active">思考中</div>
                <el-icon class="expand-icon" :class="{ expanded: thinkingExpanded }"><ArrowDown /></el-icon>
              </div>
              <div v-show="thinkingExpanded" class="thinking-body">
                <pre>首次调用可能需要加载模型（约10-30秒）</pre>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Pending files / previews -->
      <div v-if="pendingFiles.length > 0" class="pending-files-bar">
        <div
          v-for="item in pendingFiles"
          :key="item.id"
          class="pending-file-card"
          :class="{ error: item.status === 'error' }"
        >
          <button class="pending-file-remove" @click="removePendingFile(item.id)">
            <el-icon :size="10"><Close /></el-icon>
          </button>
          <div class="file-type-badge" :class="item.isImage ? 'image' : getFileTypeClass(item.name)">
            {{ item.isImage ? 'IMG' : getFileTypeLabel(item.name) }}
          </div>
          <div class="pending-file-meta">
            <div class="pending-file-name" :title="item.name">{{ item.name }}</div>
            <div class="pending-file-size">
              {{ formatSize(item.originalSize) }}
              <template v-if="item.compressedSize && item.compressedSize !== item.originalSize">
                → {{ formatSize(item.compressedSize) }}
              </template>
            </div>
            <el-progress
              v-if="item.status === 'compressing' || item.status === 'uploading'"
              :percentage="item.progress"
              :status="item.status === 'error' ? 'exception' : undefined"
              :show-text="false"
              :stroke-width="3"
              class="pending-file-progress"
            />
            <div v-else-if="item.status === 'done'" class="pending-file-status done">已就绪</div>
            <div v-else-if="item.status === 'error'" class="pending-file-status error">{{ item.error || '失败' }}</div>
          </div>
        </div>
      </div>

      <div class="chat-input-area">
        <div class="input-box">
          <el-upload
            v-model:file-list="uploadFiles"
            action="#"
            :auto-upload="false"
            :show-file-list="false"
            :multiple="true"
            :limit="10"
            :on-exceed="handleUploadExceed"
            @change="handleFileUpload"
            class="attach-upload"
          >
            <div class="attach-btn">
              <el-icon :size="18"><Paperclip /></el-icon>
            </div>
          </el-upload>
          <textarea
            v-model="inputText"
            class="input-textarea"
            rows="1"
            placeholder="输入您的问题或分析请求..."
            @keydown.enter.prevent="onEnterKey"
            @input="autoResize"
            ref="textareaRef"
          />
          <button
            v-if="agentStore.isCurrentSessionLoading"
            class="send-btn stop-btn"
            title="停止生成"
            @click="agentStore.abort()"
          >
            <el-icon :size="16"><VideoPause /></el-icon>
          </button>
          <button
            v-else-if="agentStore.compacting"
            class="send-btn stop-btn"
            title="正在压缩对话，请稍等..."
            disabled
          >
            <el-icon :size="16" class="spin-icon"><Loading /></el-icon>
          </button>
          <button
            v-else
            class="send-btn"
            :class="{ disabled: (!inputText.trim() && pendingFiles.length === 0) || hasUnreadyPendingFiles }"
            @click="handleSend(inputText)"
          >
            <el-icon :size="16"><Promotion /></el-icon>
          </button>
        </div>
      </div>

      <!-- Tools Dialog -->
      <el-dialog v-model="showTools" title="可用工具" width="600px">
        <el-descriptions :column="1" border>
          <el-descriptions-item
            v-for="tool in agentStore.tools"
            :key="tool.tool_id || tool.name"
            :label="tool.name"
          >
            <div style="font-size: 12px; color: var(--el-text-color-secondary); margin-bottom: 4px;">
              {{ tool.tool_id }}
              <el-tag v-if="tool.is_builtin" size="small" type="warning" style="margin-left: 8px;">内置</el-tag>
            </div>
            {{ tool.description }}
          </el-descriptions-item>
        </el-descriptions>
      </el-dialog>

      <!-- Attachment Preview Dialog -->
      <DocumentPreviewDialog v-model="showAttachmentPreview" :doc="previewAttachment" />
    </main>

    <!-- SOLA's Computer 右侧工作区面板 -->
    <AgentPanel v-if="agentStore.panelOpen" />
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, nextTick, onMounted, watch } from 'vue';
import {
  ChatDotRound, Tools, Delete, Loading, Menu,
  CircleCheck, Paperclip, Close, VideoPause, Delete as DeleteIcon, Document, ArrowDown, Warning, ArrowLeft,
  CopyDocument, Download, Promotion, FolderOpened, Monitor
} from '@element-plus/icons-vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { useAgentStore, type MessageAttachment } from '../stores/agent.js';
import { useAuthStore } from '@/stores/auth';
import { agentApi } from '../api/agent.js';
import MarkdownRenderer from '../components/common/MarkdownRenderer.vue';
import DocumentPreviewDialog from '../components/common/DocumentPreviewDialog.vue';
import AgentPanel from '../components/agent-panel/AgentPanel.vue';
import {
  compressFile,
  createImagePreview,
  revokeImagePreview,
  type CompressOptions,
} from '../utils/compress.js';


const agentStore = useAgentStore();
const authStore = useAuthStore();
const inputText = ref('');

// Attachment preview dialog state
const showAttachmentPreview = ref(false);
const previewAttachment = ref<{ id: string; filename: string } | null>(null);

function openAttachmentPreview(att: MessageAttachment) {
  if (att.url && !att.fileId) {
    window.open(att.url, '_blank');
    return;
  }
  if (!att.fileId) return;
  previewAttachment.value = { id: att.fileId, filename: att.name };
  showAttachmentPreview.value = true;
}

// Reset sessions when the logged-in user changes to prevent cross-user leakage
watch(() => authStore.userInfo?.id, (newId, oldId) => {
  if (newId && newId !== oldId) {
    agentStore.resetStore();
    agentStore.initializeSessions();
  }
});
const messagesRef = ref<HTMLElement>();
const sidebarCollapsed = ref(false);

function toggleSidebar() {
  sidebarCollapsed.value = !sidebarCollapsed.value;
}

// Expanded state for collapsible tool calls / tool results / thinking indicator
const expandedProcessIndices = ref<Set<number>>(new Set());
const expandedThinkingIndices = ref<Set<number>>(new Set());
const thinkingExpanded = ref(false);

function isProcessExpanded(index: number): boolean {
  return expandedProcessIndices.value.has(index);
}

function toggleProcessExpanded(index: number) {
  const next = new Set(expandedProcessIndices.value);
  if (next.has(index)) {
    next.delete(index);
  } else {
    next.add(index);
  }
  expandedProcessIndices.value = next;
}

function isThinkingExpanded(index: number): boolean {
  return expandedThinkingIndices.value.has(index);
}

function toggleThinkingExpanded(index: number) {
  const next = new Set(expandedThinkingIndices.value);
  if (next.has(index)) {
    next.delete(index);
  } else {
    next.add(index);
  }
  expandedThinkingIndices.value = next;
}

const textareaRef = ref<HTMLTextAreaElement>();
const showTools = ref(false);
const uploadFiles = ref<any[]>([]);

interface PendingFile {
  id: string;
  file: File;
  compressedFile?: File;
  docId?: string;
  name: string;
  isImage: boolean;
  previewUrl?: string;
  status: 'compressing' | 'uploading' | 'done' | 'error';
  progress: number;
  compressedSize?: number;
  originalSize: number;
  error?: string;
}

const pendingFiles = ref<PendingFile[]>([]);
const formInputs = ref<Record<number, string>>({});
const formSelections = ref<Record<number, string>>({});
const submittedForms = ref<Set<number>>(new Set());

const hasUnreadyPendingFiles = computed(() => {
  return pendingFiles.value.some(f => f.status !== 'done' && f.status !== 'error');
});

const lastMessageIsUser = computed(() => {
  const msgs = agentStore.currentMessages;
  return msgs.length > 0 && msgs[msgs.length - 1].role === 'user';
});

// Parse <think> reasoning content from assistant messages.
// Logic: anything before the first </think> is reasoning; everything after is main content.
// If no </think> is present yet, treat all content as main content.
const parsedMessages = computed(() => {
  return agentStore.currentMessages.map((msg, idx) => {
    // Only parse <think> tags in normal assistant text messages
    if (msg.role !== 'assistant' || (msg.type && msg.type !== 'content')) {
      return { ...msg, mainContent: msg.content, reasoningContent: '', isReasoning: false };
    }
    const content = msg.content || '';
    const closeTag = '</think>';
    const closeIdx = content.indexOf(closeTag);

    if (closeIdx === -1) {
      // No closing tag yet: treat everything as main content
      return { ...msg, mainContent: content, reasoningContent: '', isReasoning: false };
    }

    const beforeClose = content.slice(0, closeIdx);
    const afterClose = content.slice(closeIdx + closeTag.length);

    // Strip optional opening <think> tag from reasoning block
    const reasoning = beforeClose.replace(/<\s*think\s*>/i, '').trim();
    const mainContent = afterClose.trim();

    return { ...msg, mainContent, reasoningContent: reasoning, isReasoning: false };
  });
});

// 压缩后保留的最近原文（folded）界面折叠隐藏，不平铺显示；
// 仍在消息数组中（发送给模型保持现场），仅渲染时跳过
const visibleMessages = computed(() => {
  return parsedMessages.value.filter((m: any) => !m.folded);
});

const currentReasoningContent = computed(() => {
  const last = parsedMessages.value[parsedMessages.value.length - 1];
  if (last && last.role === 'assistant' && last.reasoningContent) {
    return last.reasoningContent;
  }
  return '';
});

// ── 压缩前历史归档折叠展开（方案 B：从后端 /compacted-history 拉取渲染）──
const archivedOpen = ref<number | null>(null);
const archivedLoading = ref(false);
const archivedMessages = ref<Array<{ role: string; content: string }>>([]);

async function toggleArchivedHistory(idx: number) {
  if (archivedOpen.value === idx) {
    // 收起
    archivedOpen.value = null;
    archivedMessages.value = [];
    return;
  }
  const sessionId = agentStore.currentSessionId;
  if (!sessionId) return;
  archivedOpen.value = idx;
  archivedLoading.value = true;
  archivedMessages.value = [];
  try {
    const data = await agentApi.compactedHistory(sessionId);
    const archived = data?.archived;
    if (archived && Array.isArray(archived.messages)) {
      // 只展示非空内容消息；tool 消息等中间结构忽略
      archivedMessages.value = archived.messages.filter((m: any) => m && typeof m.content === 'string' && m.content.trim());
    }
  } catch (e) {
    archivedMessages.value = [];
    console.error('加载压缩历史失败:', e);
  } finally {
    archivedLoading.value = false;
  }
}
// 切换会话/新消息时收起展开面板
watch(
  () => agentStore.currentSessionId,
  () => { archivedOpen.value = null; archivedMessages.value = []; },
);

const quickActions = [
  { text: '解析这份PDF文档' },
  { text: '帮我写一段Python代码' },
  { text: '提取合同中的关键信息' },
  { text: '查看GPU使用情况' },
];

function autoResize() {
  const el = textareaRef.value;
  if (!el) return;
  el.style.height = 'auto';
  el.style.height = Math.min(el.scrollHeight, 120) + 'px';
}

function toolResultTitle(method?: string, tool?: string): string {
  if (!method) return tool ? `${tool} 完成` : '工具执行完成';
  if (method === 'vision' || method === 'pymupdf' || method === 'python-docx') return '文档解析完成';
  if (method === 'vision_ocr') return 'OCR 识别完成';
  if (method === 'vision_understand') return '图片理解完成';
  return '工具执行完成';
}

/**
 * tool_call 卡片状态化：向后查找配对成功的 tool_result。
 * 优先精确匹配 tool_call_id（后端已带）；旧消息无 id 时按串行调用假设，
 * 紧跟其后第一条 tool_result 视为完成。
 */
function hasToolResultFor(idx: number): boolean {
  const msg = parsedMessages.value[idx];
  if (!msg || msg.type !== 'tool_call') return false;
  const callId = msg.data?.id || msg.data?.tool_id || msg.data?.tool_call_id || null;
  const msgs = parsedMessages.value;
  for (let i = idx + 1; i < msgs.length; i++) {
    const m = msgs[i];
    if (m.type === 'tool_call') break; // 下一工具开始仍未配对 → 未完成
    if (m.type === 'tool_result') {
      if (callId) {
        return m.tool_call_id === callId || m.data?.step === callId || m.data?.tool_id === callId;
      }
      return true; // 旧消息（无 id）：串行假设
    }
  }
  return false;
}

/** FSM 工具结果（data.result.text）是否为可渲染的 Markdown 文本（排除 JSON 页面包等）。 */
function isMarkdownText(v: unknown): v is string {
  if (typeof v !== 'string' || !v.trim()) return false;
  const t = v.trim();
  return !t.startsWith('{') && !t.startsWith('[');
}

function submitForm(idx: number) {
  const msg = parsedMessages.value[idx];
  if (!msg || msg.type !== 'form' || !msg.data) return;

  const value = msg.data.form_type === 'select'
    ? formSelections.value[idx]
    : formInputs.value[idx];

  if (value === undefined || value === '') {
    ElMessage.warning('请填写或选择后再提交');
    return;
  }

  submittedForms.value.add(idx);
  handleSend(String(value));
}

function resolveAttachmentUrl(fileId: string): string {
  const token = localStorage.getItem('sola_token') || '';
  return `/api/v2/documents/${fileId}/download?t=${encodeURIComponent(token)}`;
}

const authToken = computed(() => localStorage.getItem('sola_token') || '');

function formatFileSize(bytes: number): string {
  if (!bytes || bytes === 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const k = 1024;
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  const size = (bytes / Math.pow(k, i)).toFixed(i > 0 ? 1 : 0);
  return `${size} ${units[i]}`;
}

/**
 * 提取大工具结果落盘后的 preview 文本（上下文管理第一阶段）。
 * preview 可能位于 external_ref.preview、data.preview，或嵌套在 data 内。
 */
function getPreviewText(msg: any): string {
  if (msg?.external_ref?.preview) return msg.external_ref.preview;
  const walk = (d: any): string => {
    if (!d || typeof d !== 'object') return '';
    if (typeof d.preview === 'string') return d.preview;
    for (const v of Object.values(d)) {
      const r = walk(v);
      if (r) return r;
    }
    return '';
  };
  return walk(msg?.data) || '(预览不可用，请下载完整结果)';
}

function getFileTypeLabel(filename?: string): string {
  if (!filename) return 'FILE';
  const ext = filename.split('.').pop()?.toLowerCase();
  if (ext === 'pdf') return 'PDF';
  if (['xls', 'xlsx', 'csv'].includes(ext || '')) return 'XLS';
  if (['doc', 'docx', 'txt', 'md'].includes(ext || '')) return 'DOC';
  if (['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp'].includes(ext || '')) return 'IMG';
  return ext?.toUpperCase() || 'FILE';
}

function getFileTypeClass(filename?: string): string {
  if (!filename) return 'file';
  const ext = filename.split('.').pop()?.toLowerCase();
  if (ext === 'pdf') return 'pdf';
  if (['xls', 'xlsx', 'csv'].includes(ext || '')) return 'xls';
  if (['doc', 'docx', 'txt', 'md'].includes(ext || '')) return 'doc';
  if (['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp'].includes(ext || '')) return 'image';
  return 'file';
}

async function scrollToBottom() {
  await nextTick();
  if (messagesRef.value) {
    messagesRef.value.scrollTop = messagesRef.value.scrollHeight;
  }
}

watch(() => agentStore.currentMessages.length, () => {
  scrollToBottom();
});

watch(() => agentStore.isLoading, () => {
  scrollToBottom();
});

// 手动压缩结束（成功/失败）后滚动到底部，展示完成/错误消息
watch(() => agentStore.compacting, (val) => {
  if (!val) {
    scrollToBottom();
  }
});

watch(() => agentStore.currentSessionId, () => {
  pendingFiles.value.forEach(f => {
    if (f.previewUrl) revokeImagePreview(f.previewUrl);
  });
  pendingFiles.value = [];
  uploadFiles.value = [];
  scrollToBottom();
});

function onEnterKey(event: KeyboardEvent) {
  if (event.ctrlKey || event.metaKey) {
    if (hasUnreadyPendingFiles.value) {
      ElMessage.warning('请等待所有文件处理完成后再发送');
      return;
    }
    handleSend(inputText.value);
  }
}

async function handleSend(text: string) {
  if (
    (!text.trim() && pendingFiles.value.length === 0)
    || agentStore.isCurrentSessionLoading
    || hasUnreadyPendingFiles.value
  ) return;

  const notReady = pendingFiles.value.filter(f => f.status !== 'done');
  if (notReady.length > 0) {
    ElMessage.warning('请等待所有文件处理完成后再发送');
    return;
  }

  const attachments = pendingFiles.value
    .filter(f => f.status === 'done')
    .map(f => ({
      id: f.id,
      name: f.name,
      fileId: f.docId || f.id,
      isImage: f.isImage,
    }));

  const previewsToRevoke = pendingFiles.value.map(f => f.previewUrl).filter(Boolean) as string[];
  pendingFiles.value = [];
  uploadFiles.value = [];
  previewsToRevoke.forEach(url => revokeImagePreview(url));

  inputText.value = '';
  if (textareaRef.value) {
    textareaRef.value.style.height = 'auto';
  }

  await agentStore.sendMessage(text, undefined, attachments);
  await scrollToBottom();
}

function createNewSession() {
  pendingFiles.value.forEach(f => {
    if (f.previewUrl) revokeImagePreview(f.previewUrl);
  });
  pendingFiles.value = [];
  uploadFiles.value = [];
  agentStore.createSession();
  inputText.value = '';
  scrollToBottom();
}

async function deleteSession(id: string) {
  try {
    await ElMessageBox.confirm('确定要删除这个会话吗？', '删除会话', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
    });
    agentStore.deleteSession(id);
  } catch {
    // Cancelled
  }
}

function clearCurrent() {
  pendingFiles.value.forEach(f => {
    if (f.previewUrl) revokeImagePreview(f.previewUrl);
  });
  pendingFiles.value = [];
  uploadFiles.value = [];
  agentStore.clearCurrentSession();
  scrollToBottom();
}

function generateId() {
  return `${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatTime(timestamp?: number): string {
  if (!timestamp) return '';
  const date = new Date(timestamp);
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

async function copyMarkdown(content: string) {
  try {
    await navigator.clipboard.writeText(content || '');
    ElMessage.success('已复制 Markdown');
  } catch {
    ElMessage.error('复制失败');
  }
}

function downloadMarkdown(content: string, msgId?: string) {
  const text = content || '';
  const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `sola-message-${msgId || Date.now()}.md`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
  ElMessage.success('已开始下载 Markdown');
}

function handleUploadExceed() {
  ElMessage.warning('一次最多可选择 10 个文件，请分批上传');
}

function removePendingFile(id: string) {
  const idx = pendingFiles.value.findIndex(f => f.id === id);
  if (idx === -1) return;
  const item = pendingFiles.value[idx];
  if (item.previewUrl) {
    revokeImagePreview(item.previewUrl);
  }
  pendingFiles.value.splice(idx, 1);
}

async function handleFileUpload(uploadFile: any) {
  const file = uploadFile.raw as File;
  if (!file) return;

  if (!agentStore.currentSession) {
    agentStore.createSession();
  }

  const id = generateId();
  const isImage = file.type.startsWith('image/');
  const pending: PendingFile = reactive({
    id,
    file,
    name: file.name,
    isImage,
    originalSize: file.size,
    status: 'compressing',
    progress: 0,
  });

  if (isImage) {
    pending.previewUrl = createImagePreview(file);
  }

  pendingFiles.value.push(pending);

  try {
    const options: CompressOptions = {
      maxWidthOrHeight: 1920,
      maxSizeMB: 5,
      quality: 0.85,
      onProgress: (p: number) => {
        pending.progress = p;
      },
    };

    const compressedFile = await compressFile(file, options);
    pending.compressedFile = compressedFile;
    pending.compressedSize = compressedFile.size;
    pending.status = 'uploading';
    pending.progress = 0;

    if (isImage && pending.previewUrl) {
      revokeImagePreview(pending.previewUrl);
    }
    if (isImage) {
      pending.previewUrl = createImagePreview(compressedFile);
    }

    const result = await agentApi.upload([compressedFile], (p: number) => {
      pending.progress = p;
    });
    const docs = result as any[];
    const doc = Array.isArray(docs) ? docs[0] : docs;

    agentStore.addUploadedDoc({
      id: doc.id,
      filename: doc.filename,
      filePath: doc.filePath || doc.id,
    });
    pending.docId = doc.id;

    pending.status = 'done';
    pending.progress = 100;
    ElMessage.success(`文件 "${file.name}" 已就绪，请输入你的问题后发送`);
  } catch (error: any) {
    pending.status = 'error';
    pending.error = error.message || '处理失败';
    ElMessage.error(`"${file.name}" 处理失败: ${pending.error}`);
  }

  await scrollToBottom();
}

onMounted(() => {
  agentStore.fetchTools();
  agentStore.initializeSessions().then(() => {
    if (!agentStore.currentSession) {
      agentStore.createSession();
    }
    scrollToBottom();
  });
});
</script>

<style scoped>
.agent-layout {
  display: flex;
  height: calc(100vh - 56px);
  overflow: hidden;
}

/* Sidebar */
.session-sidebar {
  width: 256px;
  background: var(--bg-1);
  border-right: 1px solid var(--border-0);
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  transition: width 0.2s ease, padding 0.2s ease;
  overflow: hidden;
}

.sidebar-new-chat {
  padding: 12px;
}

.new-chat-btn {
  width: 100%;
  padding: 0;
  border: none;
  background: transparent;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: opacity 0.15s;
}

.new-chat-btn img {
  width: 100%;
  height: auto;
  display: block;
}

.new-chat-btn:hover {
  opacity: 0.85;
}

.sidebar-section-label {
  padding: 8px 16px;
  font-size: 12px;
  font-weight: 500;
  color: var(--t4);
}

.session-list {
  flex: 1;
  overflow-y: auto;
  padding: 0 8px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.session-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-radius: var(--r-md);
  cursor: pointer;
  font-size: 13px;
  color: var(--t3);
  transition: all 0.15s;
  position: relative;
}

.session-item:hover {
  background: var(--bg-2);
  color: var(--t2);
}

.session-item.active {
  background: var(--bg-hover);
  color: var(--teal-dim);
  font-weight: 500;
}

.session-title {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 10px;
}

.delete-btn {
  opacity: 0;
  font-size: 12px;
  padding: 2px;
  border-radius: 4px;
  transition: all 0.15s;
}

.session-item:hover .delete-btn {
  opacity: 1;
}

.delete-btn:hover {
  color: var(--red);
}

.session-loading-icon {
  font-size: 12px;
  color: var(--teal);
  animation: spin 1s linear infinite;
}

.sidebar-footer {
  padding: 12px;
  border-top: 1px solid var(--border-0);
}

.sidebar-footer-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 8px;
  border-radius: var(--r-sm);
  font-size: 12px;
  color: var(--t3);
  cursor: pointer;
  transition: all 0.15s;
}

.sidebar-footer-item:hover {
  background: var(--bg-hover);
  color: var(--t2);
}

/* Main Chat */
.chat-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  background: transparent;
  height: 100%;
  overflow: hidden;
}

.chat-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  height: 56px;
  background: rgba(255, 255, 255, 0.8);
  backdrop-filter: blur(8px);
  padding: 0 24px;
  flex-shrink: 0;
  border-bottom: 1px solid var(--border-0);
  position: sticky;
  top: 0;
  z-index: 10;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.back-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: var(--r-sm);
  color: var(--t3);
  cursor: pointer;
  transition: all 0.15s;
  flex-shrink: 0;
}

.back-btn:hover {
  background: var(--bg-hover);
  color: var(--t2);
}

.header-title-wrap {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.header-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--t1);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.header-subtitle {
  font-size: 12px;
  color: var(--t4);
}

.header-tools {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.tool-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: var(--r-sm);
  background: var(--bg-2);
  color: var(--t3);
  cursor: pointer;
  transition: all 0.15s;
}

.tool-btn:hover {
  background: var(--bg-hover);
  color: var(--t2);
}

.tool-btn.stop:hover {
  background: rgba(239, 68, 68, 0.1);
  color: var(--red);
}

.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 24px;
  min-height: 0;
}

.connection-warning {
  margin-bottom: 8px;
}

/* 手动压缩进行中消息（Sola 对话输出，2026-08-14） */
.compacting-message {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 4px 0 8px;
  padding: 10px 14px;
  background: var(--bg-3);
  border: 1px solid var(--border-0);
  border-left: 3px solid var(--teal);
  border-radius: var(--r-md, 8px);
  color: var(--teal-dim);
  font-size: 13px;
  max-width: 100%;
}
.compacting-message .el-icon {
  flex-shrink: 0;
}
.compacting-dots {
  display: inline-flex;
  gap: 1px;
}
.compacting-dots span {
  opacity: 0.2;
  animation: compacting-blink 1.2s infinite;
}
.compacting-dots span:nth-child(2) {
  animation-delay: 0.2s;
}
.compacting-dots span:nth-child(3) {
  animation-delay: 0.4s;
}
@keyframes compacting-blink {
  0%, 60%, 100% { opacity: 0.2; }
  30% { opacity: 1; }
}

/* 上下文预算预警条（第三阶段） */
.context-warning-bar {
  padding: 0 16px 8px;
}
.context-warning-text {
  margin-right: 8px;
  font-size: 12px;
}

/* 压缩边界提示（上下文管理） */
.compact-boundary-card {
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 12px 0;
  padding: 6px 14px;
  background: var(--bg-2);
  border: 1px dashed var(--border-0);
  border-radius: var(--r-md, 8px);
  color: var(--t3);
  font-size: 12px;
  text-align: center;
}

/* 压缩摘要消息（上下文管理） */
.compact-summary-card {
  margin: 4px 0 8px;
  padding: 10px 14px;
  background: var(--bg-3);
  border: 1px solid var(--border-0);
  border-left: 3px solid var(--teal);
  border-radius: var(--r-md, 8px);
  font-size: 13px;
  max-width: 100%;
}
.compact-summary-header {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--teal-dim);
  font-size: 12px;
  font-weight: 600;
  margin-bottom: 6px;
}

/* 压缩前历史归档折叠条（方案 B，2026-08-18） */
.archived-boundary-card {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  margin: 10px 0 2px;
  padding: 5px 14px;
  background: var(--bg-2);
  border: 1px solid var(--border-0);
  border-radius: var(--r-md, 8px);
  color: var(--t3);
  font-size: 12px;
  cursor: pointer;
  transition: background 0.15s ease;
  user-select: none;
}
.archived-boundary-card:hover {
  background: var(--bg-3);
  color: var(--teal-dim);
}
.archived-chevron {
  transition: transform 0.2s ease;
}
.archived-chevron.expanded {
  transform: rotate(180deg);
}
.archived-history-panel {
  margin: 2px 0 10px;
  padding: 10px 14px;
  background: var(--bg-3);
  border: 1px dashed var(--border-0);
  border-radius: var(--r-md, 8px);
  max-height: 420px;
  overflow-y: auto;
  font-size: 13px;
}
.archived-loading,
.archived-empty {
  color: var(--t3);
  font-size: 12px;
  text-align: center;
  padding: 8px 0;
}
.archived-msg {
  padding: 6px 0;
  border-bottom: 1px dashed var(--border-0);
}
.archived-msg:last-child {
  border-bottom: none;
}
.archived-msg-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 3px;
}
.archived-msg-name {
  font-size: 11px;
  font-weight: 600;
  color: var(--t3);
}
.archived-msg.user .archived-msg-name {
  color: var(--teal-dim);
}
.archived-msg-content {
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--t2);
  line-height: 1.6;
}

/* 大工具结果落盘预览（上下文管理第一阶段） */
.tool-result-preview {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.tool-result-preview-label {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--t3);
  font-size: 12px;
}
.tool-result-preview-text {
  max-height: 240px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
  background: var(--bg-3);
  border-radius: var(--r-sm, 6px);
  padding: 8px;
  font-size: 12px;
  color: var(--t2);
}

/* Welcome Screen */
.welcome-screen {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  flex: 1;
  text-align: center;
  color: var(--t3);
  padding: 40px 20px;
}

.welcome-logo {
  width: 64px;
  height: 64px;
  border-radius: 50%;
  background: linear-gradient(135deg, var(--teal), var(--teal-dim));
  color: white;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 28px;
  font-weight: 700;
  margin-bottom: 16px;
}

.welcome-screen h2 {
  font-size: 20px;
  font-weight: 600;
  color: var(--t1);
  margin-bottom: 8px;
}

.welcome-screen p {
  font-size: 13px;
  color: var(--t3);
  margin-bottom: 20px;
}

.quick-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: center;
}

.quick-action-btn {
  padding: 8px 16px;
  background: var(--bg-1);
  border: 1px solid var(--border-0);
  border-radius: var(--r-md);
  font-size: 13px;
  color: var(--t3);
  cursor: pointer;
  transition: all 0.15s;
}

.quick-action-btn:hover {
  border-color: var(--teal);
  color: var(--teal);
  background: var(--bg-hover);
}

/* Messages */
.message-row {
  display: flex;
  width: 100%;
  align-items: flex-start;
  gap: 8px;
  animation: fadeInUp 0.3s ease;
}

.message-row.user {
  justify-content: flex-end;
}

.message-row.assistant {
  flex-direction: row;
}

.message-avatar {
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-top: 18px;
  font-size: 11px;
  font-weight: 700;
}

.ai-avatar {
  background: linear-gradient(135deg, var(--teal), var(--teal-dim));
  color: white;
}

.user-avatar {
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  color: white;
}

.message-content {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-width: 720px;
  min-width: 0;
}

/* 压缩归档折叠条所在行：突破 720px 限制，占满对话区全宽 */
.message-row.archived-row {
  width: 100%;
}
.message-row.archived-row .message-content {
  max-width: 100%;
  width: 100%;
}

.message-info {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--t4);
}

.message-info.ai-info {
  flex-direction: row;
}

.message-info.user-info {
  justify-content: flex-end;
}

.message-name {
  color: var(--teal);
  font-weight: 600;
}

.message-time {
  font-size: 11px;
}

/* User message card */
.user-message-card {
  background: var(--bg-1);
  border: 1px solid var(--border-0);
  border-radius: var(--r-md);
  padding: 16px;
  box-shadow: var(--shadow);
}

.user-message-text {
  color: var(--teal);
  font-size: 13px;
  font-weight: 500;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

/* AI message card */
.ai-message-card {
  background: var(--bg-1);
  border: 1px solid var(--border-0);
  border-radius: var(--r-md);
  padding: 16px;
  box-shadow: var(--shadow);
}

.ai-message-text {
  color: var(--teal);
  font-size: 13px;
  line-height: 1.6;
}

.ai-message-text :deep(.md-editor-preview) {
  color: var(--teal);
  font-size: 13px;
  line-height: 1.6;
}

.ai-message-text :deep(.md-editor-preview p) {
  margin-bottom: 12px;
}

.ai-message-text :deep(.md-editor-preview p:last-child) {
  margin-bottom: 0;
}

.ai-message-text :deep(.md-editor-preview strong) {
  font-weight: 600;
}

/* Thinking card */
.thinking-card {
  background: var(--bg-1);
  border: 1px solid var(--border-0);
  border-radius: var(--r-md);
  padding: 12px 16px;
  box-shadow: var(--shadow-sm);
  width: 100%;
}

.thinking-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  cursor: pointer;
  user-select: none;
}

.thinking-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 500;
  color: var(--teal);
}

.thinking-status {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: var(--r-sm);
  background: var(--bg-2);
  color: var(--t3);
  margin-left: auto;
}

.thinking-status.active {
  background: var(--bg-hover);
  color: var(--teal);
}

.expand-icon {
  transition: transform 0.2s;
  color: var(--t4);
  flex-shrink: 0;
}

.expand-icon.expanded {
  transform: rotate(180deg);
}

.thinking-body {
  margin-top: 10px;
  padding: 10px 12px;
  background: var(--bg-3);
  border-radius: var(--r-sm);
  font-size: 12px;
  color: var(--t3);
  line-height: 1.65;
  overflow: hidden;
  transition: max-height 0.3s ease;
}

.thinking-body pre {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: var(--f-mono);
  font-size: 11px;
  line-height: 1.65;
  color: var(--t3);
  background: transparent;
}

.thinking-body.tool-result {
  padding: 12px;
  background: var(--bg-3);
  font-size: 13px;
  color: var(--t1);
}

.thinking-body.tool-result :deep(.md-editor-preview) {
  font-size: 13px;
  color: var(--t1);
}

.tool-result-error {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  color: var(--red);
  background: var(--error-bg-light);
  border-radius: var(--r-sm);
  padding: 10px 12px;
}

/* Tool result notice: reported file paths that could not be downloaded */
.tool-result-notice {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 10px;
  color: var(--t3);
  background: var(--bg-1);
  border: 1px dashed var(--border-1);
  border-radius: var(--r-sm);
  padding: 8px 10px;
  font-size: 12px;
  line-height: 1.5;
}

/* Generated files download section (inside tool_result card) */
.generated-files-section {
  margin-top: 14px;
  border-top: 1px solid var(--border-0);
  padding-top: 10px;
}

.generated-files-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 500;
  color: var(--t2);
  margin-bottom: 8px;
}

.generated-file-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 7px 10px;
  background: var(--bg-1);
  border: 1px solid var(--border-0);
  border-radius: var(--r-sm);
  margin-bottom: 6px;
}

.generated-file-item:last-child {
  margin-bottom: 0;
}

.gf-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  overflow: hidden;
  flex: 1;
  min-width: 0;
}

.gf-name {
  font-size: 12px;
  font-weight: 500;
  color: var(--t1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.gf-size {
  font-size: 11px;
  color: var(--t4);
  font-family: var(--f-mono);
}

.gf-download-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--teal);
  text-decoration: none;
  padding: 4px 10px;
  border: 1px solid var(--teal);
  border-radius: var(--r-sm);
  white-space: nowrap;
  transition: background 0.15s, color 0.15s;
  flex-shrink: 0;
}

.gf-download-btn:hover {
  background: var(--teal);
  color: #fff;
}

.spin-icon {
  animation: spin 1s linear infinite;
}

/* File attachment cards */
.message-attachments {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}

.file-attachment-card {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  background: var(--bg-2);
  border: 1px solid var(--border-0);
  border-radius: var(--r-md);
  cursor: pointer;
  transition: all 0.15s;
}

.file-attachment-card:hover {
  box-shadow: var(--shadow);
  border-color: var(--border-1);
}

.file-type-badge {
  width: 28px;
  height: 28px;
  border-radius: var(--r-sm);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 9px;
  font-weight: 700;
  flex-shrink: 0;
}

.file-type-badge.pdf {
  background: #fef2f2;
  color: #ef4444;
}

.file-type-badge.xls {
  background: #f0fdf4;
  color: #22c55e;
}

.file-type-badge.doc {
  background: #eff6ff;
  color: #3b82f6;
}

.file-type-badge.image {
  background: #f5f3ff;
  color: #8b5cf6;
}

.file-type-badge.file {
  background: var(--bg-3);
  color: var(--t3);
}

.file-attachment-meta {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.file-attachment-name {
  font-size: 11px;
  color: var(--t1);
  max-width: 120px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.message-image {
  max-width: 192px;
  max-height: 108px;
  border-radius: var(--r-md);
  object-fit: cover;
}

.message-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-top: 12px;
  margin-top: 8px;
  border-top: 1px solid var(--border-0);
}

.action-btn {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 5px 10px;
  border: 1px solid var(--border-0);
  border-radius: var(--r-sm);
  background: var(--bg-1);
  color: var(--t3);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
}

.action-btn:hover {
  background: var(--bg-hover);
  color: var(--t2);
  border-color: var(--teal-dim);
}

/* Pending files bar */
.pending-files-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 12px 24px;
  background: transparent;
  max-height: 120px;
  overflow-y: auto;
}

.pending-file-card {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  background: var(--bg-2);
  border: 1px solid var(--border-0);
  border-radius: var(--r-md);
  min-width: 160px;
  max-width: 240px;
  flex-shrink: 0;
  position: relative;
  transition: all 0.15s;
}

.pending-file-card.error {
  background: var(--error-bg-light);
  border-color: rgba(239, 68, 68, 0.2);
}

.pending-file-remove {
  position: absolute;
  top: -6px;
  right: -6px;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--t4);
  color: white;
  border: none;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all 0.15s;
}

.pending-file-remove:hover {
  background: var(--t3);
}

.pending-file-meta {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.pending-file-name {
  font-size: 11px;
  color: var(--t1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pending-file-size {
  font-size: 10px;
  color: var(--t4);
  font-family: var(--f-mono);
}

.pending-file-progress {
  width: 100%;
}

.pending-file-progress :deep(.el-progress-bar__outer) {
  background-color: var(--bg-3);
  border-radius: 2px;
}

.pending-file-progress :deep(.el-progress-bar__inner) {
  border-radius: 2px;
  background-color: var(--blue);
}

.pending-file-status {
  font-size: 10px;
}

.pending-file-status.done {
  color: var(--green);
}

.pending-file-status.error {
  color: var(--red);
}

/* Input Area */
.chat-input-area {
  background: var(--bg-1);
  border-top: 1px solid var(--border-0);
  padding: 16px 24px;
  flex-shrink: 0;
}

.input-box {
  display: flex;
  align-items: flex-end;
  gap: 12px;
  background: var(--bg-1);
  border: 1px solid var(--border-0);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-sm);
  padding: 12px 16px;
  transition: border-color 0.15s, box-shadow 0.15s;
}

.input-box:focus-within {
  border-color: var(--teal);
  box-shadow: 0 0 0 3px var(--teal-glow);
}

.attach-upload {
  display: flex;
  flex-shrink: 0;
}

.attach-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: var(--r-sm);
  color: var(--t3);
  cursor: pointer;
  transition: all 0.15s;
}

.attach-btn:hover {
  color: var(--t2);
  background: var(--bg-2);
}

.input-textarea {
  flex: 1;
  min-height: 24px;
  max-height: 120px;
  padding: 4px 0;
  border: none;
  font-size: 13px;
  font-family: inherit;
  color: var(--t1);
  background: transparent;
  resize: none;
  outline: none;
  line-height: 1.6;
}

.input-textarea::placeholder {
  color: var(--t4);
}

.send-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  background: var(--teal);
  color: white;
  border: none;
  border-radius: var(--r-md);
  cursor: pointer;
  transition: all 0.15s;
  flex-shrink: 0;
}

.send-btn:hover:not(.disabled) {
  background: var(--teal-dim);
  box-shadow: var(--glow);
}

.send-btn.disabled {
  background: var(--bg-3);
  color: var(--t5);
  cursor: not-allowed;
}

.send-btn.stop-btn {
  background: #ef4444;
  color: #ffffff;
}

.send-btn.stop-btn:hover {
  background: #dc2626;
  box-shadow: 0 0 0 3px rgba(239, 68, 68, 0.18);
}

/* Responsive */
.session-sidebar.collapsed {
  width: 0;
  border-right: none;
}

@media (max-width: 768px) {
  .session-sidebar {
    position: absolute;
    z-index: 100;
    height: 100%;
    transform: translateX(0);
    transition: transform 0.2s ease;
    width: 256px;
  }
  .session-sidebar.collapsed {
    transform: translateX(-100%);
    width: 256px;
  }

  .chat-messages {
    padding: 16px;
  }

  .chat-input-area {
    padding: 12px 16px;
  }

  .message-content {
    max-width: calc(100vw - 80px);
  }
}

.form-card {
  background: var(--bg-1);
  border: 1px solid var(--border-0);
  border-radius: var(--r-md);
  padding: 14px 16px;
  margin-top: 8px;
  max-width: 360px;
}

.form-question {
  font-size: 14px;
  color: var(--t2);
  margin-bottom: 10px;
}

.form-control {
  margin-bottom: 10px;
}

.form-actions {
  display: flex;
  justify-content: flex-end;
}
</style>
