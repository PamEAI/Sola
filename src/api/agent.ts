import client from './client'

export interface UploadedAgentFile {
  id: string
  filename: string
  filePath: string
}

export const agentApi = {
  upload(files: File[], onProgress?: (progress: number) => void): Promise<UploadedAgentFile[]> {
    const formData = new FormData()
    files.forEach(file => formData.append('files', file))
    return client.post('/agent/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (progressEvent) => {
        if (progressEvent.total && progressEvent.total > 0) {
          const percent = Math.round((progressEvent.loaded * 100) / progressEvent.total)
          onProgress?.(percent)
        }
      },
    }).then(res => res.data)
  },

  // ── SOLA's Computer 面板数据（2026-08-09） ──

  /** 聚合会话「生成文件」产物列表（Tab5）。 */
  sessionArtifacts(sessionId: string): Promise<Array<{ name: string; url: string; size?: number; type?: string }>> {
    return client.get(`/agent/sessions/${sessionId}/artifacts`).then(res => res.data)
  },

  /** 工作区目录树（Tab4）。 */
  workspaceTree(jobId: string): Promise<{ tree: any; stats: Record<string, any>; history: any[] }> {
    return client.get(`/agent/workspace/${jobId}/tree`).then(res => res.data)
  },

  /** 工作区文件预览（文本/图片 base64）。 */
  workspaceFilePreview(jobId: string, path: string): Promise<{ path: string; type: string; content: string; mime?: string }> {
    return client.get(`/agent/workspace/${jobId}/file`, { params: { path, preview: true } }).then(res => res.data)
  },

  /** 压缩前历史归档（方案 B：折叠展开数据源）。 */
  compactedHistory(sessionId: string): Promise<{ archived: { archived_at: string; compacted_count: number; messages: Array<{ role: string; content: string }> } | null }> {
    return client.get(`/agent/sessions/${sessionId}/compacted-history`).then(res => res.data)
  },
}
