"""统一的产物导出帮助函数（平台级产物登记）。

把工具生成的产物安全收敛到 ``settings.exports_dir``，使其落在
``_extract_generated_files`` 的白名单目录内，保证前端「生成文件」下载按钮可用。

用法（在工具函数返回前）::

    from src.tools._export import export_file
    ...
    return export_file(out_path, name="报告.pdf")

约定：
- 所有会在后台生成文件的工具，产物一律通过本函数登记（或保证 file_path
  落在 exports_dir / agent_uploads_dir 内）；
- 不要接受调用方传入的任意 output_path 写文件——平台只认白名单目录内的产物。
"""

import mimetypes
import shutil
import uuid
from pathlib import Path

from src.config import settings


def export_file(src, name=None) -> dict:
    """把产物文件 src 登记到 exports_dir，返回标准产物 dict。

    - src 已在 exports_dir 内 → 原样引用（不重复拷贝，不重复加 uuid 前缀）；
    - src 在其他位置 → 复制到 exports_dir（带 uuid 前缀防冲突）；
    - 目标名仅取 basename，防止目录逃逸。

    Returns:
        {"file_path": str, "name": str, "size": int, "type": str}；
        src 不是文件时返回 {"error": ...}。
    """
    src_path = Path(src).resolve()
    if not src_path.is_file():
        return {"error": f"产物文件不存在: {src}"}

    exports = Path(settings.exports_dir).resolve()
    exports.mkdir(parents=True, exist_ok=True)

    try:
        src_path.relative_to(exports)
        final = src_path
    except ValueError:
        safe_name = Path(name).name if name else src_path.name
        final = exports / f"{uuid.uuid4().hex[:8]}_{safe_name}"
        try:
            shutil.copy2(src_path, final)
        except OSError as e:
            return {"error": f"产物登记失败: {e}"}

    mime = mimetypes.guess_type(str(final))[0] or "application/octet-stream"
    try:
        size = final.stat().st_size
    except OSError:
        size = 0
    return {"file_path": str(final), "name": final.name, "size": size, "type": mime}
