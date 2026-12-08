import client from './client'

export interface AgentTool {
  id: string
  tool_id: string
  name: string
  domain?: string
  sub_domain?: string
  tags?: string[]
  trigger_keywords: string
  trigger_patterns?: string[]
  description: string
  when_to_use?: string
  examples?: { query: string; params: Record<string, any> }[]
  variables?: { name: string; type: string; description: string; required: boolean }[]
  instructions?: string
  implementation_type: 'prompt' | 'function' | 'api' | 'workflow'
  model_override?: string
  task_type?: string
  scope?: 'general' | 'ontology'
  bound_ontology?: string
  parameters?: object
  response_schema?: object
  runtime_config?: object
  is_builtin: boolean
  is_clonable: boolean
  status: 'active' | 'inactive'
  priority: number
  version: string
  owner_role?: string
  icon?: string
  color?: string
  usage_count: number
  last_used_at?: string
  created_at?: string
  updated_at?: string
}

export interface ToolCreateRequest {
  tool_id: string
  name: string
  domain?: string
  sub_domain?: string
  tags?: string[]
  trigger_keywords: string
  trigger_patterns?: string[]
  description: string
  when_to_use?: string
  examples?: { query: string; params: Record<string, any> }[]
  variables?: { name: string; type: string; description: string; required: boolean }[]
  instructions?: string
  implementation_type?: string
  model_override?: string
  task_type?: string
  scope?: string
  bound_ontology?: string
  auto_create_route?: boolean
  parameters?: object
  response_schema?: object
  runtime_config?: object
  status?: string
  priority?: number
  version?: string
  owner_role?: string
  icon?: string
  color?: string
}

export interface ToolUpdateRequest extends Partial<ToolCreateRequest> {}

export interface MatchRequest {
  query: string
  domain_hint?: string
  top_k?: number
}

export interface MatchResult {
  tool_id: string
  name: string
  description: string
  priority: number
  score: number
  match_reason: string
}

export interface ToolTemplate {
  template_id: string
  name: string
  description: string
  category: string
  icon?: string
  color?: string
}

export interface ToolTemplateDetail extends ToolTemplate {
  tool: ToolCreateRequest
}

export interface GenerateToolRequest {
  description: string
  domain_hint?: string
}

export async function listAgentTools(domain?: string): Promise<AgentTool[]> {
  const res = await client.get('/admin/tools', { params: { domain } })
  return res.data
}

export async function getAgentTool(toolId: string): Promise<AgentTool> {
  const res = await client.get(`/admin/tools/${toolId}`)
  return res.data
}

export async function createAgentTool(data: ToolCreateRequest): Promise<AgentTool> {
  const res = await client.post('/admin/tools', data)
  return res.data
}

export async function updateAgentTool(toolId: string, data: ToolUpdateRequest): Promise<AgentTool> {
  const res = await client.put(`/admin/tools/${toolId}`, data)
  return res.data
}

export async function deleteAgentTool(toolId: string): Promise<void> {
  await client.delete(`/admin/tools/${toolId}`)
}

export async function matchAgentTools(data: MatchRequest): Promise<MatchResult[]> {
  const res = await client.post('/admin/tools/match', data)
  return res.data
}

export async function testAgentTool(toolId: string, params: object): Promise<any> {
  const res = await client.post(`/admin/tools/${toolId}/test`, params)
  return res.data
}

export async function listToolTemplates(): Promise<ToolTemplate[]> {
  const res = await client.get('/admin/tools/templates')
  return res.data
}

export async function getToolTemplate(templateId: string): Promise<ToolTemplateDetail> {
  const res = await client.get(`/admin/tools/templates/${templateId}`)
  return res.data
}

export async function generateTool(data: GenerateToolRequest): Promise<ToolCreateRequest> {
  const res = await client.post('/admin/tools/generate', data)
  return res.data
}

export async function cloneAgentTool(toolId: string, newToolId: string, newName?: string): Promise<AgentTool> {
  const res = await client.post(`/admin/tools/${toolId}/clone`, {
    new_tool_id: newToolId,
    new_name: newName,
  })
  return res.data
}

export async function importAgentTool(data: object): Promise<AgentTool> {
  const res = await client.post('/admin/tools/import', data)
  return res.data
}

export async function exportAgentTool(toolId: string, format: 'json' | 'markdown'): Promise<{ tool_id: string; format: string; content: string }> {
  const res = await client.get(`/admin/tools/${toolId}/export`, { params: { format } })
  return res.data
}
