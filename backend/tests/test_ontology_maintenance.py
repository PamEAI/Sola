"""本体维护补丁与 diff 回归测试。"""

import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.ontology.patch import apply_patch, compute_diff
from src.ontology.engine import OntologyEngine


import pytest

@pytest.mark.asyncio
async def test_patch_and_diff():
    source = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "src", "ontology", "data", "contract_review.ttl",
    )
    with tempfile.TemporaryDirectory() as tmp:
        target = os.path.join(tmp, "patched.ttl")
        operations = [
            {
                "op": "add_class",
                "name": "LeaseContract",
                "parent": "Contract",
                "label": "租赁合同",
            },
            {
                "op": "add_step",
                "process": "ContractReviewFlow",
                "name": "VerifyPartyStep",
                "order": 4,
                "action": "tool",
                "tool": "information_extract",
                "parameters": {"file_path": "{{file_path}}", "fields": ["甲方", "乙方"]},
                "output_var": "parties",
                "description": "验证合同甲乙双方",
            },
        ]

        result = apply_patch(source, target, operations, "http://sola.local/ontology/contract-review")
        assert result["success"], result.get("error")
        assert len(result["affected"]) == 2

        diff = compute_diff(source, target)
        assert diff["added_count"] > 0

        # 验证补丁后的本体可被加载
        engine = OntologyEngine(target)
        steps = engine.get_process_steps("http://sola.local/ontology/contract-review#ContractReviewFlow")
        assert any(s["step_name"] == "VerifyPartyStep" for s in steps)

        print("Maintenance patch & diff test passed")


if __name__ == "__main__":
    asyncio.run(test_patch_and_diff())
