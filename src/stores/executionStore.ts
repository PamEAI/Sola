import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { ExecutionStep, PanelTimelineItem } from '../types/index.js'

/**
 * SOLA's Computer 执行区 Store。
 * 维护工具调用/结果执行历史栈（跨轮不清空，仅新建会话清空），
 * 支持从 agent_sessions.messages 重建（tool_call / tool_result 原始事件已持久化）。
 */
export const useExecutionStore = defineStore('execution', () => {
  const steps = ref<ExecutionStep[]>([])
  const activeStepId = ref<string | null>(null)

  const activeStep = computed(() => {
    return steps.value.find(s => s.id === activeStepId.value) || null
  })

  function toolNameOf(tc: any, fallback = 'tool'): string {
    // 兼容多种事件形态：LangChain tc{name} / FSM{data.name} / 已有 tool_name 字段
    return tc?.tool_name || tc?.name || tc?.data?.tool_name || tc?.data?.name || tc?.data?.tool_id || fallback
  }

  function toolCallIdOf(tc: any): string | null {
    // exec_id = 工具:步骤（FSM 剧本内唯一，同工具多步骤可区分）；
    // ReAct 用 data.id（LangChain call id）
    return tc?.id || tc?.tool_call_id || tc?.data?.id || tc?.data?.exec_id || tc?.data?.tool_id || null
  }

  function pushToolCall(tc: any): string {
    const id = toolCallIdOf(tc) || `tc_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
    const params = tc.parameters !== undefined ? tc.parameters : (tc.data?.parameters ?? {})
    const existing = steps.value.find(s => s.id === id)
    if (existing) {
      existing.status = 'calling'
      activeStepId.value = id
      return id
    }
    const step: ExecutionStep = {
      id,
      toolName: toolNameOf(tc),
      title: tc.title,
      code: tc.code,
      parameters: params,
      status: 'calling',
    }
    steps.value.push(step)
    activeStepId.value = id
    return id
  }

  function pushToolResult(tr: any) {
    const id = tr.tool_call_id || tr.id || tr.data?.tool_call_id || tr.data?.step || tr.data?.tool_id
    const step = id ? steps.value.find(s => s.id === id) : undefined
    const raw = tr.output !== undefined ? tr.output : (tr.data?.result ?? tr.data ?? tr.content)
    const hasError = tr.error !== undefined || (tr.data && tr.data.error) || (tr.error !== undefined)
    if (step) {
      step.output = typeof raw === 'string' ? raw : JSON.stringify(raw, null, 2)
      step.status = hasError ? 'error' : 'success'
      if (hasError) step.error = String(hasError === true ? tr.error : hasError)
      activeStepId.value = step.id
      return
    }
    // 无匹配 id（老会话/缺字段）：按顺序追加，但优先沿用上一条 tool_call 的工具名
    const lastCall = [...steps.value].reverse().find(s => s.status === 'calling')
    steps.value.push({
      id: `tr_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
      toolName: lastCall?.toolName || toolNameOf(tr.data),
      output: typeof raw === 'string' ? raw : JSON.stringify(raw, null, 2),
      status: hasError ? 'error' : 'success',
    })
  }

  function setActive(id: string | null) {
    activeStepId.value = id
  }

  function clear() {
    steps.value = []
    activeStepId.value = null
  }

  /** 从持久化消息重建执行历史（刷新/切换会话时调用）。 */
  function rebuildFromMessages(msgs: any[]) {
    clear()
    for (const msg of msgs || []) {
      if (msg?.type === 'tool_call') pushToolCall(msg)
      else if (msg?.type === 'tool_result') pushToolResult(msg)
    }
  }

  /** 生成清单 timeline 数据（工具调用列表，按消息顺序）。 */
  function buildTimeline(msgs: any[]): PanelTimelineItem[] {
    const items: PanelTimelineItem[] = []
    for (const msg of msgs || []) {
      if (msg?.type === 'tool_call') {
        items.push({
          id: toolCallIdOf(msg) || `tc_${items.length}`,
          tool_name: toolNameOf(msg),
          title: msg.title,
          code: msg.code,
          parameters: msg.parameters !== undefined ? msg.parameters : (msg.data?.parameters ?? {}),
          status: 'calling',
        })
      } else if (msg?.type === 'tool_result') {
        const last = items[items.length - 1]
        const rid = msg.tool_call_id || msg.data?.tool_call_id || msg.data?.step || msg.data?.tool_id || msg.id
        const match = last && (rid != null && last.id === rid)
        const raw = msg.output !== undefined ? msg.output : (msg.data?.result ?? msg.data ?? '')
        if (match) {
          last.status = msg.error ? 'error' : 'success'
          last.output = typeof raw === 'string' ? raw : JSON.stringify(raw, null, 2)
          if (msg.error) last.error = String(msg.error)
        } else {
          items.push({
            id: `tr_${items.length}`,
            tool_name: last?.tool_name || msg.data?.tool_name || msg.data?.name || 'tool',
            output: typeof raw === 'string' ? raw : JSON.stringify(raw, null, 2),
            status: msg.error ? 'error' : 'success',
          })
        }
      }
    }
    return items
  }

  return {
    steps,
    activeStepId,
    activeStep,
    pushToolCall,
    pushToolResult,
    setActive,
    clear,
    rebuildFromMessages,
    buildTimeline,
  }
})
