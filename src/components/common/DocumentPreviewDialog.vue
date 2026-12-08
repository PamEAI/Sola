<template>
  <el-dialog
    :model-value="modelValue"
    @update:model-value="(v: boolean) => $emit('update:modelValue', v)"
    :title="title"
    width="80%"
    top="5vh"
    destroy-on-close
  >
    <div v-loading="loading" class="preview-body">
      <img v-if="previewType === 'image'" :src="previewUrl" class="preview-image" />

      <div v-else-if="previewType === 'pdf'" class="preview-pdf">
        <div v-for="(page, idx) in pdfPages" :key="idx" class="pdf-page">
          <canvas :ref="(el) => setPageCanvas(el as HTMLCanvasElement, idx)" />
        </div>
      </div>

      <pre v-else-if="previewType === 'text'" class="preview-text">{{ previewText }}</pre>
      <div v-else-if="previewType === 'docx'" class="preview-docx" v-html="docxHtml"></div>
      <div v-else-if="previewType === 'xlsx'" class="preview-xlsx" v-html="xlsxHtml"></div>
      <div v-else class="preview-unsupported">
        <el-icon :size="48"><Document /></el-icon>
        <p>该文件类型暂不支持在线预览，请下载后查看</p>
        <p class="file-type">{{ getFileExt(props.doc?.filename || '') }}</p>
        <el-button type="primary" @click="downloadDoc">下载文件</el-button>
      </div>
    </div>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, computed, watch, nextTick } from 'vue';
import { ElMessage } from 'element-plus';
import { Document } from '@element-plus/icons-vue';

// Dynamic imports for heavy libraries - only loaded when needed
let mammothModule: typeof import('mammoth') | null = null;
let xlsxModule: typeof import('@e965/xlsx') | null = null;
let pdfjsLib: typeof import('pdfjs-dist') | null = null;

async function loadMammoth() {
  if (!mammothModule) mammothModule = await import('mammoth');
  return mammothModule;
}

async function loadXlsx() {
  if (!xlsxModule) xlsxModule = await import('@e965/xlsx');
  return xlsxModule;
}

async function loadPdfjs() {
  if (!pdfjsLib) {
    pdfjsLib = await import('pdfjs-dist');
    const workerUrl = (await import('pdfjs-dist/build/pdf.worker.min.mjs?url')).default;
    pdfjsLib.GlobalWorkerOptions.workerSrc = workerUrl;
  }
  return pdfjsLib;
}

interface PreviewDoc {
  id: string;
  filename: string;
}

const props = defineProps<{
  modelValue: boolean;
  doc: PreviewDoc | null;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void;
}>();

const loading = ref(false);
const previewType = ref<'image' | 'pdf' | 'text' | 'docx' | 'xlsx' | 'unsupported'>('unsupported');
const previewUrl = ref('');
const previewText = ref('');
const docxHtml = ref('');
const xlsxHtml = ref('');
const pdfPages = ref<Array<{ width: number; height: number }>>([]);
const pageCanvases = ref<Map<number, HTMLCanvasElement>>(new Map());

const title = computed(() => props.doc?.filename || '文件预览');

function getFileExt(filename: string): string {
  const idx = filename.lastIndexOf('.');
  return idx >= 0 ? filename.slice(idx + 1).toLowerCase() : '';
}

function detectPreviewType(filename: string): typeof previewType.value {
  const ext = getFileExt(filename);
  const imageExts = ['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'svg'];
  const textExts = ['txt', 'md', 'markdown', 'json', 'csv', 'xml', 'yaml', 'yml', 'log', 'py', 'js', 'ts', 'vue', 'html', 'css'];
  if (imageExts.includes(ext)) return 'image';
  if (ext === 'pdf') return 'pdf';
  if (textExts.includes(ext)) return 'text';
  if (ext === 'docx') return 'docx';
  if (ext === 'xlsx' || ext === 'xls') return 'xlsx';
  return 'unsupported';
}

function buildDownloadUrl(docId: string): string {
  const token = localStorage.getItem('sola_token') || '';
  return `/api/v2/documents/${docId}/download?t=${encodeURIComponent(token)}`;
}

function buildPreviewUrl(docId: string): string {
  const token = localStorage.getItem('sola_token') || '';
  return `/api/v2/documents/${docId}/preview?t=${encodeURIComponent(token)}`;
}

function downloadDoc() {
  if (!props.doc) return;
  window.open(buildDownloadUrl(props.doc.id), '_blank');
}

function setPageCanvas(el: HTMLCanvasElement | null, idx: number) {
  if (el) {
    pageCanvases.value.set(idx, el);
  }
}

async function renderPdfPages(arrayBuffer: ArrayBuffer) {
  const pdfjs = await loadPdfjs();
  const pdf = await pdfjs.getDocument({ data: arrayBuffer }).promise;
  const pages: Array<{ width: number; height: number }> = [];
  for (let i = 1; i <= pdf.numPages; i++) {
    const page = await pdf.getPage(i);
    const viewport = page.getViewport({ scale: 1.5 });
    pages.push({ width: viewport.width, height: viewport.height });
  }
  pdfPages.value = pages;

  await nextTick();

  for (let i = 1; i <= pdf.numPages; i++) {
    const page = await pdf.getPage(i);
    const canvas = pageCanvases.value.get(i - 1);
    if (!canvas) continue;
    const ctx = canvas.getContext('2d');
    if (!ctx) continue;
    const viewport = page.getViewport({ scale: 1.5 });
    canvas.width = viewport.width;
    canvas.height = viewport.height;
    await page.render({ canvasContext: ctx, viewport }).promise;
  }
}

async function loadPreview() {
  if (!props.doc) return;
  previewType.value = detectPreviewType(props.doc.filename);
  loading.value = true;
  previewUrl.value = '';
  previewText.value = '';
  docxHtml.value = '';
  xlsxHtml.value = '';
  pdfPages.value = [];
  pageCanvases.value.clear();
  const url = buildDownloadUrl(props.doc.id);
  const token = localStorage.getItem('sola_token') || '';

  try {
    if (previewType.value === 'image') {
      previewUrl.value = buildPreviewUrl(props.doc.id);
    } else if (previewType.value === 'pdf') {
      const res = await fetch(buildPreviewUrl(props.doc.id), { headers: { Authorization: `Bearer ${token}` } });
      if (!res.ok) throw new Error('加载失败');
      await renderPdfPages(await res.arrayBuffer());
    } else if (previewType.value === 'text') {
      const res = await fetch(url, { headers: { Authorization: `Bearer ${token}` } });
      if (!res.ok) throw new Error('加载失败');
      previewText.value = await res.text();
    } else if (previewType.value === 'docx') {
      const res = await fetch(url, { headers: { Authorization: `Bearer ${token}` } });
      if (!res.ok) throw new Error('加载失败');
      const arrayBuffer = await res.arrayBuffer();
      const mammoth = await loadMammoth();
      const result = await mammoth.convertToHtml({ arrayBuffer });
      docxHtml.value = result.value;
    } else if (previewType.value === 'xlsx') {
      const res = await fetch(url, { headers: { Authorization: `Bearer ${token}` } });
      if (!res.ok) throw new Error('加载失败');
      const arrayBuffer = await res.arrayBuffer();
      const XLSX = await loadXlsx();
      const workbook = XLSX.read(arrayBuffer, { type: 'array' });
      let html = '';
      workbook.SheetNames.forEach((sheetName) => {
        const worksheet = workbook.Sheets[sheetName];
        html += `<h4 class="sheet-name">${sheetName}</h4>`;
        html += XLSX.utils.sheet_to_html(worksheet, { id: '', editable: false });
      });
      xlsxHtml.value = html;
    }
  } catch (error) {
    ElMessage.error('预览加载失败');
    previewType.value = 'unsupported';
  } finally {
    loading.value = false;
  }
}

watch(
  () => props.modelValue,
  (visible) => {
    if (visible && props.doc) {
      loadPreview();
    }
  }
)
</script>

<style scoped>
.preview-body {
  min-height: 200px;
  max-height: calc(90vh - 180px);
  overflow: auto;
  display: flex;
  align-items: center;
  justify-content: center;
}

.preview-image {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.preview-pdf {
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
  padding: 16px 0;
}

.pdf-page {
  background: var(--bg-1);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  padding: 8px;
}

.pdf-page canvas {
  display: block;
  max-width: 100%;
}

.preview-text {
  width: 100%;
  min-height: 400px;
  max-height: 70vh;
  overflow: auto;
  background: var(--bg-2);
  padding: 16px;
  border-radius: var(--r-md);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 13px;
  line-height: 1.6;
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.preview-unsupported {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 48px 0;
  color: var(--t3);
}

.preview-unsupported .file-type {
  font-size: 12px;
  color: var(--t4);
  text-transform: uppercase;
}

.preview-docx {
  width: 100%;
  min-height: 400px;
  max-height: 70vh;
  overflow: auto;
  background: var(--bg-1);
  padding: 24px;
  border-radius: var(--r-md);
  line-height: 1.6;
}

.preview-xlsx {
  width: 100%;
  min-height: 400px;
  max-height: 70vh;
  overflow: auto;
  background: var(--bg-1);
  padding: 16px;
  border-radius: var(--r-md);
}

.preview-xlsx :deep(table) {
  border-collapse: collapse;
  width: 100%;
  font-size: 13px;
}

.preview-xlsx :deep(th),
.preview-xlsx :deep(td) {
  border: 1px solid var(--border-0);
  padding: 6px 10px;
  text-align: left;
}

.preview-xlsx :deep(th) {
  background: var(--bg-3);
  font-weight: 600;
}

.preview-xlsx :deep(.sheet-name) {
  margin: 16px 0 8px;
  font-size: 14px;
  color: var(--t1);
}

.preview-xlsx :deep(.sheet-name:first-child) {
  margin-top: 0;
}
</style>
