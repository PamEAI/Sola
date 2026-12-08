import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import client from '../api/client.js'
import { agentSessionsApi } from '../api/agent_sessions.js'
import { ElMessage } from 'element-plus'

export interface MessageAttachment {
  id: string
  name: string
  fileId: string
  url?: string  // legacy: base64/blob URLs from older sessions
  isImage: boolean
}

export interface AgentMessage {
  role: 'user' | 'assistant' | 'system' | 'tool'
  content: string
  type?: 'content' | 'tool_call' | 'tool_result' | 'form' | 'final' | 'compact_boundary' | 'archived_boundary'
  data?: any
  attachments?: MessageAttachment[]
  generated_files?: Array<{ name: string; url: string; size: number; type: string }>
  job_id?: string
  notice?: string
  tool_call_id?: string
  /** 上下文管理：压缩摘要消息标记（特殊样式渲染） */
  is_compact_summary?: boolean
  /** 上下文管理：大工具结果已落盘，仅含 preview */
  preview_only?: boolean
  /** 上下文管理：落盘全文引用（{url, name, size, preview}） */
  external_ref?: any
  /** 上下文管理：手动压缩进行中的加载消息（Sola 对话输出） */
  isCompacting?: boolean
  /** 上下文管理：手动压缩完成消息（不进入发送给后端的对话历史） */
  is_compact_done?: boolean
  /** 上下文管理：压缩前历史归档折叠条（archived_boundary），记录被压缩条数 */
  archived_count?: number
  /** 上下文管理：压缩后保留的最近原文标记（界面折叠隐藏，仍发送给模型保持现场） */
  folded?: boolean
  timestamp?: number
}

export interface AgentSession {
  id: string
  title: string
  messages: AgentMessage[]
  uploadedDocs: Array<{ id: string; filename: string; filePath: string }>
  createdAt: number
  updatedAt: number
}

function dtoToSession(dto: any): AgentSession {
  const messages = Array.isArray(dto.messages) ? dto.messages : [];

  // 从历史消息附件中重建 uploadedDocs，确保刷新页面后附件仍可引用
  const uploadedDocs: Array<{ id: string; filename: string; filePath: string }> = [];
  const seenIds = new Set<string>();
  for (const msg of messages) {
    if (msg.attachments) {
      for (const att of msg.attachments) {
        const fid = att.fileId;
        if (fid && !seenIds.has(fid)) {
          seenIds.add(fid);
          uploadedDocs.push({
            id: fid,
            filename: att.name || fid,
            filePath: fid,
          });
        }
      }
    }
  }

  return {
    id: dto.id,
    title: dto.title,
    messages,
    uploadedDocs,
    createdAt: dto.createdAt ? new Date(dto.createdAt).getTime() : Date.now(),
    updatedAt: dto.updatedAt ? new Date(dto.updatedAt).getTime() : Date.now(),
  }
}

function sessionToSavePayload(session: AgentSession) {
  return {
    title: session.title,
    messages: session.messages,
  }
}

export const useAgentStore = defineStore('agent', () => {
  // State
  const sessions = ref<AgentSession[]>([])
  const currentSessionId = ref<string | null>(null)
  // Tracks which session is currently waiting for a streaming response.
  // null means no session is loading.
  const loadingSessionId = ref<string | null>(null)
  const connectionWarning = ref('')
  const tools = ref<any[]>([])
  const initialized = ref(false)

  // SOLA's Computer 面板状态（2026-08-09）
  const panelOpen = ref(false)
  const activeToolCallId = ref<string | null>(null)  // 气泡卡片 ↔ 清单 ↔ 执行区 高亮联动
  const flowWaiting = ref<any | null>(null)  // 断点等待态（form 事件设置，恢复时清空）

  // 上下文管理状态（三阶段，见 docs/上下文管理改造方案.md）
  const contextWarning = ref<{ level: string; percent_left: number; tokens: number; threshold: number } | null>(null)
  const compactFailures = ref(0)  // 连续自动压缩失败计数（用于提示手动压缩）
  const compacting = ref(false)   // 手动压缩进行中（前端展示「正在压缩」加载态 + 红色运行中按钮）
  const COMPACT_KEEP_ROUNDS = 3   // 与后端 settings.context_keep_recent_rounds 保持一致
  const MICRO_GAP_MS = 60 * 60 * 1000  // 闲置微压缩阈值（与后端 context_micro_gap_minutes 一致）
  const MICRO_KEEP_RECENT = 1     // 闲置清理保留最近工具结果数（与后端一致）
  const MICRO_CLEAR_THRESHOLD = 2000  // 闲置清理判定：content+data 超过该字符数才清空

  function togglePanelOpen() {
    panelOpen.value = !panelOpen.value
  }

  // 会话数量限制（防止 localStorage 溢出）
  const MAX_SESSIONS = 50

  // Per-session abort controllers so switching conversations does not kill
  // an in-flight stream for another session.
  const abortControllers = new Map<string, AbortController>()

  // Getters
  const currentSession = computed(() => {
    return sessions.value.find(s => s.id === currentSessionId.value) || null
  })

  const currentMessages = computed(() => {
    return currentSession.value?.messages || []
  })

  const sortedSessions = computed(() => {
    return [...sessions.value].sort((a, b) => b.updatedAt - a.updatedAt)
  })

  // Backwards-compatible global loading flag.
  const isLoading = computed(() => loadingSessionId.value !== null)

  // True only when the currently viewed session is the one generating a reply.
  const isCurrentSessionLoading = computed(() => {
    return loadingSessionId.value !== null && loadingSessionId.value === currentSessionId.value
  })

  // Actions
  async function initializeSessions() {
    if (initialized.value) return
    try {
      const dtos = await agentSessionsApi.list()
      if (dtos.length > 0) {
        sessions.value = dtos.map(dtoToSession)
        currentSessionId.value = sessions.value[0].id
        // 闲置微压缩：恢复最近会话时清理旧工具结果大内容
        microCompactIfStale(currentSession.value)
      } else {
        await createSession()
      }
    } catch (error: any) {
      console.error('Failed to load agent sessions:', error)
      // Fallback to a local-only session so the UI is not broken
      createLocalSession()
    } finally {
      initialized.value = true
    }
  }

  function createLocalSession(title: string = '新对话'): string {
    const id = `agent_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`
    const session: AgentSession = {
      id,
      title,
      messages: [],
      uploadedDocs: [],
      createdAt: Date.now(),
      updatedAt: Date.now(),
    }
    sessions.value.push(session)
    currentSessionId.value = id
    return id
  }

  function resetStore() {
    // Abort any in-flight streams
    abortControllers.forEach(controller => controller.abort())
    abortControllers.clear()

    sessions.value = []
    currentSessionId.value = null
    loadingSessionId.value = null
    connectionWarning.value = ''
    tools.value = []
    initialized.value = false
  }

  async function createSession(title: string = '新对话'): Promise<string> {
    try {
      // 检查会话数量限制，如果超过则自动删除最旧的会话
      if (sessions.value.length >= MAX_SESSIONS) {
        await cleanupOldestSessions()
      }
      
      const dto = await agentSessionsApi.create({ title, messages: [] })
      const session = dtoToSession(dto)
      sessions.value.push(session)
      currentSessionId.value = session.id
      return session.id
    } catch (error: any) {
      console.error('Failed to create session on server:', error)
      return createLocalSession(title)
    }
  }

  function switchSession(id: string) {
    currentSessionId.value = id
    // 闲置微压缩：长时间未更新的会话恢复时清理旧工具结果大内容
    microCompactIfStale(currentSession.value)
  }

  async function deleteSession(id: string) {
    const idx = sessions.value.findIndex(s => s.id === id)
    if (idx > -1) {
      sessions.value.splice(idx, 1)
    }
    if (currentSessionId.value === id) {
      currentSessionId.value = sessions.value.length > 0 ? sessions.value[0].id : null
    }
    try {
      await agentSessionsApi.delete(id)
    } catch (error: any) {
      console.error('Failed to delete session on server:', error)
    }
  }

  async function cleanupOldestSessions() {
    // 按更新时间排序，删除最旧的会话直到数量低于限制
    const sorted = [...sessions.value].sort((a, b) => a.updatedAt - b.updatedAt)
    const sessionsToDelete = sorted.slice(0, Math.ceil(MAX_SESSIONS * 0.1)) // 删除 10% 的旧会话
    
    for (const session of sessionsToDelete) {
      await deleteSession(session.id)
    }
  }

  function clearCurrentSession() {
    const session = currentSession.value
    if (session) {
      session.messages = []
      session.uploadedDocs = []
      session.updatedAt = Date.now()
      saveSession(session.id)
    }
  }

  // ---- 上下文管理（三阶段）----

  /**
   * 闲置微压缩（第一阶段）：会话闲置超过阈值后，把旧工具结果的大 content/data
   * 清空为占位文本（保留最近 1 个），仅保留轻量字段（generated_files/notice/job_id）。
   * 借鉴 Claude Code maybeTimeBasedMicrocompact。
   */
  function microCompactIfStale(session: AgentSession | null) {
    if (!session) return
    if (Date.now() - session.updatedAt < MICRO_GAP_MS) return
    const toolResults = session.messages.filter(
      m => m.role === 'tool' && m.type === 'tool_result'
    )
    if (toolResults.length <= MICRO_KEEP_RECENT) return
    const keepSet = new Set(toolResults.slice(-MICRO_KEEP_RECENT))
    let changed = false
    for (const m of session.messages) {
      if (m.role !== 'tool' || m.type !== 'tool_result' || keepSet.has(m)) continue
      const contentLen = (m.content || '').length
      const dataLen = JSON.stringify(m.data || '').length
      if (contentLen + dataLen <= MICRO_CLEAR_THRESHOLD) continue
      m.content = '[旧工具结果已清理]'
      const keepData: any = {}
      if (m.generated_files) keepData.generated_files = m.generated_files
      if (m.notice) keepData.notice = m.notice
      if (m.job_id) keepData.job_id = m.job_id
      m.data = Object.keys(keepData).length ? keepData : undefined
      changed = true
    }
    if (changed) {
      session.updatedAt = Date.now()
      saveSession(session.id)
    }
  }

  /**
   * 应用压缩结果（手动压缩与 SSE compaction 事件共用）：
   * 消息流重组为「压缩边界 + 摘要消息 + 保留的最近 COMPACT_KEEP_ROUNDS 轮原文」，
   * 手动压缩路径的完成消息追加到**最末**（最新位置，位于保留消息之后），
   * 自动压缩路径（SSE compaction）无完成消息。
   *
   * @param leadingMsg 手动压缩路径的「完成消息」（原进行中消息原地转成），
   *                   置于消息流最末（对话底部）；自动压缩路径不传。
   */
  function applyCompaction(
    summary: string,
    compactedCount = 0,
    keptCount = 0,
    leadingMsg?: AgentMessage
  ) {
    const session = currentSession.value
    if (!session) return
    const msgs = session.messages
    const userIdx: number[] = []
    msgs.forEach((m, i) => { if (m.role === 'user') userIdx.push(i) })
    let start = 0
    if (userIdx.length > COMPACT_KEEP_ROUNDS) {
      start = userIdx[userIdx.length - COMPACT_KEEP_ROUNDS]
    }
    // 保留段排除压缩进行中/完成消息本身（避免完成消息在数组中出现两次）
    const kept = msgs.slice(start).filter(m => !m.isCompacting && !m.is_compact_done)
    // 保留的最近原文界面折叠隐藏（folded）：仍留在消息数组（发送给模型保持现场），
    // 但不再平铺显示——压缩后界面只保留 边界条/折叠条/摘要/完成消息，观感清爽。
    kept.forEach(m => { m.folded = true })
    // 边界提示条：手动路径已有完成消息（含统计）→ 纯语义提示；自动路径保留统计
    const boundary: AgentMessage = {
      role: 'assistant',
      type: 'compact_boundary',
      content: leadingMsg
        ? '📄 以下为压缩后的对话'
        : `📄 已压缩 ${compactedCount} 条历史消息${keptCount ? `，保留最近 ${keptCount} 条` : ''}`,
      timestamp: Date.now(),
    }
    const summaryMsg: AgentMessage = {
      role: 'user',
      content: `以下是此前对话的压缩摘要（较早的历史已压缩，最近 ${COMPACT_KEEP_ROUNDS} 轮保留原文）。请基于摘要与保留的最近消息继续回答，不要复述摘要内容。\n\n${summary}`,
      is_compact_summary: true,
      timestamp: Date.now(),
    }
    // 压缩前历史归档折叠条（方案 B：后端已落盘 pre_compact_messages.json，
    // 前端点击展开时经 /compacted-history 拉取渲染；不发送给后端）。
    // 显示条数 = 被压缩 + 保留原文总数（本例 user 轮 ≤3 时 compacted 可能为 0，
    // 但用户看到平铺的原文都应收进折叠条）。
    const archivedTotal = (compactedCount || 0) + (keptCount || 0) + kept.length
    const archivedBoundary: AgentMessage = {
      role: 'assistant',
      type: 'archived_boundary',
      content: `📁 已折叠 ${archivedTotal} 条历史消息，点击展开查看`,
      archived_count: archivedTotal,
      timestamp: Date.now(),
    }
    session.messages = [
      boundary,
      archivedBoundary,
      summaryMsg,
      ...kept,
      ...(leadingMsg ? [leadingMsg] : []),
    ]
    session.updatedAt = Date.now()
    contextWarning.value = null
    compactFailures.value = 0
  }

  /**
   * 手动压缩（第三阶段）：调用 POST /api/v2/agent/compact 生成摘要并替换本地消息。
   * 进行中：Sola 先输出一条「🔄 正在压缩对话，请稍等...」加载消息（isCompacting）；
   * 完成后原地转为「✅ 已压缩对话...」完成消息；失败转为错误消息。
   */
  async function compactConversation(instructions?: string) {
    const session = currentSession.value
    if (!session) return
    if (compacting.value) return  // 压缩进行中防重复点击
    if (session.messages.filter(m => m.role !== 'tool').length < 2) {
      ElMessage.info('对话太短，无需压缩')
      return
    }
    compacting.value = true
    // 进行中消息（压缩完成后整体重建再落库，避免中间态入库）
    const pendingMsg: AgentMessage = {
      role: 'assistant',
      type: 'content',
      content: '🔄 正在压缩对话，请稍等...',
      isCompacting: true,
      timestamp: Date.now(),
    }
    session.messages.push(pendingMsg)
    session.updatedAt = Date.now()
    try {
      // 压缩摘要生成可能较慢（长对话/慢模型），覆盖 axios 全局 30s 超时，
      // 与后端模型调用 timeout=300s 对齐（见 providers.py build_chat_model）
      const resp = await client.post('/agent/compact', {
        sessionId: session.id,
        instructions,
      }, { timeout: 300000 })
      const data = resp.data
      // 进行中消息 → 完成消息
      pendingMsg.isCompacting = false
      pendingMsg.is_compact_done = true
      pendingMsg.content =
        `✅ 已压缩对话，本次压缩已完成！\n\n` +
        `您可以继续处理业务（压缩了 ${data.compacted_count} 条历史消息，` +
        `保留最近 ${data.kept_count} 条，较早内容已归档为上下文摘要）`
      pendingMsg.timestamp = Date.now()
      applyCompaction(data.summary, data.compacted_count, data.kept_count, pendingMsg)
      await saveSession(session.id)
      ElMessage.success(
        `已压缩对话：${data.compacted_count} 条历史 → 摘要 + ${data.kept_count} 条最近消息`
      )
    } catch (error: any) {
      // 进行中消息 → 错误消息（超时给出更友好提示）
      const isTimeout =
        error?.code === 'ECONNABORTED' ||
        /timeout/i.test(error?.message || '') ||
        /超时/i.test(error?.message || '')
      const errMsg = isTimeout
        ? '压缩超时（摘要生成较慢）。请稍后重试，或先清空部分历史再压缩'
        : error?.message || '请稍后重试'
      pendingMsg.isCompacting = false
      pendingMsg.content = `❌ 压缩失败：${errMsg}`
      await saveSession(session.id)
      ElMessage.error(`压缩失败: ${errMsg}`)
    } finally {
      compacting.value = false
    }
  }

  function updateSessionTitle(title: string) {
    const session = currentSession.value
    if (session) {
      session.title = title
      session.updatedAt = Date.now()
      saveSession(session.id)
    }
  }

  function ensureSession(): AgentSession {
    if (!currentSession.value) {
      createSession()
    }
    return currentSession.value!
  }

  function addUserMessage(content: string) {
    const session = ensureSession()
    session.messages.push({ role: 'user', content, timestamp: Date.now() })
    session.updatedAt = Date.now()
  }

  function addUploadedDoc(doc: { id: string; filename: string; filePath: string }) {
    const session = ensureSession()
    if (!session.uploadedDocs.find(d => d.id === doc.id)) {
      session.uploadedDocs.push(doc)
      session.updatedAt = Date.now()
    }
  }

  async function saveSession(sessionId: string) {
    const session = sessions.value.find(s => s.id === sessionId)
    if (!session) return
    try {
      await agentSessionsApi.update(sessionId, sessionToSavePayload(session))
    } catch (error: any) {
      console.error('Failed to save session:', error)
    }
  }

  async function sendMessage(text: string, model?: string, attachments?: MessageAttachment[]) {
    const session = ensureSession()
    loadingSessionId.value = session.id
    connectionWarning.value = ''

    // Auto-title from first user message
    if (session.messages.length === 0 && session.title === '新对话') {
      session.title = text.slice(0, 20) + (text.length > 20 ? '...' : '')
    }

    session.messages.push({ role: 'user', content: text, attachments, timestamp: Date.now() })
    session.updatedAt = Date.now()

    // Persist the user message immediately
    await saveSession(session.id)

    // Build conversation (exclude tool messages for API)
    const conversation = session.messages
      .filter(m => m.role !== 'tool' && m.type !== 'compact_boundary' && m.type !== 'archived_boundary' && !m.is_compact_done)
      .map(m => ({ role: m.role, content: m.content }))

    // 附件上下文跨轮次保留：汇总已上传文档与历史消息附件中的 fileIds，
    // 确保后续提问仍能引用本会话此前上传过的所有文件。
    const fileIds = Array.from(new Set([
      ...session.uploadedDocs.map(d => d.id),
      ...session.messages.flatMap(m => (m.attachments || []).map(a => a.fileId)),
    ]))

    const controller = new AbortController()
    abortControllers.set(session.id, controller)
    const timeoutId = setTimeout(() => {
      const ctrl = abortControllers.get(session.id)
      if (ctrl) {
        ctrl.abort()
        connectionWarning.value = '请求超时，可能是模型正在加载到显存，请稍后再试'
      }
    }, 300000)

    // 未显式指定模型时，不向前端传递 model 字段，由后端使用 default_chat_model，
    // 避免普通用户因本地 localStorage 中过期/无效的模型配置导致无回复。
    // sessionId 必须携带：本体 FSM 以其为键持久化状态（暂停/恢复断点续传）。
    const payload: Record<string, any> = { messages: conversation, stream: true, fileIds, sessionId: session.id }
    if (model) {
      payload.model = model
    }

    try {
      const token = localStorage.getItem('sola_token')
      const response = await fetch('/api/v2/agent/chat', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify(payload),
        signal: controller.signal,
      })

      clearTimeout(timeoutId)

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}))
        throw new Error(errData.error?.message || `HTTP ${response.status}`)
      }

      const reader = response.body?.getReader()
      if (!reader) throw new Error('No response body')

      const decoder = new TextDecoder()
      let buffer = ''
      let receivedAny = false
      let saveTimer: ReturnType<typeof setTimeout> | null = null

      function scheduleSave() {
        if (!saveTimer) {
          saveTimer = setTimeout(async () => {
            saveTimer = null
            await saveSession(session.id)
          }, 300)
        }
      }

      async function flushAndSave() {
        if (saveTimer) {
          clearTimeout(saveTimer)
          saveTimer = null
        }
        await saveSession(session.id)
      }

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        receivedAny = true
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const data = line.slice(6)
            if (data === '[DONE]') continue

            try {
              const chunk = JSON.parse(data)
              if (chunk.type === 'content') {
                if (connectionWarning.value) connectionWarning.value = ''
                const lastMsg = session.messages[session.messages.length - 1]
                if (lastMsg && lastMsg.role === 'assistant' && lastMsg.type === 'content') {
                  lastMsg.content += chunk.content
                } else {
                  session.messages.push({
                    role: 'assistant',
                    content: chunk.content,
                    type: 'content',
                    timestamp: Date.now(),
                  })
                }
                session.updatedAt = Date.now()
                scheduleSave()
              } else if (chunk.type === 'tool_call') {
                if (connectionWarning.value) connectionWarning.value = ''
                if (saveTimer) {
                  clearTimeout(saveTimer)
                  saveTimer = null
                }
                await saveSession(session.id)
                session.messages.push({
                  role: 'tool',
                  content: chunk.content,
                  type: 'tool_call',
                  data: chunk.data,
                  timestamp: Date.now(),
                })
                await saveSession(session.id)
              } else if (chunk.type === 'tool_result') {
                if (connectionWarning.value) connectionWarning.value = ''
                await flushAndSave()
                session.messages.push({
                  role: 'tool',
                  content: chunk.content,
                  type: 'tool_result',
                  data: chunk.data,
                  generated_files: chunk.generated_files || [],
                  job_id: chunk.job_id || undefined,
                  notice: chunk.notice || '',
                  tool_call_id: chunk.tool_call_id || undefined,
                  preview_only: chunk.preview_only || undefined,
                  external_ref: chunk.external_ref || undefined,
                  timestamp: Date.now(),
                })
                await saveSession(session.id)
              } else if (chunk.type === 'compaction') {
                // 自动压缩成功：替换本地消息历史（边界 + 摘要 + 保留最近轮）
                if (connectionWarning.value) connectionWarning.value = ''
                await flushAndSave()
                applyCompaction(chunk.summary || '', chunk.compacted_count || 0, chunk.kept_count || 0)
                await saveSession(session.id)
              } else if (chunk.type === 'context_warning') {
                // 预算预警（第三阶段）
                contextWarning.value = {
                  level: chunk.level || 'warning',
                  percent_left: chunk.percent_left ?? 0,
                  tokens: chunk.tokens ?? 0,
                  threshold: chunk.threshold ?? 0,
                }
              } else if (chunk.type === 'form') {
                if (connectionWarning.value) connectionWarning.value = ''
                await flushAndSave()
                session.messages.push({
                  role: 'assistant',
                  content: chunk.question || '请补充以下信息',
                  type: 'form',
                  data: chunk,
                  timestamp: Date.now(),
                })
                await saveSession(session.id)
              } else if (chunk.type === 'final') {
                await flushAndSave()
                session.messages.push({
                  role: 'assistant',
                  content: chunk.content,
                  type: 'final',
                  timestamp: Date.now(),
                })
                await saveSession(session.id)
              } else if (chunk.type === 'error') {
                await flushAndSave()
                session.messages.push({
                  role: 'assistant',
                  content: `❌ 出错：${chunk.content}`,
                  type: 'final',
                  timestamp: Date.now(),
                })
                await saveSession(session.id)
              }
              session.updatedAt = Date.now()
            } catch {
              // Ignore parse errors
            }
          }
        }
      }

      await flushAndSave()

      if (!receivedAny) {
        session.messages.push({
          role: 'assistant',
          content: '抱歉，没有收到任何回复。请检查模型是否已加载。',
          type: 'final',
          timestamp: Date.now(),
        })
        await saveSession(session.id)
      }
    } catch (error: any) {
      clearTimeout(timeoutId)
      if (error.name === 'AbortError') {
        session.messages.push({
          role: 'assistant',
          content: '⏹ 生成已停止。',
          type: 'final',
          timestamp: Date.now(),
        })
      } else {
        ElMessage.error(`请求失败: ${error.message}`)
        session.messages.push({
          role: 'assistant',
          content: `❌ 请求失败：${error.message}。请检查服务状态。`,
          type: 'final',
          timestamp: Date.now(),
        })
      }
      console.error(error)
      await saveSession(session.id)
    } finally {
      // Only clear the loading flag if this session is still the one being tracked.
      if (loadingSessionId.value === session.id) {
        loadingSessionId.value = null
      }
      abortControllers.delete(session.id)
      session.updatedAt = Date.now()
      // uploadedDocs 保留在本会话中，后续提问继续携带 fileIds；
      // 仅在用户主动删除附件、清空会话或新建会话时清空。
    }
  }

  function abort(sessionId?: string) {
    const targetId = sessionId || loadingSessionId.value
    if (!targetId) return

    const ctrl = abortControllers.get(targetId)
    if (ctrl) {
      ctrl.abort()
      abortControllers.delete(targetId)
    }
    if (loadingSessionId.value === targetId) {
      loadingSessionId.value = null
    }
  }

  async function fetchTools() {
    try {
      const response = await client.get('/agent/tools')
      tools.value = response.data || []
    } catch {
      // Ignore
    }
  }

  return {
    sessions,
    currentSessionId,
    loadingSessionId,
    isLoading,
    isCurrentSessionLoading,
    connectionWarning,
    tools,
    initialized,
    panelOpen,
    activeToolCallId,
    flowWaiting,
    contextWarning,
    compactFailures,
    compacting,
    togglePanelOpen,
    currentSession,
    currentMessages,
    sortedSessions,
    initializeSessions,
    createSession,
    switchSession,
    deleteSession,
    clearCurrentSession,
    updateSessionTitle,
    addUserMessage,
    addUploadedDoc,
    sendMessage,
    saveSession,
    abort,
    fetchTools,
    resetStore,
    microCompactIfStale,
    applyCompaction,
    compactConversation,
  }
})
