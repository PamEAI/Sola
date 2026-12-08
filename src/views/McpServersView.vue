<template>
  <div class="mcp-servers-view">
    <div class="page-header">
      <h2 class="page-title">MCP Server 管理</h2>
      <el-button type="primary" @click="openCreateDialog">新增 Server</el-button>
    </div>

    <el-table :data="servers" v-loading="loading" style="width: 100%">
      <el-table-column prop="name" label="名称" min-width="150" />
      <el-table-column prop="transport" label="Transport" width="120" />
      <el-table-column prop="description" label="描述" min-width="200" show-overflow-tooltip />
      <el-table-column prop="is_active" label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="row.is_active ? 'success' : 'info'">
            {{ row.is_active ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="280" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="handleDiscover(row)">发现工具</el-button>
          <el-button link @click="openEditDialog(row)">编辑</el-button>
          <el-button link type="danger" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 创建/编辑弹窗 -->
    <el-dialog v-model="dialogVisible" :title="isEdit ? '编辑 MCP Server' : '新增 MCP Server'" width="600px">
      <el-form :model="form" label-width="100px" :rules="rules" ref="formRef">
        <el-form-item label="名称" prop="name">
          <el-input v-model="form.name" placeholder="如 filesystem-mcp" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="Transport" prop="transport">
          <el-select v-model="form.transport" style="width: 100%">
            <el-option label="stdio" value="stdio" />
            <el-option label="sse" value="sse" />
          </el-select>
        </el-form-item>

        <template v-if="form.transport === 'stdio'">
          <el-form-item label="命令" prop="command">
            <el-input v-model="form.command" placeholder="如 npx 或 python" />
          </el-form-item>
          <el-form-item label="参数">
            <el-select
              v-model="form.args"
              multiple
              allow-create
              filterable
              placeholder="输入启动参数，按回车确认"
              style="width: 100%"
            />
          </el-form-item>
        </template>

        <template v-if="form.transport === 'sse'">
          <el-form-item label="URL" prop="url">
            <el-input v-model="form.url" placeholder="https://example.com/sse" />
          </el-form-item>
          <el-form-item label="Headers">
            <el-input
              v-model="headersJson"
              type="textarea"
              :rows="3"
              placeholder='{"Authorization": "Bearer xxx"}'
            />
          </el-form-item>
        </template>

        <el-form-item label="环境变量">
          <el-input
            v-model="envJson"
            type="textarea"
            :rows="3"
            placeholder='{"KEY": "value"}'
          />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="form.is_active" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleSubmit" :loading="submitting">保存</el-button>
      </template>
    </el-dialog>

    <!-- 发现结果弹窗 -->
    <el-dialog v-model="discoverDialogVisible" title="发现工具结果" width="600px">
      <div v-if="discoverLoading" v-loading="true" style="height: 120px" />
      <div v-else>
        <p>发现 {{ discoveredTools.length }} 个工具，已导入 Agent 工具库。</p>
        <el-table :data="discoveredTools" style="width: 100%">
          <el-table-column prop="name" label="工具名" min-width="150" />
          <el-table-column prop="description" label="描述" min-width="300" show-overflow-tooltip />
        </el-table>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import type { FormInstance, FormRules } from 'element-plus'
import { ElMessage, ElMessageBox } from 'element-plus'
import { mcpApi, type MCPServerConfig, type MCPServerCreate } from '@/api/mcp'

const servers = ref<MCPServerConfig[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const isEdit = ref(false)
const editingId = ref('')
const submitting = ref(false)
const formRef = ref<FormInstance>()

const form = reactive<MCPServerCreate>({
  name: '',
  description: '',
  transport: 'stdio',
  command: '',
  args: [],
  url: '',
  env: {},
  headers: {},
  is_active: true,
})

const headersJson = computed({
  get: () => JSON.stringify(form.headers || {}, null, 2),
  set: (val) => {
    try {
      form.headers = JSON.parse(val || '{}')
    } catch {
      // ignore
    }
  },
})

const envJson = computed({
  get: () => JSON.stringify(form.env || {}, null, 2),
  set: (val) => {
    try {
      form.env = JSON.parse(val || '{}')
    } catch {
      // ignore
    }
  },
})

const rules: FormRules = {
  name: [{ required: true, message: '请输入名称', trigger: 'blur' }],
  transport: [{ required: true, message: '请选择 transport', trigger: 'change' }],
  command: [{ required: true, message: '请输入命令', trigger: 'blur' }],
  url: [{ required: true, message: '请输入 URL', trigger: 'blur' }],
}

const discoverDialogVisible = ref(false)
const discoverLoading = ref(false)
const discoveredTools = ref<Array<{ name: string; description?: string }>>([])

async function loadServers() {
  loading.value = true
  try {
    servers.value = await mcpApi.list()
  } catch (e: any) {
    ElMessage.error(e.message || '加载失败')
  } finally {
    loading.value = false
  }
}

function resetForm() {
  form.name = ''
  form.description = ''
  form.transport = 'stdio'
  form.command = ''
  form.args = []
  form.url = ''
  form.env = {}
  form.headers = {}
  form.is_active = true
}

function openCreateDialog() {
  isEdit.value = false
  editingId.value = ''
  resetForm()
  dialogVisible.value = true
}

function openEditDialog(row: MCPServerConfig) {
  isEdit.value = true
  editingId.value = row.id
  Object.assign(form, {
    name: row.name,
    description: row.description,
    transport: row.transport,
    command: row.command,
    args: row.args || [],
    url: row.url,
    env: row.env || {},
    headers: row.headers || {},
    is_active: row.is_active,
  })
  dialogVisible.value = true
}

async function handleSubmit() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    const payload: MCPServerCreate = {
      name: form.name,
      description: form.description,
      transport: form.transport,
      is_active: form.is_active,
    }
    if (form.transport === 'stdio') {
      payload.command = form.command
      payload.args = form.args
    } else {
      payload.url = form.url
      payload.headers = form.headers
    }
    if (form.env && Object.keys(form.env).length > 0) {
      payload.env = form.env
    }

    if (isEdit.value) {
      await mcpApi.update(editingId.value, payload)
    } else {
      await mcpApi.create(payload)
    }
    ElMessage.success('保存成功')
    dialogVisible.value = false
    await loadServers()
  } catch (e: any) {
    ElMessage.error(e.message || '保存失败')
  } finally {
    submitting.value = false
  }
}

async function handleDelete(row: MCPServerConfig) {
  try {
    await ElMessageBox.confirm(`确定删除 MCP Server "${row.name}" 吗？关联的 Agent 工具将被停用。`, '确认删除', { type: 'warning' })
    await mcpApi.delete(row.id)
    ElMessage.success('删除成功')
    await loadServers()
  } catch (e: any) {
    if (e !== 'cancel') {
      ElMessage.error(e.message || '删除失败')
    }
  }
}

async function handleDiscover(row: MCPServerConfig) {
  discoverDialogVisible.value = true
  discoverLoading.value = true
  discoveredTools.value = []
  try {
    const result = await mcpApi.discover(row.id)
    discoveredTools.value = result.tools
    ElMessage.success(`成功发现并导入 ${result.tools.length} 个工具`)
  } catch (e: any) {
    ElMessage.error(e.message || '发现失败')
  } finally {
    discoverLoading.value = false
  }
}

onMounted(loadServers)
</script>

<style scoped>
.mcp-servers-view {
  padding: 24px;
  height: 100%;
  overflow-y: auto;
  box-sizing: border-box;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}

.page-title {
  font-size: 20px;
  font-weight: 600;
  margin: 0;
}
</style>
