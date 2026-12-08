"""执行器参数校验回归测试。

覆盖 _validate_params 对 None 值的处理：非必填参数传 None（如 LLM 显式传 null
或 Pydantic 默认填充 None）应视为未提供，不得报类型错误。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.agent_tools.executor import _validate_params

_SCHEMA = {
    "type": "object",
    "properties": {
        "pptd_main": {"type": "string"},
        "pages": {"type": "object"},
        "output_filename": {"type": "string"},
        "check": {"type": "boolean"},
    },
    "required": ["pptd_main"],
}


def test_optional_none_params_are_skipped():
    # LLM 显式传 pages=None / output_filename=None：非必填，应通过校验
    assert _validate_params(_SCHEMA, {"pptd_main": "title: x", "pages": None}) is None
    assert _validate_params(_SCHEMA, {"pptd_main": "title: x", "pages": None, "output_filename": None, "check": None}) is None


def test_required_none_param_is_rejected():
    assert _validate_params(_SCHEMA, {"pptd_main": None}) is not None
    assert _validate_params(_SCHEMA, {}) is not None


def test_wrong_type_still_rejected():
    assert _validate_params(_SCHEMA, {"pptd_main": "title: x", "pages": "not-a-dict"}) is not None
    assert _validate_params(_SCHEMA, {"pptd_main": "title: x", "check": "yes"}) is not None


def test_valid_params_pass():
    assert _validate_params(_SCHEMA, {"pptd_main": "title: x", "pages": {"pages/cover.page": "pageType: cover"}}) is None
