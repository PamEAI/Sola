export type ToolType =
  | 'doc2md'
  | 'table2data'
  | 'meeting'
  | 'docdiff'
  | 'report'
  | 'contract'
  | 'email'
  | 'general'

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  reasoningContent?: string
  images?: string[]
  timestamp: Date
  toolCalls?: ToolCall[]
}

export interface ToolCall {
  name: string
  parameters: Record<string, unknown>
  result?: string
}

export interface IntentResult {
  intent: ToolType
  confidence: number
  reason: string
  parameters: Record<string, unknown>
}

export interface ChatSession {
  id: string
  title: string
  toolType: ToolType
  messages: ChatMessage[]
  createdAt: Date
  updatedAt: Date
}

export interface ToolInfo {
  id: ToolType
  name: string
  description: string
  icon: string
  image: string
  examples: string[]
  color: string
}

export interface SystemStatus {
  llmConnected: boolean
  modelLoaded: boolean
  modelName: string
  device: 'cuda' | 'mps' | 'cpu'
  cpuInfo?: CPUInfo
}

export interface CPUInfo {
  name: string
  cores: number
  threads: number
  usage: number
  memoryTotal: number
  memoryFree: number
}

export interface UploadedFile {
  id: string
  name: string
  size: number
  type: string
  url: string
  preview?: string
}

export interface StreamChunk {
  type: 'chunk' | 'reasoning' | 'tool_call' | 'result' | 'error' | 'done'
  content: string
  toolName?: string
  toolParams?: Record<string, unknown>
  done?: boolean
}

/**
 * 8大办公工具 - 围绕 Qwen3-VL 2B (128K上下文 + Vision + Tools + Thinking) 设计
 * 核心定位：本地离线、视觉理解、长文档处理、隐私安全
 */
export const TOOLS: ToolInfo[] = [
  {
    id: 'doc2md',
    name: '文档转录手',
    description: '截图、扫描PDF、照片一键转为可编辑的Markdown文档，保留表格/标题/代码块等完整格式。利用模型Vision能力精准识别图文混排内容。',
    icon: 'DocumentCopy',
    image: '/tool-doc2md.jpg',
    examples: ['把这张截图转成Markdown格式', '这个扫描PDF帮我转成可编辑的文档'],
    color: '#00b6a1'
  },
  {
    id: 'table2data',
    name: '表格提取器',
    description: '从截图或照片中的表格提取为结构化数据，输出CSV/Excel/Markdown格式。利用Vision能力精准识别单元格边界与内容。',
    icon: 'Grid',
    image: '/tool-table.jpg',
    examples: ['提取这张图片里的表格为CSV', '把截图中的数据表转成Excel'],
    color: '#33c4b0'
  },
  {
    id: 'meeting',
    name: '会议纪要官',
    description: '粘贴会议录音转写稿或要点，自动生成结构化会议纪要、待办事项和决策记录。利用128K长上下文处理超长会议全文。',
    icon: 'ChatDotSquare',
    image: '/tool-meeting.jpg',
    examples: ['生成会议纪要，包含待办和决策', '从这段会议录音文字稿提取action items'],
    color: '#54cebd'
  },
  {
    id: 'docdiff',
    name: '文档对比器',
    description: '将两份文档同时载入，逐段对比差异，高亮增删改内容，生成对比报告。利用128K上下文窗口一次性装载两份长文档。',
    icon: 'ScaleToOriginal',
    image: '/tool-compare.jpg',
    examples: ['对比这两个版本有什么不同', '找出文档B相比文档A修改了哪些'],
    color: '#008172'
  },
  {
    id: 'report',
    name: '报告速读机',
    description: '将整份长报告/白皮书/年报一次性塞入，提取核心数据、关键结论和执行摘要。利用128K长上下文优势完整理解超长报告。',
    icon: 'DataAnalysis',
    image: '/tool-report.jpg',
    examples: ['总结这份年报的核心数据和结论', '这份50页报告的执行摘要是什么'],
    color: '#00a693'
  },
  {
    id: 'contract',
    name: '合同审阅员',
    description: '上传扫描版合同PDF，自动标注风险条款、关键义务、付款节点和违约责任，生成审阅摘要。Vision读图 + Thinking推理。',
    icon: 'Checked',
    image: '/tool-contract.jpg',
    examples: ['审阅这份合同有哪些风险条款', '提取合同中的付款节点和违约责任'],
    color: '#006459'
  },

  {
    id: 'email',
    name: '邮件起草人',
    description: '根据简要要点快速起草专业商务邮件，支持正式/半正式/简洁等多种语气。支持中英文邮件格式。',
    icon: 'Message',
    image: '/tool-email.jpg',
    examples: ['起草一封请假邮件', '根据要点写一封项目进度汇报邮件'],
    color: '#004c44'
  }
]

// ── SOLA's Computer（Agent 右侧工作区面板）类型（2026-08-09） ──

export type StepStatus = 'pending' | 'calling' | 'running' | 'success' | 'error'

export interface ExecutionStep {
  id: string
  toolName: string
  title?: string
  code?: string
  parameters?: any
  output?: string
  error?: string
  status: StepStatus
}

export interface PanelTimelineItem {
  id: string
  tool_name: string
  title?: string
  code?: string
  parameters?: any
  status: 'pending' | 'calling' | 'success' | 'error'
  output?: string
  error?: string
}

export interface ArtifactData {
  name: string
  url: string
  size?: number
  type?: string
  preview?: 'image' | 'file'
}

export interface TreeNode {
  name: string
  path: string
  type: 'dir' | 'file'
  size?: number
  mime?: string
  children?: TreeNode[]
}
