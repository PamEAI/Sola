<template>
  <MdPreview
    :editorId="editorId"
    :modelValue="content"
    previewOnly
    :theme="theme"
    previewTheme="default"
    codeTheme=""
    :no-mermaid="true"
    :no-katex="true"
    :no-highlight="true"
    :code-foldable="true"
    :auto-fold-threshold="99999"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { MdPreview } from 'md-editor-v3';
import 'md-editor-v3/lib/preview.css';

const props = defineProps<{
  content: string;
  editorId?: string;
}>();

const theme = 'light';

const editorId = computed(() => props.editorId || 'md-preview-default');
</script>

<style scoped>
:deep(.md-editor-preview) {
  font-size: 14px;
  line-height: 1.7;
}

:deep(.md-editor-preview p) {
  margin: 0.6em 0;
}

/* 代码块固定最大高度，超出时内部滚动；保留手动折叠，禁止自动折叠 */
:deep(.md-editor-preview .md-editor-code pre) {
  max-height: 200px;
  overflow: auto;
}
</style>
