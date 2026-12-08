<template>
  <el-form :model="form" label-width="110px" :rules="rules" ref="formRef">
    <el-collapse v-model="activeCollapse" @change="onCollapseChange">
      <!-- 基础信息 -->
      <el-collapse-item title="基础信息" name="basic">
        <el-form-item label="工具编码" prop="tool_id">
          <el-input v-model="form.tool_id" :disabled="isEdit" placeholder="如 contract-risk-check" />
        </el-form-item>
        <el-form-item label="工具名称" prop="name">
          <el-input v-model="form.name" placeholder="如 合同风险审查" />
        </el-form-item>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="领域">
              <el-input v-model="form.domain" placeholder="如 法务/财务/通用" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="细分领域">
              <el-input v-model="form.sub_domain" placeholder="如 合同审查" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="工具描述" prop="description">
          <el-input v-model="form.description" type="textarea" :rows="2" placeholder="给模型看的工具说明" />
        </el-form-item>
        <el-form-item label="何时使用">
          <el-input v-model="form.when_to_use" type="textarea" :rows="2" placeholder="描述模型应该在什么场景下调用此工具" />
        </el-form-item>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="图标">
              <el-input v-model="form.icon" placeholder="Element Plus 图标名，如 Document" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="主题色">
              <el-color-picker v-model="form.color" show-alpha />
            </el-form-item>
          </el-col>
        </el-row>
      </el-collapse-item>

      <!-- 触发与发现 -->
      <el-collapse-item title="触发与发现" name="trigger">
        <el-form-item label="触发关键词" prop="trigger_keywords">
          <el-input
            v-model="form.trigger_keywords"
            type="textarea"
            :rows="2"
            placeholder="逗号分隔，如 合同,违约,条款,风险"
          />
        </el-form-item>
        <el-form-item label="示例问题">
          <div v-for="(ex, idx) in form.examples" :key="idx" class="example-row">
            <el-input v-model="ex.query" placeholder="示例用户问题" />
            <el-button link type="danger" @click="removeExample(idx)">删除</el-button>
          </div>
          <el-button type="primary" link @click="addExample">+ 添加示例</el-button>
        </el-form-item>
        <el-form-item label="变量定义">
          <div v-for="(v, idx) in form.variables" :key="idx" class="variable-row">
            <el-input v-model="v.name" placeholder="变量名" style="width: 120px" />
            <el-select v-model="v.type" placeholder="类型" style="width: 100px">
              <el-option label="string" value="string" />
              <el-option label="integer" value="integer" />
              <el-option label="number" value="number" />
              <el-option label="boolean" value="boolean" />
              <el-option label="array" value="array" />
              <el-option label="object" value="object" />
            </el-select>
            <el-input v-model="v.description" placeholder="说明" style="flex: 1" />
            <el-checkbox v-model="v.required">必填</el-checkbox>
            <el-button link type="danger" @click="removeVariable(idx)">删除</el-button>
          </div>
          <el-button type="primary" link @click="addVariable">+ 添加变量</el-button>
        </el-form-item>
      </el-collapse-item>

      <!-- 实现与路由 -->
      <el-collapse-item title="实现与路由" name="implementation">
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="实现类型">
              <el-select v-model="form.implementation_type" :disabled="isMcpTool" style="width: 100%">
                <el-option label="Prompt" value="prompt" />
                <el-option label="Function" value="function" />
                <el-option label="API" value="api" />
                <el-option label="MCP" value="mcp" />
                <el-option label="Workflow" value="workflow" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="任务类型">
              <el-select
                v-model="form.task_type"
                style="width: 100%"
                clearable
                allow-create
                filterable
                placeholder="选择或输入任务类型"
              >
                <el-option
                  v-for="t in availableTaskTypes"
                  :key="t"
                  :label="taskTypeLabel(t)"
                  :value="t"
                />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="16">
            <el-form-item label="自动创建路由">
              <el-switch v-model="form.auto_create_route" active-text="是" inactive-text="否" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="模型覆盖">
              <el-input v-model="form.model_override" placeholder="可选" />
            </el-form-item>
          </el-col>
        </el-row>

        <!-- Prompt 型特有 -->
        <template v-if="form.implementation_type === 'prompt'">
          <el-form-item label="详细指令">
            <el-input
              v-model="form.instructions"
              type="textarea"
              :rows="8"
              placeholder="注入 Agent 的完整执行指令。支持 {{变量名|默认值}} 插值。"
            />
          </el-form-item>
        </template>

        <!-- Function 型特有 -->
        <template v-if="form.implementation_type === 'function'">
          <el-form-item label="模块路径">
            <el-input v-model="runtimeConfig.module" placeholder="如 src.tools.xxx" />
          </el-form-item>
          <el-form-item label="函数名">
            <el-input v-model="runtimeConfig.function" placeholder="如 my_function" />
          </el-form-item>
          <el-form-item label="支持文件类型">
            <el-select
              v-model="supportedFileTypes"
              multiple
              style="width: 100%"
              placeholder="选择支持的文件类型"
            >
              <el-option label=".pdf" value=".pdf" />
              <el-option label=".docx" value=".docx" />
              <el-option label=".txt" value=".txt" />
              <el-option label=".md" value=".md" />
              <el-option label=".jpg" value=".jpg" />
              <el-option label=".png" value=".png" />
              <el-option label=".webp" value=".webp" />
            </el-select>
          </el-form-item>
        </template>

        <!-- API 型特有 -->
        <template v-if="form.implementation_type === 'api'">
          <el-form-item label="请求 URL">
            <el-input v-model="runtimeConfig.url" placeholder="http://..." />
          </el-form-item>
          <el-form-item label="请求方法">
            <el-select v-model="runtimeConfig.method" style="width: 100%">
              <el-option label="GET" value="GET" />
              <el-option label="POST" value="POST" />
              <el-option label="PUT" value="PUT" />
            </el-select>
          </el-form-item>
          <el-form-item label="Headers">
            <el-input
              v-model="headersJson"
              type="textarea"
              :rows="3"
              placeholder='{"Authorization": "Bearer xxx"}'
            />
          </el-form-item>
          <el-form-item label="超时(秒)">
            <el-input-number v-model="runtimeConfig.timeout" :min="1" :max="300" />
          </el-form-item>
        </template>

        <!-- MCP 型特有 -->
        <template v-if="form.implementation_type === 'mcp'">
          <el-form-item label="MCP Server ID">
            <el-input :model-value="runtimeConfig.mcp_server_id" disabled />
          </el-form-item>
          <el-form-item label="MCP 工具名">
            <el-input :model-value="runtimeConfig.mcp_tool_name" disabled />
          </el-form-item>
          <el-alert type="info" :closable="false" show-icon>
            <template #title>MCP 工具由 Server 发现自动导入</template>
            <div>参数 Schema 来自 MCP Server 的 inputSchema。如需更新，请在 MCP Server 配置页重新执行「发现工具」。</div>
          </el-alert>
        </template>
      </el-collapse-item>

      <!-- Schema 定义 -->
      <el-collapse-item title="输入参数 Schema" name="parameters">
        <SchemaEditor v-model="form.parameters" />
      </el-collapse-item>
      <el-collapse-item title="输出格式 Schema" name="response_schema">
        <SchemaEditor v-model="form.response_schema" />
      </el-collapse-item>

      <!-- 其他设置 -->
      <el-collapse-item title="其他设置" name="advanced">
        <el-row :gutter="16">
          <el-col :span="8">
            <el-form-item label="状态">
              <el-select v-model="form.status" style="width: 100%">
                <el-option label="启用" value="active" />
                <el-option label="停用" value="inactive" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="优先级">
              <el-input-number v-model="form.priority" :min="0" :max="100" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="版本">
              <el-input v-model="form.version" placeholder="1.0.0" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="标签">
          <el-select v-model="form.tags" multiple allow-create filterable placeholder="输入标签" style="width: 100%" />
        </el-form-item>
        <el-form-item label="允许克隆">
          <el-switch v-model="form.is_clonable" active-text="是" inactive-text="否" />
        </el-form-item>
      </el-collapse-item>
    </el-collapse>
  </el-form>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import type { FormInstance, FormRules } from 'element-plus'
import SchemaEditor from './SchemaEditor.vue'
import type { ToolCreateRequest } from '@/api/agent_tools'

const props = defineProps<{
  modelValue: ToolCreateRequest
  isEdit: boolean
  availableTaskTypes: string[]
}>()
const emit = defineEmits<{
  (e: 'update:modelValue', value: ToolCreateRequest): void
}>()

const formRef = ref<FormInstance>()
const activeCollapse = ref(['basic', 'trigger', 'implementation'])

const form = computed({
  get: () => props.modelValue,
  set: (val) => emit('update:modelValue', val),
})

const taskTypeMap: Record<string, string> = {
  chat: '通用对话',
  parse: '文档解析',
  image_ocr: '图片OCR',
  image_understanding: '图片理解',
  extract: '信息提取',
  summarize: '摘要生成',
  code: '代码生成',
}

function taskTypeLabel(type: string): string {
  return taskTypeMap[type] || type
}

const runtimeConfig = computed({
  get: () => (form.value.runtime_config as any) || {},
  set: (val) => {
    form.value.runtime_config = val
  },
})

const supportedFileTypes = computed({
  get: () => ((runtimeConfig.value.supported_file_types as string[]) || []),
  set: (val) => {
    runtimeConfig.value.supported_file_types = val
  },
})

const headersJson = computed({
  get: () => JSON.stringify(runtimeConfig.value.headers || {}, null, 2),
  set: (val) => {
    try {
      runtimeConfig.value.headers = JSON.parse(val || '{}')
    } catch {
      // ignore invalid json while typing
    }
  },
})

const isMcpTool = computed(() => form.value.implementation_type === 'mcp')

const rules: FormRules = {
  tool_id: [{ required: true, message: '请输入工具编码', trigger: 'blur' }],
  name: [{ required: true, message: '请输入工具名称', trigger: 'blur' }],
  trigger_keywords: [{ required: true, message: '请输入触发关键词', trigger: 'blur' }],
  description: [{ required: true, message: '请输入工具描述', trigger: 'blur' }],
}

function addExample() {
  if (!form.value.examples) form.value.examples = []
  form.value.examples.push({ query: '', params: {} })
}

function removeExample(idx: number) {
  form.value.examples?.splice(idx, 1)
}

function addVariable() {
  if (!form.value.variables) form.value.variables = []
  form.value.variables.push({ name: '', type: 'string', description: '', required: false })
}

function removeVariable(idx: number) {
  form.value.variables?.splice(idx, 1)
}

function onCollapseChange(val: string[]) {
  activeCollapse.value = val
}

async function validate() {
  return formRef.value?.validate()
}

defineExpose({ validate })
</script>

<style scoped>
.example-row,
.variable-row {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 8px;
}
.variable-row {
  flex-wrap: wrap;
}
</style>
