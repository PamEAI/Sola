import imageCompression from 'browser-image-compression';
import JSZip from 'jszip';

export interface CompressOptions {
  /** 最大宽度或高度（像素），默认 1920 */
  maxWidthOrHeight?: number;
  /** 最大文件大小（MB），默认不限制 */
  maxSizeMB?: number;
  /** 图片质量 0-1，默认 0.85 */
  quality?: number;
  /** 进度回调 0-100 */
  onProgress?: (progress: number) => void;
}

const DEFAULT_IMAGE_OPTIONS: CompressOptions = {
  maxWidthOrHeight: 1920,
  maxSizeMB: 5,
  quality: 0.85,
};

function reportProgress(onProgress: CompressOptions['onProgress'], percent: number) {
  onProgress?.(Math.min(100, Math.max(0, Math.round(percent))));
}

/**
 * 压缩图片文件。
 * 使用 browser-image-compression 在保持画质的前提下压缩尺寸和体积。
 */
export async function compressImage(file: File, options: CompressOptions = {}): Promise<File> {
  const opts = { ...DEFAULT_IMAGE_OPTIONS, ...options };
  const compressedBlob = await imageCompression(file, {
    maxWidthOrHeight: opts.maxWidthOrHeight,
    maxSizeMB: opts.maxSizeMB,
    initialQuality: opts.quality,
    useWebWorker: true,
    preserveExif: false,
    onProgress: (p: number) => reportProgress(opts.onProgress, p * 100),
  });

  // 保持原文件名，仅替换扩展名（浏览器压缩后可能是 jpeg）
  const originalName = file.name.replace(/\.[^/.]+$/, '');
  const ext = compressedBlob.type === 'image/png' ? 'png' : 'jpg';
  const compressedFile = new File([compressedBlob], `${originalName}.${ext}`, {
    type: compressedBlob.type,
    lastModified: file.lastModified,
  });

  return compressedFile;
}

/**
 * 压缩普通文件（非图片）。
 * 使用 JSZip 进行 DEFLATE 压缩，对 PDF/DOCX/TXT 等文档类文件有一定压缩效果。
 */
export async function compressDocument(file: File, options: CompressOptions = {}): Promise<File> {
  const opts = { ...DEFAULT_IMAGE_OPTIONS, ...options };
  const zip = new JSZip();
  zip.file(file.name, file);

  const blob = await zip.generateAsync(
    { type: 'blob', compression: 'DEFLATE', compressionOptions: { level: 6 } },
    (metadata) => {
      reportProgress(opts.onProgress, metadata.percent);
    }
  );

  const compressedFile = new File([blob], `${file.name}.zip`, {
    type: 'application/zip',
    lastModified: file.lastModified,
  });

  return compressedFile;
}

/**
 * 根据文件类型选择压缩方式。
 *
 * 图片：使用 browser-image-compression 压缩尺寸/质量。
 * 文档（PDF/DOCX 等）：目前保持原格式上传，确保后端 document_parse 工具能直接解析。
 * 如需对文档进行 zip 打包压缩，可显式调用 compressDocument。
 */
export async function compressFile(file: File, options: CompressOptions = {}): Promise<File> {
  if (file.type.startsWith('image/')) {
    return compressImage(file, options);
  }
  // Documents are kept as-is so the backend parser can read them.
  return file;
}

/**
 * 生成图片本地预览 URL（压缩前/后均可）。
 */
export function createImagePreview(file: File): string {
  return URL.createObjectURL(file);
}

/**
 * 释放预览 URL。
 */
export function revokeImagePreview(url: string) {
  URL.revokeObjectURL(url);
}
