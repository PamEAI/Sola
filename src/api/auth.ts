import client from './client'

export interface LoginData {
  username: string
  password: string
}

export interface RegisterData {
  username: string
  password: string
  email?: string
}

export interface AuthResponse {
  access_token: string
  token_type: string
  user: {
    id: string
    username: string
    email: string | null
    role: string
  }
}

export const authApi = {
  login: (data: LoginData) =>
    client.post<AuthResponse>('/auth/login', data).then(r => r.data),

  register: (data: RegisterData) =>
    client.post<AuthResponse>('/auth/register', data).then(r => r.data),

  getMe: () =>
    client.get<{ id: string; username: string; email: string | null; role: string }>('/auth/me').then(r => r.data),

  getSetupStatus: () =>
    client.get<{ hasUsers: boolean }>('/auth/setup-status').then(r => r.data),
}
