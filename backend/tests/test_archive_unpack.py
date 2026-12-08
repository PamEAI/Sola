"""archive_unpack 回归测试。

覆盖：zip/tar 正常解包、zip-slip 攻击样本拦截、压缩炸弹拒绝、
加密包 need_password 检测、危险扩展名隔离、嵌套包深度限制。
7z/rar 相关用例使用 pytest.importorskip（本地无 py7zr/rarfile 时跳过）。
"""

import asyncio
import io
import os
import sys
import tarfile
import zipfile
from zipfile import ZIP_DEFLATED, ZipInfo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from src.config import settings
from src.tools.archive_unpack import _scan_zip, resolve_input, unpack_archive


def _make_zip(path, entries):
    with zipfile.ZipFile(path, "w", ZIP_DEFLATED) as zf:
        for name, data in entries:
            zf.writestr(name, data)


def _make_gbk_zip(path, name_gbk: bytes, data: bytes) -> None:
    """手工构造无 UTF-8 flag 的 GBK 文件名 zip（模拟 Windows 中文压缩包）。

    Python zipfile 写入非 ASCII 文件名时强制置 UTF-8 flag，无法模拟
    Windows 资源管理器/WinRAR 的 GBK 包，故直接拼 zip 二进制（stored）。
    """
    import struct
    import zlib

    crc = zlib.crc32(data) & 0xFFFFFFFF
    namelen = len(name_gbk)
    # local file header（flags=0 无 UTF-8，method=0 stored）
    lfh = (
        struct.pack("<IHHHHHIIIHH", 0x04034B50, 20, 0, 0, 0, 0, crc, len(data), len(data), namelen, 0)
        + name_gbk
    )
    # central directory header
    cdh = (
        struct.pack(
            "<IHHHHHHIIIHHHHHII",
            0x02014B50, 20, 20, 0, 0, 0, 0, crc, len(data), len(data), namelen, 0, 0, 0, 0, 0, 0,
        )
        + name_gbk
    )
    # end of central directory
    cd_offset = len(lfh) + len(data)
    eocd = struct.pack("<IHHHHIIH", 0x06054B50, 0, 0, 1, 1, len(cdh), cd_offset, 0)
    with open(path, "wb") as f:
        f.write(lfh + data + cdh + eocd)


def test_unpack_zip_normal(tmp_path):
    src = tmp_path / "a.zip"
    _make_zip(src, [("x/1.txt", "hello"), ("2.md", "# title")])
    dest = tmp_path / "out"
    r = unpack_archive(str(src), str(dest))
    assert not r["need_password"]
    assert len(r["extracted"]) == 2
    assert (dest / "x/1.txt").read_text() == "hello"
    assert (dest / "2.md").read_text() == "# title"


def test_unpack_zip_gbk_filename(tmp_path):
    """Windows 中文压缩包：GBK 文件名（无 UTF-8 flag）必须还原为中文，不得乱码。

    2026-08-17 实际故障：Agent工具配置说明.md → Agent╣ñ╛▀┼Σ╓├╦╡├≈.md，
    污染 rel_path 且后续 sort/parse 路径不一致。
    """
    src = tmp_path / "gbk.zip"
    _make_gbk_zip(src, "Agent工具配置说明.md".encode("gbk"), "# 工具配置".encode("utf-8"))
    dest = tmp_path / "out"
    r = unpack_archive(str(src), str(dest))
    assert len(r["extracted"]) == 1
    assert r["extracted"][0]["path"] == "Agent工具配置说明.md", r["extracted"]
    assert (dest / "Agent工具配置说明.md").read_text() == "# 工具配置"
    # 不残留乱码文件
    assert not list(dest.glob("*╣*"))


def test_unpack_zip_utf8_filename_unchanged(tmp_path):
    """UTF-8 flag 条目（非 Windows 压缩）文件名保持原样，不被误改。"""
    src = tmp_path / "u.zip"
    _make_zip(src, [("报告/年度总结.md", "# 总结")])
    dest = tmp_path / "out"
    r = unpack_archive(str(src), str(dest))
    assert r["extracted"][0]["path"] == "报告/年度总结.md"
    assert (dest / "报告/年度总结.md").exists()


def test_resolve_input_workspace_whitelist(tmp_path, monkeypatch):
    """workspace 中间区必须在白名单内（解压后可回读做后续处理）；越界路径仍拒绝。"""
    # agent_uploads_dir / workspace_dir 是只读 property，替换类级 property
    monkeypatch.setattr(
        type(settings), "agent_uploads_dir",
        property(lambda self: str(tmp_path / "uploads")),
    )
    monkeypatch.setattr(
        type(settings), "workspace_dir",
        property(lambda self: str(tmp_path / "workspace")),
    )
    monkeypatch.setattr(settings, "allowed_local_dirs", "")

    ws_dir = tmp_path / "workspace" / "ad8b2558-ab24-4963-ae6e-d24cbe274157"
    ws_dir.mkdir(parents=True)
    (ws_dir / "inbox").mkdir()
    (ws_dir / "inbox" / "计划.txt").write_text("内容", encoding="utf-8")

    # workspace 内路径允许
    p, name = asyncio.run(resolve_input(file_path=str(ws_dir / "inbox" / "计划.txt")))
    assert p.endswith("计划.txt")
    assert name == "计划.txt"

    # 目录本身也允许（file_sort_rename 对目录分拣）
    p2, _ = asyncio.run(resolve_input(file_path=str(ws_dir / "inbox")))
    assert p2.endswith("inbox")

    # 越界路径仍拒绝
    with pytest.raises(ValueError, match="白名单"):
        asyncio.run(resolve_input(file_path=str(tmp_path / "etc" / "passwd")))


def test_zip_slip_blocked(tmp_path):
    src = tmp_path / "evil.zip"
    _make_zip(src, [("../evil.txt", "pwned")])
    dest = tmp_path / "out"
    with pytest.raises(ValueError, match="Zip Slip"):
        unpack_archive(str(src), str(dest))


def test_dangerous_extension_isolated(tmp_path):
    src = tmp_path / "d.zip"
    _make_zip(src, [("virus.exe", "MZ"), ("ok.txt", "fine")])
    dest = tmp_path / "out"
    r = unpack_archive(str(src), str(dest))
    assert len(r["extracted"]) == 1
    assert len(r["skipped"]) == 1
    assert not (dest / "virus.exe").exists()
    assert (dest / "ok.txt").exists()


def test_zip_bomb_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "unpack_max_bytes", 50)
    src = tmp_path / "bomb.zip"
    _make_zip(src, [("a.txt", "x" * 100)])
    with pytest.raises(ValueError, match="压缩炸弹"):
        unpack_archive(str(src), str(tmp_path / "out"))


def test_encrypted_zip_flag_detected():
    info = ZipInfo("secret.txt")
    info.flag_bits |= 0x1
    info.file_size = 100

    class _FakeZF:
        def infolist(self):
            return [info]

    assert _scan_zip(_FakeZF())["encrypted"] is True


def test_tar_gz_normal(tmp_path):
    src = tmp_path / "a.tar.gz"
    with tarfile.open(src, "w:gz") as tf:
        data = b"tar content"
        ti = tarfile.TarInfo("t/1.txt")
        ti.size = len(data)
        tf.addfile(ti, io.BytesIO(data))
    dest = tmp_path / "out"
    r = unpack_archive(str(src), str(dest))
    assert len(r["extracted"]) == 1
    assert (dest / "t/1.txt").read_bytes() == b"tar content"


def test_nested_archive_recursive(tmp_path):
    inner = tmp_path / "inner.zip"
    _make_zip(inner, [("nested.txt", "deep")])
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as zf:
        zf.write(inner, "nested.zip")
    dest = tmp_path / "out"
    r = unpack_archive(str(outer), str(dest), recursive_depth=2)
    names = [e["path"] for e in r["extracted"]]
    assert any("nested.txt" in n for n in names)


def test_7z_with_password(tmp_path):
    py7zr = pytest.importorskip("py7zr")
    src = tmp_path / "e.7z"
    with py7zr.SevenZipFile(src, "w", password="secret") as z:
        # py7zr>=1.1 的 writestr 接受 bytes；旧版接受 BytesIO（兼容两者）
        z.writestr(b"encrypted data", "secret.txt")
    dest = tmp_path / "out"
    # 无密码 → need_password
    r = unpack_archive(str(src), str(dest))
    assert r["need_password"] is True
    # 密码正确 → 解出
    r2 = unpack_archive(str(src), str(dest), password="secret")
    assert r2["need_password"] is False
    assert (dest / "secret.txt").read_bytes() == b"encrypted data"


def test_unsupported_archive_raises(tmp_path):
    src = tmp_path / "a.weird"
    src.write_bytes(b"not an archive")
    with pytest.raises(ValueError, match="不支持的压缩格式"):
        unpack_archive(str(src), str(tmp_path / "out"))
