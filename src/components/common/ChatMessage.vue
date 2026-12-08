<template>
  <div class="message-wrapper" :class="message.role">
    <div class="message-avatar">
      <img v-if="message.role === 'assistant'" src="/logo.png" alt="AI" />
      <el-icon v-else :size="20"><User-Filled /></el-icon>
    </div>
    <div class="message-content">
      <div class="message-header">
        <span class="message-role">{{ message.role === 'assistant' ? 'AI 助手' : '你' }}</span>
        <span class="message-time">{{ formatTime(message.timestamp) }}</span>
      </div>
      
      <!-- Images -->
      <div v-if="message.images && message.images.length > 0" class="message-images">
        <div 
          v-for="(img, idx) in message.images" 
          :key="idx" 
          class="msg-image"
          @click="previewImage(img)"
        >
          <img :src="img" alt="uploaded" />
        </div>
      </div>
      
      <!-- Thinking Content -->
      <div v-if="message.reasoningContent" class="reasoning-block">
        <div class="reasoning-header" @click="showReasoning = !showReasoning">
          <el-icon :size="14">
            <Arrow-Down v-if="showReasoning" />
            <Arrow-Right v-else />
          </el-icon>
          <span>思考过程</span>
        </div>
        <div v-show="showReasoning" class="reasoning-body">
          <MdPreview
            :modelValue="message.reasoningContent"
            :theme="previewTheme"
            previewTheme="default"
            codeTheme=""
            :noMermaid="true"
            :noKatex="true"
            :noHighlight="true"
            :code-foldable="true"
            :auto-fold-threshold="99999"
          />
        </div>
      </div>
      
      <!-- Text Content -->
      <div class="message-text">
        <MdPreview
          :modelValue="message.content"
          :theme="previewTheme"
          previewTheme="default"
          codeTheme=""
          :noMermaid="true"
          :noKatex="true"
          :noHighlight="true"
          :code-foldable="true"
          :auto-fold-threshold="99999"
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { UserFilled, ArrowDown, ArrowRight } from '@element-plus/icons-vue'
import { MdPreview } from 'md-editor-v3'
import 'md-editor-v3/lib/preview.css'
import type { ChatMessage } from '@/types'

const props = defineProps<{
  message: ChatMessage
}>()

const showReasoning = ref(false)

const previewTheme = 'light'

function formatTime(date: Date): string {
  const d = new Date(date)
  return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

function previewImage(img: string) {
  window.open(img, '_blank')
}
</script>

<style scoped>
.message-wrapper {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
  animation: fadeInUp 0.3s ease-out;
}

@keyframes fadeInUp {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}

.message-wrapper.user {
  flex-direction: row-reverse;
}

.message-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  overflow: hidden;
  flex-shrink: 0;
  background: var(--primary-50);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--primary-600);
}

.message-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.message-content {
  max-width: 80%;
  background: var(--bg-secondary);
  border: 1px solid var(--gray-200);
  border-radius: 12px 12px 12px 4px;
  padding: 12px 16px;
}

.message-wrapper.user .message-content {
  background: var(--primary-500);
  color: white;
  border-radius: 12px 12px 4px 12px;
  border: none;
}

.message-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}

.message-role {
  font-size: 12px;
  font-weight: 600;
  color: var(--primary-600);
}

.message-wrapper.user .message-role {
  color: rgba(255,255,255,0.9);
}

.message-time {
  font-size: 11px;
  color: var(--text-tertiary);
}

.message-wrapper.user .message-time {
  color: rgba(255,255,255,0.7);
}

.message-images {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}

.msg-image {
  width: 120px;
  height: 120px;
  border-radius: var(--radius-sm);
  overflow: hidden;
  cursor: pointer;
  border: 1px solid var(--gray-200);
}

.msg-image img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.2s;
}

.msg-image:hover img {
  transform: scale(1.05);
}

/* Reasoning block */
.reasoning-block {
  margin-bottom: 8px;
  border: 1px solid var(--gray-200);
  border-radius: var(--radius-md);
  background: var(--gray-50);
}

.reasoning-header {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  font-size: 12px;
  color: var(--text-tertiary);
  cursor: pointer;
  user-select: none;
}

.reasoning-header:hover {
  color: var(--primary-600);
}

.reasoning-body {
  padding: 0 10px 10px;
  font-size: 13px;
  color: var(--text-secondary);
}

.reasoning-body :deep(p) {
  margin: 4px 0;
}

/* Message text with md-editor-v3 */
.message-text {
  font-size: 14px;
  line-height: 1.7;
  color: var(--text-primary);
}

.message-wrapper.user .message-text {
  color: white;
}

/* Override md-editor-v3 styles for message bubbles */
.message-text :deep(.md-editor-preview) {
  font-size: 14px;
  line-height: 1.7;
}

.message-text :deep(.md-editor-preview p) {
  margin: 6px 0;
}

.message-text :deep(.md-editor-preview pre) {
  background: var(--gray-800);
  color: var(--gray-50);
  padding: 12px;
  border-radius: var(--radius-sm);
  overflow-x: auto;
  margin: 8px 0;
}

.message-wrapper.user .message-text :deep(.md-editor-preview pre) {
  background: rgba(0,0,0,0.2);
}

.message-text :deep(.md-editor-preview code) {
  background: var(--gray-100);
  padding: 2px 6px;
  border-radius: 4px;
  font-size: 13px;
}

.message-wrapper.user .message-text :deep(.md-editor-preview code) {
  background: rgba(255,255,255,0.2);
  color: white;
}

.message-text :deep(.md-editor-preview pre code) {
  background: transparent;
  color: inherit;
  padding: 0;
}

/* 代码块固定最大高度，超出时内部滚动；保留手动折叠，禁止自动折叠 */
.message-text :deep(.md-editor-preview .md-editor-code pre),
.reasoning-body :deep(.md-editor-preview .md-editor-code pre) {
  max-height: 200px;
  overflow: auto;
}

.message-text :deep(.md-editor-preview table) {
  border-collapse: collapse;
  margin: 8px 0;
}

.message-text :deep(.md-editor-preview th),
.message-text :deep(.md-editor-preview td) {
  border: 1px solid var(--gray-200);
  padding: 6px 10px;
}

.message-text :deep(.md-editor-preview blockquote) {
  border-left: 3px solid var(--primary-400);
  padding-left: 12px;
  margin: 8px 0;
  color: var(--text-secondary);
}
</style>
