import { createRouter, createWebHistory } from 'vue-router';
import { useAuthStore } from '@/stores/auth';

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/agent' },
    {
      path: '/login',
      name: 'Login',
      component: () => import('../views/LoginView.vue'),
      meta: { public: true },
    },
    {
      path: '/register',
      name: 'Register',
      component: () => import('../views/RegisterView.vue'),
      meta: { public: true },
    },
    {
      path: '/agent',
      name: 'Agent',
      component: () => import('../views/AgentView.vue'),
      meta: { title: '智能助手', icon: 'ChatDotRound', requiresAuth: true },
    },
    {
      path: '/settings',
      name: 'Settings',
      component: () => import('../views/SettingsView.vue'),
      meta: { title: '模型配置', icon: 'Setting', requiresAuth: true, requiresAdmin: true },
    },
    {
      path: '/admin/dashboard',
      name: 'AdminDashboard',
      component: () => import('../views/AdminDashboardView.vue'),
      meta: { title: '数据看板', icon: 'DataLine', requiresAuth: true, requiresAdmin: true },
    },
    {
      path: '/admin/users',
      name: 'UserManagement',
      component: () => import('../views/UserManagementView.vue'),
      meta: { title: '用户管理', icon: 'User', requiresAuth: true, requiresAdmin: true },
    },
    {
      path: '/admin/tools',
      name: 'AgentTools',
      component: () => import('../views/AgentToolsView.vue'),
      meta: { title: 'Agent 工具', icon: 'Tools', requiresAuth: true, requiresAdmin: true },
    },
    {
      path: '/admin/mcp-servers',
      name: 'McpServers',
      component: () => import('../views/McpServersView.vue'),
      meta: { title: 'MCP Server 管理', icon: 'Connection', requiresAuth: true, requiresAdmin: true },
    },
    {
      path: '/admin/ontologies',
      name: 'Ontologies',
      component: () => import('../views/OntologyView.vue'),
      meta: { title: '本体管理', icon: 'Collection', requiresAuth: true, requiresAdmin: true },
    },
    // v1.0 兼容路由
    { path: '/chat/:sessionId?', redirect: '/agent' },
    { path: '/tools/:toolId?', redirect: '/agent' },
    // 旧路由重定向（文档中心已移除，统一回到智能助手）
    { path: '/documents', redirect: '/agent' },
    { path: '/documents/:sub*', redirect: '/agent' },
    { path: '/parse', redirect: '/agent' },
    { path: '/extract', redirect: '/agent' },
    { path: '/tasks', redirect: '/agent' },
  ],
});

router.beforeEach((to, _from, next) => {
  const authStore = useAuthStore();

  // Public routes don't need auth
  if (to.meta.public) {
    next();
    return;
  }

  // Check if user is logged in
  if (!authStore.isLoggedIn) {
    // Try to restore from localStorage
    const token = localStorage.getItem('sola_token');
    if (token) {
      authStore.fetchUser().then(() => {
        if (authStore.isLoggedIn) {
          next();
        } else {
          next('/login');
        }
      });
      return;
    }
    next('/login');
    return;
  }

  // Check admin routes
  if (to.meta.requiresAdmin && !authStore.isAdmin) {
    next('/agent');
    return;
  }

  next();
});

export default router;
