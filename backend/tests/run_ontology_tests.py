"""运行全部本体论相关回归测试。"""

import asyncio
import sys

from test_ontology_poc import test_ontology_poc_end_to_end
from test_ontology_maintenance import test_patch_and_diff


async def main():
    await test_ontology_poc_end_to_end()
    await test_patch_and_diff()
    print("All ontology tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
