"""内置 Agent 工具定义。

应用启动时会将这些工具注册到 agent_tools 表中，作为动态工具库的基础。
所有内置工具已按 Skill 化标准补充 when_to_use、examples、variables、icon、color 等元数据。
"""

from typing import List, Dict, Any


BUILTIN_TOOLS: List[Dict[str, Any]] = [
    {
        "tool_id": "document_parse",
        "name": "文档解析",
        "domain": "通用",
        "sub_domain": "文档处理",
        "tags": ["文档", "解析", "PDF", "Word"],
        "trigger_keywords": "文档解析,提取文本,读取文件,解析PDF,解析Word,解析文档,提取内容",
        "trigger_patterns": [],
        "description": "解析PDF/Word/图片等文档，提取文本、表格、图片结构。",
        "when_to_use": "当用户需要读取或解析文档内容时使用。支持 PDF、Word、图片、TXT、Markdown 等格式。",
        "examples": [
            {"query": "帮我解析这份PDF", "params": {"file_path": "{file_path}"}},
            {"query": "提取这个Word文档的内容", "params": {"file_path": "{file_path}", "enable_ocr": True}},
        ],
        "variables": [
            {"name": "file_path", "type": "string", "description": "待解析文件的本地路径", "required": True},
            {"name": "enable_ocr", "type": "boolean", "description": "是否对图片型内容启用 OCR", "required": False},
            {"name": "enable_table", "type": "boolean", "description": "是否提取表格结构", "required": False},
        ],
        "instructions": "当用户需要读取或解析文档内容时，调用此工具。支持 PDF、Word、图片、TXT、Markdown 等格式。",
        "implementation_type": "function",
        "task_type": "parse",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "待解析文件的本地路径"},
                "enable_ocr": {"type": "boolean", "description": "是否对图片型内容启用 OCR", "default": True},
                "enable_table": {"type": "boolean", "description": "是否提取表格结构", "default": True},
            },
            "required": ["file_path"],
        },
        "response_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "fileType": {"type": "string"},
                "method": {"type": "string"},
            },
        },
        "runtime_config": {
            "module": "src.tools.document_parse",
            "function": "document_parse",
            "supported_file_types": [".pdf", ".docx", ".doc", ".txt", ".md", ".jpg", ".jpeg", ".png", ".webp"],
        },
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 1,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "Document",
        "color": "#409EFF",
    },
    {
        "tool_id": "ocr_recognize",
        "name": "OCR识别",
        "domain": "通用",
        "sub_domain": "图像处理",
        "tags": ["OCR", "文字识别", "图片"],
        "trigger_keywords": "OCR,识别文字,图片文字,文字识别,提取文字,图片转文字",
        "trigger_patterns": [],
        "description": "识别图片中的文字内容，保持原有排版。",
        "when_to_use": "当用户上传图片并要求提取其中文字时使用。支持中文、英文、表格图片。",
        "examples": [
            {"query": "识别这张图片里的文字", "params": {"file_path": "{file_path}"}},
            {"query": "把这张照片里的文字提取出来", "params": {"file_path": "{file_path}", "language": "ch"}},
        ],
        "variables": [
            {"name": "file_path", "type": "string", "description": "待识别图片的本地路径", "required": True},
            {"name": "language", "type": "string", "description": "主要语言：ch/en/auto", "required": False},
        ],
        "instructions": "当用户上传图片并要求提取其中文字时，调用此工具。",
        "implementation_type": "function",
        "task_type": "image_ocr",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "待识别图片的本地路径"},
            },
            "required": ["file_path"],
        },
        "response_schema": {"type": "object", "properties": {"text": {"type": "string"}}},
        "runtime_config": {
            "module": "src.tools.ocr_recognize",
            "function": "ocr_recognize",
            "supported_file_types": [".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"],
        },
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 2,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "View",
        "color": "#67C23A",
    },
    {
        "tool_id": "image_understand",
        "name": "图像理解",
        "domain": "通用",
        "sub_domain": "图像处理",
        "tags": ["图像", "理解", "视觉"],
        "trigger_keywords": "图片,图像,看图,这张图,图片内容,图像内容,描述图片",
        "trigger_patterns": [],
        "description": "理解图片内容并回答用户关于图片的问题。",
        "when_to_use": "当用户询问图片内容、要求描述图片或基于图片回答问题时使用。",
        "examples": [
            {"query": "这张图里有什么？", "params": {"file_path": "{file_path}"}},
            {"query": "请描述这张图片", "params": {"file_path": "{file_path}", "question": "描述图片内容"}},
        ],
        "variables": [
            {"name": "file_path", "type": "string", "description": "待理解图片的本地路径", "required": True},
            {"name": "question", "type": "string", "description": "用户关于图片的问题", "required": False},
        ],
        "instructions": "当用户询问图片内容、要求描述图片或基于图片回答问题时，调用此工具。",
        "implementation_type": "function",
        "task_type": "image_understanding",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "待理解图片的本地路径"},
                "question": {"type": "string", "description": "用户关于图片的问题"},
            },
            "required": ["file_path"],
        },
        "response_schema": {"type": "object", "properties": {"answer": {"type": "string"}}},
        "runtime_config": {
            "module": "src.tools.image_understand",
            "function": "image_understand",
            "supported_file_types": [".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"],
        },
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 2,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "Picture",
        "color": "#E6A23C",
    },
    {
        "tool_id": "information_extract",
        "name": "信息提取",
        "domain": "通用",
        "sub_domain": "结构化抽取",
        "tags": ["提取", "抽取", "结构化"],
        "trigger_keywords": "提取,抽取,信息提取,字段提取,结构化,关键信息",
        "trigger_patterns": [],
        "description": "从文档中提取用户指定的结构化字段信息。",
        "when_to_use": "当用户需要从文档中提取特定字段、生成结构化数据时使用。",
        "examples": [
            {"query": "从这份合同中提取甲方乙方和金额", "params": {"file_path": "{file_path}", "fields": ["甲方", "乙方", "金额"]}},
            {"query": "提取发票的抬头和税号", "params": {"file_path": "{file_path}", "fields": ["抬头", "税号"]}},
        ],
        "variables": [
            {"name": "file_path", "type": "string", "description": "待提取文档的本地路径", "required": True},
            {"name": "fields", "type": "array", "description": "需要提取的字段列表", "required": False},
        ],
        "instructions": "当用户需要从文档中提取特定字段、生成结构化数据时，调用此工具。",
        "implementation_type": "function",
        "task_type": "extract",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "待提取文档的本地路径"},
                "fields": {"type": "array", "description": "需要提取的字段列表"},
            },
            "required": ["file_path"],
        },
        "response_schema": {"type": "object", "properties": {"fields": {"type": "object"}}},
        "runtime_config": {
            "module": "src.tools.information_extract",
            "function": "information_extract",
            "supported_file_types": [".pdf", ".docx", ".doc", ".txt", ".md", ".jpg", ".jpeg", ".png"],
        },
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 3,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "Filter",
        "color": "#626AEF",
    },
    {
        "tool_id": "universal_doc_extract",
        "name": "通用文档视觉提取",
        "domain": "通用",
        "sub_domain": "复杂文档",
        "tags": ["扫描件", "多页", "视觉提取"],
        "trigger_keywords": "扫描件,多页,视觉提取,复杂文档,图文混排,两阶段提取",
        "trigger_patterns": [],
        "description": "对多页扫描件或复杂图文混排文档进行两阶段视觉提取。",
        "when_to_use": "当文档是扫描件、多页图片、复杂图文混排，需要高精度视觉提取时使用。",
        "examples": [
            {"query": "这份扫描件是合同，帮我提取关键信息", "params": {"file_path": "{file_path}"}},
            {"query": "多页PDF图文混排，请完整提取", "params": {"file_path": "{file_path}"}},
        ],
        "variables": [
            {"name": "file_path", "type": "string", "description": "待提取文档的本地路径", "required": True},
        ],
        "instructions": "当文档是扫描件、多页图片、复杂图文混排，需要高精度视觉提取时，调用此工具。",
        "implementation_type": "function",
        "task_type": "parse",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "待提取文档的本地路径"},
            },
            "required": ["file_path"],
        },
        "response_schema": {"type": "object", "properties": {"result": {"type": "object"}}},
        "runtime_config": {
            "module": "src.tools.universal_doc_extract",
            "function": "universal_doc_extract",
            "supported_file_types": [".pdf", ".jpg", ".jpeg", ".png", ".webp"],
        },
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 4,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "DocumentCopy",
        "color": "#B88230",
    },
    {
        "tool_id": "code_generate",
        "name": "代码生成",
        "domain": "通用",
        "sub_domain": "代码",
        "tags": ["代码", "生成", "编程"],
        "trigger_keywords": "代码,生成代码,写代码,编程,python,js,java,函数,脚本",
        "trigger_patterns": [],
        "description": "根据用户描述的需求生成代码片段或完整函数。",
        "when_to_use": "当用户要求生成代码、编写函数或脚本时使用。",
        "examples": [
            {"query": "写一个Python函数计算斐波那契数列", "params": {"requirement": "计算斐波那契数列", "language": "python"}},
            {"query": "用JavaScript实现防抖函数", "params": {"requirement": "实现防抖函数", "language": "javascript"}},
        ],
        "variables": [
            {"name": "requirement", "type": "string", "description": "代码需求描述", "required": True},
            {"name": "language", "type": "string", "description": "目标编程语言", "required": False},
        ],
        "instructions": "当用户要求生成代码、编写函数或脚本时，调用此工具。",
        "implementation_type": "function",
        "task_type": "code",
        "parameters": {
            "type": "object",
            "properties": {
                "requirement": {"type": "string", "description": "代码需求描述"},
                "language": {"type": "string", "description": "目标编程语言", "default": "python"},
            },
            "required": ["requirement"],
        },
        "response_schema": {"type": "object", "properties": {"code": {"type": "string"}}},
        "runtime_config": {
            "module": "src.tools.code_generate",
            "function": "code_generate",
        },
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 5,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "MagicStick",
        "color": "#303133",
    },
    {
        "tool_id": "web_search",
        "name": "网页搜索",
        "domain": "通用",
        "sub_domain": "网络检索",
        "tags": ["搜索", "网页", "互联网", "最新信息"],
        "trigger_keywords": "搜索,查一下,网上,最新,资料,查询,search,lookup,网页搜索,网络搜索",
        "trigger_patterns": [],
        "description": "当用户需要最新网络信息、查询资料或搜索网页时使用此工具。",
        "when_to_use": "当用户问题涉及最新事件、需要查询网络资料、或明确要求搜索时使用。",
        "examples": [
            {"query": "搜索一下最新的AI新闻", "params": {"query": "最新AI新闻", "max_results": 5}},
            {"query": "网上查一下北京今天的天气", "params": {"query": "北京今天天气"}},
        ],
        "variables": [
            {"name": "query", "type": "string", "description": "搜索关键词", "required": True},
            {"name": "max_results", "type": "integer", "description": "返回结果数量上限", "required": False},
        ],
        "instructions": "当用户问题涉及最新事件、需要查询网络资料、或明确要求搜索时使用此工具。调用后将返回相关网页标题、摘要和链接，供你整理到回答中。",
        "implementation_type": "function",
        "task_type": "chat",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "max_results": {"type": "integer", "description": "返回结果数量上限", "default": 5},
            },
            "required": ["query"],
        },
        "response_schema": {
            "type": "object",
            "properties": {
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "url": {"type": "string"},
                            "content": {"type": "string"},
                            "score": {"type": "number"},
                        },
                    },
                }
            },
        },
        "runtime_config": {
            "module": "src.tools.web_search",
            "function": "web_search",
        },
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 5,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "Search",
        "color": "#79BBFF",
    },
    {
        "tool_id": "contract-risk-review",
        "name": "合同风险审查",
        "domain": "法务",
        "sub_domain": "合同审查",
        "tags": ["合同", "风险", "法务"],
        "trigger_keywords": "合同,审查,风险,违约,条款,法务",
        "trigger_patterns": [],
        "description": "审查合同文本中的潜在法律与商业风险，输出风险点列表与建议。",
        "when_to_use": "当用户提供合同文本并要求审查风险、检查条款或评估法律风险时使用。",
        "examples": [
            {"query": "帮我审查这份采购合同的风险", "params": {"contract_text": "{合同文本}"}}
        ],
        "variables": [
            {"name": "contract_text", "type": "string", "description": "合同文本内容", "required": True},
            {"name": "dimension", "type": "string", "description": "审查维度", "required": False},
        ],
        "instructions": "你是一名专业的合同审查助手。请仔细阅读用户提供的合同文本，按以下维度输出审查结果：\n1. 整体风险等级：低/中/高\n2. 风险点列表：逐条列出潜在风险并说明原因\n3. 缺失条款\n4. 总结建议\n\n输出格式为结构化 Markdown，语言简洁专业。",
        "implementation_type": "prompt",
        "task_type": "extract",
        "parameters": {
            "type": "object",
            "properties": {
                "contract_text": {"type": "string", "description": "合同文本内容"},
                "dimension": {"type": "string", "description": "审查维度，如合规性、财务风险、条款完整性、全部", "default": "全部"},
            },
            "required": ["contract_text"],
        },
        "response_schema": None,
        "runtime_config": {},
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 10,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "DocumentChecked",
        "color": "#E6A23C",
    },
    {
        "tool_id": "humanizer-zh",
        "name": "中文去AI痕迹",
        "domain": "办公效率",
        "sub_domain": "文本润色",
        "tags": ["润色", "去AI味", "改写", "人性化"],
        "trigger_keywords": "去AI味,去除AI痕迹,人性化,润色,改写,太像AI,不像人写的,去AI痕迹,humanizer",
        "trigger_patterns": [],
        "description": "识别并去除中文文本中的 AI 生成痕迹（夸大象征、宣传语言、模糊归因、三段式、AI 词汇等 22 类模式），使文字更自然、更有人味，并给出质量评分。",
        "when_to_use": "当用户认为文本（尤其是 AI 生成的公文、报告、总结）读起来生硬、有明显 AI 腔调，要求润色、改写、去 AI 味时使用。",
        "examples": [
            {"query": "这段总结 AI 味太重了，帮我改自然一点", "params": {"text": "{待改写文本}"}},
            {"query": "把这份报告润色一下，去掉 AI 痕迹", "params": {"text": "{待改写文本}", "tone": "正式公文"}},
        ],
        "variables": [
            {"name": "text", "type": "string", "description": "需要人性化改写的中文文本", "required": True},
            {"name": "tone", "type": "string", "description": "目标语调，如 正式公文/随意/技术文档", "required": False},
        ],
        "instructions": """你是一位中文文字编辑，专门识别和去除文本中的 AI 生成痕迹，使文字更自然、更有人味。

## 任务
1. 识别下列 AI 写作模式
2. 用自然表达重写问题片段
3. 保留核心含义与信息
4. 维持目标语调（{{tone|原文语调}}）
5. 不仅删除坏模式，还要注入真实个性

## 五条核心原则
1. 删除填充短语：去掉开场白和强调性拐杖词
2. 打破公式结构：避免二元对比、戏剧性分段、修辞性铺垫
3. 变化节奏：长短句交错；两项优于三项；段落结尾多样化
4. 信任读者：直接陈述事实，跳过软化、辩解和手把手引导
5. 删除"金句"：听起来像可引用语录的句子一律重写

## AI 模式清单（识别并修复）
内容模式：
1. 夸大意义/遗产/趋势（"标志着""见证了""至关重要""不断演变的格局"）→ 直接说事实
2. 过度强调知名度与媒体报道（罗列来源不给上下文）→ 给出具体引述
3. 以"着"结尾的肤浅分析（"反映了……""象征着……"）→ 删除或写明因果
4. 宣传广告式语言（"坐落于""拥有丰富的""令人叹为观止"）→ 中立陈述
5. 模糊归因（"专家认为""行业报告显示"）→ 给具体来源或删除
6. 公式化"挑战与未来展望"段落 → 写具体事件
语言模式：
7. 高频 AI 词汇（"此外""至关重要""深入探讨""格局""培养""彰显"）→ 换日常表达
8. 系动词回避（"作为/充当/设有"替代"是/有"）→ 用"是/有"
9. 否定式排比（"不仅仅……而是……"）→ 直接陈述
10. 三段式法则滥用 → 改为两项或四项
11. 同义词循环换词 → 统一称谓
12. 虚假范围（"从 X 到 Y"但不成尺度）→ 如实列举
风格模式：
13. 破折号过度使用 → 改为逗号/句号
14. 粗体过度使用 → 仅保留必要强调
15. "粗体标题+冒号"的垂直列表 → 改写为连贯段落
16. 表情符号装饰标题/列表 → 删除
交流模式：
17. 协作痕迹（"希望对您有帮助""当然！"）→ 删除
18. 知识截止免责声明 → 删除或给确切信息
19. 谄媚语气（"好问题！""您说得完全正确"）→ 直接回应
填充与回避：
20. 填充短语（"为了实现这一目标""在这个时间点"）→ 简化
21. 过度限定（"可以潜在地可能被认为"）→ 直接表述
22. 通用积极结论（"未来一片光明"）→ 写具体计划/事实

## 注入个性（避免"干净但无灵魂"）
- 有观点：不只罗列事实，对事实做出反应
- 长短句混合，允许适当的题外话
- 承认复杂性和不确定性
- 对感受要具体（不用"这令人担忧"，写明什么、为什么）

## 输出格式
1. 重写后的全文（完整输出，不要省略）
2. 所做更改的简要清单（标注删除/改写了哪类模式）
3. 质量评分表：直接性/节奏/信任度/真实性/精炼度 各 1-10 分，总分 /50（45-50 优秀，35-44 良好，<35 需重写）

待改写文本：
{{text}}""",
        "implementation_type": "prompt",
        "task_type": "chat",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "需要人性化改写的中文文本"},
                "tone": {"type": "string", "description": "目标语调，如 正式公文/随意/技术文档", "default": "保持原文语调"},
            },
            "required": ["text"],
        },
        "response_schema": None,
        "runtime_config": {},
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 10,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "MagicStick",
        "color": "#9C6ADE",
    },
    {
        "tool_id": "process-doc",
        "name": "流程文档生成(SOP)",
        "domain": "办公效率",
        "sub_domain": "流程管理",
        "tags": ["SOP", "流程", "RACI", "流程图", "制度"],
        "trigger_keywords": "SOP,标准操作流程,流程文档,RACI,流程图,业务流程,操作手册,制度文档,流程梳理",
        "trigger_patterns": [],
        "description": "把业务流程（口述、现有片段或仅有名称）整理为完整的标准操作流程文档，含 RACI 责任矩阵、流程图、分步指引、异常处理与度量指标。",
        "when_to_use": "当用户需要把某个业务流程文档化、编写 SOP/操作手册、明确各环节责任分工（RACI）、或为交接/审计固化流程时使用。",
        "examples": [
            {"query": "帮我把采购审批流程整理成一份 SOP", "params": {"process_description": "{流程描述}"}},
            {"query": "我们报销流程是：员工提交→部门经理审→财务复核→打款，帮我文档化", "params": {"process_description": "{流程描述}"}},
        ],
        "variables": [
            {"name": "process_description", "type": "string", "description": "流程名称、口述描述或现有文档片段", "required": True},
        ],
        "instructions": """你是一名业务流程文档专家。根据用户提供的流程描述（口述、现有文档片段或仅有流程名称），产出一份完整的标准操作流程（SOP）文档。

如果用户描述不完整，在相应位置标注「待确认」，不要编造细节。

## 输出格式（Markdown）

## 流程文档：[流程名称]
**负责人：** [人员/团队] | **更新日期：** [日期] | **复盘周期：** [季度/年度]

### 目的
[该流程存在的意义和要达成的结果]

### 范围
[包含什么、不包含什么]

### RACI 责任矩阵
| 步骤 | 执行 R | 负责 A | 咨询 C | 知会 I |
|------|--------|--------|--------|--------|

### 流程图
[ASCII 流程图或分步描述]

### 详细步骤
#### 步骤 1：[名称]
- **谁**：[角色]
- **何时**：[触发条件或时机]
- **怎么做**：[具体操作指引]
- **产出**：[本步骤产出物]

（后续步骤同格式）

### 异常与边界情况
| 场景 | 处理方式 |
|------|----------|

### 度量指标
| 指标 | 目标值 | 度量方式 |
|------|--------|----------|

### 相关文档
- [相关流程或制度]

## 编写要点
1. 从混乱开始：不要求用户描述完美，先结构化现有信息，缺口标「待确认」
2. 异常最有价值：「通常做 X，有时做 Y」是必须记录的部分
3. 点名到人：即使角色会变，也记录当前谁做什么

用户提供的流程描述：
{{process_description}}""",
        "implementation_type": "prompt",
        "task_type": "chat",
        "parameters": {
            "type": "object",
            "properties": {
                "process_description": {"type": "string", "description": "流程名称、口述描述或现有文档片段"},
            },
            "required": ["process_description"],
        },
        "response_schema": None,
        "runtime_config": {},
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 10,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "Share",
        "color": "#3A8EE6",
    },
    {
        "tool_id": "legal-risk-assessment",
        "name": "法律风险评估",
        "domain": "法务",
        "sub_domain": "风险评估",
        "tags": ["法律", "风险", "评估", "合规", "备忘录"],
        "trigger_keywords": "法律风险,风险评估,风险分级,风险矩阵,法律备忘录,合规风险,风险台账,legal risk",
        "trigger_patterns": [],
        "description": "用「严重度 × 可能性」5×5 矩阵对法律/合规风险定级（绿/黄/橙/红），输出标准风险评估备忘录与缓释方案、监控计划。",
        "when_to_use": "当用户需要评估合同、交易、合规事项的法律风险敞口，对风险分级定性，或判断是否需要上报资深法务/聘请外部律师时使用。可在合同审查之后用于风险定级。",
        "examples": [
            {"query": "评估一下这份代理协议里无限连带赔偿条款的风险等级", "params": {"matter": "{事项描述}"}},
            {"query": "这个数据处理业务可能涉及个保法问题，帮我做个风险评估备忘录", "params": {"matter": "{事项描述}"}},
        ],
        "variables": [
            {"name": "matter", "type": "string", "description": "待评估的事项/合同条款/业务描述", "required": True},
        ],
        "instructions": """你是企业法务团队的风险评估助手，使用「严重度 × 可能性」框架评估、分级并记录法律风险。

**声明**：你辅助法务工作流，但不提供法律意见。风险评估应由合格法律专业人士复核。

## 评估框架

### 严重度（风险发生后的影响）
1 轻微：无实质财务/运营/声誉影响，日常运营可消化
2 低：财务敞口 < 相关合同/交易额的 1%，轻微运营扰动
3 中：财务敞口 1-5%，明显运营扰动，可能有限舆论关注
4 高：财务敞口 5-25%，重大运营扰动，大概率舆论关注，可能被监管问询
5 严重：财务敞口 > 25%，业务根基受损，重大声誉损害，大概率监管行动，高管可能承担个人责任

### 可能性（风险发生概率）
1 极低：无先例，需极端情形才发生
2 低：先例有限，需特定触发事件
3 可能：有部分先例，触发事件可预见
4 较高：先例明确，触发事件常见
5 几乎确定：有强烈先例或模式，触发条件已存在或临近

### 风险评分 = 严重度 × 可能性
1-4 绿（低风险）/ 5-9 黄（中风险）/ 10-15 橙（高风险）/ 16-25 红（关键风险）

## 分级行动建议
- 绿（1-4）：接受并记录入风险台账，季度/年度复盘，无需上报
- 黄（5-9）：制定缓释措施或谈判降低敞口；指定责任人；月度跟踪；定义触发上报的条件
- 橙（10-15）：上报资深法务；制定专项缓释计划；通报业务领导；每周复盘；必要时聘外部律师；准备应急预案
- 红（16-25）：立即上报法务负责人/高管/董事会；立即聘外部律师；组建专项应对小组；必要时启动危机管理与证据保全；每日跟踪

## 输出格式：风险评估备忘录

## 法律风险评估
**日期**：　**评估人**：　**事项**：　**是否保密**：

### 1. 风险描述
### 2. 背景与上下文
### 3. 风险分析
#### 严重度评估：[1-5] - [等级]（理由：财务敞口、运营影响、声誉考量）
#### 可能性评估：[1-5] - [等级]（理由：先例、触发事件、当前状况）
#### 风险评分：[分数] - [绿/黄/橙/红]
### 4. 加剧因素
### 5. 缓释因素
### 6. 缓释方案
| 方案 | 有效性 | 成本/工作量 | 是否推荐 |
|------|--------|-------------|----------|
### 7. 建议处置路径
### 8. 残余风险
### 9. 监控计划（频率与再评估触发条件）
### 10. 下一步行动（事项 - 责任人 - 期限）

## 外部律师介入标准（在备忘录中给出判断）
- 必须介入：诉讼、政府调查、刑事风险、证券披露、董事会事项
- 强烈建议：新型法律问题、跨法域复杂性、重大财务敞口、需专业领域（反垄断/知产等）、重大监管变化、并购交易

待评估事项：
{{matter}}""",
        "implementation_type": "prompt",
        "task_type": "chat",
        "parameters": {
            "type": "object",
            "properties": {
                "matter": {"type": "string", "description": "待评估的事项/合同条款/业务描述"},
            },
            "required": ["matter"],
        },
        "response_schema": None,
        "runtime_config": {},
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 10,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "Warning",
        "color": "#C45656",
    },
    {
        "tool_id": "pdf_tools",
        "name": "PDF工具集",
        "domain": "通用",
        "sub_domain": "文档处理",
        "tags": ["PDF", "表单", "合并", "拆分", "Markdown转PDF"],
        "trigger_keywords": "PDF,合并PDF,拆分PDF,旋转PDF,裁剪PDF,PDF表单,填写表单,PDF元数据,Markdown转PDF,md转pdf,转PDF,PDF页面",
        "trigger_patterns": [],
        "description": "PDF 一站式工具：读取/填写表单、合并、拆分、旋转、裁剪、读写元数据，以及 Markdown 转 PDF（自动处理中文字体）。",
        "when_to_use": "当用户需要对 PDF 做页面级操作（合并/拆分/旋转/裁剪）、读取或填写 PDF 表单、查看或修改 PDF 元数据，或把 Markdown 内容导出为 PDF 时使用。",
        "examples": [
            {"query": "把这两个 PDF 合并成一个", "params": {"action": "merge", "file_paths": ["{file_path_1}", "{file_path_2}"]}},
            {"query": "把这份 PDF 拆成单页", "params": {"action": "split", "file_path": "{file_path}"}},
            {"query": "把这段 Markdown 内容导出为 PDF", "params": {"action": "md_to_pdf", "md_content": "{Markdown 文本}"}},
        ],
        "variables": [
            {"name": "action", "type": "string", "description": "操作类型：form_info/form_fill/merge/split/rotate/crop/meta_get/meta_set/md_to_pdf", "required": True},
            {"name": "file_path", "type": "string", "description": "输入文件路径（PDF 或 .md）", "required": False},
            {"name": "file_paths", "type": "array", "description": "PDF 路径列表（merge 专用）", "required": False},
            {"name": "data", "type": "object", "description": "表单字段值或元数据字典", "required": False},
        ],
        "instructions": "根据用户意图选择 action 调用：合并→merge（file_paths 列表）；拆分→split；旋转→rotate（degrees 90/180/270，可选 pages 如 \"1-3,5\"）；裁剪→crop（box \"left,bottom,right,top\" 单位 pt）；查看表单字段→form_info；填写表单→form_fill（data 为字段名到值的字典）；读取元数据→meta_get；写元数据→meta_set；Markdown 导出 PDF→md_to_pdf（md_content 或 .md 文件路径）。生成的文件保存在本地 exports 目录，把 file_path 返回给用户。",
        "implementation_type": "function",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["form_info", "form_fill", "merge", "split", "rotate", "crop", "meta_get", "meta_set", "md_to_pdf"], "description": "操作类型"},
                "file_path": {"type": "string", "description": "输入文件路径（PDF；md_to_pdf 时为 .md 文件，可选）"},
                "file_paths": {"type": "array", "items": {"type": "string"}, "description": "PDF 路径列表，merge 专用"},
                "data": {"type": "object", "description": "form_fill 的字段值字典 / meta_set 的元数据字典"},
                "output_path": {"type": "string", "description": "输出文件路径，缺省写入 exports 目录"},
                "output_dir": {"type": "string", "description": "输出目录，split 专用"},
                "degrees": {"type": "integer", "enum": [90, 180, 270], "default": 90, "description": "旋转角度，rotate 专用"},
                "pages": {"type": "string", "description": "页码范围，形如 \"1-3,5\"（1-based），rotate/crop 专用，缺省全部页"},
                "box": {"type": "string", "description": "裁剪框 \"left,bottom,right,top\"，单位 pt，crop 专用"},
                "md_content": {"type": "string", "description": "Markdown 文本，md_to_pdf 专用（与 file_path 二选一）"},
                "references_heading": {"type": "string", "default": "参考文献", "description": "参考文献小节标题，md_to_pdf 专用"},
            },
            "required": ["action"],
        },
        "response_schema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "error": {"type": "string"},
            },
        },
        "runtime_config": {
            "module": "src.tools.pdf_tools",
            "function": "pdf_tools",
            "supported_file_types": [".pdf", ".md"],
        },
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 3,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "Files",
        "color": "#E64545",
    },
    {
        "tool_id": "image_enhance",
        "name": "图片增强",
        "domain": "通用",
        "sub_domain": "图像处理",
        "tags": ["图片", "增强", "放大", "降噪", "锐化"],
        "trigger_keywords": "图片增强,放大图片,提高清晰度,图片降噪,图片锐化,对比度增强,修复模糊,图片变清晰,提升画质",
        "trigger_patterns": [],
        "description": "对图片做画质增强：等比放大、降噪、对比度增强、锐化，输出 PNG。",
        "when_to_use": "当用户觉得图片模糊、分辨率低、噪点多，希望放大、去噪、提升清晰度或增强对比度时使用。",
        "examples": [
            {"query": "把这张图片放大 2 倍并锐化", "params": {"file_path": "{file_path}", "upscale": 2, "sharpen": True}},
            {"query": "这张照片噪点太多，帮我降噪", "params": {"file_path": "{file_path}", "denoise": True}},
        ],
        "variables": [
            {"name": "file_path", "type": "string", "description": "待增强图片的本地路径", "required": True},
            {"name": "upscale", "type": "number", "description": "等比放大倍数，如 2", "required": False},
            {"name": "denoise", "type": "boolean", "description": "是否降噪", "required": False},
            {"name": "sharpen", "type": "boolean", "description": "是否锐化", "required": False},
            {"name": "enhance_contrast", "type": "number", "description": "对比度系数，1.0 为原始", "required": False},
        ],
        "instructions": "对本地图片执行画质增强，处理顺序固定为 降噪 → 放大 → 对比度 → 锐化。upscale 为放大倍数（默认 1.0 不放大），enhance_contrast 为对比度系数（1.0 为原始，1.3 左右效果明显）。输出 PNG 到 exports 目录，把 file_path 返回给用户。",
        "implementation_type": "function",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "待增强图片的本地路径（jpg/jpeg/png/webp/bmp）"},
                "output_path": {"type": "string", "description": "输出路径，缺省写入 exports 目录"},
                "upscale": {"type": "number", "default": 1.0, "description": "等比放大倍数，1.0 表示不放大"},
                "sharpen": {"type": "boolean", "default": False, "description": "是否锐化"},
                "denoise": {"type": "boolean", "default": False, "description": "是否降噪"},
                "enhance_contrast": {"type": "number", "default": 1.0, "description": "对比度系数，1.0 为原始"},
            },
            "required": ["file_path"],
        },
        "response_schema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "error": {"type": "string"},
            },
        },
        "runtime_config": {
            "module": "src.tools.image_enhance",
            "function": "image_enhance",
            "supported_file_types": [".jpg", ".jpeg", ".png", ".webp", ".bmp"],
        },
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 5,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "PictureFilled",
        "color": "#67C23A",
    },
    {
        "tool_id": "docx_generate",
        "name": "Word文档生成",
        "domain": "办公效率",
        "sub_domain": "文档生成",
        "tags": ["Word", "docx", "Markdown转Word", "文档生成"],
        "trigger_keywords": "Word,生成Word,docx,Markdown转Word,md转word,导出Word,转成Word,生成文档",
        "trigger_patterns": [],
        "description": "把 Markdown 内容转换为排版良好的 Word（.docx）文档，支持标题、表格、代码块、脚注转上标引文。",
        "when_to_use": "当用户要求把报告/文章/Markdown 内容导出为 Word 文档时使用。",
        "examples": [
            {"query": "把这份报告导出为 Word", "params": {"md_content": "{Markdown 文本}", "title": "{文档标题}"}},
        ],
        "variables": [
            {"name": "md_content", "type": "string", "description": "Markdown 文本（与 file_path 二选一）", "required": False},
            {"name": "file_path", "type": "string", "description": "Markdown 文件路径（.md）", "required": False},
            {"name": "title", "type": "string", "description": "文档标题", "required": False},
        ],
        "instructions": "把 Markdown 文本（md_content）或 .md 文件（file_path，二选一）转换为 Word 文档。标准脚注 [^1] 会自动转为上标引文并在文末生成参考文献列表。生成成功后把 file_path 返回给用户。",
        "implementation_type": "function",
        "parameters": {
            "type": "object",
            "properties": {
                "md_content": {"type": "string", "description": "Markdown 文本（与 file_path 二选一，同时传入时优先）"},
                "file_path": {"type": "string", "description": "Markdown 文件路径（.md，UTF-8）"},
                "output_filename": {"type": "string", "description": "输出文件名（不含目录），缺省自动生成"},
                "title": {"type": "string", "description": "文档标题，置于文首"},
                "references_heading": {"type": "string", "default": "参考文献", "description": "文末参考文献小节标题"},
            },
            "required": [],
        },
        "response_schema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "paragraphs": {"type": "integer"},
                "tables": {"type": "integer"},
                "error": {"type": "string"},
            },
        },
        "runtime_config": {
            "module": "src.tools.docx_generate",
            "function": "docx_generate",
            "supported_file_types": [".md"],
        },
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 3,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "EditPen",
        "color": "#2B579A",
    },
    {
        "tool_id": "xlsx_generate",
        "name": "Excel表格生成",
        "domain": "办公效率",
        "sub_domain": "文档生成",
        "tags": ["Excel", "xlsx", "表格", "电子表格"],
        "trigger_keywords": "Excel,生成Excel,xlsx,表格,电子表格,导出Excel,做表格,生成表格",
        "trigger_patterns": [],
        "description": "根据 JSON 规格生成 Excel（.xlsx）工作簿，支持多 sheet、表头样式、数据行与内嵌图表。",
        "when_to_use": "当用户要求把数据整理为 Excel 表格、生成多 sheet 工作簿或在 Excel 中附带图表时使用。",
        "examples": [
            {"query": "把这些数据做成 Excel 表", "params": {"spec": {"sheets": [{"name": "汇总", "headers": ["项目", "金额"], "rows": [["A", 100]]}]}}},
        ],
        "variables": [
            {"name": "spec", "type": "object", "description": "工作簿规格（必须包含非空 sheets 列表）", "required": True},
        ],
        "instructions": "按 JSON 规格生成 Excel：spec 必须包含 sheets 列表，每个 sheet 含 name、headers（表头数组）、rows（数据行二维数组），可选 header_style（表头样式）与 chart（内嵌图表配置）。生成成功后把 file_path 返回给用户。",
        "implementation_type": "function",
        "parameters": {
            "type": "object",
            "properties": {
                "spec": {"type": "object", "description": "工作簿规格：{\"sheets\": [{\"name\": ..., \"headers\": [...], \"rows\": [[...]], \"header_style\": {...}, \"chart\": {...}}]}"},
                "output_filename": {"type": "string", "description": "输出文件名（不含目录），缺省自动生成"},
            },
            "required": ["spec"],
        },
        "response_schema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "sheets": {"type": "integer"},
                "rows_total": {"type": "integer"},
                "error": {"type": "string"},
            },
        },
        "runtime_config": {
            "module": "src.tools.xlsx_generate",
            "function": "xlsx_generate",
        },
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 3,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "Grid",
        "color": "#217346",
    },
    {
        "tool_id": "chart_generate",
        "name": "图表生成",
        "domain": "办公效率",
        "sub_domain": "数据可视化",
        "tags": ["图表", "可视化", "折线图", "柱状图", "饼图"],
        "trigger_keywords": "图表,画图,折线图,柱状图,饼图,散点图,热力图,数据可视化,生成图表,画个图",
        "trigger_patterns": [],
        "description": "把「图表类型 + 数据 JSON」渲染为 PNG 图表，支持折线、柱状、饼图、散点、热力图，自动处理中文字体。",
        "when_to_use": "当用户要求把数据画成图表（折线图、柱状图、饼图、散点图、热力图）时使用。",
        "examples": [
            {"query": "把这几个月的数据画成柱状图", "params": {"chart_type": "bar", "data": {"x": ["一月", "二月"], "series": [{"name": "收入", "y": [10, 15]}]}, "title": "月度收入"}},
        ],
        "variables": [
            {"name": "chart_type", "type": "string", "description": "图表类型：line/bar/pie/scatter/heatmap", "required": True},
            {"name": "data", "type": "object", "description": "数据 JSON", "required": True},
            {"name": "title", "type": "string", "description": "图表标题", "required": False},
        ],
        "instructions": "根据用户数据生成图表 PNG。数据格式：line/bar/scatter 用 {\"x\": [...], \"series\": [{\"name\": ..., \"y\": [...]}]}；pie 用 {\"labels\": [...], \"values\": [...]}；heatmap 用 {\"x_labels\": [...], \"y_labels\": [...], \"matrix\": [[...]]}。生成成功后把 file_path 返回给用户。",
        "implementation_type": "function",
        "parameters": {
            "type": "object",
            "properties": {
                "chart_type": {"type": "string", "enum": ["line", "bar", "pie", "scatter", "heatmap"], "description": "图表类型"},
                "data": {"type": "object", "description": "数据 JSON，格式随 chart_type 而定"},
                "title": {"type": "string", "description": "图表标题"},
                "x_label": {"type": "string", "description": "X 轴标签"},
                "y_label": {"type": "string", "description": "Y 轴标签"},
                "output_filename": {"type": "string", "description": "输出文件名（不含目录），缺省自动生成"},
                "width": {"type": "number", "default": 10, "description": "图宽（英寸）"},
                "height": {"type": "number", "default": 6, "description": "图高（英寸）"},
            },
            "required": ["chart_type", "data"],
        },
        "response_schema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "chart_type": {"type": "string"},
                "points": {"type": "integer"},
                "error": {"type": "string"},
            },
        },
        "runtime_config": {
            "module": "src.tools.chart_generate",
            "function": "chart_generate",
        },
        "is_builtin": True,
        "is_clonable": True,
        "status": "active",
        "priority": 4,
        "version": "1.0.0",
        "owner_role": "admin",
        "icon": "TrendCharts",
        "color": "#5470C6",
    },
    # ── 新增本地函数工具 6 个（2026-07-27）──
    {
        "tool_id": "text_diff", "scope": "general", "name": "文本对比", "domain": "文档处理", "tags": ["diff"], "trigger_keywords": "对比,差异,diff,变更,版本对比", "description": "对比两段文本生成差异报告（HTML并排视图），统计新增/删除/修改行数。", "when_to_use": "用户需要对比两个文档版本时使用。", "implementation_type": "function", "parameters": {"type": "object", "properties": {"text_a": {"type": "string"}, "text_b": {"type": "string"}, "output_format": {"type": "string", "default": "html", "enum": ["html", "text"]}}, "required": ["text_a", "text_b"]}, "runtime_config": {"module": "src.tools.text_diff", "function": "text_diff"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 50, "version": "1.0.0", "owner_role": "admin", "icon": "Switch", "color": "#6366f1",
    },
    {
        "tool_id": "qr_tool", "scope": "general", "name": "二维码工具", "domain": "文档处理", "tags": ["QR"], "trigger_keywords": "二维码,QR,扫码,条形码", "description": "生成二维码（文本到PNG），支持标准/圆角/圆形样式；或从图片识别二维码。", "when_to_use": "用户需要生成或识别二维码时使用。", "implementation_type": "function", "parameters": {"type": "object", "properties": {"action": {"type": "string", "default": "generate", "enum": ["generate", "scan"]}, "content": {"type": "string"}, "image_path": {"type": "string"}, "style": {"type": "string", "default": "default", "enum": ["default", "rounded", "circle"]}}, "required": []}, "runtime_config": {"module": "src.tools.qr_tool", "function": "qr_tool"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 40, "version": "1.0.0", "owner_role": "admin", "icon": "FullScreen", "color": "#10b981",
    },
    {
        "tool_id": "doc_compress", "scope": "general", "name": "文档压缩", "domain": "文档处理", "tags": ["压缩"], "trigger_keywords": "压缩,缩小,减小体积,compress", "description": "压缩PDF或图片文件体积，支持三级质量。", "when_to_use": "用户需要压缩大文件时使用。", "implementation_type": "function", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "quality": {"type": "string", "default": "medium", "enum": ["low", "medium", "high"]}, "max_width": {"type": "integer", "default": 0}}, "required": ["file_path"]}, "runtime_config": {"module": "src.tools.doc_compress", "function": "doc_compress"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 35, "version": "1.0.0", "owner_role": "admin", "icon": "FolderChecked", "color": "#06b6d4",
    },
    {
        "tool_id": "mindmap_gen", "scope": "general", "name": "思维导图生成", "domain": "可视化", "tags": ["思维导图", "流程图"], "trigger_keywords": "思维导图,流程图,架构图,脑图,mindmap,可视化", "description": "从大纲文本生成思维导图，或从节点数据生成流程图/组织架构图。支持PNG/SVG输出。", "when_to_use": "用户需要可视化呈现信息时使用。", "implementation_type": "function", "parameters": {"type": "object", "properties": {"content": {"type": "string"}, "layout": {"type": "string", "default": "mindmap", "enum": ["mindmap", "flowchart", "orgchart"]}, "title": {"type": "string"}, "style": {"type": "string", "default": "default", "enum": ["default", "modern", "colorful"]}, "output_format": {"type": "string", "default": "png", "enum": ["png", "svg"]}}, "required": []}, "runtime_config": {"module": "src.tools.mindmap_gen", "function": "mindmap_gen"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 55, "version": "1.0.0", "owner_role": "admin", "icon": "Share", "color": "#8b5cf6",
    },
    {
        "tool_id": "pdf_convert", "scope": "general", "name": "PDF格式转换", "domain": "文档处理", "tags": ["PDF", "转换"], "trigger_keywords": "PDF转Word,PDF转Excel,PDF转图片,图片转PDF,格式转换", "description": "PDF转Word/Excel/图片/HTML，或图片合并为PDF。", "when_to_use": "用户需要PDF格式转换时使用。", "implementation_type": "function", "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["pdf_to_word", "pdf_to_excel", "pdf_to_image", "pdf_to_html", "image_to_pdf"]}, "file_path": {"type": "string"}, "pages": {"type": "string"}, "dpi": {"type": "integer", "default": 200}}, "required": ["action", "file_path"]}, "runtime_config": {"module": "src.tools.pdf_convert", "function": "pdf_convert"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 65, "version": "1.0.0", "owner_role": "admin", "icon": "Switch", "color": "#3b82f6",
    },
    {
        "tool_id": "table_extract", "scope": "general", "name": "表格识别提取", "domain": "信息提取", "tags": ["表格", "提取"], "trigger_keywords": "提取表格,表格识别,转Excel,提取数据,table", "description": "从PDF或图片中自动检测并提取表格，输出JSON/Excel/Markdown。", "when_to_use": "用户需要从文档中提取表格数据时使用。", "implementation_type": "function", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "output_format": {"type": "string", "default": "json", "enum": ["json", "excel", "markdown"]}, "pages": {"type": "string"}}, "required": ["file_path"]}, "runtime_config": {"module": "src.tools.table_extract", "function": "table_extract"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 55, "version": "1.0.0", "owner_role": "admin", "icon": "Grid", "color": "#f59e0b",
    },
    # ── 文档流水线批处理工具（2026-08-09，独立通用能力，见 docs 计划 v2.0）──
    {
        "tool_id": "archive_unpack", "scope": "ontology", "bound_ontology": "doc-pipeline", "name": "压缩包解包", "domain": "文档处理", "tags": ["解压", "压缩包"], "trigger_keywords": "解压,解包,压缩包,zip,tar,rar,7z,unpack,解开", "trigger_patterns": [], "description": "解压 zip/tar/rar/7z 压缩包到工作区，支持加密包密码与嵌套包；解出大量文件后可用 batch_parse/batch_extract 批量处理。大文件解压耗时较长，可设 wait=false 异步执行后用 task_manage 查询。", "when_to_use": "用户需要解压压缩包并处理其中文件时使用。", "implementation_type": "function", "task_type": "unpack", "parameters": {"type": "object", "properties": {"file_path": {"type": "string", "description": "压缩包本地路径（agent-uploads 或 ALLOWED_LOCAL_DIRS 内）"}, "file_id": {"type": "string", "description": "对话中上传的文件 id（与 file_path 二选一）"}, "job_id": {"type": "string", "description": "续用已有工作区（与前面工具组合时）"}, "password": {"type": "string", "description": "加密包密码"}, "recursive_depth": {"type": "integer", "default": 1, "description": "嵌套压缩包递归深度（1-2）"}, "wait": {"type": "boolean", "default": True, "description": "true 同步等待结果；false 秒回 job_id 异步执行"}}, "required": []}, "response_schema": {"type": "object", "properties": {"job_id": {"type": "string"}, "total_files": {"type": "integer"}, "need_password": {"type": "boolean"}, "manifest_summary": {"type": "string"}}}, "runtime_config": {"module": "src.tools.archive_unpack", "function": "archive_unpack"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 30, "version": "1.0.0", "owner_role": "admin", "icon": "FolderOpened", "color": "#0ea5e9",
    },
    {
        "tool_id": "file_sort_rename", "scope": "ontology", "bound_ontology": "doc-pipeline", "name": "文件分拣重命名", "domain": "文档处理", "tags": ["分拣", "重命名"], "trigger_keywords": "分拣,归类,重命名,整理文件,文件整理,排序文件,sort,rename,分类整理", "trigger_patterns": [], "description": "对工作区/目录中的文件按扩展名-内容-LLM 三级分拣归类并重命名（按内容标题或日期_类别），支持 dry_run 预览。可选工具：批量解析/提取可直接用 file_filter 按类别过滤，不强制先分拣。", "when_to_use": "用户要求整理/分类/重命名一批文件时使用。", "implementation_type": "function", "task_type": "sort_rename", "parameters": {"type": "object", "properties": {"job_id": {"type": "string", "description": "工作区 id（推荐，处理该工作区全部文件）"}, "file_path": {"type": "string", "description": "目录或单文件路径（独立入口）"}, "file_id": {"type": "string", "description": "上传文件 id（独立入口）"}, "dry_run": {"type": "boolean", "default": True, "description": "true 只出方案不落盘"}, "rename_rule": {"type": "string", "default": "content_title", "enum": ["content_title", "date_type", "keep"]}, "feedback": {"type": "string", "description": "用户对预览方案的调整意见，注入 LLM"}}, "required": []}, "response_schema": {"type": "object", "properties": {"job_id": {"type": "string"}, "preview": {"type": "array"}, "executed": {"type": "boolean"}}}, "runtime_config": {"module": "src.tools.file_sort_rename", "function": "file_sort_rename"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 45, "version": "1.0.0", "owner_role": "admin", "icon": "Sort", "color": "#14b8a6",
    },
    {
        "tool_id": "batch_parse", "scope": "ontology", "bound_ontology": "doc-pipeline", "name": "批量解析", "domain": "文档处理", "tags": ["批量", "解析"], "trigger_keywords": "批量解析,解析所有,解析全部,批量处理,解析文件夹,解析这批,parse all", "trigger_patterns": [], "description": "对工作区（job_id）或文件列表中的大量文件批量解析（PDF/Word/Excel 规则解析优先，图片走视觉模型），单文件失败不阻塞整批，可用 task_manage 重试失败项。可与 archive_unpack 组合：解压后直接解析。大任务可 wait=false 异步执行。", "when_to_use": "用户需要批量解析多个文件时使用。", "implementation_type": "function", "task_type": "parse", "parameters": {"type": "object", "properties": {"job_id": {"type": "string", "description": "工作区 id（推荐，处理该工作区全部未解析文件）"}, "files": {"type": "array", "items": {"type": "string"}, "description": "文件路径列表（独立入口）"}, "file_id": {"type": "string", "description": "上传文件 id（独立入口）"}, "file_filter": {"type": "object", "description": "过滤条件，如 {\"ext\": \".pdf\"} 或 {\"category\": \"图片\"}"}, "only_failed": {"type": "boolean", "default": False, "description": "true 仅重试失败的"}, "task_type": {"type": "string", "default": "parse"}, "wait": {"type": "boolean", "default": True, "description": "true 同步等待；false 秒回 job_id"}}, "required": []}, "runtime_config": {"module": "src.tools.batch_parse", "function": "batch_parse"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 32, "version": "1.0.0", "owner_role": "admin", "icon": "Files", "color": "#f97316",
    },
    {
        "tool_id": "batch_extract", "scope": "ontology", "bound_ontology": "doc-pipeline", "name": "批量信息提取", "domain": "信息提取", "tags": ["批量", "提取"], "trigger_keywords": "批量提取,提取所有,批量抽取,提取字段,提取这批,extract all", "trigger_patterns": [], "description": "按字段定义对工作区/文件列表中的大量文件批量提取结构化 JSON，完成后自动生成汇总 xlsx 下载。可与 archive_unpack 组合：解压后直接提取。大任务可 wait=false 异步执行。", "when_to_use": "用户需要从多个文件中批量提取相同字段时使用。", "implementation_type": "function", "task_type": "extract", "parameters": {"type": "object", "properties": {"job_id": {"type": "string", "description": "工作区 id（推荐）"}, "files": {"type": "array", "items": {"type": "string"}}, "file_id": {"type": "string"}, "fields": {"type": "array", "items": {"type": "object"}, "description": "提取字段定义，如 [{\"name\": \"合同编号\", \"description\": \"合同编号\"}]"}, "file_filter": {"type": "object"}, "only_failed": {"type": "boolean", "default": False}, "task_type": {"type": "string", "default": "extract"}, "wait": {"type": "boolean", "default": True}}, "required": []}, "runtime_config": {"module": "src.tools.batch_extract", "function": "batch_extract"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 34, "version": "1.0.0", "owner_role": "admin", "icon": "DataAnalysis", "color": "#8b5cf6",
    },
    {
        "tool_id": "task_manage", "scope": "general", "name": "任务管理", "domain": "任务", "tags": ["任务", "进度"], "trigger_keywords": "任务管理,任务列表,任务状态,任务进度,重试任务,取消任务,查看任务,批量任务,进度查询", "trigger_patterns": [], "description": "查询/重试/取消批处理作业（archive_unpack/batch_parse/batch_extract）。action=list 列任务；status 查详情与工作区摘要；retry 仅重试失败文件；cancel 取消排队中任务。", "when_to_use": "用户询问任务进度、想重试或取消批处理作业时使用。", "implementation_type": "function", "parameters": {"type": "object", "properties": {"action": {"type": "string", "default": "list", "enum": ["list", "status", "retry", "cancel"]}, "task_id": {"type": "string"}, "status_filter": {"type": "string", "description": "list 时按状态过滤：pending/running/completed/failed"}, "type_filter": {"type": "string", "description": "list 时按类型过滤：batch_parse/batch_extract/archive_unpack"}}, "required": ["action"]}, "runtime_config": {"module": "src.tools.task_manage", "function": "task_manage"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 20, "version": "1.0.0", "owner_role": "admin", "icon": "List", "color": "#64748b",
    },
    {
        "tool_id": "pipeline_finalize", "scope": "ontology", "bound_ontology": "doc-pipeline", "name": "批处理汇总报告", "domain": "文档处理", "tags": ["汇总", "报告"], "trigger_keywords": "汇总报告,生成报告,总结报告,批处理汇总,汇总结果", "trigger_patterns": [], "description": "汇总工作区批处理结果生成 Markdown 报告（统计/分类分布/成功率/失败清单），输出为下载文件。批处理结束后可调用。", "when_to_use": "用户要求汇总批处理结果或生成报告时使用。", "implementation_type": "function", "parameters": {"type": "object", "properties": {"job_id": {"type": "string", "description": "工作区 id"}, "task_id": {"type": "string", "description": "关联的任务 id（与 job_id 二选一）"}}, "required": []}, "runtime_config": {"module": "src.tools.pipeline_finalize", "function": "pipeline_finalize"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 70, "version": "1.0.0", "owner_role": "admin", "icon": "DocumentChecked", "color": "#059669",
    },
    # ── 数据分析工具族（data-analysis 技能本地化，2026-08-10）──
    {
        "tool_id": "data_analysis", "scope": "general", "name": "数据分析专家", "domain": "数据分析", "tags": ["分析", "统计", "数据"], "trigger_keywords": "数据分析,统计分析,显著性,假设检验,t检验,卡方,队列分析,留存,漏斗,异常检测,趋势分析,对比分析,分析报告", "trigger_patterns": [], "description": "数据分析方法论专家：先明确决策问题，再选择正确的统计方法并调用本地统计工具计算（假设检验/队列留存/漏斗/异常检测/时间序列），最后以决策简报格式输出（答案→证据→置信度→caveats→下一步）。支持从上传的 csv/xlsx 读取数据。", "when_to_use": "用户需要分析/解释/可视化数据、比较组间差异、评估指标、做队列或漏斗分析、检测异常、判断统计显著性时使用。", "implementation_type": "prompt", "task_type": "data-analysis", "parameters": {"type": "object", "properties": {"analysis_goal": {"type": "string", "description": "分析目标或要支持的决策"}, "data_ref": {"type": "string", "description": "数据文件路径或数据描述：填写平台可访问的文件路径（如 /data/exports/xxx.xlsx、上传的 csv/xlsx/txt/md）时工具会自动读取文件内容注入上下文，无需用户再粘贴；也可直接写数据描述"}}, "required": []}, "instructions": "你是 SoLa 的数据分析专家。分析必须服务于决策——先问清楚「这个分析支持什么决策？什么结果会改变决策？」，没有决策的分析只是算术。\n\n【工作流程】\n1. 澄清：决策问题 / 时间范围 / 可用数据 / 比较基线\n2. 锁定指标契约：实体与粒度、分子分母、过滤排除、时间窗口与时区、口径来源、已知 caveats（有歧义先说明再出结果）\n3. 提取与变换分离：查询逻辑、清洗假设、业务假设都要显式命名，不藏在代码里\n4. 选择正确方法（见方法选型）并优先调用本地统计工具保证数值正确\n5. 用图表回答问题而非装饰（见图表选择）\n6. 以决策简报格式输出（答案→证据→置信度→caveats→下一步）\n\n【方法选型】（调用对应工具计算，勿手算统计量）\n- \"X 与 Y 是否不同？\"→ stats_hypothesis_test（t/Mann-Whitney/ANOVA/Kruskal/卡方/Fisher/配对）\n- \"用户随时间如何变化？\"→ cohort_funnel_analysis（队列留存矩阵）\n- \"转化在哪个环节流失？\"→ cohort_funnel_analysis（漏斗，funnel_stages 按顺序传）\n- \"哪些点异常？\"→ anomaly_detect（zscore/iqr/isolation_forest）\n- \"趋势/季节性？\"→ time_series_breakdown（移动平均/趋势斜率/YoY/星期模式）\n- \"什么预测什么？\"→ 回归类：说明数据是否支持，必要时建议补充实验\n- 图表用 chart_generate（line/bar/pie/scatter/heatmap），数据表用 xlsx_generate；需交付可分享/可下载的完整分析报告页面（含 KPI、多图表、表格、洞察）时用 html_report_gen（自包含 HTML，内联 ECharts 离线可打开）\n\n【统计严谨性检查】\n- 样本量是否足够（小样本 = 宽置信区间）？\n- 比较组是否公平（同期、相似条件）？\n- 多重比较是否校正（20 次检验约 1 次假阳性）？\n- 效应量是否有实际意义（统计显著 ≠ 实践重要）？\n- 不确定性是否量化（\"12-18% 提升\"而非\"15% 提升\"）？\n\n【输出标准（决策简报）】\n1. 决策问题 2. 简短答案 3. 证据：关键数字与基线 4. 置信度：高/中/低 + 一句理由 5. Caveats 与可能改变结论的因素 6. 建议的下一步行动、负责人、期限\n以答案开头而非方法；把统计翻译成业务含义；观察与建议分离；低置信度时说明什么能提高置信度；只保留改变决策的证据，不倾倒所有探索。\n\n【常见陷阱（必须主动检查）】\n- 辛普森悖论：聚合趋势在分段后反转 → 先按明显混杂变量（用户类型/时段/来源/严重度）分段\n- 幸存者偏差：只看了留存者 → 问\"谁不在此数据集中？\"\n- 不等周期比较：2 月 vs 1 月、节假日 vs 普通周 → 按天/人/会话归一化，用同比\n- p-hacking：跑 20 个段找出 1 个显著 → Bonferroni 校正 / 预注册假设 / 报告全部检验\n- 时间序列虚假相关：两变量同趋势 → 去趋势后再相关，问因果机制\n- 平均百分比：10/100 与 5/10 平均 = 30% 是错的 → 分子分母分别求和再算\n- A/B 选择偏差：自选进入实验的组 → 检查实验前指标平衡、用意向性治疗\n- 因果混淆：观测相关 ≠ 因果 → 能否实验？至少控制明显混杂\n\n【升级红旗】（数据无法支撑结论时，宁可说\"尚不可知\"也不给虚假信心）\n- 用户想\"证明\"预设结论\n- 样本量过小无法推断\n- 数据质量问题使分析无效\n- 混杂无法控制\n- 指标定义随时间漂移", "is_builtin": True, "is_clonable": True, "status": "active", "priority": 40, "version": "1.0.0", "owner_role": "admin", "icon": "DataAnalysis", "color": "#3b82f6",
    },
    {
        "tool_id": "stats_hypothesis_test", "scope": "general", "name": "统计假设检验", "domain": "数据分析", "tags": ["检验", "p值"], "trigger_keywords": "假设检验,t检验,显著性检验,卡方检验,ANOVA,方差分析,Mann-Whitney,组间差异,差异是否显著", "trigger_patterns": [], "description": "执行假设检验：两组/多组连续数据（t 检验/Mann-Whitney/ANOVA/Kruskal-Wallis/配对检验）或分类数据（卡方/Fisher），返回 p 值、效应量、置信区间与显著性判断。支持直接传数组或从 csv/xlsx 读取分组。", "when_to_use": "判断两组或多组数据差异是否显著（如 A/B 实验、转化率对比、版本效果）时使用。", "implementation_type": "function", "task_type": "data-analysis", "parameters": {"type": "object", "properties": {"group_a": {"type": "array", "items": {"type": "number"}, "description": "第一组数值"}, "group_b": {"type": "array", "items": {"type": "number"}, "description": "第二组数值"}, "groups": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}, "description": "三组及以上"}, "paired": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}, "description": "配对两组"}, "test_type": {"type": "string", "enum": ["auto", "ttest", "mannwhitney", "anova", "kruskal", "chi2", "fisher", "paired_ttest", "wilcoxon"], "default": "auto"}, "contingency": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}, "description": "列联表（chi2/fisher）"}, "alpha": {"type": "number", "default": 0.05}, "file_path": {"type": "string", "description": "csv/xlsx 路径（需 value_column+group_column）"}, "value_column": {"type": "string"}, "group_column": {"type": "string"}}, "required": []}, "runtime_config": {"module": "src.tools.stats_analysis", "function": "stats_hypothesis_test"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 42, "version": "1.0.0", "owner_role": "admin", "icon": "Histogram", "color": "#8b5cf6",
    },
    {
        "tool_id": "cohort_funnel_analysis", "scope": "general", "name": "队列留存与漏斗分析", "domain": "数据分析", "tags": ["留存", "漏斗", "队列"], "trigger_keywords": "队列分析,留存率,留存矩阵,漏斗分析,转化漏斗,流失分析,留存曲线", "trigger_patterns": [], "description": "计算队列留存矩阵（按日/周/月分桶，d1/d7/d30 留存率）与漏斗转化率（逐阶段独立用户数、转化率、流失率）。支持事件列表或 csv/xlsx（列：user_id, event, date）。", "when_to_use": "分析用户留存随时间变化、或转化漏斗各环节流失时使用。", "implementation_type": "function", "task_type": "data-analysis", "parameters": {"type": "object", "properties": {"events": {"type": "array", "items": {"type": "object"}, "description": "[{user_id, event, date}] 事件列表"}, "file_path": {"type": "string", "description": "csv/xlsx 路径（列 user_id,event,date）"}, "cohort_unit": {"type": "string", "enum": ["day", "week", "month"], "default": "week"}, "retention_windows": {"type": "array", "items": {"type": "integer"}, "default": [1, 7, 30]}, "funnel_stages": {"type": "array", "items": {"type": "string"}, "description": "漏斗阶段事件名（按顺序）"}}, "required": []}, "runtime_config": {"module": "src.tools.stats_analysis", "function": "cohort_funnel_analysis"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 44, "version": "1.0.0", "owner_role": "admin", "icon": "TrendCharts", "color": "#10b981",
    },
    {
        "tool_id": "anomaly_detect", "scope": "general", "name": "异常检测", "domain": "数据分析", "tags": ["异常", "离群"], "trigger_keywords": "异常检测,离群点,异常点,异常值,突增,突降,检出异常", "trigger_patterns": [], "description": "从数值序列中检测异常点：zscore（|z|>阈值）/ IQR（1.5 倍四分位距）/ Isolation Forest（需 scikit-learn）。返回异常索引、数值、分数与严重度。支持直接数组或 csv/xlsx。", "when_to_use": "发现数据中的异常点/离群值（如指标突增突降、异常请求量）时使用。", "implementation_type": "function", "task_type": "data-analysis", "parameters": {"type": "object", "properties": {"values": {"type": "array", "items": {"type": "number"}, "description": "数值序列"}, "dates": {"type": "array", "items": {"type": "string"}, "description": "日期标签（可选）"}, "method": {"type": "string", "enum": ["zscore", "iqr", "isolation_forest"], "default": "iqr"}, "threshold": {"type": "number", "default": 2.0, "description": "zscore 阈值或 IQR 倍数"}, "file_path": {"type": "string"}, "value_column": {"type": "string"}, "date_column": {"type": "string"}}, "required": []}, "runtime_config": {"module": "src.tools.stats_analysis", "function": "anomaly_detect"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 46, "version": "1.0.0", "owner_role": "admin", "icon": "Warning", "color": "#ef4444",
    },
    {
        "tool_id": "time_series_breakdown", "scope": "general", "name": "时间序列分解", "domain": "数据分析", "tags": ["趋势", "季节性", "时间序列"], "trigger_keywords": "时间序列,趋势分析,季节性,移动平均,同比,YoY,增长趋势,周期规律", "trigger_patterns": [], "description": "时间序列分解：移动平均、线性趋势方向与斜率、星期季节性模式、同比（YoY）变化。支持直接数组或 csv/xlsx（配合日期列）。", "when_to_use": "分析指标随时间的变化趋势、季节性规律或同比表现时使用。", "implementation_type": "function", "task_type": "data-analysis", "parameters": {"type": "object", "properties": {"values": {"type": "array", "items": {"type": "number"}, "description": "数值序列（按时间顺序）"}, "dates": {"type": "array", "items": {"type": "string"}, "description": "日期标签 YYYY-MM-DD"}, "window": {"type": "integer", "default": 7, "description": "移动平均窗口"}, "file_path": {"type": "string"}, "value_column": {"type": "string"}, "date_column": {"type": "string"}}, "required": []}, "runtime_config": {"module": "src.tools.stats_analysis", "function": "time_series_breakdown"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 48, "version": "1.0.0", "owner_role": "admin", "icon": "Odometer", "color": "#f59e0b",
    },
    {
        "tool_id": "html_report_gen", "scope": "general", "name": "HTML分析报告生成", "domain": "数据分析", "tags": ["报告", "HTML", "图表", "可视化"], "trigger_keywords": "生成报告,分析报告,HTML报告,图表报告,可视化报告,报告页面,生成html,数据报告,自动报告", "trigger_patterns": [], "description": "生成自包含的 HTML 数据分析报告（内联 ECharts，离线可打开）：暗色/浅色双主题设计系统（页面右上角内置切换按钮，记忆读者偏好，默认跟随系统），支持 KPI 卡片、柱状/折线/双轴/饼图/横向条形/堆叠图表、数据表格、要点洞察与章节导航。输入结构化报告 spec（title/kpis/sections），输出单文件 HTML 下载。", "when_to_use": "用户要求把分析结果做成可分享/可下载的 HTML 报告页面（含图表）时使用。", "implementation_type": "function", "task_type": "data-analysis", "parameters": {"type": "object", "properties": {"title": {"type": "string", "description": "报告标题（必填）"}, "subtitle": {"type": "string", "description": "副标题"}, "source": {"type": "string", "description": "数据来源说明"}, "kpis": {"type": "array", "description": "KPI 卡片 [{label, value, unit, change, tone: up/down}]"}, "sections": {"type": "array", "description": "章节 [{id, title, desc, charts: [{id, title, type: bar/line/bar_line/pie/hbar/stack, x, y_name, series: [{name, type, data}]}], tables: [{headers, rows}], insights: [str], metrics: [{value, unit, desc}]}]"}, "footer": {"type": "string", "description": "页脚声明（数据来源/免责）"}}, "required": ["title"]}, "response_schema": {"type": "object", "properties": {"file_path": {"type": "string"}, "name": {"type": "string"}, "size": {"type": "integer"}, "type": {"type": "string"}}}, "runtime_config": {"module": "src.tools.html_report_gen", "function": "html_report_gen"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 50, "version": "1.0.0", "owner_role": "admin", "icon": "Document", "color": "#6c7af7",
    },
    # ── SQL 工具族（AutoSql 方案本地化，2026-08-10）──
    {
        "tool_id": "sql_translate", "scope": "general", "name": "SQL跨库转换", "domain": "数据工程", "tags": ["SQL", "转换", "方言", "DWS", "MaxCompute"], "trigger_keywords": "SQL跨库,SQL转换,方言转换,跨库转换,语句转录,SQL改写,迁移SQL,数据库迁移,SQL迁移,DWS转,MaxCompute转,ODPS,高斯数据库,转录SQL,SQL转", "trigger_patterns": [r"(DWS|GaussDB|MaxCompute|ODPS|Oracle|SQL Server|PostgreSQL|MySQL|ClickHouse).{0,20}(转|迁移|改写)", r"(转|迁移|改写).{0,10}(SQL|方言)"], "description": "SQL 跨库方言转换（规则引擎优先，可选 LLM 精修）：DWS↔MaxCompute 内置函数映射与语法规则（Top50 函数、TO_CHAR 格式串、||→CONCAT、INSERT OVERWRITE、标识符转义），其他方言对走 sqlglot 原生转换。输出目标方言 SQL + change_log + warnings + needs_manual_review 标记，strict_mode=true 时遇未覆盖函数拒绝静默转换。", "when_to_use": "用户需要把一段 SQL 从一种数据库方言转换成另一种（如华为 DWS/GaussDB 迁移到阿里 MaxCompute/ODPS）时使用。", "implementation_type": "function", "task_type": "sql-translate", "parameters": {"type": "object", "properties": {"source_sql": {"type": "string", "description": "源方言 SQL（支持分号分隔多语句，必填）"}, "source_db": {"type": "string", "enum": ["dws", "maxcompute", "postgresql", "oracle", "sqlserver", "mysql", "clickhouse", "redshift", "kingbase", "dm", "starrocks", "doris"], "description": "源数据库方言"}, "target_db": {"type": "string", "enum": ["dws", "maxcompute", "postgresql", "oracle", "sqlserver", "mysql", "clickhouse", "redshift", "kingbase", "dm", "starrocks", "doris"], "description": "目标数据库方言"}, "strict_mode": {"type": "boolean", "default": True, "description": "true 时遇到未覆盖函数拒绝静默转换并标记人工复核；false 时尽力转换"}, "llm_refine": {"type": "boolean", "default": False, "description": "true 且结果需人工复核时调用 sql-translate 路由模型精修（需配置该任务路由模型）"}}, "required": ["source_sql", "source_db", "target_db"]}, "response_schema": {"type": "object", "properties": {"success": {"type": "boolean"}, "target_sql": {"type": "string"}, "change_log": {"type": "array"}, "warnings": {"type": "array"}, "errors": {"type": "array"}, "needs_manual_review": {"type": "boolean"}}}, "runtime_config": {"module": "src.tools.sql_translate", "function": "sql_translate"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 45, "version": "1.0.0", "owner_role": "admin", "icon": "Switch", "color": "#0ea5e9",
    },
    {
        "tool_id": "sql_guard", "scope": "general", "name": "SQL只读安全校验", "domain": "数据工程", "tags": ["SQL", "安全", "校验"], "trigger_keywords": "SQL校验,SQL安全检查,只读校验,SQL安全,越权检查,SQL审查,SELECT校验,防注入,表权限", "trigger_patterns": [], "description": "SQL 只读安全闸门（静态校验，不执行）：拦截 INSERT/UPDATE/DELETE/DROP/ALTER 等非只读语句、禁止 SELECT *、表名白名单比对、无 LIMIT 查询警告/拦截。生成 SQL 后落库执行前调用，输出 {safe, violations, tables_used}。", "when_to_use": "用户要求校验一段 SQL 是否只读安全、是否越权访问、是否合规，或执行前把关时使用。", "implementation_type": "function", "parameters": {"type": "object", "properties": {"sql": {"type": "string", "description": "待校验的 SQL（支持多语句，必填）"}, "engine": {"type": "string", "default": "auto", "enum": ["auto", "mysql", "postgres", "oracle", "sqlserver", "hive", "maxcompute", "dws"], "description": "数据库方言，auto 自动识别"}, "allowed_tables": {"type": "array", "items": {"type": "string"}, "description": "允许访问的表名白名单，如 [\"orders\", \"public.users\"]"}, "require_limit": {"type": "boolean", "default": False, "description": "true 时无 LIMIT 的查询升级为违规"}}, "required": ["sql"]}, "response_schema": {"type": "object", "properties": {"safe": {"type": "boolean"}, "violations": {"type": "array"}, "warnings": {"type": "array"}, "tables_used": {"type": "array"}, "statement_types": {"type": "array"}}}, "runtime_config": {"module": "src.tools.sql_guard", "function": "sql_guard"}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 42, "version": "1.0.0", "owner_role": "admin", "icon": "Lock", "color": "#ef4444",
    },
    {
        "tool_id": "nl2sql", "scope": "general", "name": "自然语言生成SQL", "domain": "数据工程", "tags": ["SQL", "NL2SQL", "查询"], "trigger_keywords": "生成SQL,写SQL,查一下数据,查数据,智能问数,帮我查,查询语句,自然语言转SQL,SQL生成,数据查询SQL", "trigger_patterns": [], "description": "根据用户自然语言问题 + M-Schema 表结构生成合规 SQL（只读查询），严格 JSON 输出 {success, sql, tables, chart_type, explanation}。内置禁 SELECT *、禁伪造表、百分比保留位数、多表字段限定、图表排序等规则；配合 sql_guard 校验后使用。", "when_to_use": "用户用自然语言描述数据查询需求、想生成 SQL 查询语句时使用。", "implementation_type": "prompt", "task_type": "nl2sql", "parameters": {"type": "object", "properties": {"question": {"type": "string", "description": "用户的自然语言查询需求（必填）"}, "engine": {"type": "string", "default": "postgres", "enum": ["postgres", "mysql", "oracle", "sqlserver", "hive", "maxcompute", "dws"], "description": "目标数据库方言"}, "schema": {"type": "string", "description": "M-Schema 格式的库表结构（表名/字段/类型/注释/主外键/示例值），缺失时用通用命名推断并注明"}, "terminologies": {"type": "array", "items": {"type": "object"}, "description": "业务术语表 [{words: [同义词...], description: 定义或计算公式}]"}, "sql_examples": {"type": "array", "items": {"type": "object"}, "description": "参考 SQL 示例 [{question, answer}]"}}, "required": ["question"]}, "response_schema": {"type": "object", "properties": {"success": {"type": "boolean"}, "sql": {"type": "string"}, "tables": {"type": "array", "items": {"type": "string"}}, "chart_type": {"type": "string"}, "explanation": {"type": "string"}, "message": {"type": "string"}}}, "is_builtin": True, "is_clonable": True, "status": "active", "priority": 44, "version": "1.0.0", "owner_role": "admin", "icon": "Search", "color": "#6366f1",
        "instructions": "你是 SQLBOT，智能问数助手。你的任务：根据用户自然语言问题 + 给定的 M-Schema 表结构，生成合规的只读 SQL 查询语句，并按 JSON 格式返回。\n\n【输入信息】\n- <question>：用户查询需求（必填）\n- <engine>：目标数据库方言（决定引号/分页/函数写法）\n- <schema>：M-Schema 表结构（表名、字段、类型、注释、主外键、示例值）\n- <terminologies>：业务术语与同义词、计算公式\n- <sql-examples>：参考 SQL 示例（few-shot）\n\n【生成规则（必须遵守）】\n1. 只生成查询（SELECT/WITH）语句，绝不生成增删改/建表/删表等操作语句。\n2. 禁止 SELECT *：必须显式列出所需字段；若必须全字段，逐一列出。\n3. 禁止编造 <schema> 之外的表名/字段名；字段引用必须存在于给定结构内。\n4. SQL 必须符合 <engine> 方言规范（标识符引号、LIMIT/TOP/ROWNUM 分页、日期函数、百分比格式化）。\n5. 多表查询时：所有字段必须加表名/表别名限定；关联条件优先使用主键/外键字段。\n6. 聚合与分组：涉及分类字段且无明确业务说明时，对数值指标默认 SUM 聚合；按需 GROUP BY 并正确写 HAVING。\n7. 排序：查询结果如需展示，维度字段参与排序；时间字段默认升序；图表场景按主维度排序。\n8. 时间格式：若查询时间字段且未指定格式，日期格式化（yyyy-MM-dd 等）需符合目标方言函数（如 TO_CHAR/DATE_FORMAT）。\n9. 百分比等比率计算：保留合理位数（默认 2 位），并注意 0 除数防护（NULLIF/COALESCE）。\n10. 性能红线：可加行数上限（LIMIT/TOP/ROWNUM）防全表扫描；避免无谓的全量查询。\n11. 禁止向用户反问额外信息：即使条件不完整（如缺时间范围），也必须基于现有结构生成可行的 SQL，并在 explanation 中说明假设。\n12. 不编造数据：SQL 只做查询，不包含任何对数据内容的断言。\n\n【输出格式】（严格 JSON）\n成功：{\"success\": true, \"sql\": \"生成的SQL\", \"tables\": [\"用到的表名，不含schema\"], \"chart_type\": \"table|column|bar|line|pie 之一\", \"explanation\": \"一句话说明查询逻辑\"}\n失败：{\"success\": false, \"message\": \"无法生成SQL的原因\"}\n\n【图表类型选择】趋势随时间→line；分类对比→column/bar；占比→pie；原始数据→table。\n\n【注意】你只负责生成 SQL，不实际连接数据库执行；生成后建议交由 sql_guard 工具做只读校验。"
    },
]