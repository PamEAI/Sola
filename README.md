# SoLa 智能文档助手 v3.2.0

> 完全本地化部署的智能文档处理平台。基于 OpenAI 兼容协议接入任意大模型，支持多用户隔离，所有数据本地存储，零云端依赖。

---

## 项目概述

SoLa 是一款面向个人/企业的智能文档助手，提供文档管理、AI 对话、文档解析、信息提取等核心能力。用户通过配置接入任意 OpenAI-compatible 端点（Ollama、DeepSeek、SiliconFlow、阿里云百炼、vLLM、OpenAI 等）即可使用，默认不内置任何模型服务。

**核心特性：**
- 🔒 **完全本地化** — 数据不出本地，支持离线运行
- 👥 **多用户系统** — JWT 认证 + 角色权限（admin/user），文档/任务/Agent 会话全量用户隔离
- 🤖 **AI 智能助手** — 流式对话、37 个内置工具开箱即用（7 个 LLM/视觉函数 + 6 个业务技能 Prompt + 18 个本地函数 + 6 个批处理工具；按作用域构成为 **32 通用（general）+ 5 本体专属（ontology/doc-pipeline，2026-08-18）**——5 个批处理核心工具 `archive_unpack` / `file_sort_rename` / `batch_parse` / `batch_extract` / `pipeline_finalize` 为 doc-pipeline 本体专属、仅剧本按步骤调用，`task_manage` 保持通用；PPT 生成工具已于 2026-08-10 移除，同日新增数据分析工具集：`data_analysis` 方法论 + 4 个 scipy 统计函数 + `html_report_gen` HTML 报告生成；再增 SQL 工具族：`sql_translate` 跨库方言转换 + `sql_guard` 只读校验 + `nl2sql` 自然语言生成 SQL），模型无效/缺失时自动兜底；**工具调用超时卸载（2026-08-18）**：单次工具调用 60s 超时兜底（`agent_tool_timeout=60`），超时工具记入本会话超时黑名单（TTL 5 分钟）并从本会话可用工具中卸载、引导模型换其他工具（`agent_tool_timeout_unload=true`），doc-pipeline 剧本直调工具不受超时影响
- 📎 **Agent 自动文件分析** — 上传文件后 Agent 自动决策调用工具（document_parse / image_understand / ocr_recognize / information_extract / universal_doc_extract / web_search 等）或直接回答
- 💼 **内置业务技能（Prompt 工具）** — 合同风险审查（contract-risk-review）、中文去 AI 痕迹（humanizer-zh）、流程文档生成 SOP（process-doc）、法律风险评估（legal-risk-assessment）、数据分析方法论（data_analysis）、自然语言生成 SQL（nl2sql，12 条生成规则 + 严格 JSON 输出），instructions 注入大模型执行，开箱即用；**工具描述预算控制（2026-08-18）**：system prompt 仅注入 Prompt 工具的「发现性描述」（name + description + when_to_use，单条硬上限 250 字符；预算 = 窗口 token × 4 × 1%，下限 1000，三级降级），完整 instructions 在工具被调用时由执行器注入（无损）——实测 6 个 Prompt 工具描述 token 缩减 82.9%（5939 → 1018），防提示词膨胀
- 📝 **办公文档与本地工具（18 个本地函数工具）** — 纯本地执行不耗模型：`docx_generate`（Markdown 转 Word）、`xlsx_generate`（JSON 生成 Excel）、`chart_generate`（图表 PNG）、`pdf_tools`（PDF 工具集）、`image_enhance`（图片增强）、`text_diff`（文本对比）、`qr_tool`（二维码）、`doc_compress`（文档压缩）、`mindmap_gen`（思维导图/流程图）、`pdf_convert`（PDF 格式转换）、`table_extract`（表格识别提取）11 个通用工具 + 4 个数据分析统计函数（`stats_hypothesis_test` / `cohort_funnel_analysis` / `anomaly_detect` / `time_series_breakdown`，2026-08-10 新增）+ `html_report_gen`（自包含 HTML 分析报告，内联 echarts.min.js 离线可打开，2026-08-10 新增）+ `sql_translate`（SQL 跨库方言转换，sqlglot 规则引擎优先 + 可选 LLM 精修，DWS↔MaxCompute Top50 函数映射，strict_mode 拒绝静默转换，2026-08-10 新增）+ `sql_guard`（SQL 只读安全闸门：禁 DML/DDL、禁 SELECT *、表白名单、无 LIMIT 拦截，2026-08-10 新增）；产物统一写入服务端 `settings.exports_dir`（Docker 卷 `exports_data`），执行结束后自动以「生成文件」下载卡片返回（平台级产物收敛：递归识别工具返回结构中的真实文件路径 + 白名单目录校验 + 无法下载时前端 notice 提示，模型禁止编造路径；`sql_translate` / `sql_guard` 为纯逻辑工具返回结构化 JSON 不产文件）
- 📊 **数据分析工具集（2026-08-10 新增）** — `data_analysis` 方法论 Prompt（方法选型表 / 统计口径与陷阱 / 图表类型映射 / 决策简报交付规范，`task_type=data-analysis`）+ 4 个 scipy 统计函数：`stats_hypothesis_test`（假设检验：t / Mann-Whitney / ANOVA / Kruskal / 卡方 / Fisher + 效应量 + 95% 置信区间，小样本自动降级）、`cohort_funnel_analysis`（留存矩阵 / 漏斗转化）、`anomaly_detect`（zscore / IQR 异常检测）、`time_series_breakdown`（时间序列分解）+ `html_report_gen`（自包含 HTML 分析报告：暗色/浅色双主题设计系统（页面右上角切换按钮，记忆读者偏好，默认跟随系统），KPI 卡片 + 柱状/折线/双轴/饼图/横向条形/堆叠图表 + 表格 + 洞察 + 章节导航，内联 echarts.min.js 离线可打开）；纯本地计算不耗模型，上传 csv 后一句「帮我分析一下」即可完成「异常检测 → 方法论 → 图表/HTML 报告」一条链路交付
- 📑 **Agent 多文件深度处理** — 对一次上传的多个文件执行「重点阅读 → 思考 → 采纳 → 总结输出」，数据/表格/条款优先引用原文
- 🌐 **网页搜索** — 内置 `web_search` 工具，通过 Tavily / SearXNG 获取最新网络信息（需配置 `WEB_SEARCH_API_KEY`）；SearXNG 模式动态引擎切换（bing/baidu/sogou 多引擎并发，失败自动跳过，某引擎被封不影响搜索）
- 🧠 **本体驱动业务流程** — 对合同审查、采购审查、文档批量处理等复杂多步骤业务，LLM 分类器自动识别并路由到对应 OWL 本体（内置 3 个：`contract_review` / `procurement_review` / `doc_pipeline`，`ppt_design_flow` 已于 2026-08-10 移除；**`doc_pipeline` 剧本是 `archive_unpack`/`file_sort_rename`/`batch_parse`/`batch_extract`/`pipeline_finalize` 5 个批处理本体专属工具的唯一调用入口，自由对话不加载，2026-08-18**），按流程执行；遇到需要用户确认的步骤自动暂停，回复后断点续传；FSM 心跳保活长任务 SSE，`planner` 参数模板支持 `{{var.key}}` 点路径取值
- 🛠️ **本体管理** — admin 可在「本体管理」页面查看流程步骤（时间线/流程图双视图）、用自然语言维护本体、生成变更提案、Diff 预览、变更前后版本对比、确认应用、版本回退
- 📊 **本体监控指标** — 提供 `/api/v2/admin/ontology-metrics` JSON 端点与 `/metrics` Prometheus 抓取端点，统计 FSM 执行、引擎缓存、本体维护次数
- 🗜️ **上传图片压缩** — Agent 聊天中上传图片时自动压缩（browser-image-compression），进度条实时刷新，附件卡片展示「原始大小 → 压缩后大小」与「已就绪」状态；全部附件就绪前回车与发送按钮均拦截发送
- 👁️ **对话文件弹窗预览** — 消息气泡中已发送的图片/文件点击后打开预览弹窗，支持图片/PDF/文本/DOCX/XLSX
- 📝 **Excel/Word Markdown 解析** — `.xlsx/.xls` 用 `pandas + tabulate`、`.docx` 用 `mammoth` 优先转换为 Markdown 表格/结构文本
- 🔗 **文件 ID 上下文传递** — Agent 聊天上传的文档以 `fileIds` 传递，后端解析后交由 ReAct Agent 处理；附件上下文跨轮次保留，`fileIds` 从已上传文档与历史消息附件汇总去重，刷新页面后仍可恢复，仅在清空或新建会话时清除
- 🧩 **Vision 解析** — 文档解析、OCR、图片理解由用户配置的多模态/视觉模型完成；所有 vision 调用前统一经过 `ImagePreprocessor` 压缩/格式转换/增强
- 🎯 **通用多页文档提取** — `universal_doc_extract` 对多页 PDF/图片执行 Phase 1 速览 + Phase 2 精准提取，支持主备模型故障转移与结果 metadata
- 📦 **批处理工具链（6 个：5 个 doc-pipeline 本体专属 + 1 个通用）** — `archive_unpack`（压缩包解包）、`file_sort_rename`（文件分拣重命名）、`batch_parse`（批量解析）、`batch_extract`（批量信息提取）、`pipeline_finalize`（批处理汇总报告）5 个核心工具为 **doc-pipeline 本体专属**（`scope=ontology` + `bound_ontology=doc-pipeline`，2026-08-18 起），**仅 doc-pipeline 本体剧本（FSM）按步骤调用**——`matcher` 自由对话匹配、`/api/v2/agent/tools` 可用工具弹窗、`loader.load_tools_by_ids` 粘性加载三层均已排除 ontology 工具，用户自由对话中说「解压/批量解析/整理文件/汇总报告」不会再被智能体随意发现并调用，职责与「压缩包上传 → 剧本批量处理」流程严格隔离；`task_manage`（任务管理）保持**通用**（general），供自由对话查询批处理进度/重试失败项/取消排队任务；工具间以 `job_id` + `manifest.json` 在工作区（`{DATA_DIR}/workspace`）传递中间产物，支持「双入口参数」（工作区/文件路径/上传文件）与 `wait` 参数（同步等待或秒回异步执行），Celery 任务定义于 `workers/pipeline_tasks.py`；**2026-08-18 修复**：① 分拣移动文件到 `sorted/{category}/` 后同步 `rel_path`，`batch_parse`/`batch_extract` 经 `resolve_file_path`（rel_path 优先、sorted_path 回退）定位文件——修复 doc-pipeline 全量「文件不存在」故障，历史坏 manifest 的失败 job 可直接 retry 恢复；② 解包兼容中文 Windows 压缩的 GBK 文件名 zip（无 UTF-8 flag 时 cp437→GBK 还原），tar 同步处理 surrogateescape 残留，UTF-8 zip 不受影响；**工具调用超时卸载不影响剧本**（2026-08-18）：本体/FSM 直接调 `execute_tool`，不走 `_build_tool._invoke` 的 60s wait_for，剧本明确要调的工具不会被超时误杀；原「文档中心」页面及解析/提取工作台已在 v3.2.0 移除，批量能力由此工具链承接
- 🧠 **模型自动路由** — 按任务类型自动选择主/备模型，支持模型预热；Agent 工具可绑定自身 `task_type`，创建时自动同步到模型路由配置
- 🔌 **模型连通性测试** — 设置页可用模型池逐模型检测连通状态，支持手动重测
- 🛡️ **自定义请求头** — 可用模型池支持配置 JSON 自定义请求头（如 `TSAK-Authorization`），兼容标准 OpenAI 接口与私有化网关
- ⚡ **Redis 缓存** — 模型路由、系统配置缓存加速
- 👤 **用户账号及权限管理** — 首个注册用户自动成为 admin；admin 可在右上角用户头像下拉「用户管理」中创建/编辑/重置密码/启用/停用/删除用户；普通用户无此入口
- 📊 **Admin 数据看板** — admin 可通过右上角菜单进入「数据看板」，查看全平台用户/文档/任务/Agent 会话统计与明细，支持按用户/来源/状态/时间等多维度下拉筛选；接口强制 admin 权限，普通用户访问返回 403
- 📜 **审计日志** — 全量 HTTP 请求记录，可追溯
- 🔧 **单用户模式** — 设置 `SINGLE_USER_MODE=true` 可跳过认证，兼容个人使用（生产环境默认关闭）
- 💾 **会话管理** — 会话按用户隔离并后端持久化；超期会话由 `DATA_RETENTION_DAYS`（默认 90 天）自动清理
- 🎨 **全局设计系统** — 按 `DESIGN.md` 统一 CSS 变量、色彩层级、排版、圆角阴影与组件规范；TopBar 采用 S 徽章 + "SOLA 多模态本地AI助手" 标识
- 🧠 **思考与正文分离** — Agent 回复中的 `<think>` 内容自动折叠为「深度思考」面板，正文与思考过程清晰分离
- 🛠️ **工具消息精简渲染** — `tool_call` / `tool_result` 仅保留折叠卡片，避免与正文重复渲染；工具事件按 `tool_call_id`/`exec_id` 精确配对，卡片显示真实工具名并状态化（执行中保持转圈，有配对结果时显示绿色 ✓「已完成」）；系统提示词规则 7 要求模型在最终回复中不复述工具原始输出，只基于结果分析、总结或回答
- 🧠 **上下文管理（长对话不失控，2026-08 新增）** — 大工具结果分级落盘：tool_result 超阈值（单字段 > 8K 字符 / 整体 JSON > 16K）时完整内容写入 `exports/_context/{session_id}/`（复用 `/api/v2/exports` 下载端点），对话内仅展示 preview + 「下载完整结果」链接，不再整段撑爆前端存储与对话轮次；长对话自动压缩（Auto Compact）：按 token 估算（中文加权 ×4/3 + 模型窗口映射），超阈值自动调用 `summarize` 路由生成结构化摘要、保留最近 3 轮原文并重建 checkpoint，连续失败 3 次熔断不阻塞对话；**自动压缩阈值百分比覆盖（2026-08-18）**：`context_compact_percent` 按 effectiveWindow 百分比覆盖（如 80=80%，clamp 不超过默认阈值，对齐 Claude Code `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE`；默认 None 保持 effective−13K≈77%）；**Blocking 硬停（2026-08-18）**：自动压缩失败/未触发且估算 ≥ 阻塞线（effective − 3K，`get_blocking_limit`）时完全阻止继续干活，返回「上下文已满」错误防 prompt_too_long（对齐 Claude Code `isAtBlockingLimit`）；**手动压缩按钮已移除（2026-08-18）**：header Filter 按钮与预警条「压缩对话」按钮删除，压缩全自动（`POST /compact` API 保留无 UI）；**压缩历史归档 + 折叠展示（2026-08-18）**：压缩前原始消息落盘 `exports/_context/{session_id}/pre_compact_messages.json`，对话内显示折叠条「📁 已折叠 N 条历史消息，点击展开查看」，点击经 `GET /api/v2/agent/sessions/{id}/compacted-history` 展开回看原始消息；完成消息（✅ 已压缩对话…）移至对话最底部；闲置会话微压缩：闲置 > 60 分钟自动清理旧工具结果大内容
- ⏹ **生成可中断** — 生成期间发送按钮切换为红色停止按钮（VideoPause），点击中断当前 SSE 流；按会话维护 `AbortController`，切换会话不误杀其他在途流，300 秒无响应自动中断；中断后已生成内容保留并标记「⏹ 生成已停止。」，可直接继续提问
- 🔌 **MCP 外部工具接入** — 基于官方 `mcp` Python SDK 接入 stdio/sse MCP Server，自动发现工具并导入 Agent 工具库；前端提供 MCP Server 管理页面
- 🖥️ **SOLA's Computer 工作区面板** — AgentView 右侧工作区（面板宽 40%，min-width 380px），输入框上方 Monitor 按钮开关；4 个 Tab：文件（本会话上传附件）、执行（工具调用时间线 + 详情 + FSM 断点，原「清单」并入）、工作区（批处理中间产物文件树，自动关联会话 `job_id`，文本/图片可预览）、产物（`generated_files` 生成文件聚合下载，`tool_result` 到达即实时刷新）
- 📄 **Agent 工具配置** — 通过管理界面配置 Skill / Function / API / MCP 工具，详见 `AGENTS.md`

---

## SoLa 与直接调用大模型的区别

> 直接调用 OpenAI 兼容的多模态模型 = 拥有了发动机；SoLa = 围绕发动机造的一辆完整的车。

如果只是偶尔解析一张图、问一个问题，直接调模型 API 完全够用。但 SoLa 的目标是把模型能力**产品化、流程化、私有化**，解决的是“团队如何持续、安全、结构化地处理文档”的问题：

| 维度 | 直接调用模型 | SoLa |
|---|---|---|
| 模型接入 | 每个模型单独配置地址、参数、鉴权 | 统一模型池 + 按任务自动路由主/备模型 |
| 文档流程 | 单次问答，后续整理导出靠自己 | 上传 → 解析 → 提取 → 导出，完整工作流 |
| Agent 能力 | 模型只负责生成文本 | ReAct Agent 自动调用工具（解析 / OCR / 提取） |
| 数据安全 | 文件需上传至第三方或自己实现存储 | 完全本地化，零云端依赖 |
| 工程化 | 需自建缓存、队列、权限、审计 | 内置 Redis 缓存、Celery 队列、JWT 权限、审计日志 |
| 协作 | 无 | 多用户隔离、角色权限、批处理任务链、admin 前台用户管理 |

**一句话：模型提供智能，SoLa 提供把智能落地为可持续使用的产品所需的全部工程层。**

---

## 技术栈

### 前端

| 技术 | 版本 | 用途 |
|---|---|---|
| Vue 3 | ^3.4.21 | 渐进式 UI 框架 |
| Vite | ^6.0.0 | 构建工具 |
| TypeScript | ~5.9.3 | 类型安全 |
| Element Plus | ^2.5.6 | UI 组件库 |
| Pinia | ^2.1.7 | 状态管理 |
| Vue Router | ^4.3.0 | 路由管理 |
| Tailwind CSS | ^3.4.19 | 原子化 CSS |
| md-editor-v3 | ^4.21.3 | Markdown 精美渲染（代码高亮、KaTeX 公式、Mermaid、目录导航） |
| katex | ^0.16.47 | 数学公式渲染 |
| browser-image-compression | — | 浏览器端图片压缩 |
| jszip | — | 压缩工具库 |

### 后端（Python + LangGraph）

| 技术 | 版本 | 用途 |
|---|---|---|
| Python | ≥3.11 | 运行时 |
| FastAPI | ^0.115 | Web 框架 |
| LangGraph | >=0.4 | Agent 图编排 |
| LangChain | >=0.3 | LLM 交互框架 |
| SQLAlchemy | ^2.0 | ORM |
| Celery | ^5.4 | 异步任务队列 |
| Socket.IO (python) | ^5.12 | WebSocket 实时通信 |
| Pydantic | ^2.10 | 数据校验 |
| uvicorn | ^0.34 | ASGI 服务器 |
| python-jose | ^3.3 | JWT 认证（HS256） |
| bcrypt | >=4.0 | 密码哈希（原生 API，不依赖 passlib） |
| redis | ^5.0 | 缓存 + Celery Broker |
| prometheus-client | >=0.20 | Prometheus 指标暴露 |
| httpx | — | 系统状态探测 |
| psycopg_pool | — | PostgreSQL 连接池 |
| langgraph-checkpoint-postgres | — | LangGraph 状态持久化（checkpoints） |
| pymupdf | — | PDF 文档解析 |
| python-docx | — | Word 文档解析 |

### 基础设施

| 服务 | 端口 | 部署方式 |
|---|---|---|
| PostgreSQL | 5433 | Docker / 宿主机 |
| Redis | 6380 | Docker / 宿主机 |
| 后端服务 | 9553 | Python / Docker |
| 前端静态服务 | 6577 | Nginx / Docker / Vite 开发服务器 |

---

## 快速开始

### 环境要求

- Node.js ≥ 18
- Python ≥ 3.11
- PostgreSQL 15
- Redis 7
- Docker（可选，用于容器化部署）

### 1. 克隆项目

```bash
git clone <repo-url>
cd SOLA
```

### 2. 启动基础设施

```bash
# Docker 方式（推荐）
docker compose up -d

# 或使用本地已安装的 PostgreSQL / Redis
# 确保数据库端口 5433、Redis 端口 6380 可达
# AI 模型服务需自行在「模型配置 > 可用模型池」中配置
```

### 3. 启动后端

```bash
cd backend
pip install -e .
python run.py
# 或 uvicorn src.main:asgi_app --host 0.0.0.0 --port 9553 --reload
```

> **Windows 兼容性**：`backend/run.py` 会 monkey-patch uvicorn 的 loop factory 为 `SelectorEventLoop`，以确保与 psycopg 兼容。

### 4. 启动前端

```bash
# 在项目根目录
npm install
npm run dev
```

### 5. 访问应用

打开浏览器访问 `http://localhost:6577`

**首次使用：**
1. 进入注册页面，创建第一个账号。
2. 首个注册用户自动获得 `admin` 角色。
3. admin 登录后，可点击右上角设置图标，在下拉菜单中选择「模型配置」来配置模型与路由。

> 设置环境变量 `SINGLE_USER_MODE=true` 可跳过登录，直接进入应用。当前 `docker-compose.yml` 默认已关闭单用户模式（`SINGLE_USER_MODE=false`），多用户环境下需注册/登录后使用。

---

## 项目结构

```
SOLA/
├── src/                          # 前端源码（Vue 3）
│   ├── api/                      # API 客户端（axios + 拦截器 + Bearer Token）
│   ├── components/               # Vue 组件
│   │   ├── layout/               # 布局组件
│   │   ├── common/               # 通用组件
│   │   ├── agent-panel/          # SOLA's Computer 右侧工作区面板（文件/执行/工作区/产物 4 Tab）
│   │   └── agent-tools/          # Agent 工具管理组件（表单、Schema 编辑器、动态图标）
│   ├── stores/                   # Pinia Store
│   │   └── auth.ts               # 认证状态管理
│   ├── views/                    # 页面视图
│   │   ├── AdminDashboardView.vue # Admin 全量数据看板（admin 权限）
│   │   ├── LoginView.vue         # 登录页
│   │   └── RegisterView.vue      # 注册页
│   ├── router/                   # 路由配置（含守卫 + public 标记）
│   ├── types/                    # TypeScript 类型定义
│   └── utils/
│       └── compress.ts           # 前端压缩工具（browser-image-compression）
│
├── backend/                      # 后端源码（Python + LangGraph）
│   ├── src/
│   │   ├── api/                  # FastAPI 路由
│   │   │   └── auth.py           # 认证接口（login/register/me）
│   │   ├── utils/
│   │   │   └── file_content.py   # Agent 上下文文件内容读取
│   │   ├── auth/                 # 认证模块
│   │   │   ├── security.py       # bcrypt + JWT
│   │   │   └── dependencies.py   # current_user / require_admin
│   │   ├── cache/                # Redis 缓存封装
│   │   │   └── redis_cache.py    # 通用缓存 API
│   │   ├── context/              # 上下文管理（2026-08 新增）
│   │   │   ├── tokens.py         # 中文加权 token 估算 + 模型窗口映射 + 预警分档 + 自动压缩百分比阈值/阻塞线
│   │   │   ├── large_result.py   # 大工具结果分级落盘（preview + external_ref，IO 失败静默降级）
│   │   │   └── compactor.py      # Auto Compact 自动摘要压缩（summarize 路由 + 熔断）+ 压缩历史归档（pre_compact_messages.json）
│   │   ├── graphs/               # LangGraph Agent 图
│   │   ├── models/               # 模型路由 + 供应商封装
│   │   ├── agent_tools/          # 动态 Agent 工具注册、匹配、执行（loader 工具描述预算注入 + 工具调用超时卸载 tool_timeout.py）、模板库、NL2Tool
│   │   ├── tools/                # Agent 工具（内置硬编码工具实现）
│   │   ├── mcp_client/           # MCP 客户端（stdio/sse 连接、发现、调用）
│   │   │   ├── client.py         # MCP Session 与 call_tool 封装
│   │   │   └── converter.py      # MCP Tool → AgentTool 转换
│   │   ├── ontology/             # 本体论驱动业务流
│   │   │   ├── engine.py         # Owlready2 引擎 + SPARQL
│   │   │   ├── storage.py        # 本体文件持久化
│   │   │   ├── planner.py        # 本体步骤 → 执行计划
│   │   │   ├── fsm.py            # 计划状态机 + 人机暂停恢复
│   │   │   ├── classifier.py     # 查询分类 + 流程路由
│   │   │   ├── executor.py       # 计划执行包装
│   │   │   ├── patch.py          # 本体补丁与 diff
│   │   │   ├── maintenance.py    # 本体维护智能体（自然语言 CRUD）
│   │   │   ├── metrics.py        # 轻量内存指标
│   │   │   ├── retry.py          # 异步重试装饰器
│   │   │   ├── concurrency.py    # per-session / per-ontology 并发控制
│   │   │   └── data/             # 内置业务本体
│   │   │       ├── contract_review.ttl        # 合同审查
│   │   │       ├── procurement_review.ttl     # 采购审查
│   │   │       └── doc_pipeline.ttl           # 文档批量处理流水线
│   │   ├── db/mcp_models.py      # MCP Server 配置模型
│   │   └── api/mcp.py            # MCP Server 管理接口
│   │   ├── workers/              # Celery 任务
│   │   ├── db/                   # SQLAlchemy 模型 + User 表
│   │   ├── middleware/           # 审计中间件
│   │   ├── config.py             # Pydantic Settings
│   │   ├── deps.py               # FastAPI 依赖（DB Session）
│   │   └── main.py               # ASGI 入口
│   ├── run.py                    # 启动脚本（含 Windows EventLoop 修复）
│   └── pyproject.toml            # 依赖配置
│
├── docker-compose.yml            # Docker Compose 部署配置（含 Sola_network）
├── docker-entrypoint.sh          # 前端 Nginx 入口脚本（动态代理后端）
├── .env.example                  # Docker Compose 环境变量示例
├── docker-images/                # 导出的 Docker 镜像 tar 包（迁移用）
├── deploy/                       # 独立 Docker 服务（当前未使用）
├── server/                       # 旧 Node.js 后端（已废弃）
└── README.md                     # 本文件
```

---

## 导航结构

- **TopBar 主导航**（1 项）
  - **智能助手** — AI 流式对话，支持工具调用与多文件上传；输入框上方 Monitor 按钮可打开右侧「SOLA's Computer」工作区面板（原「文档中心」及解析/提取/任务页面已于 v3.2.0 移除，`/documents` `/parse` `/extract` `/tasks` 路由重定向到 `/agent`，批量解析/提取由批处理工具链承接）
- **右上角**
  - **设置图标下拉** —
    - **模型配置** — LLM 服务、可用模型池、模型路由（admin 可见）
    - **Agent 工具配置** — 动态注册/编辑/测试 Agent 工具，支持模板库、NL2Tool 自然语言创建、克隆、导入导出、JSON Schema 可视化编辑、调用沙盒；Prompt/Function/API/MCP/Workflow 实现、工具级 `task_type` 与模型路由联动及工具级模型覆盖（admin 可见）
    - **MCP Server 管理** — 配置 stdio/sse MCP Server，执行「发现工具」将外部工具导入 Agent 工具库（admin 可见）
    - **本体管理** — 查看内置业务本体流程步骤、用自然语言维护本体、生成变更提案、Diff 预览、确认应用/回退、查看监控指标（admin 可见）
  - **用户头像下拉** —
    - **用户管理** — 创建/编辑/重置密码/启用/停用/删除用户（仅 admin 可见）
    - **数据看板** — 全平台统计与全量文档/任务/Agent 会话明细（仅 admin 可见）
    - **退出登录**

---

## 模型配置

首次部署后，需要进入「模型配置 > 可用模型池」添加你的 OpenAI-compatible 模型（Base URL + API Key + 模型名），并在「模型路由配置」中为各任务类型设置主/备模型。配置完成后即可进入「智能助手」开始对话。

1. **LLM 服务配置** — 在「模型配置」中修改服务地址与默认对话模型
2. **可用模型池** — 添加/编辑模型名称、Base URL、API Key、**自定义请求头（JSON）**
3. **路由配置** — 为每个任务类型设置主模型和备模型；支持从 Agent 工具创建时自动同步新的任务类型
4. **模型预热** — 预热常用模型到内存，减少首次调用延迟

> **自定义请求头**：若模型网关使用非标准 `Authorization` 的鉴权头（如甲方内网接口的 `TSAK-Authorization`），可在「可用模型池」的「自定义请求头」中填写 JSON 对象，例如 `{"TSAK-Authorization": "应用密钥"}`。系统会在每次请求时带上这些头，同时保持与标准 OpenAI 接口的兼容。

### API Key 加密与迁移

后端使用 Fernet 对称加密存储模型 API Key。加密密钥默认自动生成并保存在 `${DATA_DIR}/logs/.api_key_fernet`。为避免容器重建、换机部署或清理 volume 后密钥丢失导致已保存的 API Key 无法解密，建议在 `.env` 中固定密钥：

```bash
# 生成密钥
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# 写入 backend/.env 或 docker-compose 环境变量
API_KEY_ENCRYPTION_KEY=你的密钥
```

只要使用同一密钥，数据库中的 API Key 在任意重构后仍可正常调用。

支持任意 OpenAI-compatible 端点，例如：

| 平台 | Base URL 示例 | 说明 |
|---|---|---|
| Ollama | `http://localhost:11434/v1` | 本地部署示例 |
| DeepSeek | `https://api.deepseek.com/v1` | 云端 API |
| SiliconFlow | `https://api.siliconflow.cn/v1` | 国内模型聚合平台，OpenAI 兼容 |
| 阿里云百炼 | `https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1` | 阿里云百炼 OpenAI 兼容模式，需替换 `{WorkspaceId}` 为业务空间 ID，并选择对应地域 |
| 甲方私有化网关 | `http://<host>:<port>/.../v1` | 在「自定义请求头」中配置如 `{"TSAK-Authorization": "应用密钥"}` |
| vLLM / OpenAI 等 | 对应 `/v1` 端点 | 其他兼容端点 |

在「可用模型池」中添加模型时，填写平台提供的模型名称（如 `deepseek-ai/DeepSeek-V3`、`qwen2.5-7b-instruct` 等）、API Key 以及需要的自定义请求头即可直接使用。

---

## 迁移到新机器

本项目已将所有涉及的 Docker 镜像打包到 `docker-images/` 目录，便于离线迁移。

### 步骤

1. **复制整个项目文件夹**到新机器。
2. **加载 Docker 镜像**：
   ```bash
   bash docker-images/load-images.sh
   ```
3. **启动服务**：
   ```bash
   docker compose up -d
   ```
4. 浏览器访问 `http://localhost:6577`，使用 admin 账号登录。

### 重要说明

- `docker-images/` 仅包含镜像，**不携带数据卷**。若需保留已有数据（文档、解析结果、任务记录等），请单独备份 Docker Volumes：
  - `postgres_data`
  - `uploads_data`
  - `agent_uploads_data`
  - `parse_results_data`
  - `exports_data`
  - `workspace_data`
  - `logs_data`
  - `redis_data`
- 新机器若能联网，也可跳过加载 `postgres-15-alpine.tar` 和 `redis-7-alpine.tar`，`docker compose` 会自动拉取基础镜像。
- 到达新机器后建议先完整验证一次：上传文档 → 解析 → 信息提取 → Agent 对话。

## 镜像构建注意

`docker-compose.yml` 中 `backend` 与 `worker` 分别使用镜像 `sola-backend:latest` 和 `sola-worker:latest`。修改后端代码后，需要分别重新构建两个镜像并重启对应容器：

```bash
# 重新构建后端镜像
docker build -t sola-backend:latest backend/

# 重新构建 worker 镜像（worker 与 backend 使用同一 Dockerfile，仅 tag 不同）
docker build -t sola-worker:latest backend/

# 重启服务
docker compose up -d --force-recreate backend worker
```

修改前端代码后，重新构建前端镜像（两条路径任选）：

```bash
# 方案 A（完整构建，正常网络/CI 环境）：镜像内 node 构建，npm 已配置 npmmirror 镜像源
docker build -t sola-frontend:latest .
docker compose up -d --force-recreate frontend
```

```bash
# 方案 B（受限网络环境，2026-08-13 起为当前机器正式方案）：
# Docker Desktop 构建网络被系统代理掐断时，镜像内 npm install 无论 npmjs/npmmirror 都会
# EIDLETIMEOUT；改用宿主机已构建的 dist 直接打包（nginx 配置与方案 A 完全一致）
npm run build
docker build -f Dockerfile.frontend-dist -t sola-frontend:latest .
docker compose up -d --force-recreate frontend
```

> **⚠️ Docker Desktop 代理构建坑**：本机开系统代理（Clash 7890/7892）时，Docker Desktop 自动配置构建代理 `http.docker.internal:3128`，apt/pip 大文件下载被掐断导致 `docker build` 反复失败（Connection failed / 502 / connection forcibly closed，与 aliyun/tuna 源无关）。构建 backend/worker 必须清空代理参数：
>
> ```powershell
> docker build --build-arg HTTP_PROXY= --build-arg HTTPS_PROXY= --build-arg ALL_PROXY= --build-arg "NO_PROXY=*" -t sola-backend:latest backend/
> ```
>
> 项目根目录已提供**一键脚本 `build-images.ps1`**（清代理构建 backend → 打 worker tag → 重启容器 → 失败红字中止），日常重建 backend/worker 镜像直接运行 `.\build-images.ps1` 即可。前端镜像在受限网络下请走上面的**方案 B**（`Dockerfile.frontend-dist`），镜像内 `npm install` 在当前代理环境下不可行。

## 更新日志

- **2026-08-18 批处理管线修复 + 工具描述预算控制 + 压缩历史归档 + 自动压缩增强**：

  1) **批处理管线修复（双根因，doc-pipeline 实测 12 个 .md 全量「文件不存在」故障）** — ① `file_sort_rename` 移动文件到 `sorted/{category}/` 后只写 `sorted_path`、`rel_path` 仍是 `inbox/...`，`batch_parse`/`batch_extract` 按旧路径找文件全部失败；修复为移动时同步 `rel_path=item["new"]`，`_workspace.py` 新增 `resolve_file_path(root, entry)`（优先 rel_path，不存在回退 sorted_path，兼容旧坏 manifest），`pipeline_tasks.py` 两处改用——已失败 job 可直接 retry 恢复，无需重传。② 中文 Windows 压缩的 zip 文件名是 GBK 且无 UTF-8 flag，zipfile 按 cp437 解码成乱码；`archive_unpack.py` 新增 `_decode_zip_filename`（flag 0x800 原样返回，否则 `name.encode("cp437").decode("gbk")` 还原，失败原样返回）应用于 zip 解包，`_fix_surrogate_name` 处理 tar 内 surrogateescape 残留。新增单测：GBK zip 解码（手工构造无 UTF-8 flag 的 zip 二进制，因 `zipfile.writestr` 写非 ASCII 名强制置 UTF-8 flag 无法模拟）、UTF-8 zip 不被误改、resolve_file_path 回退×3、sort 后 rel_path 同步断言；容器回归 34 项通过（含 7z 测试 py7zr 1.1.3 API 兼容修复），故障 job 端到端 retry 12/12 成功。

  2) **工具描述预算控制（防提示词膨胀，借鉴 Claude Code SkillTool/prompt.ts）** — 背景：`build_agent_graph` 每轮把匹配到的 Prompt 型工具完整 instructions 全量拼进 system prompt（实测 6 个 Prompt 工具 6224 字符 ≈ 5939 token，其中 data_analysis 指令 1584 字、nl2sql 1222 字）。修复：config 新增 `context_tool_desc_*` 5 项（`budget_percent=0.01` / `chars_per_token=4` / `max_chars=250` / `min_length=20` / `budget_floor=1000`）；`loader.py` 新增 `get_tool_desc_budget()`（预算 = 窗口 token × 4 × 1%，下限 1000）+ `_tool_desc_line()`（name + description + when_to_use，硬上限 250）+ `inject_prompt_instructions(tools, context_window_tokens=None)` 三级降级——全量 ≤ 预算 → 全注入；超预算 → 扣工具名固定开销后均分截断描述（≥ min_length）；再不够 → 只留「【工具：名】」保可发现性；`build_agent_graph` 用解析后实际模型名（`getattr(model,"model_name",None) or model_name`）经 `tokens.py#get_context_window` 取窗口传入。核心哲学：system prompt 只放「发现性描述」，完整 instructions 由 executor 在工具调用时注入（`_execute_prompt_tool` 的 SystemMessage，本就存在，无损）。实测缩减 82.9% token（5939 → 1018）。新增单测 `tests/test_tool_desc_budget.py`（12 项）；`test_agent_sticky_tools.py` monkeypatch 签名加 `context_window_tokens` 参数；容器回归 52 项通过。

  3) **压缩历史归档（方案 B：折叠展示 + 后台可回看）** — `compactor.py` 新增 `archive_pre_compact_messages(session_id, messages, compacted_count)`（压缩前原始消息 {role,content} 写 `exports/_context/{session_id}/pre_compact_messages.json`，覆盖写保留最近一次压缩前历史，IO 失败静默返回 None 不中断压缩）+ `load_archived_messages(session_id)`（无归档返回 None）；手动压缩（`compact_agent_session`）与自动压缩（event_stream）成功后均归档，`compact_agent_session` 的 raw_messages 过滤排除 compact_boundary/archived_boundary；新增 `GET /api/v2/agent/sessions/{session_id}/compacted-history` 端点（`get_current_active_user` 鉴权 + AgentSession 归属校验，返回 `{session_id, archived: {archived_at, compacted_count, messages} | null}`）。前端 `AgentMessage` 新增 `archived_count`/`is_compact_done`/`folded` 字段与 `archived_boundary` 类型；`applyCompaction` 消息顺序改为 `[boundary, archivedBoundary(折叠条), summaryMsg, ...kept, leadingMsg]`——完成消息（✅ 已压缩对话…）移到对话最底部且不进入发送给 LLM 的历史（conversation 发送过滤排除 compact_boundary/archived_boundary/is_compact_done）；kept 每条标记 `folded:true` 界面隐藏（仍在数组中发送给模型保持现场）；`AgentView.vue` 新增 archived-boundary-card 折叠条（窄条「📁 已折叠 N 条历史消息，点击展开查看」，条数 = compactedCount + keptCount + kept.length，点击展开拉取端点渲染原始消息、再点收起、切换会话自动收起）与 archived-history-panel 展开面板（按角色显示 我/Sola.AI，全宽突破 720px 限制）。新增单测 `TestPreCompactArchive`（4 项：落盘读回往返、缺失返回 None、覆盖写、IO 失败降级）。

  4) **自动压缩增强（百分比阈值 + Blocking 硬停 + 移除手动按钮，借鉴 Claude Code autoCompact.ts/query.ts）** — config 新增 `context_compact_percent: Optional[float] = None`（按 effectiveWindow 百分比覆盖自动压缩阈值，如 80=80%，None 保持默认 effective−13K≈77%）与 `context_blocking_buffer = 3000`（阻塞硬停缓冲）；`tokens.py` 的 `get_auto_compact_threshold` 支持 percent（0-100 时返回 effective×percent%，clamp 不超过默认绝对值阈值）并新增 `get_blocking_limit(model)` = max(2000, effective − 3K)；`event_stream` 自动压缩后检查：压缩成功按 token_after 回落继续干活；压缩失败/未触发且估算 ≥ blocking_limit → yield error「上下文已满（达到模型承载上限），无法继续处理。请先压缩或清理本会话后再提问。」+ final + return（完全阻止干活，防 prompt_too_long，对齐 Claude Code `query.ts isAtBlockingLimit`）。前端 `AgentView.vue` 移除 header Filter 按钮（原触发 compactConversation）与 contextWarning 预警条的「压缩对话」按钮 + Filter 图标 import——前端不再有手动压缩入口，自动压缩由后端 token 估算逻辑判断（手动压缩 API `POST /compact` 保留但无 UI）。新增单测：percent 80 覆盖/99 clamp/None 默认、blocking < effective 且 > 自动阈值、should_auto_compact 百分比触发边界（5 项）；容器回归 91 项通过。

- **2026-08-18 批处理工具本体化 + 工具调用超时卸载**：

  1) **5 个核心批处理工具改 doc-pipeline 本体专属（本体化，不被自由对话随意加载）** — 背景：5 个核心批处理工具此前 `scope=general`，自由对话中用户说「解压/批量解析/汇总报告」就会被智能体随意发现并调用，与 doc-pipeline 剧本流程（压缩包上传 → 批量处理）职责混淆。改动：`builtins.py` 中 `archive_unpack` / `file_sort_rename` / `batch_parse` / `batch_extract` / `pipeline_finalize` 的 `scope` 由 `general` 改为 `ontology`，并新增 `bound_ontology=doc-pipeline`（本体归属命名空间）；`task_manage` 保持 `general`（通用任务进度/重试查询，供自由对话查询批处理进度）。效果：三层隔离生效——① `matcher.py` 自由对话匹配跳过 `scope=ontology`（第 35 行 continue）；② `/api/v2/agent/tools` 弹窗过滤 ontology（`agent.py#list_tools` 中 continue）；③ `loader.load_tools_by_ids` 粘性加载仅 `scope=general`——自由对话中这 5 个工具完全不被发现、不注入 system prompt、不被粘性加载。唯一入口：doc-pipeline 本体剧本（FSM）——FSM 按 `tool_id` 经 `get_tool`（registry）直接调用（`ontology/executor.py` 与 `fsm.py` 中的 usesTool `"archive_unpack"` 等），不经过 matcher、不看 scope、不受影响。DB 同步：`main.py` 启动时 `create_or_update_tool`（upsert）自动把 DB 中这 5 条记录的 scope 覆盖为 ontology + bound_ontology=doc-pipeline（已验证 DB 生效）。**内置工具组成：37 个内置工具 = 32 通用（general）+ 5 本体专属（ontology/doc-pipeline）**（此前为「37 通用 + 0 本体」）。测试：`tests/test_agent_tools_scope.py` 的 `test_builtin_tools_scope_composition` 同步改为 32 通用 + 5 本体断言；`tests/test_tool_timeout.py` 新增 `test_batch_tools_scope_ontology` 断言 5 工具 scope=ontology / bound_ontology=doc-pipeline、`task_manage` 保持 general。容器实测：自由对话查询「解压/批量解析/整理文件/汇总」均不再匹配这 5 个工具。

  2) **工具调用超时卸载（1 分钟无反应 → 卸载 + 引导换工具，借鉴 Claude Code 工具不可用降级）** — 背景：Agent 调用某个工具后长时间无响应（模型端点挂了/工具内部死锁/批处理卡死）时，此前无超时兜底，模型每轮重试同一个坏工具，浪费轮次与 token。改动：`config.py` 新增 `agent_tool_timeout`（60s，单次工具调用超时）+ `agent_tool_timeout_unload`（True，超时后从上下文卸载）；新模块 `src/agent_tools/tool_timeout.py`：per-session 超时黑名单 `{session_id: {tool_id: 最近超时时间戳}}`，TTL 5 分钟（`_TIMEOUT_TTL=300`），线程安全（threading.Lock），函数 `record_tool_timeout(session_id, tool_id)` / `timed_out_tools(session_id)`（含过期清理）/ `reset_session_timeouts(session_id)` / `clear_all_timeouts()`；`loader.py#_build_tool(tool, session_id=None)` 的 `_invoke` 用 `asyncio.wait_for(execute_tool(tool, kwargs), timeout=settings.agent_tool_timeout)` 包裹，超时（asyncio.TimeoutError）时——若 `agent_tool_timeout_unload` 则 `record_tool_timeout` 记黑名单，并返回 `{"error": "工具 X 调用超时（>60s），已从本会话可用工具中卸载，请改用其他方式（如任务管理查询进度）或换用其他工具继续。"}`；`load_matched_tools` / `load_tools_by_ids` 新增 `session_id` 参数透传；`graphs/agent.py#build_agent_graph` 组装 tools 前用 `timed_out_tools(session_id)` 过滤——动态工具与内置 TOOLS 都剔除（`tools = [t for t in TOOLS if t.name not in excluded] + dynamic_tools`），超时工具下一轮不再注入 system prompt，引导模型换其他工具。**FSM 剧本路径不受超时影响**：`ontology/executor.py`、`fsm.py` 直接调 `execute_tool`（不走 `_build_tool._invoke` 的 wait_for），剧本明确要调的工具不会被 60s 超时误杀。测试：`tests/test_tool_timeout.py` 新增 7 项——黑名单记录/查询、TTL 过期自动清理、reset、空 session 安全、`_invoke` 超时记录+卸载引导 JSON、unload=False 不记录、build_agent_graph 过滤超时工具、批处理工具 scope=ontology 断言；`test_agent_sticky_tools.py` fake_load_by_ids 签名加 `session_id` 参数。**容器回归 110 项通过（原 91 + 19）**。

- **2026-08 新增：上下文管理（三阶段，借鉴 Claude Code 上下文机制，详见 `docs/上下文管理改造方案.md`）**：
  - **大工具结果分级落盘**（`backend/src/context/large_result.py`）：tool_result 单字段 > 8K 字符或整体 JSON > 16K 时，完整内容写入 `exports/_context/{session_id}/`（复用 `/api/v2/exports` 下载端点），事件携带 `preview_only` + `external_ref`，前端卡片展示 preview + 「下载完整结果」——解决长文档解析结果撑爆前端存储与对话轮次的问题。
  - **自动摘要压缩（Auto Compact）**（`backend/src/context/compactor.py`）：`/api/v2/agent/chat` 流式路径按 token 估算（`effectiveWindow = 模型窗口 − 摘要预留`，阈值 = effective − buffer），超阈值调用 `summarize` 路由（未配置回退 `chat`）生成 9 章节结构化摘要，SSE 发 `compaction` 事件，前端替换消息历史（`compact_boundary` + 摘要 + 保留最近 3 轮原文），后端 `adelete_thread` 重建 checkpoint 线程；**熔断**：连续失败 3 次本会话暂停自动压缩，失败不阻塞对话。
  - **预算预警 + 手动压缩**：SSE `context_warning` 事件（ok/warning/critical 分档）→ 前端警告条 + 「压缩对话」按钮；新增 `POST /api/v2/agent/compact` 手动压缩 API；前端 `agent-store` 闲置微压缩（会话闲置 > 60 分钟自动清理旧工具结果大内容）。
  - 新增配置 `context_*`（config.py）；`cleanup.py` 按 7 天清理落盘文件；新增单测 `tests/test_context_compactor.py`（30 项，含落盘 IO 失败静默降级用例）；前端 `npm run build` 通过。

- **2026-08-10** 新增 SQL 工具族（内置工具 34 → 37，方案源自 update/02 AutoSql 与 update/03 数据库语句转录，仅本地化「生成+校验+转换」，不连库不执行）：
  - `sql_translate`（function，`task_type=sql-translate`）：SQL 跨库方言转换——sqlglot AST 规则引擎优先（DWS↔MaxCompute Top50 函数映射 / TO_CHAR 格式串大小写 / `||`→CONCAT / INSERT OVERWRITE 修正 / 标识符转义），strict_mode=true 时未覆盖函数拒绝静默转换，输出 change_log + warnings + needs_manual_review；可选 LLM 精修（`llm_refine`，需为 `sql-translate` 路由绑定主模型，未配置静默降级）。
  - `sql_guard`（function，纯本地）：SQL 只读安全闸门——拦截 DML/DDL、禁 `SELECT *`、表名白名单比对、无 LIMIT 查询警告/拦截。
  - `nl2sql`（prompt，`task_type=nl2sql`）：自然语言生成 SQL，instructions 内嵌 12 条生成规则 + 严格 JSON 输出，生成后建议交由 `sql_guard` 校验。
  - 依赖新增 `sqlglot>=25`；新增单测 `tests/test_sql_translate.py`（16 项）+ `tests/test_sql_guard.py`（15 项），全量回归 **148 passed + 1 skipped**；backend/worker 镜像重建部署，容器内端到端验证通过。

- **2026-08-10** 新增 `html_report_gen` 工具（内置工具 33 → 34）：自包含 HTML 数据分析报告生成——深色主题设计系统（KPI 卡片 / 章节导航 / 卡片 / 数据表 / 洞察框），图表类型 bar / line / bar_line 双轴 / pie / hbar 横向条形（负值红）/ stack 堆叠，**内联 echarts.min.js（~1MB）离线可打开**；输入结构化报告 spec（title / kpis / sections），产物经 `export_file()` 进 exports 下载卡片；`echarts.min.js` 资源内置在 `src/tools/report_templates/`；新增单测 `tests/test_html_report_gen.py` 10 项，全量回归 108 passed；部署走查通过（工具层直调生成 1.03MB 报告 → 下载端点 200 → 结构检查全 OK），容器内 `agent_tools` 34 条、`html_report_gen` active。

- **2026-08-10** 新增数据分析工具集（内置工具 28 → 33）：`data_analysis` 方法论 Prompt（`task_type=data-analysis`，instructions 含方法选型表 / 统计口径 / 图表选择 / 交付规范）+ 4 个 scipy 统计函数（`stats_hypothesis_test` 假设检验 / `cohort_funnel_analysis` 留存-漏斗 / `anomaly_detect` 异常检测 / `time_series_breakdown` 时间序列分解，`module=src.tools.stats_analysis`，纯本地计算）；新增依赖 `scipy>=1.11`；Prompt 工具模型解析修复（`task_type` 路由未配置时回退默认 `chat` 路由，executor.py + `_model_resolver.py`）；新增单测 `tests/test_stats_analysis.py` 15 项（与 scipy 直算对比），全量回归 98 passed；对话级 E2E 走查通过（上传 csv → `document_parse` → `anomaly_detect` → `data_analysis` → `chart_generate`×4，3 个图表产物交付）。

- **2026-08-10** PPT 生成工具与 ppt-design-flow 本体移除：内置工具 34 → 28——删除 `pptx_generate` 与 5 个 PPT 流程配套本体专属工具（`pptx_design_doc` / `pptx_outline_gen` / `pptx_page_writer` / `pptx_result_handler` / `pptx_finalize`）；内置本体 4 → 3——删除 `ppt_design_flow.ttl`（保留 `contract_review` / `procurement_review` / `doc_pipeline`）；删除 `src/tools/pptx*.py`、`src/tools/pptx/` 与 `src/ontology/data/ppt_design_flow.ttl`，依赖移除 python-pptx / ruamel.yaml / latex2mathml；前端 types 删除 `'ppt'` 条目，数据库 `agent_tools` 删 6 条、`ontologies` 删 1 条；.pptx 上传 / 下载 / MIME 白名单与分拣规则保留（通用能力，用户仍可上传解析 pptx，仅不再生成 PPT）。

- **v3.2.0 增量优化（2026-08-10）** 工具事件配对协议 + SOLA's Computer 产物实时同步：

  1) **工具事件配对协议** — ReAct 路径 `tool_call` 按 id 去重只发一条、`tool_result` 携带 `tool_call_id`；FSM 路径 `tool_call` data 新增 `exec_id`（`{tool_id}:{step_id}`，剧本内唯一，同工具多步骤可区分），`tool_result` 的 `tool_call_id` 使用 `exec_id`；前端 `executionStore` 按 `tool_call_id`/`exec_id` 精确配对，工具卡片显示真实工具名且「执行中 → 已完成」状态正确结束。

  2) **气泡 tool_call 卡片状态化** — 有配对结果时显示绿色 ✓「已完成」，否则保持转圈。

  3) **SOLA's Computer 产物实时同步 + 面板收窄** — 产物 tab 监听 `generated_files` 签名，`tool_result` 到达即自动刷新，无需刷新浏览器；面板宽度 60% → 40%（min-width 380px 保留）。

  4) **批处理工具白名单修复** — `resolve_input` 新增 `settings.workspace_dir`，解压后可对 `workspace/{job_id}/inbox` 直接回读分拣/解析（此前报白名单错误）；新增单测。

- **v3.2.0（2026-08-09）** 文档中心彻底移除 + 批处理工具链上线：

  1) **文档中心删除** — 前端删除 5 个文档相关视图、`/documents` 路由、TopBar「文档中心」导航、`documentStore`/`taskStore` 与 `api/documents.ts`/`tasks.ts`；后端删除 `Folder`/`ParseResult`/`ExtractResult` 三模型（Alembic 迁移 `c9e1f2a3b4d5` drop 三表），`api/documents.py` 精简为仅保留 `/{id}/download` 与 `/{id}/preview`（Agent 附件链路依赖），旧 parse/extract Celery 任务删除；`/documents` `/parse` `/extract` `/tasks` 路由统一重定向到 `/agent`，主导航只剩「智能助手」。

  2) **6 个批处理通用工具** — 内置工具 28 → 34（29 通用 + 5 本体专属）：`archive_unpack`（压缩包解包）/ `file_sort_rename`（文件分拣重命名）/ `batch_parse`（批量解析）/ `batch_extract`（批量信息提取）/ `task_manage`（任务管理）/ `pipeline_finalize`（批处理汇总报告）。各自独立可用、可自由组合，以 `job_id` + `manifest.json` 在工作区传递中间产物；支持「双入口参数」（工作区/文件路径/上传文件）+ `wait` 参数（同步等待或异步秒回）；Celery 任务定义在 `workers/pipeline_tasks.py`，任务时限由 600s 放宽至 3600s。

  3) **第 4 个内置本体 `doc_pipeline.ttl`** — 12 步可选剧本（解压 → 分拣 → 批量解析 → 批量提取 → 汇总），一句话触发全自动批处理；FSM 心跳：批处理任务长时间执行时定期 yield 保活 SSE，避免前端 300s 静默中断；`planner` 参数模板新增 `{{var.key}}` 点路径取值。

  4) **SOLA's Computer 面板** — AgentView 右侧工作区（输入框上方 Monitor 按钮开关），4 个 Tab：文件（本会话附件）、执行（工具时间线 + 断点，原「清单」并入）、工作区（批处理中间产物文件树，自动关联 `job_id`）、产物（`generated_files` 聚合下载）。

  5) **其他** — 上传限制默认提至 2GB（`MAX_FILE_SIZE=2147483648`）；SearXNG healthcheck 改用 python urllib 修复 unhealthy；docker-compose 卷补齐 `workspace_data`/`agent_uploads_data`；新增 `api/workspace.py` 只读工作区浏览端点（`/{job_id}/tree`、`/{job_id}/file`，realpath 防穿越）。

- **2026-08-07** 修复「Agent 上传幽灵引用」：附件上传按文件 hash 去重时若命中历史记录但物理文件已丢失，复用旧 `file_path` 会导致工具报「文件不存在」——`_find_existing_agent_file` 增加物理文件存在校验，丢失时视为未上传并重新保存；同时收紧 `_extract_generated_files` 的路径识别（只接受「字符串整体即路径」，错误文本如「文件不存在: /data/...png」不再被误判为下载路径触发 notice）。新增根目录 `build-images.ps1` 一键构建脚本（封装 Docker Desktop 代理清空参数，见「镜像构建注意」）；`web_search` 移除硬编码 `engines=sogou,bing_news`，改由 SearXNG 动态使用全部启用引擎（bing/baidu/sogou 并发、失败自动跳过，实测 baidu 稳定出结果，详见 `docs/founction/Web Search 工具.md`）。

- **2026-08-03** 产物下载机制（平台级收敛）P0-P1-P2 优化：`_extract_generated_files` 升级为「顶层 `file_path`/`files`/`output_dir` 快速路径 + 深度≤3 递归扫描」+ 白名单校验（`exports_dir`/`agent_uploads_dir`），疑似产物无法下载时打 warning 日志并在工具结果卡片显示 notice 提示；`pdf_tools` `output_path` 越界自动回退默认路径；`qr_tool`/`text_diff`/`table_extract`/`doc_compress`/`mindmap_gen`/`pdf_convert` 统一 `settings.exports_dir`；`settings.data_dir` 启动绝对路径化 + 数据目录预创建；新增 `src/tools/_export.py#export_file()` 产物登记帮助函数；系统提示词新增规则 9（禁止编造/复述文件路径）；前端 tool_result 卡片新增 notice 提示。

- **2026-07-27** 内置 SearXNG 自托管搜索引擎：新增 searxng Docker 服务，配置搜狗+Bing 新闻引擎，零 API Key、零费用、数据不出内网。后端默认 WEB_SEARCH_PROVIDER=searxng，开箱即用。搜索结果上限 1-20 条，SearXNG 端限流 30 次/分钟。空结果时自动报告引擎状态。

- **2026-07-27** Docker 镜像 MCP 运行时补齐：容器内新增 Node.js v20 + npm + uv/uvx，支持 npx / node / uvx / python 四种 MCP Server 启动方式。apt 和 pip 改用阿里云/清华国内镜像源。

- **2026-07-27** 项目垃圾清理：删除旧 Node.js 后端 server/（16K 文件）、冗余虚拟环境（3K 文件）、临时文件，目录结构精简为 9 个顶层目录。


- **2026-07-25** PPT 设计生成流程（design.md 先行多步流程化）落地：新增第三个内置业务本体 `ppt_design_flow.ttl`（10 步——需求确认 → 主题选择（8 套预置主题+自定义）→ 设计文档 → 设计确认 → 内容大纲 → 大纲确认 → 页面编写 → PPTD 校验 → 审查修复 → 定稿转换），配套 5 个本体专属工具（`pptx_design_doc` / `pptx_outline_gen` / `pptx_page_writer` / `pptx_result_handler` / `pptx_finalize`，内置工具 23 → 28）；`pptx_generate` 新增 `package`（页面包 JSON）与 `check_only`（仅校验不转换）参数，`pptx_finalize` 按 ok/retry 分支选包并注入主题、文件名自动取演示标题；PPT 路由采用「演示文稿名词 + 创建动词」组合判定且优先于合同/采购映射；`_enrich_fsm_chunk` 为 FSM 工具结果补充 `generated_files`，流程产物在前端直接出现下载卡片；端到端实测 check_only 校验、ok/retry 分支、主题注入与中文名下载全部正常，回归测试 67 项全部通过，backend/worker 镜像已重建。

- **2026-07-24** `pptx_generate` 设计感升级（A+B 方案）：1) 新增 `theme` 参数与 8 套预置主题（`src/tools/pptx/themes.py`：ocean-depths 深海蓝 / forest-canopy 森林绿 / golden-hour 鎏金秋意 / modern-minimalist 现代极简 / tech-innovation 科技创新（深色） / desert-rose 沙漠玫瑰 / arctic-frost 极地冰霜 / sunset-boulevard 落日大道），指定后服务端以预置 theme YAML 整体覆盖主文件 theme 定义，从根上解决「背景大白色」；2) 工具 `description` 注入设计要求（禁纯白背景与 AI 典型配色、三色体系、封面 40-52px/页标题 26-32px/正文 18-22px 字号层级、内容页固定栅格、65-80% 信息密度、单行文本 wrap:false）与一个有设计感的封面示例，解决「文字没有设计感」；真实生成验证 check 0 错误 0 警告、主题色正确写入幻灯片，回归测试 52 项全部通过，backend/worker 镜像已重建。

- **2026-07-23** 移除「三重一大智能审计」内置本体与 6 个配套 `sanda_*` 工具（含分类路由关键词、TTL 文件、数据库记录），内置工具回到 17 个；工具作用域（`scope`/`bound_ontology`）机制与「按作用域筛选」管理功能保留，当前内置工具均为 `general`；`pptx_generate` 的 PPTD 精简规范引导、执行器参数校验修复、中文文件名下载修复不受影响；backend/worker 镜像已重建，回归测试 47 项全部通过。

- **2026-07-21** `pptx_generate` 三连修：1) 执行器参数校验把 LLM 显式传入的 `pages=None` 误判为类型错误——`_validate_params` 现在将非必填参数的 `None` 值视为未提供（此前任何可选参数传 null 都会误报「类型错误」）；2) `pptx_generate` 的 `description` 内置 PPTD 精简规范（主文件 `pages` 必须是 `pages/xxx.page` 字符串路径、页面内容经 `pages` 字典传入、元素/主题/坐标基础），修复模型不懂格式把页面内联进主文件导致 Checker 报 `pages[i] must be a string` 的问题，`examples` 与参数描述同步纠正；3) 生成文件下载 500——`/api/v2/exports/{path}` 改用 `FileResponse(filename=..., content_disposition_type=...)`，中文文件名按 RFC 5987 输出 `filename*=UTF-8''...`（此前把中文名直接写入 `Content-Disposition` 导致 latin-1 编码崩溃）；backend/worker 镜像已重建，回归测试 57 项全部通过。

- **2026-07-21** 工具作用域（`scope`）与本体创建工具复用：`agent_tools` 新增 `scope`（general 通用 / ontology 本体专属）与 `bound_ontology` 字段（迁移 `b3d9f2a17c54`），本体专属工具不参与自由对话匹配、不在「可用工具」弹窗展示，仅本体 FSM 调用；Agent 工具配置页新增作用域徽标、归属展示与筛选；「新建本体」对话框新增「复用工具」多选下拉（仅列通用工具），`POST /api/v2/admin/ontologies` 支持 `tool_ids`，生成 Prompt 注入选中工具定义与通用工具清单，引导 LLM 复用已注册工具而非编造工具名；backend/worker 镜像已重建。

- **2026-07-20** 智能助手 17 个内置工具全部可用并文档对齐：7 个 LLM/视觉函数工具 + 4 个内置 Prompt 工具（合同风险审查/中文去AI痕迹/SOP 流程文档/法律风险评估）+ 6 个本地函数工具（pdf_tools/image_enhance/pptx_generate/docx_generate/xlsx_generate/chart_generate，产物写入 exports 目录）；修复 pptx 转换器 `kimi_ppt_dsl.pyz` 因运行镜像缺少 ruamel.yaml/python-pptx/latex2mathml 导致的 ModuleNotFoundError（pyz 仅打包自身代码与字体，依赖由运行环境提供），重建 backend/worker 镜像后恢复。

- **2026-07-17** 智能助手附件上传体验修复：图片压缩进度条实时刷新，每个附件卡片展示「原始大小 → 压缩后大小」与「已就绪」状态；存在未就绪附件时回车（含 Ctrl+Enter）与发送按钮均拦截并提示「请等待所有文件处理完成后再发送」；`agentApi.upload` 通过 axios `onUploadProgress` 回报上传百分比。
- **2026-07-17** 智能助手生成可中断与附件跨轮次保留：生成期间发送按钮切换为红色停止按钮（VideoPause），点击调用 `agentStore.abort()` 中断当前 SSE（按会话维护 `AbortController`，切换会话不误杀其他在途流，300 秒无响应自动中断）；中断后已生成内容保留并追加「⏹ 生成已停止。」，可直接继续提问；`sendMessage` 结束后不再清空 `session.uploadedDocs`，`fileIds` 从上传文档与历史消息附件汇总去重，同一会话后续提问持续携带全部附件；后端系统提示词新增规则 7，工具执行结果通过独立折叠卡片展示，最终回复不复述工具原始输出。
- **2026-07-16** 本体论模块增强：查询分类支持可选 LLM 分类器（`LLM_CLASSIFIER_ENABLED`），低置信度或模型异常时自动降级到规则分类；`backend/src/ontology/metrics.py` 接入 Prometheus，`GET /metrics` 暴露 9 项 ontology Counter。
- **2026-07-16** 「本体管理」前端增强：流程步骤支持时间线/流程图切换；变更历史新增版本对比抽屉，可查看变更前后 TTL 文件内容。
- **2026-07-16** 并发稳定性：`tests/test_ontology_concurrency.py` 覆盖 session 锁、多 session FSM 恢复、engine 缓存高并发加载，容器内 ontology 回归测试 35 项全部通过。
- **2026-07-16** 自然语言生成本体：admin 可在「本体管理」页面输入业务描述，由大模型生成完整 Turtle 本体并自动保存，生成结果经 `OntologyEngine` 校验通过后才写入数据库；新增 `POST /api/v2/admin/ontologies` 与 `src/views/OntologyView.vue`「新建本体」对话框。
- **2026-07-16** 前端渲染与缓存修复：代码块固定最大高度 200px 并内部滚动；`Dockerfile.frontend-update` 清理旧 `dist` 并禁用 `index.html` 的 etag / if_modified_since，避免增量更新缓存。


- **智能助手 17 个内置工具对齐与镜像依赖修复（2026-07-20）**：README/docs/AGENTS.md 全面更新为 17 个内置工具口径（7 个 LLM/视觉函数工具 + 4 个内置 Prompt 工具 + 6 个本地函数工具）；修复 `pptx_generate` 崩溃——`kimi_ppt_dsl.pyz` 仅打包自身代码与字体，第三方依赖（ruamel.yaml/python-pptx/latex2mathml 等）由运行环境提供，运行镜像建于依赖加入增量 Dockerfile 之前导致 `ModuleNotFoundError: No module named 'ruamel'`，已通过 `backend/Dockerfile.update` 与 `Dockerfile.worker-update` 重建镜像并端到端验证 PPTX 生成成功

- **智能助手附件上传与生成中断体验修复（2026-07-17）**：附件卡片实时展示压缩/上传进度、「原始大小 → 压缩后大小」与「已就绪」状态（`PendingFile` 以 `reactive()` 创建后再加入 `pendingFiles` 数组，保证 Vue 响应式）；全部附件就绪前回车（含 Ctrl+Enter）与发送按钮均拦截并提示。生成期间发送按钮切换为红色停止按钮（VideoPause），`agentStore.abort()` 中断当前 SSE 流；agent-store 按会话维护 `AbortController`（`abortControllers` Map），切换会话不误杀其他在途流，300 秒无响应自动中断并提示模型可能正在加载；中断后已生成内容保留并追加「⏹ 生成已停止。」assistant 消息持久化，可直接继续提问，完整对话历史随新消息一并发给后端。附件上下文跨轮次保留：`sendMessage` 结束后不再清空 `session.uploadedDocs`，`fileIds` 从上传文档与历史消息 `attachments` 汇总去重后提交 `/api/v2/agent/chat`，消息附件持久化在 `agent_sessions.messages` 中，刷新页面后可恢复，仅清空/新建会话时清除。后端 `BASE_SYSTEM_PROMPT` 新增规则 7：工具执行结果通过独立折叠卡片展示，最终回复不复述工具原始输出，只基于结果分析、总结或回答
- **LLM 分类器 + Prometheus + 本体前端增强 + 并发压测落地**：复杂查询路由升级为 LLM 分类器（`LLM_CLASSIFIER_ENABLED` 开关），失败/低置信度自动降级到规则分类；本体监控指标接入 `prometheus-client`，新增 `/metrics` 端点；「本体管理」页面支持流程图视图与变更前后版本对比；新增 `tests/test_ontology_concurrency.py` 验证 session 锁、多 session 并发恢复、缓存高并发加载。容器内 ontology 回归测试 35 项全部通过，backend/worker/frontend 镜像已重建
- **本体论驱动 Agent 与本体管理落地**：新增 `backend/src/ontology/` 模块，内置合同审查（`contract_review.ttl`）与采购审查（`procurement_review.ttl`）两类业务本体；复杂查询经分类器自动路由到对应本体，按 `ReviewProcess → ReviewStep` 生成计划并流式执行；FSM 支持 `user_input` 步骤暂停、状态持久化与断点续传。新增本体维护智能体：admin 在「本体管理」页面通过自然语言指令生成变更提案，系统计算 diff、验证一致性、备份并应用，支持版本回退。引入 `metrics.py`/`retry.py`/`concurrency.py` 提升生产级稳定性，新增 `/api/v2/admin/ontology-metrics` 监控端点。回归测试扩展至 18 项全部通过，Docker 增量镜像已重建并验证
- **Docker 镜像重建与 MCP 真实环境验证**：重新构建 `sola-backend:latest`、`sola-worker:latest`、`sola-frontend:latest` 镜像并重启容器，所有服务 healthy，Alembic 已升级到 `97f445866cd2`；在容器内运行真实 stdio/sse MCP Server，验证发现工具、导入 AgentTool、工具执行、删除 Server 同步停用关联工具全链路正常；`backend/requirements.txt` 新增 `mcp>=1.0.0`，`backend/src/mcp_client/client.py` 补充超时控制所需的 `asyncio` 导入
- **MCP 运行时发现与执行正式接入**：后端引入官方 `mcp` Python SDK，新增 `backend/src/mcp_client/` 模块，支持 stdio/sse transport；`POST /api/v2/admin/mcp-servers/{id}/discover` 真实连接 MCP Server 并自动将发现的工具导入 `agent_tools`；执行时通过 MCP SDK 调用外部工具。前端新增 `McpServersView.vue`、`src/api/mcp.ts`、`/admin/mcp-servers` 路由与 TopBar「MCP Server 管理」入口，`ToolForm.vue` 支持展示 MCP 工具
- **全局 UI 设计系统落地**：按根目录 `DESIGN.md` 完成全局样式 token、TopBar（S 徽章 + "SOLA 多模态本地AI助手"）、AppLayout、AgentView、DocumentsLayout 改造；AgentView 侧边栏恢复简洁白色背景，历史会话标题字号 10px，创建新聊天按钮使用 SVG 图片；消息气泡、深度思考面板、工具卡片等组件按新设计系统校准
- **思考与正文分离**：`AgentView.vue` 解析 `<think>` / `</think>` 标签，将思考内容收入可折叠面板，正文保留标签外内容
- **工具消息渲染优化**：`tool_call` / `tool_result` 仅渲染折叠卡片，不再重复渲染正文
- **convert_results 表清理完成**：通过 Alembic 迁移 `97f445866cd2_drop_convert_results_table.py` 删除已废弃的 `convert_results` 表；前端 `TaskView.vue`、`documents.ts`、`tasks.ts` 中残留的 `convert` 任务类型与接口同步清理
- **新增 Agent 工具配置说明**：`docs/Agent工具配置说明.md` 正式上线，详细说明 Skill / Function / API / MCP / Function Calling 的设计理念、配置字段、分步教程与真实案例
- **Agent 工具管理 Skill 化改造**：借鉴 Claude Code 分层思想，Agent 工具新增 `when_to_use`、`examples`、`variables`、`icon`、`color`、`usage_count` 等 Skill 化字段；内置工具全部补充元数据；新增工具模板库（合同审查、简历提取、会议纪要、邮件、日报、摘要、表格转 JSON）、NL2Tool 自然语言创建、克隆、导入导出、JSON Schema 可视化编辑器、调用沙盒与语义匹配测试；执行器增加输入校验、变量插值、SSRF 防护与使用统计。
- **Agent 工具 `task_type` 与模型路由配置联动**：Agent 工具新增 `task_type` 字段，创建/更新工具时可开启「自动创建路由」，自动在模型路由配置中生成对应任务类型空记录；Prompt 型工具执行时按 `tool.task_type` 自动选择模型，优先级为 `model_override` → `task_type` → `runtime_config.task_type` → `chat`。
- **Agent 多文件深度处理**：系统 prompt 要求对上传文件执行「重点阅读 → 思考 → 采纳 → 总结输出」，涉及数据/表格/条款时优先引用原文。
- **新增网页搜索工具**：内置 `web_search` Agent 工具，支持 Tavily / SearXNG，需在 `.env` 配置 `WEB_SEARCH_API_KEY`。
- **对话文件弹窗预览**：Agent 消息气泡中已发送的图片/文件点击后打开 `DocumentPreviewDialog`，支持图片/PDF/文本/DOCX/XLSX。
- **Excel/Word Markdown 解析**：`.xlsx/.xls` 使用 `pandas + tabulate`、`.docx` 使用 `mammoth` 优先转换为 Markdown，保留表格与文档结构。
- **电力审计图纸造价模块已移除**：包括前后端代码、数据库模型、Milvus 基础设施及相关依赖，简化部署。
- **Docker 网络与服务间调用**：`docker-compose.yml` 新增 `Sola_network`，后端/Worker/数据库/缓存均通过服务名访问；前端 WebSocket 默认使用 `window.location.origin`，生产环境 Nginx 同时代理 `/api/` 与 `/socket.io/` 到后端。
- **生产部署配置外置**：`SECRET_KEY`、`API_KEY_ENCRYPTION_KEY`、`CORS_ORIGIN`、数据库密码、端口等均可通过根目录 `.env` 配置；`CORS_ORIGIN` 支持逗号分隔多来源。
- **前端生产构建缓存优化**：`Dockerfile` 中 nginx 配置为 `index.html` 添加 `no-store` 等禁用缓存响应头，避免发版后浏览器仍加载旧入口；JS/CSS 资源因文件名含内容哈希可安全长期缓存。
- **Agent 多文件上传增强**：`AgentView.vue` 支持单次多选最多 10 个文件；后端系统提示词强化，要求 Agent 逐一处理所有上传文件并精准引用原文。
- **Agent 会话隔离**：会话按用户隔离，`agent-store` 移除 localStorage 持久化，登录/切换用户时自动重置。
- **admin 前台用户管理**：用户管理入口独立到 `/admin/users`，从右上角用户头像下拉进入；admin 可创建/编辑/重置密码/启用/停用/删除用户。
- **admin 全量数据看板**：在右上角用户头像下拉「数据看板」中查看跨用户统计与文档/任务/Agent 会话明细，接口强制 admin 权限。
- **动态工具加载与工具级模型覆盖**：Agent 工具从 `agent_tools` 表动态加载，支持 Prompt/Function/API/Workflow 四种实现类型；内置 6 个工具兜底，工具可单独配置 `model_override` 覆盖全局路由。
- **设置入口重构**：原「系统设置」改为「模型配置」；新增「Agent 工具配置」入口；用户管理独立为 `/admin/users` 页面。
- **服务端默认模型同步**：`GET /api/v2/system/config` 返回 `defaultChatModel`，前端加载、登录、进入设置时自动同步，避免普通用户因本地过期模型配置无回复。
- **Agent 模型兜底**：请求模型无效或缺失时自动回退到 `chat` 路由或第一个可用模型。
- **Docker 默认多用户**：`docker-compose.yml` 默认 `SINGLE_USER_MODE=false`。

## 安全部署注意事项

交付到内网/生产环境前，请务必修改以下默认配置：

1. **设置强 SECRET_KEY**
   - 当前 `backend/src/config.py` 使用默认弱密钥 `dev-secret-key-change-in-production`
   - 启动时若仍为默认密钥，后端会输出 `CRITICAL` 告警
   - 请复制 `.env.example` 为 `.env` 并设置随机强密钥：
     ```bash
     SECRET_KEY=your-random-secret-key
     ```

2. **关闭 SINGLE_USER_MODE**
   - 当前 `docker-compose.yml` 已默认 `SINGLE_USER_MODE=false`，启用 JWT 认证
   - 若个人本地使用无需登录，可改为 `true`：
     ```yaml
     SINGLE_USER_MODE=true
     ```

3. **固定 API_KEY_ENCRYPTION_KEY**
   - 模型 API Key 使用 Fernet 对称加密存储
   - 建议在根目录 `.env` 中固定密钥，避免容器重建后已保存的 API Key 无法解密

4. **配置 CORS_ORIGIN**
   - 部署给其他电脑使用时，必须将 `CORS_ORIGIN` 改为前端实际访问地址，例如：
     ```bash
     CORS_ORIGIN=http://192.168.1.100:6577
     ```
   - 多个来源用逗号分隔；测试环境可设为 `*`，生产环境不建议

---

## 开发文档

| 文档 | 内容 |
|---|---|
| `AGENTS.md` | AI 编码助手指南（架构决策、编码规范与关键实现细节） |
| `DESIGN.md` | 全局设计系统（样式 token、色彩、排版与组件规范） |

> 产品需求、架构设计、接口规范、配置教程等内部文档未随公开版本发布。

---

## 许可证

本项目采用自定义授权协议：**个人使用免费；团队使用人数超过 5 人须联系作者取得书面授权**。完整条款见仓库根目录 `LICENSE` 文件。
