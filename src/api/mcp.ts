import client from './client.js'

export interface MCPServerConfig {
  id: string
  name: string
  description?: string
  transport: 'stdio' | 'sse'
  command?: string
  args?: string[]
  url?: string
  env?: Record<string, string>
  headers?: Record<string, string>
  is_active: boolean
  created_at?: string
}

export interface MCPServerCreate {
  name: string
  description?: string
  transport: 'stdio' | 'sse'
  command?: string
  args?: string[]
  url?: string
  env?: Record<string, string>
  headers?: Record<string, string>
  is_active?: boolean
}

export const mcpApi = {
  list: () => client.get<MCPServerConfig[]>('/admin/mcp-servers').then(r => r.data),

  create: (data: MCPServerCreate) =>
    client.post<{ id: string; name: string }>('/admin/mcp-servers', data).then(r => r.data),

  update: (id: string, data: Partial<MCPServerCreate>) =>
    client.put<{ id: string }>(`/admin/mcp-servers/${id}`, data).then(r => r.data),

  delete: (id: string) =>
    client.delete<{ id: string }>(`/admin/mcp-servers/${id}`).then(r => r.data),

  discover: (id: string) =>
    client
      .post<{
        server_id: string
        status: string
        tools: Array<{
          name: string
          description?: string
          inputSchema?: object
        }>
        imported_tool_ids: string[]
      }>(`/admin/mcp-servers/${id}/discover`)
      .then(r => r.data),
}
