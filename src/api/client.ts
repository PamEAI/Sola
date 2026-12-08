import axios from 'axios';
import { ElMessage } from 'element-plus';

const client = axios.create({
  baseURL: '/api/v2',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor — add auth token
client.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('sola_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Response interceptor — unwraps { success: true, data: T } → T
client.interceptors.response.use(
  (response) => {
    const data = response.data;
    if (!data.success) {
      ElMessage.error(data.error?.message || '请求失败');
      return Promise.reject(new Error(data.error?.message));
    }
    // Replace response data so TypeScript sees the unwrapped type
    response.data = data.data;
    return response;
  },
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('sola_token');
      window.location.href = '/login';
      return Promise.reject(error);
    }
    const message = error.response?.data?.error?.message || error.message || '网络错误';
    ElMessage.error(message);
    return Promise.reject(error);
  }
);

export default client;
