import client from './client.js';

export interface AdminOverview {
  users: number;
  activeUsers: number;
  documents: number;
  tasks: number;
  agentSessions: number;
}

export interface AdminDocument {
  id: string;
  filename: string;
  fileType: string;
  fileSize: number;
  isParsed: boolean;
  isExtracted: boolean;
  source: string;
  userId: string;
  username: string;
  createdAt: string;
  updatedAt: string;
}

export interface AdminTask {
  id: string;
  type: string;
  status: string;
  progress: number;
  userId: string;
  username: string;
  documentId: string | null;
  documentName: string | null;
  modelUsed: string | null;
  errorMsg: string | null;
  createdAt: string;
}

export interface AdminAgentSession {
  id: string;
  title: string;
  messageCount: number;
  userId: string;
  username: string;
  createdAt: string;
  updatedAt: string;
}

export interface PagedResponse<T> {
  items: T[];
  total: number;
  page: number;
  limit: number;
}

export interface AdminFilterUser {
  id: string;
  username: string;
}

export interface AdminFilterOptions {
  users: AdminFilterUser[];
  sources: string[];
  fileTypes: string[];
  taskStatuses: string[];
  taskTypes: string[];
}

export interface AdminDocumentParams {
  search?: string;
  fileType?: string;
  source?: string;
  isParsed?: boolean;
  username?: string;
  createdAfter?: string;
  createdBefore?: string;
  page?: number;
  limit?: number;
}

export interface AdminTaskParams {
  search?: string;
  status?: string;
  type?: string;
  username?: string;
  createdAfter?: string;
  createdBefore?: string;
  page?: number;
  limit?: number;
}

export interface AdminSessionParams {
  search?: string;
  username?: string;
  createdAfter?: string;
  createdBefore?: string;
  page?: number;
  limit?: number;
}

export const adminApi = {
  getOverview: () => client.get<AdminOverview>('/admin/overview').then(r => r.data),

  getFilterOptions: () =>
    client.get<AdminFilterOptions>('/admin/filter-options').then(r => r.data),

  listDocuments: (params?: AdminDocumentParams) =>
    client.get<PagedResponse<AdminDocument>>('/admin/documents', { params }).then(r => r.data),

  listTasks: (params?: AdminTaskParams) =>
    client.get<PagedResponse<AdminTask>>('/admin/tasks', { params }).then(r => r.data),

  listAgentSessions: (params?: AdminSessionParams) =>
    client.get<PagedResponse<AdminAgentSession>>('/admin/agent/sessions', { params }).then(r => r.data),
};
