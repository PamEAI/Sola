import client from './client.js';

export interface AvailableModel {
  id: string;
  name: string;
  baseUrl: string;
  apiKey?: string;
  apiKeyMasked?: string;
  extraHeaders?: Record<string, string> | null;
  isActive: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface ModelRouteConfig {
  taskType: string;
  primaryModel: string;
  fallbackModel?: string;
  temperature: number;
}

export const modelsApi = {
  getList: () => client.get<any[]>('/models').then(r => r.data),
  getAvailable: () => client.get<AvailableModel[]>('/models/available').then(r => r.data),
  createAvailable: (data: Omit<AvailableModel, 'id' | 'createdAt' | 'updatedAt'>) =>
    client.post('/models/available', data).then(r => r.data),
  updateAvailable: (id: string, data: Partial<Omit<AvailableModel, 'id' | 'createdAt' | 'updatedAt'>>) =>
    client.put(`/models/available/${id}`, data).then(r => r.data),
  deleteAvailable: (id: string) => client.delete(`/models/available/${id}`).then(r => r.data),
  testConnection: (baseUrl: string, apiKey?: string, modelName?: string, extraHeaders?: Record<string, string> | null) =>
    client.post('/models/available/test', { baseUrl, apiKey, modelName, extraHeaders }).then(r => r.data),
  testConnectionById: (id: string) =>
    client.post(`/models/available/${id}/test`).then(r => r.data),
  getRoutes: () => client.get<ModelRouteConfig[]>('/models/routes').then(r => r.data),
  getRouteTaskTypes: () => client.get<string[]>('/models/route-task-types').then(r => r.data),
  updateRoutes: (data: ModelRouteConfig[]) => client.put('/models/routes', data).then(r => r.data),
  getModel: (name: string) => client.get(`/models/${name}`).then(r => r.data),
  loadModel: (name: string) => client.post(`/models/${name}/load`).then(r => r.data),
  unloadModel: (name: string) => client.post(`/models/${name}/unload`).then(r => r.data),
  updateModelConfig: (name: string, config: { temperature?: number; topK?: number; topP?: number }) =>
    client.put(`/models/${name}/config`, config).then(r => r.data),
};
