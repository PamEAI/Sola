import client from './client.js';

export interface SystemStatus {
  status: string;
  version: string;
  database: string;
  llm: {
    connected: boolean;
    host: string;
  };
  models: any[];
  timestamp: string;
}

export const systemApi = {
  getStatus: () => client.get<SystemStatus>('/system/status').then(r => r.data),
  getConfig: () => client.get<Record<string, string>>('/system/config').then(r => r.data),
  updateConfig: (data: Record<string, string>) => client.put('/system/config', data).then(r => r.data),
  getLogs: (params?: { level?: string; limit?: number; offset?: number }) =>
    client.get('/system/logs', { params }).then(r => r.data),
  health: () => client.get('/system/health').then(r => r.data),
};
