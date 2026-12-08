<template>
  <header class="top-bar">
    <!-- Brand Logo -->
    <div class="brand-logo" @click="$router.push('/agent')">
      <div class="brand-badge">S</div>
      <span class="brand-text">SoLa WorkHarness</span>
    </div>

    <!-- Left: Nav -->
    <div class="flex items-center space-x-1">
      <div
        v-for="(item, index) in mainNavItems"
        :key="item.name"
        class="flex items-center"
      >
        <div
          class="nav-item"
          :class="{ active: isNavActive(item) }"
          @click="$router.push(item.path)"
        >
          <el-icon :size="16"><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
        </div>
        <div v-if="index < mainNavItems.length - 1" class="nav-divider"></div>
      </div>
    </div>

    <!-- Spacer -->
    <div class="flex-1"></div>

    <!-- Right: Settings + User -->
    <div class="flex items-center space-x-4">
      <el-dropdown v-if="authStore.isAdmin" @command="handleSettingsCommand">
        <div class="icon-btn">
          <el-icon :size="18"><Setting /></el-icon>
        </div>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item command="settings">模型配置</el-dropdown-item>
            <el-dropdown-item command="tools">Agent 工具配置</el-dropdown-item>
            <el-dropdown-item command="mcp-servers">MCP Server 管理</el-dropdown-item>
            <el-dropdown-item command="ontologies">本体管理</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>

      <el-dropdown v-if="authStore.isLoggedIn" @command="handleUserCommand">
        <div class="user-badge">
          <div class="user-avatar">
            {{ authStore.username?.charAt(0)?.toUpperCase() || 'U' }}
          </div>
          <span class="user-name">{{ authStore.username }}</span>
        </div>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item v-if="authStore.isAdmin" command="users">用户管理</el-dropdown-item>
            <el-dropdown-item v-if="authStore.isAdmin" command="dashboard">数据看板</el-dropdown-item>
            <el-dropdown-item :divided="authStore.isAdmin" command="logout">退出登录</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </div>
  </header>
</template>

<script setup lang="ts">
import { useRoute, useRouter } from 'vue-router'
import { computed } from 'vue'
import { ElMessage } from 'element-plus'
import {
  ChatDotRound, Setting
} from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { useAgentStore } from '@/stores/agent'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const agentStore = useAgentStore()

function handleSettingsCommand(command: string) {
  if (command === 'settings') {
    router.push('/settings')
  } else if (command === 'tools') {
    router.push('/admin/tools')
  } else if (command === 'mcp-servers') {
    router.push('/admin/mcp-servers')
  } else if (command === 'ontologies') {
    router.push('/admin/ontologies')
  }
}

function handleUserCommand(command: string) {
  if (command === 'users') {
    router.push('/admin/users')
  } else if (command === 'dashboard') {
    router.push('/admin/dashboard')
  } else if (command === 'logout') {
    agentStore.resetStore()
    authStore.logout()
    ElMessage.success('已退出登录')
    router.push('/login')
  }
}

const mainNavItems = computed(() => {
  return [
    { name: 'Agent', path: '/agent', label: '智能助手', icon: ChatDotRound },
  ]
})

function isNavActive(item: typeof mainNavItems.value[0]) {
  return route.path === item.path || route.path.startsWith(item.path + '/')
}


</script>

<style scoped>
.top-bar {
  height: 56px;
  background: rgba(255, 255, 255, 0.8);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--border-0);
  display: flex;
  align-items: center;
  padding: 0 24px;
  flex-shrink: 0;
}

.brand-logo {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-right: 24px;
  cursor: pointer;
}

.brand-badge {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: linear-gradient(135deg, var(--teal), var(--teal-dim));
  color: white;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
}

.brand-text {
  font-size: 14px;
  font-weight: 600;
  color: var(--t1);
  letter-spacing: -0.01em;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 11px;
  border-radius: var(--r-sm);
  cursor: pointer;
  font-size: 13px;
  font-weight: 500;
  color: var(--t3);
  transition: all 0.15s;
}

.nav-item:hover {
  color: var(--t2);
  background: var(--bg-hover);
  border: 1px solid var(--teal-dim);
}

.nav-item.active {
  color: var(--teal);
  font-weight: 600;
  background: transparent;
}

.nav-divider {
  width: 1px;
  height: 16px;
  background: var(--border-1);
  margin: 0 12px;
}

.icon-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: var(--r-sm);
  cursor: pointer;
  color: var(--t3);
  transition: all 0.15s;
}

.icon-btn:hover {
  color: var(--t2);
  background: var(--bg-hover);
}

.user-badge {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 10px;
  border-radius: var(--r-sm);
  cursor: pointer;
  transition: all 0.15s;
}

.user-badge:hover {
  background: var(--bg-hover);
}

.user-avatar {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  color: white;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 500;
}

.user-name {
  font-size: 13px;
  color: var(--t2);
  font-weight: 500;
}
</style>
