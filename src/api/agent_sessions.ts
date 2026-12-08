import client from './client'

export interface AgentSessionDto {
  id: string
  title: string
  messages: any[]
  createdAt: string
  updatedAt: string
}

export const agentSessionsApi = {
  list(): Promise<AgentSessionDto[]> {
    return client.get('/agent/sessions').then(res => res.data)
  },

  create(data: { title?: string; messages?: any[] } = {}): Promise<AgentSessionDto> {
    return client.post('/agent/sessions', data).then(res => res.data)
  },

  get(id: string): Promise<AgentSessionDto> {
    return client.get(`/agent/sessions/${id}`).then(res => res.data)
  },

  update(id: string, data: { title?: string; messages?: any[] }): Promise<AgentSessionDto> {
    return client.put(`/agent/sessions/${id}`, data).then(res => res.data)
  },

  delete(id: string): Promise<{ deleted: string }> {
    return client.delete(`/agent/sessions/${id}`).then(res => res.data)
  },
}
