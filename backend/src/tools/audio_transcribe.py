"""
audio_transcribe.py — 音频/视频转文字工具
使用 openai-whisper 本地模型，不调用外部 API。
支持常见音频格式及 mp4/mkv 等视频（自动提取音轨）。
输出格式：纯文本 / SRT 字幕 / 带时间戳 JSON。
依赖：openai-whisper、pydub（视频音轨提取需系统 ffmpeg）
"""

import json
import os
import tempfile

try:
    import whisper

    HAS_WHISPER = True
except ImportError:
    HAS_WHISPER = False

try:
    from pydub import AudioSegment

    HAS_PYDUB = True
except ImportError:
    HAS_PYDUB = False

# 支持的格式
AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".wma", ".opus"}
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv"}

# 全局模型缓存
_whisper_model = None
_whisper_model_size = None


def _get_whisper_model(model_size: str = "base"):
    """懒加载并缓存 Whisper 模型，避免重复加载。"""
    global _whisper_model, _whisper_model_size
    if _whisper_model is None or _whisper_model_size != model_size:
        _whisper_model = whisper.load_model(model_size)
        _whisper_model_size = model_size
    return _whisper_model


def _extract_audio(input_path: str) -> str:
    """从视频文件提取音轨为 WAV，返回临时文件路径。"""
    if not HAS_PYDUB:
        raise ImportError("pydub 未安装: pip install pydub")
    audio = AudioSegment.from_file(input_path)
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    audio.export(tmp.name, format="wav")
    return tmp.name


def _format_srt_time(seconds: float) -> str:
    """将秒数转换为 SRT 时间格式 HH:MM:SS,mmm"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def audio_transcribe(
    file_path: str,
    model_size: str = "base",
    language: str = "",
    task: str = "transcribe",
    output_format: str = "text",
    **kwargs,
) -> str:
    """
    将音频/视频文件转录为文字。

    Args:
        file_path: 音频或视频文件路径
        model_size: Whisper 模型大小 —
            "tiny": 最快精度最低（~1GB VRAM）
            "base": 推荐默认（~1GB VRAM）
            "small": 更好精度（~2GB VRAM）
            "medium": 高精度（~5GB VRAM）
            "large": 最高精度（~10GB VRAM）
        language: 语言代码（如 "zh"、"en"），留空自动检测
        task: "transcribe"（原语言转录）或 "translate"（翻译为英文）
        output_format: "text"（纯文本）/ "srt"（SRT 字幕）/ "json"（含时间戳）

    Returns:
        转录结果文本、时间戳、语言检测信息
    """
    if not HAS_WHISPER:
        return json.dumps(
            {
                "error": "openai-whisper 未安装",
                "install": "pip install openai-whisper",
                "note": "需要 ffmpeg: apt install ffmpeg 或 brew install ffmpeg",
            },
            ensure_ascii=False,
        )

    if not file_path or not os.path.exists(file_path):
        return json.dumps({"error": f"文件不存在: {file_path}"}, ensure_ascii=False)

    _, ext = os.path.splitext(file_path)
    ext = ext.lower()

    # 视频文件先提取音轨
    tmp_audio = None
    if ext in VIDEO_EXTENSIONS:
        try:
            tmp_audio = _extract_audio(file_path)
            audio_path = tmp_audio
        except Exception as e:
            return json.dumps({"error": f"提取音轨失败: {e}"}, ensure_ascii=False)
    elif ext in AUDIO_EXTENSIONS:
        audio_path = file_path
    else:
        supported = ", ".join(sorted(AUDIO_EXTENSIONS | VIDEO_EXTENSIONS))
        return json.dumps(
            {"error": f"不支持的格式: {ext}，支持: {supported}"},
            ensure_ascii=False,
        )

    try:
        model = _get_whisper_model(model_size)
        options = {"task": task}
        if language:
            options["language"] = language

        result = model.transcribe(audio_path, **options)

        detected_language = result.get("language", "unknown")
        segments = result.get("segments", [])
        full_text = result.get("text", "").strip()

        output = {
            "language": detected_language,
            "model": model_size,
            "duration_seconds": round(segments[-1]["end"], 1) if segments else 0,
            "text": full_text,
            "segment_count": len(segments),
        }

        if output_format == "srt":
            srt_lines = []
            for i, seg in enumerate(segments, 1):
                start = _format_srt_time(seg["start"])
                end = _format_srt_time(seg["end"])
                srt_lines.append(f"{i}\n{start} --> {end}\n{seg['text'].strip()}\n")
            output["srt"] = "\n".join(srt_lines)

        elif output_format == "json":
            output["segments"] = [
                {
                    "id": seg["id"],
                    "start": round(seg["start"], 2),
                    "end": round(seg["end"], 2),
                    "text": seg["text"].strip(),
                }
                for seg in segments
            ]

        return json.dumps(output, ensure_ascii=False)

    except Exception as e:
        return json.dumps({"error": f"转录失败: {e}"}, ensure_ascii=False)
    finally:
        if tmp_audio and os.path.exists(tmp_audio):
            os.unlink(tmp_audio)
