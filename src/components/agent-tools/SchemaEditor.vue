<template>
  <div class="schema-editor">
    <div class="schema-toolbar">
      <el-button type="primary" size="small" @click="addProperty" :icon="Plus">添加字段</el-button>
      <el-button size="small" @click="toggleRaw">
        {{ showRaw ? '返回可视化' : '编辑原始 JSON' }}
      </el-button>
    </div>

    <div v-if="showRaw">
      <el-input
        v-model="rawJson"
        type="textarea"
        :rows="8"
        placeholder='{"type":"object","properties":{...}}'
      />
      <div v-if="rawError" class="schema-error">{{ rawError }}</div>
    </div>

    <div v-else class="schema-properties">
      <div v-for="(prop, key) in properties" :key="key" class="schema-property">
        <el-row :gutter="8" align="middle">
          <el-col :span="6">
            <el-input v-model="prop.name" placeholder="字段名" size="small" @change="syncKey(prop, key)" />
          </el-col>
          <el-col :span="5">
            <el-select v-model="prop.type" placeholder="类型" size="small" style="width: 100%">
              <el-option label="字符串 string" value="string" />
              <el-option label="整数 integer" value="integer" />
              <el-option label="数字 number" value="number" />
              <el-option label="布尔 boolean" value="boolean" />
              <el-option label="数组 array" value="array" />
              <el-option label="对象 object" value="object" />
            </el-select>
          </el-col>
          <el-col :span="9">
            <el-input v-model="prop.description" placeholder="字段说明" size="small" />
          </el-col>
          <el-col :span="2">
            <el-checkbox v-model="prop.required">必填</el-checkbox>
          </el-col>
          <el-col :span="2">
            <el-button link type="danger" size="small" @click="removeProperty(key)" :icon="Delete" />
          </el-col>
        </el-row>
        <el-row v-if="prop.type === 'array'" :gutter="8" class="array-item-type">
          <el-col :span="24">
            <el-select v-model="prop.itemsType" placeholder="数组项类型" size="small" style="width: 160px">
              <el-option label="字符串" value="string" />
              <el-option label="对象" value="object" />
            </el-select>
          </el-col>
        </el-row>
      </div>
      <el-empty v-if="Object.keys(properties).length === 0" description="暂无字段，点击上方添加" :image-size="60" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { Plus, Delete } from '@element-plus/icons-vue'

interface SchemaProperty {
  name: string
  type: string
  description: string
  required: boolean
  itemsType?: string
}

const props = defineProps<{
  modelValue?: object
}>()
const emit = defineEmits<{
  (e: 'update:modelValue', value: object): void
}>()

const showRaw = ref(false)
const rawJson = ref('')
const rawError = ref('')

const properties = ref<Record<string, SchemaProperty>>({})

function initFromValue(value?: object) {
  const schema = value || { type: 'object', properties: {}, required: [] }
  const required = new Set((schema as any).required || [])
  const propsMap: Record<string, SchemaProperty> = {}
  const props = (schema as any).properties || {}
  for (const [key, p] of Object.entries(props)) {
    propsMap[key] = {
      name: key,
      type: (p as any).type || 'string',
      description: (p as any).description || '',
      required: required.has(key),
      itemsType: (p as any).items?.type,
    }
  }
  properties.value = propsMap
}

initFromValue(props.modelValue)

watch(() => props.modelValue, (value) => {
  if (!showRaw.value) {
    initFromValue(value)
  }
})

watch([properties, showRaw], () => {
  if (showRaw.value) {
    try {
      const parsed = JSON.parse(rawJson.value)
      rawError.value = ''
      emit('update:modelValue', parsed)
    } catch (e: any) {
      rawError.value = e.message
    }
    return
  }

  const result: any = {
    type: 'object',
    properties: {},
    required: [],
  }
  for (const [key, prop] of Object.entries(properties.value)) {
    if (!prop.name.trim()) continue
    const field: any = {
      type: prop.type,
      description: prop.description,
    }
    if (prop.type === 'array' && prop.itemsType) {
      field.items = { type: prop.itemsType }
    }
    result.properties[prop.name] = field
    if (prop.required) {
      result.required.push(prop.name)
    }
  }
  emit('update:modelValue', result)
}, { deep: true })

function addProperty() {
  const key = `field_${Object.keys(properties.value).length + 1}`
  properties.value[key] = {
    name: '',
    type: 'string',
    description: '',
    required: false,
  }
}

function removeProperty(key: string) {
  delete properties.value[key]
}

function syncKey(prop: SchemaProperty, oldKey: string) {
  if (prop.name === oldKey) return
  const newKey = prop.name.trim() || oldKey
  const value = properties.value[oldKey]
  delete properties.value[oldKey]
  properties.value[newKey] = value
}

function toggleRaw() {
  if (showRaw.value) {
    // 从 raw 切回可视化：先解析
    try {
      const parsed = JSON.parse(rawJson.value)
      initFromValue(parsed)
      rawError.value = ''
    } catch (e: any) {
      rawError.value = e.message
      return
    }
  } else {
    // 从可视化切到 raw
    rawJson.value = JSON.stringify(props.modelValue || { type: 'object', properties: {} }, null, 2)
  }
  showRaw.value = !showRaw.value
}
</script>

<style scoped>
.schema-editor {
  border: 1px solid var(--el-border-color);
  border-radius: 4px;
  padding: 12px;
  background: var(--el-fill-color-light);
}
.schema-toolbar {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}
.schema-properties {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.schema-property {
  padding: 8px;
  background: var(--el-bg-color);
  border-radius: 4px;
}
.array-item-type {
  margin-top: 8px;
}
.schema-error {
  color: var(--el-color-danger);
  font-size: 12px;
  margin-top: 8px;
}
</style>
