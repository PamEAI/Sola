"""Agent 工具模板库。

借鉴 Claude Code 的 bundled skills 思想，内置一批覆盖 SoLa 核心场景的
工具模板。管理员在创建工具时可以从模板快速开始，自动填充字段。
"""

from typing import List, Dict, Any, Optional
import copy


BUILTIN_TOOL_TEMPLATES: List[Dict[str, Any]] = [
    {
        "template_id": "contract-risk-review",
        "name": "合同风险审查",
        "description": "审查合同文本中的潜在法律与商业风险，输出风险点列表与建议。",
        "category": "法务",
        "icon": "DocumentChecked",
        "color": "#E6A23C",
        "tool": {
            "tool_id": "contract-risk-review",
            "name": "合同风险审查",
            "domain": "法务",
            "sub_domain": "合同审查",
            "tags": ["合同", "风险", "法务"],
            "trigger_keywords": "合同,审查,风险,违约,条款,法务",
            "trigger_patterns": [],
            "description": "审查合同文本中的潜在法律与商业风险，识别不公平条款、缺失条款及违约责任问题。",
            "when_to_use": "当用户上传合同文件并要求审查风险、检查条款或评估法律风险时使用。",
            "examples": [
                {"query": "帮我审查这份采购合同的风险", "params": {"file_path": "{file_path}"}},
                {"query": "这份合同有没有对我不利的条款？", "params": {"file_path": "{file_path}"}},
            ],
            "variables": [
                {"name": "file_path", "type": "string", "description": "待审查合同文件路径", "required": True},
            ],
            "instructions": """你是一名专业的合同审查助手。请仔细阅读用户上传的合同文本，并按以下维度输出审查结果：

1. 整体风险等级：低/中/高
2. 风险点列表：逐条列出潜在风险，包括：
   - 风险描述
   - 涉及条款（原文引用或概括）
   - 可能后果
   - 修改建议
3. 缺失条款：指出合同中应包含但未明确的重要条款
4. 总结建议：给出是否建议签署及需要注意的核心事项

输出格式为结构化 JSON，字段如下：
{
  "risk_level": "string",
  "risks": [
    {"description": "string", "clause": "string", "impact": "string", "suggestion": "string"}
  ],
  "missing_clauses": ["string"],
  "summary": "string"
}""",
            "implementation_type": "prompt",
            "task_type": "extract",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "待审查合同文件路径"},
                },
                "required": ["file_path"],
            },
            "response_schema": {
                "type": "object",
                "properties": {
                    "risk_level": {"type": "string"},
                    "risks": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "description": {"type": "string"},
                                "clause": {"type": "string"},
                                "impact": {"type": "string"},
                                "suggestion": {"type": "string"},
                            },
                        },
                    },
                    "missing_clauses": {"type": "array", "items": {"type": "string"}},
                    "summary": {"type": "string"},
                },
            },
            "runtime_config": {},
            "status": "active",
            "priority": 10,
            "version": "1.0.0",
            "owner_role": "admin",
        },
    },
    {
        "template_id": "resume-extract",
        "name": "简历信息提取",
        "description": "从简历文档中提取关键信息并结构化输出。",
        "category": "人力资源",
        "icon": "UserFilled",
        "color": "#409EFF",
        "tool": {
            "tool_id": "resume-extract",
            "name": "简历信息提取",
            "domain": "人力资源",
            "sub_domain": "简历解析",
            "tags": ["简历", "提取", "结构化"],
            "trigger_keywords": "简历,提取,解析,个人信息,工作经历,教育背景",
            "trigger_patterns": [],
            "description": "从简历 PDF/Word/图片中提取姓名、联系方式、教育背景、工作经历、技能等结构化信息。",
            "when_to_use": "当用户上传简历并要求提取信息、生成人才画像或做简历筛选时使用。",
            "examples": [
                {"query": "提取这份简历的关键信息", "params": {"file_path": "{file_path}"}},
                {"query": "帮我整理这位候选人的工作经历", "params": {"file_path": "{file_path}"}},
            ],
            "variables": [
                {"name": "file_path", "type": "string", "description": "简历文件路径", "required": True},
            ],
            "instructions": """你是一名 HR 助手。请从用户上传的简历中提取以下字段，并以 JSON 格式返回：

{
  "name": "姓名",
  "contact": {"phone": "电话", "email": "邮箱", "location": "所在地"},
  "education": [
    {"school": "学校", "degree": "学历", "major": "专业", "period": "时间段"}
  ],
  "work_experience": [
    {"company": "公司", "title": "职位", "period": "时间段", "highlights": ["主要业绩"]}
  ],
  "skills": ["技能1", "技能2"],
  "summary": "整体评价"
}

如果某些字段在简历中没有找到，使用 null 或空数组，不要编造。""",
            "implementation_type": "prompt",
            "task_type": "extract",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "简历文件路径"},
                },
                "required": ["file_path"],
            },
            "response_schema": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "contact": {"type": "object"},
                    "education": {"type": "array"},
                    "work_experience": {"type": "array"},
                    "skills": {"type": "array", "items": {"type": "string"}},
                    "summary": {"type": "string"},
                },
            },
            "runtime_config": {},
            "status": "active",
            "priority": 10,
            "version": "1.0.0",
            "owner_role": "admin",
        },
    },
    {
        "template_id": "meeting-minutes",
        "name": "会议纪要生成",
        "description": "根据会议录音转写或会议记录生成结构化会议纪要。",
        "category": "办公效率",
        "icon": "ChatDotRound",
        "color": "#67C23A",
        "tool": {
            "tool_id": "meeting-minutes",
            "name": "会议纪要生成",
            "domain": "办公效率",
            "sub_domain": "会议",
            "tags": ["会议", "纪要", "总结"],
            "trigger_keywords": "会议,纪要,总结,会议纪要,会议记录,会议内容",
            "trigger_patterns": [],
            "description": "根据会议文本内容生成包含议题、决议、待办事项的结构化会议纪要。",
            "when_to_use": "当用户提供会议记录、录音转写文本并要求生成会议纪要时使用。",
            "examples": [
                {"query": "把这次会议内容整理成纪要", "params": {"content": "{content}"}},
                {"query": "生成会议纪要并列出待办", "params": {"content": "{content}"}},
            ],
            "variables": [
                {"name": "content", "type": "string", "description": "会议文本内容", "required": True},
            ],
            "instructions": """请根据以下会议内容生成结构化会议纪要，输出 JSON 格式：

{
  "theme": "会议主题",
  "participants": ["参会人"],
  "key_points": ["要点1", "要点2"],
  "decisions": ["决议1", "决议2"],
  "action_items": [
    {"task": "任务描述", "owner": "负责人", "deadline": "截止日期"}
  ],
  "summary": "会议总结"
}

如果信息缺失，使用 null 或空数组。""",
            "implementation_type": "prompt",
            "task_type": "summarize",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "会议文本内容"},
                },
                "required": ["content"],
            },
            "response_schema": {
                "type": "object",
                "properties": {
                    "theme": {"type": "string"},
                    "participants": {"type": "array", "items": {"type": "string"}},
                    "key_points": {"type": "array", "items": {"type": "string"}},
                    "decisions": {"type": "array", "items": {"type": "string"}},
                    "action_items": {"type": "array"},
                    "summary": {"type": "string"},
                },
            },
            "runtime_config": {},
            "status": "active",
            "priority": 10,
            "version": "1.0.0",
            "owner_role": "admin",
        },
    },
    {
        "template_id": "email-draft",
        "name": "邮件草稿生成",
        "description": "根据要点生成正式、礼貌的商务邮件。",
        "category": "办公效率",
        "icon": "Message",
        "color": "#909399",
        "tool": {
            "tool_id": "email-draft",
            "name": "邮件草稿生成",
            "domain": "办公效率",
            "sub_domain": "邮件",
            "tags": ["邮件", "写作", "商务"],
            "trigger_keywords": "邮件,写信,草稿,商务邮件,邮件模板,写邮件",
            "trigger_patterns": [],
            "description": "根据用户提供的要点、收件人、目的生成正式商务邮件草稿。",
            "when_to_use": "当用户需要写商务邮件、正式函件或沟通邮件时使用。",
            "examples": [
                {"query": "帮我写一封请求延期交付的邮件", "params": {"topic": "请求延期交付", "key_points": "项目遇到技术难题，希望延期一周"}},
                {"query": "生成一封会议邀请邮件", "params": {"topic": "周会邀请", "key_points": "周五下午2点，讨论项目进度"}},
            ],
            "variables": [
                {"name": "topic", "type": "string", "description": "邮件主题/目的", "required": True},
                {"name": "key_points", "type": "string", "description": "核心要点", "required": True},
                {"name": "tone", "type": "string", "description": "语气：正式/友好/简洁", "required": False},
            ],
            "instructions": """你是一名商务写作助手。请根据用户提供的信息生成一封正式、礼貌的商务邮件。

输出 JSON 格式：
{
  "subject": "邮件主题",
  "body": "邮件正文，包含称呼、正文、结尾敬语",
  "notes": "发送前需要注意的事项"
}

语气要求：{{tone|default('正式')}}。""",
            "implementation_type": "prompt",
            "task_type": "chat",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string", "description": "邮件主题/目的"},
                    "key_points": {"type": "string", "description": "核心要点"},
                    "tone": {"type": "string", "description": "语气：正式/友好/简洁", "default": "正式"},
                },
                "required": ["topic", "key_points"],
            },
            "response_schema": {
                "type": "object",
                "properties": {
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                    "notes": {"type": "string"},
                },
            },
            "runtime_config": {},
            "status": "active",
            "priority": 10,
            "version": "1.0.0",
            "owner_role": "admin",
        },
    },
    {
        "template_id": "weekly-report",
        "name": "日报/周报生成",
        "description": "根据工作内容生成结构化的日报或周报。",
        "category": "办公效率",
        "icon": "Calendar",
        "color": "#626AEF",
        "tool": {
            "tool_id": "weekly-report",
            "name": "日报/周报生成",
            "domain": "办公效率",
            "sub_domain": "报告",
            "tags": ["日报", "周报", "工作总结"],
            "trigger_keywords": "日报,周报,总结,工作总结,报告,工作汇报",
            "trigger_patterns": [],
            "description": "根据用户输入的工作内容生成日报或周报，包含完成事项、进展、问题与计划。",
            "when_to_use": "当用户提供工作内容并要求生成日报、周报或工作总结时使用。",
            "examples": [
                {"query": "根据这些内容生成周报", "params": {"content": "完成了登录页重构；修复了3个bug；下周计划做权限模块"}},
                {"query": "帮我写一份今日日报", "params": {"content": "完成了API文档；参加了需求评审", "report_type": "日报"}},
            ],
            "variables": [
                {"name": "content", "type": "string", "description": "工作内容描述", "required": True},
                {"name": "report_type", "type": "string", "description": "报告类型：日报/周报", "required": False},
            ],
            "instructions": """你是一名工作效率助手。请根据用户提供的工作内容生成{{report_type|default('周报')}}。

输出 JSON 格式：
{
  "title": "报告标题",
  "completed": ["已完成工作1", "已完成工作2"],
  "progress": ["进行中事项1"],
  "issues": ["遇到的问题"],
  "plans": ["下一步计划"],
  "summary": "整体总结"
}

如果某项没有内容，使用空数组。""",
            "implementation_type": "prompt",
            "task_type": "summarize",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "工作内容描述"},
                    "report_type": {"type": "string", "description": "报告类型：日报/周报", "default": "周报"},
                },
                "required": ["content"],
            },
            "response_schema": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "completed": {"type": "array", "items": {"type": "string"}},
                    "progress": {"type": "array", "items": {"type": "string"}},
                    "issues": {"type": "array", "items": {"type": "string"}},
                    "plans": {"type": "array", "items": {"type": "string"}},
                    "summary": {"type": "string"},
                },
            },
            "runtime_config": {},
            "status": "active",
            "priority": 10,
            "version": "1.0.0",
            "owner_role": "admin",
        },
    },
    {
        "template_id": "document-summary",
        "name": "文档摘要",
        "description": "为长文档生成摘要，支持按指定长度和重点输出。",
        "category": "文档处理",
        "icon": "Document",
        "color": "#79BBFF",
        "tool": {
            "tool_id": "document-summary",
            "name": "文档摘要",
            "domain": "文档处理",
            "sub_domain": "摘要",
            "tags": ["文档", "摘要", "总结"],
            "trigger_keywords": "摘要,总结,概述,文档摘要,主要内容",
            "trigger_patterns": [],
            "description": "对文档内容进行摘要，提炼核心观点、关键数据和结论。",
            "when_to_use": "当用户上传文档并要求总结主要内容、生成摘要或提炼要点时使用。",
            "examples": [
                {"query": "帮我总结一下这份报告的核心内容", "params": {"file_path": "{file_path}"}},
                {"query": "这份文档主要讲了什么？", "params": {"file_path": "{file_path}"}},
            ],
            "variables": [
                {"name": "file_path", "type": "string", "description": "待摘要文档路径", "required": True},
            ],
            "instructions": """请阅读用户上传的文档，生成一份结构化摘要。输出 JSON 格式：

{
  "title": "文档标题",
  "overview": "一句话概述",
  "key_points": ["要点1", "要点2", "要点3"],
  "conclusion": "结论",
  "keywords": ["关键词1", "关键词2"]
}

摘要应简洁准确，优先引用文档中的关键数据和事实，禁止编造。""",
            "implementation_type": "prompt",
            "task_type": "summarize",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "待摘要文档路径"},
                },
                "required": ["file_path"],
            },
            "response_schema": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "overview": {"type": "string"},
                    "key_points": {"type": "array", "items": {"type": "string"}},
                    "conclusion": {"type": "string"},
                    "keywords": {"type": "array", "items": {"type": "string"}},
                },
            },
            "runtime_config": {},
            "status": "active",
            "priority": 10,
            "version": "1.0.0",
            "owner_role": "admin",
        },
    },
    {
        "template_id": "table-to-json",
        "name": "表格转 JSON",
        "description": "将文档中的表格内容提取为结构化 JSON。",
        "category": "文档处理",
        "icon": "Grid",
        "color": "#B88230",
        "tool": {
            "tool_id": "table-to-json",
            "name": "表格转 JSON",
            "domain": "文档处理",
            "sub_domain": "结构化抽取",
            "tags": ["表格", "JSON", "结构化"],
            "trigger_keywords": "表格,转JSON,提取表格,表格数据,结构化表格",
            "trigger_patterns": [],
            "description": "从 PDF/Word/图片中的表格提取数据并转换为 JSON 数组。",
            "when_to_use": "当用户上传包含表格的文档并要求提取表格数据时使用。",
            "examples": [
                {"query": "把这份报价单转成 JSON", "params": {"file_path": "{file_path}"}},
                {"query": "提取这个表格里的数据", "params": {"file_path": "{file_path}"}},
            ],
            "variables": [
                {"name": "file_path", "type": "string", "description": "包含表格的文档路径", "required": True},
            ],
            "instructions": """请从用户上传的文档中提取所有表格，并将每个表格转换为 JSON 数组。输出 JSON 格式：

{
  "tables": [
    {
      "table_index": 1,
      "headers": ["列1", "列2"],
      "rows": [
        {"列1": "值1", "列2": "值2"}
      ]
    }
  ]
}

如果文档中没有表格，返回空数组并说明情况。""",
            "implementation_type": "prompt",
            "task_type": "extract",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "包含表格的文档路径"},
                },
                "required": ["file_path"],
            },
            "response_schema": {
                "type": "object",
                "properties": {
                    "tables": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "table_index": {"type": "integer"},
                                "headers": {"type": "array", "items": {"type": "string"}},
                                "rows": {"type": "array"},
                            },
                        },
                    },
                },
            },
            "runtime_config": {},
            "status": "active",
            "priority": 10,
            "version": "1.0.0",
            "owner_role": "admin",
        },
    },
]


def get_builtin_templates() -> List[Dict[str, Any]]:
    """返回所有内置工具模板的副本。"""
    import copy
    return copy.deepcopy(BUILTIN_TOOL_TEMPLATES)


def get_template_by_id(template_id: str) -> Optional[Dict[str, Any]]:
    """根据 template_id 获取模板。"""
    for t in BUILTIN_TOOL_TEMPLATES:
        if t["template_id"] == template_id:
            return copy.deepcopy(t)
    return None
