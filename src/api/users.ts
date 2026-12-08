import client from './client.js';

export interface User {
  id: string;
  username: string;
  email?: string;
  role: 'admin' | 'user';
  isActive: boolean;
  createdAt: string;
}

export interface UserListResponse {
  items: User[];
  total: number;
  page: number;
  limit: number;
}

export interface CreateUserData {
  username: string;
  password: string;
  email?: string;
  role?: 'admin' | 'user';
}

export interface UpdateUserData {
  email?: string;
  role?: 'admin' | 'user';
  isActive?: boolean;
  password?: string;
}

export const usersApi = {
  list: (params?: { page?: number; limit?: number; search?: string }) =>
    client.get<UserListResponse>('/users', { params }).then(r => r.data),

  create: (data: CreateUserData) =>
    client.post<User>('/users', data).then(r => r.data),

  update: (id: string, data: UpdateUserData) =>
    client.put<User>(`/users/${id}`, data).then(r => r.data),

  delete: (id: string) =>
    client.delete(`/users/${id}`).then(r => r.data),

  resetPassword: (id: string, password: string) =>
    client.post(`/users/${id}/reset-password`, { password }).then(r => r.data),

  activate: (id: string) =>
    client.post<User>(`/users/${id}/activate`).then(r => r.data),

  deactivate: (id: string) =>
    client.post<User>(`/users/${id}/deactivate`).then(r => r.data),
};
