<template>
  <div class="users-section">
    <div class="users-card">
      <div class="users-card-header">
        <span class="users-card-title">用户管理</span>
        <div class="users-card-actions">
          <el-input
            v-model="searchKeyword"
            placeholder="搜索用户名"
            size="small"
            style="width: 200px"
            clearable
            @keyup.enter="loadUsers"
            @clear="loadUsers"
          >
            <template #suffix>
              <el-icon><Search /></el-icon>
            </template>
          </el-input>
          <el-button type="primary" size="small" :icon="Plus" @click="openCreateDialog">
            创建用户
          </el-button>
        </div>
      </div>

      <el-table
        v-loading="loading"
        :data="users"
        border
        size="small"
        style="width: 100%"
      >
        <el-table-column prop="username" label="用户名" min-width="120" />
        <el-table-column prop="email" label="邮箱" min-width="160">
          <template #default="{ row }">
            {{ row.email || '-' }}
          </template>
        </el-table-column>
        <el-table-column prop="role" label="角色" width="110">
          <template #default="{ row }">
            <el-tag :type="row.role === 'admin' ? 'warning' : 'info'" size="small">
              {{ row.role === 'admin' ? '管理员' : '普通用户' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="isActive" label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.isActive ? 'success' : 'danger'" size="small">
              {{ row.isActive ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="createdAt" label="创建时间" width="170">
          <template #default="{ row }">
            {{ formatDate(row.createdAt) }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="260" fixed="right">
          <template #default="{ row }">
            <el-button link size="small" :icon="Edit" @click="openEditDialog(row)">
              编辑
            </el-button>
            <el-button link size="small" :icon="Key" @click="openResetDialog(row)">
              重置密码
            </el-button>
            <el-button
              link
              size="small"
              :type="row.isActive ? 'danger' : 'success'"
              @click="toggleActive(row)"
            >
              {{ row.isActive ? '停用' : '启用' }}
            </el-button>
            <el-button link size="small" type="danger" :icon="Delete" @click="handleDelete(row)">
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-pagination
        v-model:current-page="page"
        v-model:page-size="limit"
        :total="total"
        :page-sizes="[10, 20, 50]"
        layout="total, sizes, prev, pager, next"
        style="margin-top: 12px; justify-content: flex-end"
        @change="loadUsers"
      />
    </div>

    <!-- Create / Edit Dialog -->
    <el-dialog
      v-model="dialogVisible"
      :title="isEdit ? '编辑用户' : '创建用户'"
      width="420px"
      @closed="resetDialog"
    >
      <el-form :model="form" label-width="80px">
        <el-form-item label="用户名" required>
          <el-input v-model="form.username" :disabled="isEdit" placeholder="请输入用户名" />
        </el-form-item>
        <el-form-item label="邮箱">
          <el-input v-model="form.email" placeholder="选填" />
        </el-form-item>
        <el-form-item label="角色" required>
          <el-select v-model="form.role" placeholder="请选择角色" style="width: 100%">
            <el-option label="管理员" value="admin" />
            <el-option label="普通用户" value="user" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="!isEdit" label="密码" required>
          <el-input v-model="form.password" type="password" placeholder="不少于 6 位" />
        </el-form-item>
        <el-form-item v-if="isEdit" label="状态">
          <el-switch
            v-model="form.isActive"
            active-text="启用"
            inactive-text="停用"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveUser">保存</el-button>
      </template>
    </el-dialog>

    <!-- Reset Password Dialog -->
    <el-dialog v-model="resetDialogVisible" title="重置密码" width="420px" @closed="resetResetForm">
      <el-form :model="resetForm" label-width="100px">
        <el-form-item label="新密码" required>
          <el-input v-model="resetForm.password" type="password" placeholder="不少于 6 位" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resetDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="resetting" @click="confirmReset">确认重置</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { Plus, Search, Edit, Key, Delete } from '@element-plus/icons-vue';
import { usersApi, type User } from '../../api/users.js';

const users = ref<User[]>([]);
const page = ref(1);
const limit = ref(20);
const total = ref(0);
const searchKeyword = ref('');
const loading = ref(false);

const dialogVisible = ref(false);
const isEdit = ref(false);
const saving = ref(false);
const form = reactive({
  id: '',
  username: '',
  email: '',
  role: 'user' as 'admin' | 'user',
  password: '',
  isActive: true,
});

const resetDialogVisible = ref(false);
const resetting = ref(false);
const resetForm = reactive({ id: '', password: '' });

function formatDate(iso?: string) {
  if (!iso) return '-';
  const d = new Date(iso);
  return d.toLocaleString('zh-CN', { hour12: false });
}

async function loadUsers() {
  loading.value = true;
  try {
    const res = await usersApi.list({
      page: page.value,
      limit: limit.value,
      search: searchKeyword.value.trim() || undefined,
    });
    users.value = res.items;
    total.value = res.total;
  } finally {
    loading.value = false;
  }
}

function resetDialog() {
  form.id = '';
  form.username = '';
  form.email = '';
  form.role = 'user';
  form.password = '';
  form.isActive = true;
}

function openCreateDialog() {
  isEdit.value = false;
  resetDialog();
  dialogVisible.value = true;
}

function openEditDialog(row: User) {
  isEdit.value = true;
  form.id = row.id;
  form.username = row.username;
  form.email = row.email || '';
  form.role = row.role;
  form.password = '';
  form.isActive = row.isActive;
  dialogVisible.value = true;
}

async function saveUser() {
  if (!form.username.trim()) {
    ElMessage.warning('用户名不能为空');
    return;
  }
  if (!isEdit.value && form.password.length < 6) {
    ElMessage.warning('密码长度不能少于 6 位');
    return;
  }
  saving.value = true;
  try {
    if (isEdit.value) {
      await usersApi.update(form.id, {
        email: form.email || undefined,
        role: form.role,
        isActive: form.isActive,
      });
    } else {
      await usersApi.create({
        username: form.username,
        password: form.password,
        email: form.email || undefined,
        role: form.role,
      });
    }
    ElMessage.success('保存成功');
    dialogVisible.value = false;
    await loadUsers();
  } finally {
    saving.value = false;
  }
}

function openResetDialog(row: User) {
  resetForm.id = row.id;
  resetForm.password = '';
  resetDialogVisible.value = true;
}

function resetResetForm() {
  resetForm.id = '';
  resetForm.password = '';
}

async function confirmReset() {
  if (!resetForm.password || resetForm.password.length < 6) {
    ElMessage.warning('密码长度不能少于 6 位');
    return;
  }
  resetting.value = true;
  try {
    await usersApi.resetPassword(resetForm.id, resetForm.password);
    ElMessage.success('密码重置成功');
    resetDialogVisible.value = false;
  } finally {
    resetting.value = false;
  }
}

async function toggleActive(row: User) {
  try {
    if (row.isActive) {
      await ElMessageBox.confirm(
        `确定停用用户 "${row.username}" 吗？`,
        '提示',
        { type: 'warning' }
      );
      await usersApi.deactivate(row.id);
      ElMessage.success('已停用');
    } else {
      await usersApi.activate(row.id);
      ElMessage.success('已启用');
    }
    await loadUsers();
  } catch (e: any) {
    if (e === 'cancel' || e?.message === 'cancel') return;
  }
}

async function handleDelete(row: User) {
  try {
    await ElMessageBox.confirm(
      `确定删除用户 "${row.username}" 吗？删除后不可恢复。`,
      '警告',
      { type: 'error' }
    );
    await usersApi.delete(row.id);
    ElMessage.success('删除成功');
    await loadUsers();
  } catch (e: any) {
    if (e === 'cancel' || e?.message === 'cancel') return;
  }
}

onMounted(loadUsers);
</script>

<style scoped>
.users-section {
  padding: 0 24px 24px;
}

.users-card {
  background: var(--bg-1);
  border-radius: var(--r-lg);
  box-shadow: var(--shadow);
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.users-card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.users-card-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--t1);
}

.users-card-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}
</style>
