"""executor Prompt 型工具文件引用注入测试：_load_prompt_file_refs。

验证：Prompt 型工具（如 data_analysis）的 params 中指向平台可访问目录
（exports / agent-uploads / workspace / ALLOWED_LOCAL_DIRS）的文件路径
会被只读读取内容并注入 user_content，供 LLM 直接分析。
"""

import pytest

from src.agent_tools import executor


class FakeSettings:
    agent_uploads_dir = None
    exports_dir = None
    workspace_dir = None
    allowed_local_dirs = ""


@pytest.fixture
def fake_settings(tmp_path, monkeypatch):
    fs = FakeSettings()
    fs.agent_uploads_dir = str(tmp_path / "agent-uploads")
    fs.exports_dir = str(tmp_path / "exports")
    fs.workspace_dir = str(tmp_path / "workspace")
    fs.allowed_local_dirs = str(tmp_path / "local-inbox")
    for d in (fs.agent_uploads_dir, fs.exports_dir, fs.workspace_dir, fs.allowed_local_dirs):
        (tmp_path / d.split(tmp_path.name)[1].lstrip("\\/")).mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(executor, "settings", fs)
    return fs


def _mkdir(fs, name):
    import os
    p = os.path.join(fs.exports_dir, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


class TestLoadPromptFileRefs:
    def test_reads_csv_in_exports(self, fake_settings):
        p = _mkdir(fake_settings, "data.csv")
        with open(p, "w", encoding="utf-8") as f:
            f.write("name,value\na,1\nb,2\n")
        out = executor._load_prompt_file_refs({"data_ref": p})
        assert p in out
        assert "name,value" in out[p]
        assert "a,1" in out[p]

    def test_reads_xlsx_via_pandas(self, fake_settings):
        pd = pytest.importorskip("pandas")
        p = _mkdir(fake_settings, "audit.xlsx")
        df = pd.DataFrame({"分项": ["土方", "混凝土"], "金额": [1000, 2000]})
        df.to_excel(p, index=False)
        out = executor._load_prompt_file_refs({"file_path": p})
        assert p in out
        assert "土方" in out[p]
        assert "混凝土" in out[p]

    def test_reads_txt_uploads(self, fake_settings):
        p = _mkdir(fake_settings, "note.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write("# 说明\n内容")
        out = executor._load_prompt_file_refs({"data_ref": p})
        assert "内容" in out[p]

    def test_outside_whitelist_skipped(self, fake_settings, tmp_path):
        outside = tmp_path / "outside.txt"
        outside.write_text("secret", encoding="utf-8")
        out = executor._load_prompt_file_refs({"data_ref": str(outside)})
        assert out == {}

    def test_missing_file_skipped(self, fake_settings):
        out = executor._load_prompt_file_refs({"data_ref": _mkdir(fake_settings, "nope.csv")})
        assert out == {}

    def test_non_path_string_skipped(self, fake_settings):
        out = executor._load_prompt_file_refs({"analysis_goal": "分析造价"})
        assert out == {}

    def test_list_of_paths(self, fake_settings):
        p1 = _mkdir(fake_settings, "a.csv")
        p2 = _mkdir(fake_settings, "b.txt")
        with open(p1, "w", encoding="utf-8") as f:
            f.write("x,y\n1,2\n")
        with open(p2, "w", encoding="utf-8") as f:
            f.write("hello")
        out = executor._load_prompt_file_refs({"files": [p1, p2]})
        assert p1 in out and p2 in out

    def test_truncates_long_content(self, fake_settings):
        p = _mkdir(fake_settings, "long.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write("x" * 30000)
        out = executor._load_prompt_file_refs({"data_ref": p})
        assert "已截断" in out[p]

    def test_unsupported_type_hint(self, fake_settings):
        p = _mkdir(fake_settings, "doc.pdf")
        with open(p, "wb") as f:
            f.write(b"%PDF-1.4 fake")
        out = executor._load_prompt_file_refs({"data_ref": p})
        assert "不支持自动读取" in out[p]
