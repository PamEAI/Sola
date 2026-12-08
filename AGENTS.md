# AGENTS.md — SoLa 智能文档助手 v3.2.0

> 本文件面向 AI 编码助手，描述项目背景、架构决策、编码规范与关键实现细节。
>
> **v3.2.0（2026-08-09）**：文档中心已整体移除，批处理能力工具化（6 个批处理通用工具
> + doc-pipeline 可选剧本）；新增 SOLA's Computer 右侧工作区面板。详见 §5.10 / §5.27 / §5.28。
>
> **2026-08-10 增量优化**：SSE tool_call/tool_result 配对协议（ReAct 去重 + `tool_result.tool_call_id`、FSM `exec_id`）、气泡工具卡片按配对结果状态化；SOLA's Computer 面板宽度 60%→40%；批处理工具 `resolve_input` 白名单加入 workspace（工具可回读中间区分拣）。
>
> **2026-08-10 新增**：数据分析工具集（内置工具 28→33）——`data_analysis` 方法论 Prompt + 4 个 scipy 统计函数（`src/tools/stats_analysis.py`）；Prompt 工具 `task_type` 路由未配置时回退默认 `chat` 路由。
>
> **2026-08-10 新增**：SQL 工具族（内置工具 34→37，方案源自 update/02 AutoSql 与 update/03 数据库语句转录，仅本地化"生成+校验+转换"，不连库不执行）——`sql_translate` SQL 跨库方言转换（sqlglot AST 规则引擎 + 可选 LLM 精修，DWS↔MaxCompute Top50 函数映射/格式串/`||`→CONCAT/INSERT OVERWRITE，strict_mode 拒绝静默转换，`task_type=sql-translate`）、`sql_guard` SQL 只读安全闸门（禁 DML/DDL、禁 SELECT *、表白名单、LIMIT 建议，纯本地）、`nl2sql` 自然语言生成 SQL（prompt 型，12 条生成规则 + 严格 JSON 输出，`task_type=nl2sql`）；新增依赖 `sqlglot`（pyproject + requirements + Dockerfile 三处同步）。
>
> **2026-08-10 增量修复**：① Agent 工具**会话粘性加载**——追问（如"再改一下"）不含关键词时本轮动态工具为空，但模型会按 checkpoint 历史中的 tool_call 再次调用上轮工具，报 "not a valid tool"；修复为 `build_agent_graph` 新增 `session_id` 参数，从 checkpoint 历史消息收集已调用工具名，经 `loader.load_tools_by_ids`（仅 active + scope=general，上限 10 个）并入本轮 tools。② 产物 tab **落库竞态**——tool_result push 触发 watch 时 `saveSession` 的 PUT 尚未落库，GET artifacts 读到旧数据且不重试（需手动刷新）；修复为本地聚合 `generated_files` 优先展示 + 与后端对账、缺失时延迟 600ms 重试一次。③ `html_report_gen` 报告暗/浅双主题（页面内置切换按钮，见 §5.10）。
>
> **2026-08-10 移除**：移除 PPT 生成工具与 ppt-design-flow 本体（内置工具 34→28、本体 4→3）。
>
> **2026-08 新增：上下文管理（三阶段，借鉴 Claude Code 上下文机制，方案见 `docs/上下文管理改造方案.md`）**：
> ① **大工具结果分级落盘**（`src/context/large_result.py#maybe_externalize_result`）——tool_result 单文本字段 > `context_large_result_threshold`(8K 字符) 或整体 JSON > `context_large_json_threshold`(16K) 时，完整内容写入 `exports/_context/{session_id}/`（复用 `/api/v2/exports` 下载端点），`data` 中替换为 `{__external_ref__, preview}`，SSE 事件携带 `preview_only` + `external_ref`；ReAct 路径（`api/agent.py` tool 分支）与 FSM 路径（`_enrich_fsm_chunk`）共用；前端 tool_result 卡片展示 preview + 「下载完整结果」。
> ② **自动摘要压缩（Auto Compact）**（`src/context/compactor.py`）——`agent_chat` 流式路径在分类/本体之后按 `estimate_messages_tokens` 估算，超阈值（`effectiveWindow = 模型窗口 - context_compact_output_reserve`，触发阈值 = effective - `context_compact_buffer`；模型窗口映射见 `src/context/tokens.py`）时调用 `summarize` 任务路由（未配置回退 chat）生成 9 章节结构化摘要（`<analysis>` 草稿区剥离、`<summary>` 保留），构造「摘要消息 + 最近 `context_keep_recent_rounds`(3) 轮原文」，SSE 先发 `compaction` 事件（前端替换消息历史为 compact_boundary + 摘要 + 保留轮），并 `checkpointer.adelete_thread(session_id)` 重建 checkpoint 线程；**熔断**：连续失败 `context_compact_max_failures`(3) 次后本会话暂停自动压缩（失败不阻塞对话）。
> ③ **预算预警 + 手动压缩**——`calculate_warning_state` 分档（ok/warning/critical），SSE `context_warning` 事件 → 前端 `AgentView` 警告条 + 「压缩对话」按钮；`POST /api/v2/agent/compact` 手动压缩 API（从 agent_sessions 加载消息 → 摘要 → 重建线程）。前端 `agent-store`：`compactConversation` / `applyCompaction`（手动与自动共用）/ `microCompactIfStale`（闲置 > `context_micro_gap_minutes`(60) 分钟时清理旧工具结果大内容，保留最近 1 个）。新增配置见 `config.py` `context_*` 段；`cleanup.py` 按 `context_external_retention_days`(7) 清理落盘文件；新增单测 `tests/test_context_compactor.py`（30 项，含落盘失败静默降级用例）。
>
> **2026-08-14 验收修复**：① `event_stream` 闭包内对 `messages` 的重新赋值（自动压缩分支 `stream_messages, _ = _convert_raw_messages(...)`）使其成为局部变量，未触发压缩时访问外层 `messages` 抛 `UnboundLocalError`（SSE 500「cannot access local variable 'messages'」）。修复：`event_stream` 开头显式绑定 `stream_messages = messages` / `stream_query = query`，全函数改用局部绑定。容器内端到端验证：正常对话（content+final）、`context_warning` 预警、`compaction` 自动压缩（178K 字符触发）均正常。② 大工具结果落盘**IO 失败静默降级**（`large_result.py#maybe_externalize_result` 内部 `_try_externalize` try/except 包裹 `_write_external`，OSError 时返回原数据 + None，绝不替换内容/抛异常）——否则落盘失败会中断整个 SSE tool_result 链路（整轮对话报错）；新增单测 `test_externalize_failure_degrades_gracefully`，上下文管理单测 30 项。
>
> **2026-08-18 批处理管线修复**：doc-pipeline 实测 12 个 .md 全部「文件不存在」故障，双根因：① **sort 后 rel_path 未同步**——`file_sort_rename` 移动文件到 `sorted/{category}/` 后只写 `sorted_path`，`rel_path` 仍是 `inbox/...`，而 `batch_parse`/`batch_extract` 按 `root/rel_path` 找文件 → 文件已被移走 → 全部失败。修复：移动时同步 `rel_path=item["new"]`；`_workspace.py` 新增 `resolve_file_path(root, entry)`（优先 `rel_path`，不存在回退 `sorted_path`），`pipeline_tasks.py` 两处改用它（兼容历史坏 manifest，已失败 job 可直接 retry 恢复，无需重传）。② **zip 内 GBK 文件名乱码**——中文 Windows 压缩的 zip 文件名是 GBK 且无 UTF-8 flag，Python zipfile 按 cp437 解码成 `Agent工具配置说明.md → Agent╣ñ╛▀┼Σ╓├╦╡├≈.md`；修复：`archive_unpack.py#_decode_zip_filename`（flag 0x800 原样返回；否则 `name.encode("cp437").decode("gbk")` 还原，失败原样返回）应用于 zip 解包，tar 用 `_fix_surrogate_name` 处理 surrogateescape 残留。新增单测：GBK zip 解码（手工构造无 UTF-8 flag 的 zip 二进制，因 `zipfile.writestr` 写非 ASCII 名时强制置 UTF-8 flag 无法模拟）、UTF-8 zip 不被误改、resolve_file_path 回退×3、sort 后 rel_path 同步断言；容器回归 34 项通过（含 7z 测试 py7zr 1.1.3 API 兼容修复）。已重建 backend/worker 镜像部署，故障 job 端到端 retry 验证 12/12 成功。
>
> **2026-08-18 工具描述预算控制（防提示词膨胀，借鉴 Claude Code SkillTool）**：背景——`graphs/agent.py#build_agent_graph` 每轮把**匹配到的 Prompt 型工具完整 instructions 全量拼接进 system prompt**（`loader.py#inject_prompt_instructions`），工具多/指令长时膨胀显著（实测 6 个 Prompt 工具 = 6224 字符 ≈ 5939 token，其中 data_analysis 指令 1584 字、nl2sql 1222 字）。修复：按 Claude Code `SkillTool/prompt.ts` 的预算机制（`SKILL_BUDGET_CONTEXT_PERCENT=0.01`、`CHARS_PER_TOKEN=4`、`MAX_LISTING_DESC_CHARS=250`、三级降级）改造——**system prompt 只放「发现性描述」（name + description + when_to_use，单条硬上限 `context_tool_desc_max_chars`(250)），完整 instructions 由 executor 在工具调用时注入（`_execute_prompt_tool` 的 SystemMessage，本就存在，无损）**。预算 = 窗口 token × `context_tool_desc_chars_per_token`(4) × `context_tool_desc_budget_percent`(0.01)，下限 `context_tool_desc_budget_floor`(1000)；`build_agent_graph` 用解析后实际模型名经 `tokens.py#get_context_window` 取窗口传入。三级策略：全量 ≤ 预算 → 全注入；超预算 → 扣掉工具名固定开销后均分截断描述（不低于 `context_tool_desc_min_length`(20)）；再不够 → 只留 `【工具：名】`（保可发现性）。实测缩减 **82.9% token**（5939 → 1018）。新增单测 `tests/test_tool_desc_budget.py`（12 项：预算计算/floor/默认窗口、单条硬上限、三级降级、非 Prompt 不注入）；`test_agent_sticky_tools.py` monkeypatch 签名同步加 `context_window_tokens` 参数。已重建 backend/worker 镜像部署，容器回归 52 项通过。config 新增 `context_tool_desc_*` 5 项（见 §5.10 注入说明）。
>
> **2026-08-18 压缩历史归档（方案 B：折叠展示 + 后台可回看）**：用户反馈手动压缩后完成消息显示在最上方（`applyCompaction` 把 leadingMsg 放在消息数组首位）。修复：① 完成消息移到**最末**（对话底部），新增 `is_compact_done` 标记并从 `conversation` 发送过滤排除（不再作为历史发给 LLM）；`kept` 切片排除 isCompacting/is_compact_done 防重复。② **压缩前原始消息落盘归档**——`compactor.py` 新增 `archive_pre_compact_messages()`（写 `exports/_context/{session_id}/pre_compact_messages.json`，{role,content} 口径、覆盖写保留最近一次压缩前历史、IO 失败静默）+ `load_archived_messages()`；手动压缩（`api/agent.py#compact_agent_session`）与自动压缩（event_stream）成功后均归档。③ 新增 `GET /api/v2/agent/sessions/{session_id}/compacted-history` 端点（鉴权 + 会话归属校验，返回 {archived:{archived_at, compacted_count, messages}} 或空）。④ 前端：`AgentMessage` 加 `archived_count` + 新类型 `archived_boundary`；`applyCompaction` 在边界条后插入折叠条（「📁 已折叠 N 条历史消息，点击展开查看」）；`AgentView.vue` 渲染窄条（点击展开拉取端点渲染原始消息、再点收起、切换会话自动收起），头像/AI 头部排除 archived_boundary；发送与后端再压缩均排除该类型。新增单测 `TestPreCompactArchive`（4 项：落盘读回往返、缺失返回 None、覆盖写、IO 失败降级）。前端构建 + backend/worker/frontend 镜像重建部署；容器回归 86 项通过。
>
> **2026-08-18 完成消息位置修复**：`applyCompaction` 消息顺序改为 `[boundary, archivedBoundary, summaryMsg, ...kept, leadingMsg]`——完成消息（✅ 已压缩对话…）位于对话最底部，边界条 + 折叠条 + 摘要 + 保留消息在其上方；`is_compact_done` 标记使完成消息不进入 `conversation`（前端发送）与后端再次压缩的 `raw_messages`（`compact_agent_session` 过滤排除 compact_boundary/archived_boundary）。
>
> **2026-08-18 自动压缩增强（百分比阈值 + Blocking 硬停 + 移除手动按钮，借鉴 Claude Code autoCompact.ts/query.ts）**：用户要求「会话 token 达到上下文一定比例后先压缩再干活、不要前端手动按钮」。改造：① **百分比阈值覆盖**——`config.py` 新增 `context_compact_percent: Optional[float] = None`（默认 None 保持现状 effective−13K≈77%；设 80 → `get_auto_compact_threshold` = `effective×80%`，且 clamp 不超过默认阈值，对齐 Claude Code `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` 语义）。② **Blocking 硬停**——`tokens.py` 新增 `get_blocking_limit(model)` = `effective − context_blocking_buffer`(3K，Claude Code `MANUAL_COMPACT_BUFFER_TOKENS`)；`api/agent.py` event_stream 在自动压缩之后检查：压缩成功则按 `token_after` 回落、继续干活；**压缩失败/未触发且估算 ≥ blocking → yield error「上下文已满…」+ final 并 return（完全阻止干活，防 prompt_too_long）**——Claude Code `query.ts:637` `isAtBlockingLimit` 同款闸门。③ **移除前端压缩按钮**——`AgentView.vue` 删除 header Filter 按钮（原触发 `compactConversation`）与 contextWarning 预警条的「压缩对话」按钮 + `Filter` 图标 import；手动压缩 API（`POST /compact`）保留（无 UI 入口）。自动压缩仍由 event_stream 逻辑判断（token 估算 ≥ 阈值），用户无感自动「先压缩后干活」。新增单测：percent 80 覆盖/99 clamp/None 默认、blocking < effective 且 > 自动阈值、`should_auto_compact` 百分比触发边界。容器回归 91 项通过（原 86 + 5）。
>
> **2026-08-18 批处理工具本体化 + 工具超时卸载**：① **5 个核心批处理工具改 doc-pipeline 本体专属**——`builtins.py` 中 `archive_unpack`/`file_sort_rename`/`batch_parse`/`batch_extract`/`pipeline_finalize` 的 `scope` 由 `general` 改为 `ontology` + `bound_ontology=doc-pipeline`（启动 `main.py` upsert 自动同步 DB，容器验证 DB 已更新）；效果：matcher 自由对话匹配、`/api/v2/agent/tools` 弹窗、`loader.load_tools_by_ids` 粘性加载三层均已排除 ontology 工具，只有 doc-pipeline 本体剧本（FSM 按 `tool_id` 经 `get_tool` 直接调用，不受 scope 影响）能按步骤调用；`task_manage` 保留 `general`（通用任务进度查询）。② **工具调用超时卸载**（借鉴 Claude Code 工具不可用降级）——`config.py` 新增 `agent_tool_timeout`(60s，单次工具调用超时) + `agent_tool_timeout_unload`(True，超时后从上下文卸载)；新模块 `src/agent_tools/tool_timeout.py`（per-session 超时黑名单 `{session_id: {tool_id: ts}}`，TTL 5 分钟，`record_tool_timeout`/`timed_out_tools`/`reset_session_timeouts`，线程安全）；`loader.py#_build_tool(tool, session_id=None)` 的 `_invoke` 用 `asyncio.wait_for(execute_tool, timeout=agent_tool_timeout)` 包裹，超时 → 记黑名单 + 返回 `{"error": "工具 X 调用超时（>60s），已从本会话可用工具中卸载，请改用其他方式…"}`；`graphs/agent.py#build_agent_graph` 组装 tools 时用 `timed_out_tools(session_id)` 过滤（动态 + 内置 TOOLS 都过滤），`load_matched_tools`/`load_tools_by_ids` 加 `session_id` 透传。新增单测 `tests/test_tool_timeout.py`（7 项：黑名单记录/查询/TTL 过期/重置/空 session 安全、`_invoke` 超时记录+卸载引导、unload=False 不记录、build_agent_graph 过滤超时工具、批处理工具 scope=ontology 断言）；`test_agent_tools_scope.py` 同步改为 32 通用 + 5 本体；`test_agent_sticky_tools.py` fake 签名加 `session_id`。容器回归 110 项通过（原 91 + 19）。
>
> **2026-08-19 中断恢复孤儿 tool_call 修复**：用户实测「主动停止生成后重新发送 → 直接无回复结束」，SSE 只出 error+final。根因：停止生成时若恰好中断在「assistant 已发出 tool_call、ToolMessage 尚未写入 checkpoint」之间，checkpoint 残留孤儿 AIMessage（带 tool_calls 无对应 ToolMessage）；重新发送时前端全量发纯文本历史，LangGraph 校验合并后消息报「Found AIMessages with tool_calls that do not have a corresponding ToolMessage」→ astream 抛错 → error+final。修复：`api/agent.py` 新增 `_repair_orphan_tool_calls(checkpointer, session_id)`——astream 前 `checkpointer.aget` 读 checkpoint，收集所有已发 tool_call id 与已配对 ToolMessage 的 `tool_call_id`，存在 `call_ids - result_ids` 非空（孤儿）时 `adelete_thread(session_id)` 删除线程重建（前端每轮全量发送历史，重建无损，与自动压缩 adelete_thread 语义一致）；aget 异常/无 checkpoint/无 tool_call 均静默跳过。新增单测 `tests/test_repair_orphan_tool_calls.py`（6 项：孤儿触发删除、配对保留、无 tool_call 保留、无 checkpoint 保留、None checkpointer 安全、aget 失败忽略）。容器回归 116 项通过（原 110 + 6）。
>
> **2026-08-29 移除默认模型种子数据（源码移交改造）**：`src/db/seed.py#seed_defaults` 改为 no-op——全新部署不再预置任何大模型配置（SystemConfig 的 `ollama_host`/`default_chat_model`、`available_models` 模型池、`model_route_configs` 任务路由均不自动写入，同时移除路由强制同步与退役模型清理），首次部署后必须由管理员在「模型配置」页面手动添加模型、填 API Key、配路由。既有已配置环境不受影响（不再写入/修改/删除任何模型数据）。模型路由未配置时的回退链不变（task_type → chat → 首个可用模型），零模型时 Agent 按「无可用模型」报错属预期。

---

## 1. 项目概述

SoLa 是一款**完全本地化部署**的智能文档助手，基于 OpenAI 兼容协议接入多模态大模型，支持任意 OpenAI-compatible 端点。所有数据本地存储和处理，零云端依赖。

**新增：多用户系统**
- JWT (HS256) 认证 + bcrypt 密码哈希
- 用户角色：`admin` / `user`
- 数据隔离：Document / Folder / Task / AgentSession 均绑定 `user_id`
- 首个注册用户自动成为 `admin`
- `SINGLE_USER_MODE=true` 环境变量可跳过全部认证（兼容个人使用）

核心设计理念：
- **纯 OpenAI 兼容方案**：所有 AI 能力（对话、OCR、文档解析、代码生成、图片理解、sql生成校验、HTML汇报页面、需求交互设计、文件批处理）均通过 `openai` SDK 调用用户配置的 OpenAI-compatible 端点，不绑定任何特定模型供应商
- **零内置模型服务**：Docker Compose 不内置 Ollama 或其他模型服务，用户按需配置本地或云端端点
- **流式响应优先**：Agent 智能助手默认直接流式传输，每个 token 实时推送到前端
- **模型自动路由**：根据任务类型自动路由到用户配置的主/备模型；Agent 工具可携带自身 `task_type`，创建时自动同步到模型路由配置
- **LangGraph 编排**：后端使用 LangGraph `create_react_agent` 实现原生工具调用
- **性能优化**：Redis 缓存 + DB 复合索引 + selectinload N+1 修复 + 模型预热池
- **审计追踪**：全量 HTTP 请求记录到 `OperationLog`

---

## 2. 技术栈

### 2.1 前端

| 技术 | 版本 | 用途 |
|---|---|---|
| Vue 3 | ^3.4.21 | 渐进式 UI 框架 |
| Vite | ^6.0.0 | 构建工具 |
| TypeScript | ~5.9.3 | 类型安全 |
| Element Plus | ^2.5.6 | UI 组件库 |
| Pinia | ^2.1.7 | 状态管理（持久化到 localStorage） |
| Vue Router | ^4.3.0 | 路由管理 |
| Tailwind CSS | ^3.4.19 | 原子化 CSS |
| md-editor-v3 | ^4.21.3 | Markdown 精美渲染（代码高亮、KaTeX 公式、Mermaid、目录导航） |
| katex | ^0.16.47 | 数学公式渲染 |

### 2.2 后端（Python + LangGraph）

| 技术 | 版本 | 用途 |
|---|---|---|
| Python | ≥3.11 | 运行时 |
| FastAPI | ^0.115 | Web 框架 |
| LangGraph | >=0.4 | Agent 图编排 |
| LangChain | >=0.3 | LLM 交互框架 |
| SQLAlchemy | ^2.0 | ORM |
| Celery | ^5.4 | 异步任务队列 |
| Socket.IO (python) | ^5.12 | WebSocket 实时通信 |
| Pydantic | ^2.10 | 数据校验 + Settings |
| uvicorn | ^0.34 | ASGI 服务器 |
| PyJWT (python-jose) | ^3.3 | JWT 编解码 |
| bcrypt | >=4.0 | 密码哈希（原生 API，不依赖 passlib） |
| redis | ^5.0 | 缓存 + Celery Broker |

### 2.3 基础设施

| 服务 | 端口 | 部署方式 |
|---|---|---|
| PostgreSQL | 5433 | Docker |
| Redis | 6380 | Docker |
| SearXNG | 8081 | Docker |
| 后端服务 | 9553 | Docker |
| Worker (Celery) | — | Docker，与 backend 共享镜像（sola-worker:latest） |
| 前端静态服务 | 6577 | Docker (Nginx)

---

## 3. 目录结构

```
SOLA/
├── src/                          # 前端源码
│   ├── api/                      # API 客户端（axios + 拦截器）
│   │   ├── admin.ts              # Admin 数据看板 API
│   │   ├── mcp.ts                # MCP Server 管理 API
│   │   └── client.ts             # Bearer Token 自动附加 + 401 跳转
│   ├── assets/styles/            # 全局 CSS + Tailwind
│   ├── components/               # Vue 组件
│   │   ├── layout/               # 布局组件（AppLayout, TopBar）
│   │   ├── common/               # 通用组件（MarkdownRenderer, DocumentPreviewDialog）
│   │   └── agent-panel/          # SOLA's Computer 右侧工作区面板（AgentPanel.vue，v3.2.0）
│   ├── composables/              # Vue Composables
│   │   └── useWebSocket.ts       # Socket.IO 任务进度订阅
│   ├── directives/               # Vue 自定义指令
│   │   └── permission.ts         # v-permission 权限指令
│   ├── stores/                   # Pinia Store
│   │   ├── auth.ts               # 认证状态（token, user, isLoggedIn, isAdmin）
│   │   ├── agent.ts              # Agent 会话与 SSE 流式状态（含面板开关/断点/高亮联动）
│   │   ├── executionStore.ts     # SOLA's Computer 执行区（工具调用历史栈，v3.2.0）
│   │   ├── settings.ts           # 主题与 LLM 服务缓存
│   │   └── systemStore.ts        # 系统状态探测
│   ├── views/                    # 页面视图
│   │   ├── AdminDashboardView.vue # Admin 全量数据看板
│   │   ├── AgentView.vue         # 智能助手（双栏：对话区 + SOLA's Computer 面板）
│   │   ├── SettingsView.vue      # 模型配置（admin）
│   │   ├── UserManagementView.vue # 用户管理（admin）
│   │   ├── AgentToolsView.vue    # Agent 工具配置（admin）
│   │   ├── McpServersView.vue    # MCP Server 管理（admin）
│   │   ├── LoginView.vue         # 登录页
│   │   └── RegisterView.vue      # 注册页
│   ├── router/                   # 路由配置（requiresAuth + public + requiresAdmin）
│   ├── types/                    # TypeScript 类型定义
│   └── utils/                    # 工具函数
│       └── compress.ts           # 图片压缩（browser-image-compression）
│
├── backend/                      # 后端源码（Python + LangGraph）
│   ├── src/
│   │   ├── api/                  # FastAPI 路由
│   │   │   ├── auth.py           # /login, /register, /me, /setup-status
│   │   │   ├── users.py          # 用户管理 CRUD（admin 权限，已挂载）
│   │   │   ├── admin.py          # Admin 数据看板（admin 权限，已挂载）
│   │   │   ├── agent.py          # Agent 对话 /api/v2/agent/chat
│   │   │   ├── agent_sessions.py # Agent 会话 CRUD
│   │   │   ├── agent_tools.py    # Agent 工具管理（admin 权限）
│   │   │   ├── mcp.py            # MCP Server 管理（admin 权限）
│   │   │   ├── documents.py      # 仅保留 /{id}/download 与 /{id}/preview（v3.2.0 精简）
│   │   │   ├── workspace.py      # 批处理工作区只读浏览端点（SOLA's Computer Tab4，v3.2.0）
│   │   │   ├── tasks.py          # 异步任务管理
│   │   │   ├── models.py         # 模型池与路由配置
│   │   │   ├── system.py         # 系统配置 / 状态 / 日志
│   │   │   └── health.py         # 健康检查 /health
│   │   ├── auth/                 # 认证模块
│   │   │   ├── security.py       # get_password_hash / verify_password / create_access_token
│   │   │   ├── dependencies.py   # get_current_user / get_current_active_user / require_admin
│   │   │   └── api_key_encryption.py # 模型 API Key 加密
│   │   ├── cache/                # Redis 缓存封装
│   │   │   └── redis_cache.py    # get / set / delete / pattern_delete
│   │   ├── context/              # 上下文管理（2026-08 三阶段，见 docs/上下文管理改造方案.md）
│   │   │   ├── tokens.py         # token 估算 + 模型窗口映射 + 阈值/预警分档
│   │   │   ├── large_result.py   # 大工具结果分级落盘（exports/_context + preview，失败静默降级）
│   │   │   └── compactor.py      # 自动摘要压缩（summarize 路由 9 章节摘要 + 熔断）
│   │   ├── graphs/               # LangGraph Agent 图
│   │   │   └── agent.py          # ReAct Agent（create_react_agent）
│   │   ├── memory/               # Agent 状态持久化
│   │   │   └── checkpointer.py   # AsyncPostgresSaver 工厂（在 api/agent.py 中初始化）
│   │   ├── ontology/             # 本体论驱动业务流
│   │   │   ├── engine.py         # Owlready2 引擎 + SPARQL + 自动 IRI 探测
│   │   │   ├── storage.py        # 本体文件持久化
│   │   │   ├── planner.py        # 本体步骤 → 执行计划
│   │   │   ├── fsm.py            # 计划状态机 + 人机暂停恢复
│   │   │   ├── classifier.py     # 查询分类（简单/中等/复杂）+ 流程路由
│   │   │   ├── executor.py       # 计划执行包装
│   │   │   ├── patch.py          # 本体补丁与 diff
│   │   │   ├── maintenance.py    # 本体维护智能体（自然语言 CRUD）
│   │   │   ├── metrics.py        # 轻量内存指标
│   │   │   ├── retry.py          # 异步重试装饰器
│   │   │   ├── concurrency.py    # per-session / per-ontology 并发控制
│   │   │   └── data/             # 内置业务本体
│   │   │       ├── contract_review.ttl
│   │   │       ├── procurement_review.ttl
│   │   │       └── doc_pipeline.ttl   # 文档批量处理可选剧本（v3.2.0，12 步）
│   │   ├── state/                # LangGraph 状态定义
│   │   │   └── schemas.py        # AgentState / ParseState / ExtractState
│   │   ├── tasks/                # 后台清理任务
│   │   │   └── cleanup.py        # Agent 附件过期清理
│   │   ├── models/               # 模型路由 + 供应商封装
│   │   │   ├── router.py         # 任务类型 → 模型解析（带缓存）
│   │   │   └── providers.py      # ChatOpenAI 实例构建
│   │   ├── tools/                # Agent 工具（@tool 装饰器）
│   │   │   ├── image_preprocessor.py  # 统一图片预处理
│   │   │   ├── universal_doc_extract.py # 多页文档两阶段视觉提取
│   │   │   ├── document_parse.py
│   │   │   ├── ocr_recognize.py
│   │   │   ├── image_understand.py
│   │   │   ├── information_extract.py
│   │   │   ├── code_generate.py       # 代码生成工具（预留）
│   │   │   ├── web_search.py          # 网页搜索（Tavily / SearXNG）
│   │   │   ├── pdf_tools.py           # PDF 一站式工具集（9 个 action，pikepdf）
│   │   │   ├── image_enhance.py       # 图片画质增强（Pillow + numpy）
│   │   │   ├── docx_generate.py       # Markdown 转 Word（python-docx）
│   │   │   ├── xlsx_generate.py       # JSON spec 生成 Excel（openpyxl）
│   │   │   ├── chart_generate.py      # 图表渲染 PNG（matplotlib/seaborn）
│   │   │   ├── stats_analysis.py      # 数据分析统计函数（scipy：假设检验/留存漏斗/异常检测/时间序列，v3.2.0）
│   │   │   ├── html_report_gen.py     # 自包含 HTML 分析报告（内联 ECharts 离线可打开，v3.2.0）
│   │   │   ├── sql_translate.py       # SQL 跨库方言转换（sqlglot 规则引擎 + 可选 LLM 精修，2026-08-10）
│   │   │   ├── sql_guard.py           # SQL 只读安全闸门（静态校验，2026-08-10）
│   │   │   ├── report_templates/      # 报告模板资源（echarts.min.js ~1MB）
│   │   │   ├── _model_resolver.py     # 工具层模型路由解析
│   │   │   ├── _parsers.py            # 公共解析器矩阵（规则优先 + 视觉降级链，v3.2.0）
│   │   │   ├── _workspace.py          # 批处理工作区与 manifest 管理（v3.2.0）
│   │   │   ├── _fallback.py           # 批处理模型降级链（主→备→兜底，v3.2.0）
│   │   │   ├── _batch_utils.py        # wait_task Task 表轮询（v3.2.0）
│   │   │   ├── _export.py             # export_file() 产物收敛（v3.2.0 补全）
│   │   │   ├── archive_unpack.py      # 压缩包解包（v3.2.0 批处理工具）
│   │   │   ├── file_sort_rename.py    # 文件分拣重命名（v3.2.0 批处理工具）
│   │   │   ├── batch_parse.py         # 批量解析（v3.2.0 批处理工具）
│   │   │   ├── batch_extract.py       # 批量信息提取（v3.2.0 批处理工具）
│   │   │   ├── task_manage.py         # 任务管理（v3.2.0 批处理工具）
│   │   │   ├── pipeline_finalize.py   # 批处理汇总报告（v3.2.0 批处理工具）
│   │   │   └── stats_analysis.py        # 数据分析统计函数集（scipy，v3.2.0）
│   │   ├── workers/              # Celery 任务
│   │   │   ├── celery_app.py     # Celery 应用配置（时限 3600s；新增任务模块须显式 import，见 #22）
│   │   │   ├── document_tasks.py # 任务状态/进度推送 helper（旧 parse/extract 任务已删，v3.2.0）
│   │   │   └── pipeline_tasks.py # 批处理任务（unpack/batch_parse/batch_extract，v3.2.0）
│   │   ├── db/                   # SQLAlchemy 模型与引擎
│   │   │   ├── base.py           # 声明式基类
│   │   │   ├── engine.py         # 异步引擎与会话
│   │   │   ├── models.py         # 表模型（含 User + user_id 外键）
│   │   │   └── seed.py           # 启动钩子（2026-08-29 起为 no-op，不再预置模型配置）
│   │   ├── middleware/           # 中间件
│   │   │   ├── audit.py          # AuditMiddleware（记录所有请求）
│   │   │   ├── security.py       # 基础安全响应头
│   │   │   └── rate_limit.py     # 基于 IP 的内存速率限制
│   │   ├── utils/                # 通用工具
│   │   │   ├── file_content.py   # 文件内容读取
│   │   │   └── file_validation.py # 上传文件扩展名/大小校验
│   │   ├── config.py             # Pydantic Settings（含 single_user_mode）
│   │   ├── deps.py               # FastAPI 依赖（get_db）
│   │   └── main.py               # ASGI 入口
│   ├── run.py                    # 启动脚本（含 Windows EventLoop 修复）
│   └── pyproject.toml            # 依赖配置
│
├── docker-images/                # 导出的 Docker 镜像 tar 包（迁移用）
├── deploy/                       # 独立 Docker 服务（当前未使用）
├── server/                       # 旧 Node.js 后端（已废弃，保留参考）
├── docker-compose.yml            # Docker Compose 配置
├── docs/                         # 项目文档
└── AGENTS.md                     # 本文件
```

---

## 4. 开发规范

### 4.1 前端编码风格

- **TypeScript**：严格模式 `strict: true`
- **命名**：函数/变量 camelCase，类型 PascalCase，常量 UPPER_SNAKE_CASE
- **导入**：相对路径用于同级/子目录，`@/` 别名用于 src 根目录引用
- **错误处理**：统一 `try/catch` + ElMessage
- **组件**：单文件组件 `<script setup>` 语法
- **认证**：`client.ts` 自动附加 `Authorization: Bearer ${token}`；401 时清除 token 并跳转 `/login`

### 4.2 后端编码风格

- **命名**：函数/变量 snake_case，类名 PascalCase，常量 UPPER_SNAKE_CASE
- **导入**：绝对路径 `src.xxx`（因已安装 editable package）
- **错误处理**：FastAPI `HTTPException` + 全局异常处理器（统一 `{success, error, timestamp}` 格式）
- **类型注解**：强制使用类型注解
- **认证依赖**：所有数据端点使用 `Depends(get_current_active_user)`；admin 端点使用 `Depends(require_admin)`
- **缓存**：模型路由查询使用 `RedisCache.get/set`，TTL 默认 600s

### 4.3 API 规范

- 基础路径：`/api/v2`
- 响应格式：`{ success: boolean, data: T, error?: { message, code }, timestamp }`
- `client.ts` interceptor 自动解包 `response.data.data`，Store 中通过 `result.data` 访问
- **Agent 文件上传**：`POST /api/v2/agent/upload` 接收 `files: List[UploadFile]`，支持一次性上传多个文件（文档中心已移除，v3.2.0）

### 4.4 数据库

- SQLAlchemy 2.0 声明式模型，映射到现有 PostgreSQL 表
- `__tablename__` 匹配 Prisma `@map()` 名称
- 复合索引：`ix_documents_user_id_created_at`, `ix_tasks_user_id_status`
- `selectinload` 预加载关系字段，解决 N+1 查询
- `Document` 使用两个独立布尔字段 `is_parsed` / `is_extracted` 表示解析/提取状态，允许一个文档同时「已解析」和「已提取」

---

## 5. 关键实现细节

### 5.1 认证系统

**密码哈希**：
```python
# src/auth/security.py — 使用原生 bcrypt >=4.0，不依赖 passlib
import bcrypt

def get_password_hash(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode(), salt).decode()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode(), hashed_password.encode())
```

**JWT**：
- Algorithm: HS256
- Expire: 24 小时（`timedelta(minutes=60*24)`）
- Payload: `{"sub": user_id}`

**依赖注入**：
- `get_current_user()`：解析 Bearer Token → 查 DB 验证用户
- `get_current_active_user()`：额外检查 `is_active=True`
- `require_admin()`：检查 `role == "admin"`
- `SINGLE_USER_MODE=true` 时返回虚拟 admin 用户，跳过所有认证检查

### 5.2 LangGraph Agent

`build_agent_graph()` 使用 `create_react_agent`：

```python
agent = create_react_agent(
    model=model,
    tools=TOOLS,
    prompt=SYSTEM_PROMPT,
    checkpointer=checkpointer,
)
```

- **工具调用**：原生 OpenAI function calling
- **持久化**：`AsyncPostgresSaver`（基于 `AsyncConnectionPool`）保存对话状态（thread_id = session_id）；启动时调用 `setup()` 创建 checkpoints 表，索引使用普通 `CREATE INDEX`（避免 `CREATE INDEX CONCURRENTLY` 在异步池中的问题）
- **流式**：`stream_mode="messages"` 统一流式输出
- **前端实时渲染**：`agent.ts` 收到每个 content chunk 立即追加到当前 assistant 消息，`AgentView.vue` 全程使用 `MarkdownRenderer` 实时渲染 Markdown（含代码高亮、表格、公式），不再等整段返回后才渲染
- **会话切换自动滚动到底部**：`AgentView.vue` 监听 `currentSessionId` 变化，切换对话后自动滚动到最新消息
- **思考与正文分离**：`AgentView.vue` 解析 `<think>` / `</think>` 标签，将思考内容收入可折叠的「深度思考」面板，正文保留标签外内容；首个 `</think>` 作为分界点
- **工具消息渲染**：`tool_call` / `tool_result` 只保留折叠卡片，不再重复渲染正文；`type === 'content'` 或 `undefined` 走正文卡片
- **tool_call/tool_result 配对协议**（2026-08-10，解决「工具已出结果但前一步仍显示执行中」）：ReAct 路径（`api/agent.py`）`tool_call` 事件按 id/name 去重——跳过参数增量分片，同一工具调用只发一条；`tool_result` 事件新增 `tool_call_id` 字段（取自 LangChain `ToolMessage.tool_call_id`）。FSM 路径（`fsm.py`/`executor.py`）`tool_call` 事件 `data` 新增 `exec_id`（=`{tool_id}:{step_id}`，剧本内唯一，解决同一工具多步骤如 doc_pipeline 步骤 9 批量解析与步骤 11 失败重试都用 `batch_parse` 时前端无法区分），`tool_result` 的 `tool_call_id` 改用 `exec_id` 与 `tool_call` 的 `data.exec_id` 对应。前端 `executionStore.ts`：`toolCallIdOf` 提取顺序 `id → tool_call_id → data.id → data.exec_id → data.tool_id`，`toolNameOf` 兼容 `name/tool_name/data.name/data.tool_id`，`pushToolResult` 精确配对后置为 success/error、无匹配时沿用最近 calling 步骤的工具名；`agent.ts` 的 `AgentMessage` 持久化 `tool_call_id`
- **气泡 tool_call 卡片状态化**（2026-08-10）：`AgentView.vue#hasToolResultFor(idx)` 向后查找精确配对（`tool_call_id`/`data.id`/`data.tool_id`/`data.step`；旧消息无 id 时按串行假设匹配紧随的第一条 tool_result），有配对结果显示绿色 ✓「已完成」，否则保持「执行中」转圈
- **FSM 工具结果 Markdown 渲染**：`AgentView.vue` 的 `tool_result` 卡片详情区按优先级渲染——`data.description` / `data.text` / `data.markdown` 直接走 `MarkdownRenderer`；`data.result.text` 经 `isMarkdownText()` 判定（字符串且不以 `{` / `[` 开头）后同样渲染为 Markdown，Prompt 工具结果因此可读展示（已移除（2026-08-10）：原「PPT 设计文档、内容大纲等 Prompt 工具结果可读展示，`pptx_page_writer` / `pptx_result_handler` 输出的 JSON 页面包保持原样 JSON 视图」的说明已随 PPT 生成工具移除）
- **不支持 tool calling 的模型回退**：如 `deepseek-r1:*` 不支持工具调用，`build_agent_graph` 会透明地回退到配置中 `chat` 任务类型的模型；若显式模型无效或 `chat` 路由不可用，则回退到第一个可用模型
- **Agent 会话用户隔离**：`agent_sessions` 表含 `user_id`，`/api/v2/agent/sessions` 按当前用户过滤；`agent-store` 已移除 `sessions` 的 localStorage 持久化，登录/退出/切换用户时调用 `resetStore()` 清空本地缓存并重新加载
- **系统提示词规则**：`BASE_SYSTEM_PROMPT` 规则 7 明确「工具执行结果通过独立卡片展示给用户，最终回复不要重复复述工具原始输出内容，只基于结果做分析、总结或回答」；规则 9 明确「禁止编造/推测/复述任何文件路径——下载由平台「生成文件」卡片自动提供，平台未提供时说明文件不可用或建议重试，绝不自行给出路径」；`_build_system_prompt` 在存在 `file_refs` 时追加多文件「重点阅读 → 思考 → 采纳 → 总结输出」强指令
- **生成中断**：前端按会话维护 `AbortController`（`agent-store` 的 `abortControllers` Map），中断 SSE 后已生成的部分内容保留在会话消息中并追加「⏹ 生成已停止。」标记；`loadingSessionId` 清空后用户可继续提问，完整对话历史随新消息一并发送，模型基于已有上下文继续执行
- **上下文管理（三阶段，2026-08，见 `docs/上下文管理改造方案.md`）**：
  - 背景：前端每轮全量发送纯文本历史（tool 消息排除），checkpoint 经 `add_messages` 无限膨胀直到模型窗口溢出——`agent_max_context_rounds` 配置从未被使用，此前无任何截断/压缩。
  - **大工具结果分级落盘**（`src/context/large_result.py#maybe_externalize_result`）：SSE `tool_result` 组装时（ReAct 路径 tool 分支 + FSM 路径 `_enrich_fsm_chunk` 共用），单文本字段 > `context_large_result_threshold`(8K) 或整体 JSON > `context_large_json_threshold`(16K) 时完整内容写入 `exports/_context/{session_id}/`（复用 `/api/v2/exports` 下载端点），`data` 中替换为 `{__external_ref__, preview}`，事件携带 `preview_only` + `external_ref`（content 同步替换为轻量提示）；**落盘 IO 失败静默降级**（`_try_externalize` try/except，返回原数据不中断链路）。
  - **自动摘要压缩（Auto Compact）**（`src/context/compactor.py`）：`event_stream` 在查询分类/本体路由之后、`build_agent_graph` 之前按 `estimate_messages_tokens` 估算（`effectiveWindow = 模型窗口 − context_compact_output_reserve`，触发阈值 = effective − `context_compact_buffer`；窗口映射见 `tokens.py`），超阈值时调用 **summarize 任务路由**（需在「模型配置」手动配置，未配置回退 chat）生成 9 章节结构化摘要（`<analysis>` 剥离、`<summary>` 保留），构造「摘要消息 + 最近 `context_keep_recent_rounds`(3) 轮原文」→ SSE 先发 `compaction` 事件 → `checkpointer.adelete_thread(session_id)` 重建 checkpoint 线程（前端全量发送，旧线程历史为冗余追加）；**熔断**：连续失败 `context_compact_max_failures`(3) 次后本会话暂停自动压缩（失败不阻塞对话）。
  - **预算预警 + 手动压缩**：`calculate_warning_state` 分档（ok/warning/critical），SSE `context_warning` 事件；`POST /api/v2/agent/compact` 手动压缩（从 agent_sessions 加载消息 → 摘要 → 重建线程）。
  - **自动压缩增强（2026-08-18，借鉴 Claude Code autoCompact.ts/query.ts）**：
    - **百分比阈值覆盖**：`config.py` 新增 `context_compact_percent: Optional[float] = None`——默认 None 保持 `effective − context_compact_buffer`(13K) 绝对值（≈77%）；设 80 时 `get_auto_compact_threshold` = `effective × 80%`，且 clamp 不超过默认阈值（对齐 Claude Code `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE`）。
    - **Blocking 硬停**：`tokens.py` 新增 `get_blocking_limit(model)` = `effective − context_blocking_buffer`(3K，对齐 Claude Code `MANUAL_COMPACT_BUFFER_TOKENS`)；`event_stream` 自动压缩之后检查——压缩成功按 `token_after` 回落继续干活；**压缩失败/未触发且估算 ≥ blocking → yield error「上下文已满（达到模型承载上限），无法继续处理…」+ final + return（完全阻止干活，防 prompt_too_long）**（对齐 Claude Code `query.ts` `isAtBlockingLimit`）。
    - **移除前端手动压缩入口**：`AgentView.vue` 删除 header Filter 按钮与 contextWarning 预警条「压缩对话」按钮（含 `Filter` 图标 import）；`POST /compact` 保留无 UI。自动压缩全由后端 token 估算逻辑判断。
  - **压缩历史归档（方案 B，2026-08-18）**：压缩前原始消息落盘 `exports/_context/{session_id}/pre_compact_messages.json`（`compactor.py#archive_pre_compact_messages`，{role,content} 口径、覆盖写、IO 失败静默；`load_archived_messages` 读取）；手动压缩与自动压缩成功均归档；新增 `GET /api/v2/agent/sessions/{session_id}/compacted-history` 端点（鉴权 + 会话归属校验）。前端：`AgentMessage` 新增 `archived_boundary` 类型 + `archived_count`/`folded`/`is_compact_done` 字段；`applyCompaction` 消息顺序 `[boundary, archivedBoundary, summaryMsg, ...kept, leadingMsg]`（完成消息置底）；kept 标记 `folded`（界面折叠隐藏、仍发送给模型保持现场）；`AgentView.vue` 折叠条（「📁 已折叠 N 条历史消息，点击展开查看」，全宽 `archived-row`，点击经 `/compacted-history` 拉取渲染、再点收起、切换会话自动收起）。发送与后端再压缩均排除 `compact_boundary`/`archived_boundary`/`is_compact_done`。
  - **闭包变量遮蔽教训（2026-08-14 验收修复）**：`event_stream` 内对 `messages` 的重新赋值使其成为局部变量，未触发压缩时访问外层变量抛 `UnboundLocalError`（SSE 500）；修复为开头显式绑定 `stream_messages = messages` / `stream_query = query`。**改动 `event_stream` 内任何变量赋值时务必注意此坑。**

### 5.3 模型路由（带缓存，支持动态任务类型）

`ModelRouter` 从 `ModelRouteConfig` + `AvailableModel` 表解析，结果缓存到 Redis。路由配置中的 `task_type` 不再硬编码：前端通过 `GET /api/v2/models/route-task-types` 拉取所有已有任务类型；创建 Agent 工具时开启「自动创建路由」可自动在 `model_route_configs` 中生成新任务类型空记录，随后管理员在「模型配置」中为其绑定主模型即可生效。

```python
# 伪代码
cache_key = f"model_route:{task_type}"
cached = await redis_cache.get(cache_key)
if cached:
    return cached

config = await db.query(ModelRouteConfig).filter_by(task_type=task_type).first()
model = await db.query(AvailableModel).filter_by(name=config.primary_model).first()
result = ChatOpenAI(
    base_url=model.base_url,
    api_key=model.api_key,
    model=model.name,
    model_kwargs={"extra_headers": model.extra_headers} if model.extra_headers else {},
)
await redis_cache.set(cache_key, result, expire=600)
return result
```

缓存失效：模型配置变更时调用 `pattern_delete("model_route:*")`。

### 5.4 Redis 缓存

`src/cache/redis_cache.py` 提供：
- `get(key)` — 获取缓存值（自动 JSON 反序列化）
- `set(key, value, expire=600)` — 设置缓存值
- `delete(key)` — 删除单个键
- `pattern_delete(pattern)` — 按模式批量删除（如 `model_route:*`）

用途：
- 模型路由配置（TTL 600s）
- 系统配置（TTL 300s）
- 可用模型列表（TTL 300s）

### 5.5 DB 优化

**N+1 修复**：
```python
from sqlalchemy.orm import selectinload

# 查询文档时预加载 parse_results
stmt = select(Document).options(selectinload(Document.parse_results))
```

**复合索引**：
```python
__table_args__ = (
    Index("ix_documents_user_id_created_at", "user_id", "created_at"),
    Index("ix_tasks_user_id_status", "user_id", "status"),
)
```

**模型预热**：
- 全局 `_model_pool: dict[str, ChatOpenAI]` 保持模型实例热加载
- `POST /api/v2/models/warmup` 端点预热指定模型
- 减少首次调用时的初始化延迟

### 5.6 审计日志

`AuditMiddleware`（`BaseHTTPMiddleware`）记录所有 HTTP 请求：

```python
async def dispatch(self, request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    duration = int((time.time() - start) * 1000)
    # 异步写入 OperationLog：
    # user_id, method, path, status_code, duration_ms, client_ip, user_agent
    return response
```

- 异步写入，不阻塞响应
- 记录在 `operation_logs` 表
- 审计日志当前仅通过后端/数据库查看，前端未单独提供审计日志页面

### 5.7 前端 SSE 消费

```typescript
// src/stores/agent.ts
const response = await fetch('/api/v2/agent/chat', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${token}`,
  },
  body: JSON.stringify(payload),
});
const reader = response.body.getReader();
while (true) {
  const { done, value } = await reader.read();
  if (done) break;
  buffer += decoder.decode(value, { stream: true });
  // 解析 SSE data: {...} 行
  // type='content' → 增量追加
}
```

- SSE 请求需显式携带 `Authorization: Bearer ${token}`，因为 `EventSource` 不支持自定义 header
- 请求体必须携带 `sessionId`（agent 会话 UUID）：本体 FSM 以 `session_id` 为键在 `ontology_session_states`（`varchar(36)`）持久化暂停/恢复状态；后端兜底为 `generate_uuid()`（36 字符）。历史上兜底值是 `session_{user_id}_{timestamp}`（约 62 字符），导致 FSM 一进入人工节点就因超长写入失败而静默崩溃，2026-07-25 已修复
- **流式中断**：`sendMessage` 为每个会话创建独立的 `AbortController` 并传入 `fetch` 的 `signal`；`agentStore.abort(sessionId?)` 触发 `AbortError` 后，catch 分支把「⏹ 生成已停止。」作为 assistant 消息写入并 `saveSession()` 持久化；切换会话不会误杀其他会话的在途流
- **超时兜底**：300 秒未收到响应自动 abort，并设置 `connectionWarning` 提示「模型可能正在加载到显存」
- **SSE 事件类型**（2026-08 上下文管理新增）：`content`（增量正文）/ `tool_call` / `tool_result` / `form`（FSM 表单）/ `final` / `error` 之外，新增：
  - `compaction`：自动压缩成功（流式开始前），字段 `{summary, compacted_count, kept_count, token_before, token_after}`；前端收到后 `applyCompaction()` 替换消息历史（compact_boundary + 摘要 + 保留最近 3 轮）。
  - `context_warning`：预算预警（流式开始前），字段 `{level: ok|warning|critical, percent_left, tokens, threshold}`；前端据此显示预警条。
  - `tool_result` 新增 `preview_only: true` + `external_ref: {url, name, size, preview}`：大工具结果落盘时携带，前端卡片展示 preview + 「下载完整结果」。
- **消息存储瘦身**：tool_result 落盘后 `content` 被替换为轻量提示 `[大工具结果已归档…]`，前端 `session.messages` 与 DB `agent_sessions.messages` 不再存整段大结果；`microCompactIfStale` 还会在会话闲置 >60 分钟时把旧 tool_result 大内容清空为占位文本。

### 5.8 导航结构

- **TopBar 主导航**（2项）：智能助手 → 文档中心
- **Admin 入口**（仅 admin 可见）：
  - 右上角**设置图标下拉**：「模型配置」「Agent 工具配置」
  - 右上角**用户头像下拉**：「用户管理」「数据看板」「退出登录」
  - 模型配置：LLM 服务地址、默认对话模型、可用模型池、模型路由，对应 `/settings`
  - 用户管理：创建/编辑/重置密码/启用/停用/删除用户，对应 `/admin/users`
  - 数据看板：跨用户统计 + 全量文档/任务/Agent 会话明细，对应 `/admin/dashboard`
  - Agent 工具：admin 可维护动态工具 registry，对应 `/admin/tools`
- **DocumentsLayout 子导航**：已随文档中心移除（v3.2.0，见 §5.12）；「解析工作台 / 信息提取 / 任务中心」能力由批处理通用工具取代（见 §5.27）
- **TopBar 最终形态**：S 徽章 + "SOLA 多模态本地AI助手" 文字，主导航仅「智能助手」；智能助手会话头部新增 Monitor 按钮（SOLA's Computer 面板开关）
- **AgentView 创建新聊天按钮**：替换为 `src/assets/images/创建新聊天.svg` SVG 图片
- **历史会话标题字号**：侧边栏会话标题字号缩小至 10px，恢复简洁白色背景
- **登录/注册**：独立页面，无 TopBar（`route.meta.public = true`）
  - 首次启动且本地无用户时，登录页自动跳转注册页
  - 所有数据（含聊天记录、文件、任务、审计日志）均本地存储，90 天自动清理
  - 卸载/重置数据后需重新注册

### 5.9 状态持久化

- `agent-store`：仅持久化 `currentSessionId` 到 localStorage；`sessions` 实际保存在后端 `agent_sessions` 表（按 `user_id` 隔离），store 启动时通过 `GET /api/v2/agent/sessions` 加载当前用户会话，支持跨设备同步；切换用户时自动重置
- `settings-store`：持久化 `theme` + `sidebarCollapsed` + `ollamaConfig`
- `chat-store`：旧版聊天 store，仅持久化 `currentSessionId`（当前版本已废弃，由 `agent-store` 替代）
- `auth-store`：`token` 保存到 localStorage（`sola_token`），`user` 保存到内存；启动时通过 `GET /api/v2/auth/me` 恢复登录状态

### 5.10 Agent 动态工具加载

Agent 工具已从硬编码列表改造为**动态加载**：工具元数据存储在 `agent_tools` 表，启动时自动注册内置工具，运行时根据用户查询动态匹配并加载。

**核心模块**（`backend/src/agent_tools/`）：

- **`registry.py`**：工具 CRUD、缓存失效、启动时 `ensure_builtin_tools()` 自动写入 37 个内置工具
- **`matcher.py`**：基于 `trigger_keywords` / `trigger_patterns` / 文件类型加权匹配用户查询；支持中文子串互助，避免 "文档解析" 因缺少完整关键词而在 "帮我解析 PDF" 中漏配
- **`loader.py`**：把 `agent_tools` 记录转换为 `StructuredTool`，供 `create_react_agent` 使用；`inject_prompt_instructions` 按上下文窗口预算注入 Prompt 型工具**发现性描述**（name + description + when_to_use，单条硬上限 `context_tool_desc_max_chars`，三级降级，见 2026-08-18 增量）；完整 instructions 由 executor 在工具调用时注入
- **`executor.py`**：按 `implementation_type` 分发执行
  - `prompt`：注入 instructions 后调用 LLM，支持 `model_override` 与 `task_type` 覆盖/路由模型
  - `function`：动态调用 `src.tools.*` 白名单内的本地函数
  - `api`：调用外部 HTTP 接口
  - `workflow`：预留扩展点
- **`builtins.py`**：37 个内置工具的元数据（2026-08-10 数据分析工具集）——
  - 7 个 function 工具（`document_parse`、`ocr_recognize`、`image_understand`、`information_extract`、`universal_doc_extract`、`code_generate`、`web_search`，各分配默认 `task_type`）
  - 6 个通用 Prompt 工具（`contract-risk-review` 合同风险审查、`humanizer-zh` 中文去 AI 痕迹（22 类模式识别改写+质量评分）、`process-doc` SOP 流程文档生成（含 RACI 矩阵）、`legal-risk-assessment` 法律风险 5×5 矩阵评估备忘录、`data_analysis` 数据分析方法论（方法选型/统计口径/图表选择/交付规范，`task_type=data-analysis`，2026-08-10 新增；`nl2sql` 自然语言生成 SQL——instructions 内嵌 12 条生成规则（禁 SELECT*/禁伪造表/方言适配/多表限定/聚合排序/时间格式/百分比防护/性能红线/禁反问/JSON 输出），`task_type=nl2sql`，2026-08-10 新增））
  - 18 个本地函数工具（`pdf_tools`、`image_enhance`、`docx_generate`、`xlsx_generate`、`chart_generate`、`text_diff`、`qr_tool`、`doc_compress`、`mindmap_gen`、`pdf_convert`、`table_extract`，纯本地执行不依赖 LLM；数据分析统计函数 `stats_hypothesis_test` 假设检验 / `cohort_funnel_analysis` 队列-漏斗 / `anomaly_detect` 异常检测 / `time_series_breakdown` 时间序列分解，module=`src.tools.stats_analysis`，scipy 纯本地，2026-08-10 新增；`html_report_gen` 自包含 HTML 分析报告生成（内联 echarts.min.js ~1MB，离线可打开，支持 KPI/柱状/折线/双轴/饼图/横向条形/堆叠/表格/洞察，2026-08-10 新增；**暗/浅双主题**——页面右上角内置切换按钮，偏好记忆 localStorage，默认跟随系统 prefers-color-scheme，ECharts option 经主题占位符 `__T_*` 由 JS 重绘，CSS 变量 `:root[data-theme="light"]` 覆盖页面配色）；`sql_translate` SQL 跨库方言转换（sqlglot AST 规则引擎优先 + 可选 LLM 精修，内置 DWS↔MaxCompute Top50 函数映射/TO_CHAR 格式串/`||`→CONCAT/INSERT OVERWRITE/标识符转义，strict_mode=true 时未覆盖函数拒绝静默转换，输出 change_log + needs_manual_review；`task_type=sql-translate`，2026-08-10 新增）；`sql_guard` SQL 只读安全校验（静态闸门：禁 DML/DDL、禁 SELECT *、表名白名单、无 LIMIT 警告/拦截，纯本地不执行，2026-08-10 新增））、6 个批处理工具（`archive_unpack` 解包 / `file_sort_rename` 分拣重命名 / `batch_parse` 批量解析 / `batch_extract` 批量提取 / `task_manage` 任务管理 / `pipeline_finalize` 汇总报告，见 §5.27）。（已移除（2026-08-10）：
  - 工具按 `scope` 字段分为 `general`（通用，参与自由对话匹配）与 `ontology`（本体专属，`matcher` 自由对话匹配与 `/api/v2/agent/tools` 弹窗均隐藏，仅本体 FSM 调用），`bound_ontology` 记录归属本体命名空间（弱绑定，仅展示/筛选，FSM 不强制校验）；当前 32 个通用 + 5 个本体专属（2026-08-18：`archive_unpack`/`file_sort_rename`/`batch_parse`/`batch_extract`/`pipeline_finalize` 由 general 改为 `ontology` + `bound_ontology=doc-pipeline`，仅 doc-pipeline 剧本按步骤调用；`task_manage` 保持 general）
  - **工具调用超时卸载**（2026-08-18，借鉴 Claude Code 工具不可用降级）：`loader.py#_build_tool(tool, session_id=None)` 的 `_invoke` 用 `asyncio.wait_for(execute_tool, timeout=settings.agent_tool_timeout)`(默认 60s) 包裹，超时 → `tool_timeout.record_tool_timeout(session_id, tool_id)` 记入本会话超时黑名单（TTL 5 分钟）+ 返回 `{"error": "工具 X 调用超时（>60s），已从本会话可用工具中卸载，请改用其他方式…"}`；`build_agent_graph` 组装 tools 时按 `tool_timeout.timed_out_tools(session_id)` 过滤（动态 + 内置 TOOLS 都剔除），引导模型换其他工具。FSM 剧本路径（按 tool_id 直接 `get_tool` 调用）不受超时/scope 影响


**工具级模型覆盖与 `task_type` 路由**：

`AgentTool` 新增 `task_type` 字段（`VARCHAR(50)`，可空，索引），用于把 Prompt 型工具绑定到 `model_route_configs` 中的某条任务路由。Prompt 工具执行时模型选择优先级：
1. 调用方传入的模型
2. `tool.model_override` 指定的模型
3. `tool.task_type` 对应的任务路由
4. `runtime_config.task_type` 对应的任务路由
5. 默认 `chat` 任务路由

**工具 `task_type` 与模型路由配置联动**：

- 管理后台创建/更新工具时，可填写 `task_type` 并开启 `auto_create_route`
- 后端 `src/api/agent_tools.py` 在保存工具前，会检查 `model_route_configs`；若该 `task_type` 不存在，则自动插入一条 `primary_model` 为空的记录
- 管理员随后到「模型配置 > 模型路由配置」为新任务类型选择主模型，即可让该工具按任务类型自动路由模型
- 新增 `GET /api/v2/models/route-task-types` 返回当前所有任务类型，供前端模型路由配置页动态渲染
- 前端 `AgentToolsView.vue` 提供「任务类型」下拉框（支持创建新类型）和「自动创建路由」开关；`SettingsView.vue` 动态加载任务类型，无需硬编码

**接口解耦**：

- `GET /api/v2/agent/tools`：返回当前用户可见的 active 工具（供智能助手弹窗）
- `GET/POST/PUT/DELETE /api/v2/admin/tools*`：管理后台维护工具（仅 admin 可写，非 admin 按 `owner_role` 过滤读权限）

**内置工具真实执行逻辑仍保留**（非 stub）：

- **`document_parse`**：根据文件类型调用对应解析器（PDF→`pymupdf`、DOCX→`mammoth` 转 Markdown、Excel→`pandas + tabulate` 转 Markdown、图片→vision 模型、纯文本直接读取）
- **`web_search`**：通过 `httpx` 调用 Tavily / SearXNG 搜索 API，返回网页标题/摘要/链接；配置项 `WEB_SEARCH_API_KEY`（以及可选 `WEB_SEARCH_PROVIDER`、`WEB_SEARCH_API_BASE`）。SearXNG 模式**不指定 engines 参数**（2026-08-07 移除硬编码 `sogou,bing_news`）：由 SearXNG 使用 `settings.yml` 全部启用引擎（bing/baidu/sogou/bing_news）并发搜索，单引擎被封/失败/超时自动跳过（原生 `unresponsive_engines` 机制，实现动态引擎切换）；实测 baidu 稳定出结果、sogou 验证码封禁被自动跳过。如需固定引擎组合，在 `_searxng_search` 的 `params` 加回 `"engines": "bing,baidu"` 即可。详见 `docs/founction/Web Search 工具.md`
- **`image_understand`**：经 `ImagePreprocessor` 预处理后调用 vision 模型进行描述或问答
- **`ocr_recognize`**：经 `ImagePreprocessor` 预处理后调用 vision 模型 OCR，返回 `text`
- **`information_extract`**：从文本/PDF/DOCX/图片中提取结构化字段（文本截断 12000 字符后由 LLM 输出 JSON）
- **`universal_doc_extract`**：多页 PDF/图片的两阶段视觉提取（速览→精准提取）
- **`code_generate`**：占位/预留工具，仅回显请求参数，实际代码生成由对话中的 LLM 完成
- **`ImagePreprocessor`**（工具层公共模块）：统一进行图片压缩、透明通道转换、格式转换、可选对比度增强/锐化

**本地函数工具**（纯本地执行，不调用 LLM；输出文件统一写入 `settings.exports_dir`，文件名带 uuid 前缀）：

- **`pdf_tools`**（`src/tools/pdf_tools.py`）：PDF 一站式工具集，统一入口 `pdf_tools(action, ...)` 按 action 分发——`form_info`/`form_fill`（表单读取与填写）、`merge`/`split`/`rotate`/`crop`（页面合并/拆分/旋转/裁剪）、`meta_get`/`meta_set`（元数据读写）、`md_to_pdf`（Markdown 转 PDF，markdown2 → HTML → **WeasyPrint 渲染**（Pango 自动处理中文，CSS 完整排版：页边距/表格边框/代码块/引用上标），依赖缺失或渲染失败时**回退 xhtml2pdf**（CJK 字体探测注册 + 脚注转上标引用）；新增依赖 `weasyprint>=60`（pyproject + requirements + Dockerfile 三处同步，Dockerfile apt 增装 libpango-1.0-0/libpangoft2-1.0-0/libgdk-pixbuf-2.0-0）；底层使用 pikepdf
- **`image_enhance`**（`src/tools/image_enhance.py`）：图片画质增强（降噪→放大→对比度→锐化），Pillow + numpy 实现，cv2（opencv-python-headless）为可选依赖，缺失时降级为 Pillow 滤波组合
- **`docx_generate`**（`src/tools/docx_generate.py`）：Markdown 转 Word（python-docx），支持标题/表格/代码块、标准脚注转上标引文与文末参考文献
- **`xlsx_generate`**（`src/tools/xlsx_generate.py`）：按 JSON spec 生成 .xlsx（openpyxl），支持多 sheet、表头样式与内嵌图表
- **`chart_generate`**（`src/tools/chart_generate.py`）：「图表类型 + 数据 JSON」渲染 PNG（matplotlib/seaborn，Agg 后端），支持 line/bar/pie/scatter/heatmap，自动探测注册中文字体（Docker 镜像已安装 `fonts-noto-cjk`）
- **	ext_diff**（src/tools/text_diff.py）：文本对比工具，标准库 difflib 实现，零外部依赖；对比两段文本生成差异报告（HTML 并排视图或 unified diff），统计新增/删除/修改行数；适用于合同版本对比、文档修订审核
- **qr_tool**（src/tools/qr_tool.py）：二维码/条形码生成与识别工具；生成模式支持标准方块、圆角、圆形三种样式（qrcode 库）；识别模式从图片中提取二维码内容（pyzbar）；产物 PNG 写入 exports 目录
- **doc_compress**（src/tools/doc_compress.py）：文档/图片压缩工具；PDF 压缩通过降低内嵌图片质量并去除冗余数据（pymupdf），图片压缩降低分辨率后输出 JPEG（Pillow）；支持 low/medium/high 三级质量
- **mindmap_gen**（src/tools/mindmap_gen.py）：思维导图/流程图生成工具；从 Markdown 缩进大纲自动解析树结构生成思维导图，或从节点/连线数据生成流程图和组织架构图（graphviz 渲染）；支持 default/modern/colorful 三种配色风格，输出 PNG/SVG
- **pdf_convert**（src/tools/pdf_convert.py）：PDF 格式转换工具集，统一 action 入口——pdf_to_word（pdf2docx 保留排版）、pdf_to_excel（tabula-py 提取表格）、pdf_to_image（pymupdf 逐页渲染）、pdf_to_html（pymupdf 文本提取）、image_to_pdf（多图片合成）；支持页码范围参数
- **`	able_extract`**（src/tools/table_extract.py）：表格识别提取工具；从 PDF（tabula-py）或图片（Pillow 转 PDF 后提取）中自动检测表格，输出结构化 JSON、Excel（openpyxl）或 Markdown 表格
- **`stats_analysis`**（src/tools/stats_analysis.py，2026-08-10 新增）：数据分析统计函数集（scipy 纯本地计算，不调用 LLM，`task_type=data-analysis` 仅标记不参与路由）——`stats_hypothesis_test`（auto 选型 t/Mann-Whitney/ANOVA/Kruskal/卡方/Fisher + 效应量 Cohen d/Cramér V/OR + 95% 置信区间 + 小样本自动降级）、`cohort_funnel_analysis`（留存矩阵排除起点事件 + 漏斗各阶段转化率/流失率）、`anomaly_detect`（zscore/IQR 标定异常点与严重度，Isolation Forest 需 sklearn 缺失自动降级）、`time_series_breakdown`（趋势/移动平均/同比 YoY/季节性检测）；全部支持 csv/xlsx 文件读取（`file_path` 入口）+ `resolve_input` 路径白名单校验

**产物下载机制（平台级收敛，2026-08-03 P0-P1-P2 优化）**：

「生成文件 → 下载卡片」是平台出口能力，不依赖工具返回值约定。SSE `tool_result` 事件组装时统一提取产物（`backend/src/api/agent.py#_extract_generated_files`，ReAct 与本体 FSM 共用，FSM 经 `_enrich_fsm_chunk`）：

- **识别**：顶层 `file_path` / `files` / `output_dir` 快速路径 + 深度≤3 递归扫描返回结构中的真实文件路径（字符串以已知产物扩展名结尾且形似路径，避免误判普通文本）。
- **白名单**：仅放行 `settings.exports_dir` 与 `settings.agent_uploads_dir` 内的文件，转换为 `/api/v2/exports/{path}` 下载链接；越界/不存在的疑似产物记入 skipped，打 warning 日志并在 `tool_result` 事件携带 `notice` 提示（前端工具结果卡片显示灰色提示块），不再静默丢失。
- **工具读文件白名单与产物下载白名单分离**（2026-08-10）：`archive_unpack.py#resolve_input`（工具读文件）白名单新增 `settings.workspace_dir`——解压后可对 `workspace/{job_id}/inbox` 等中间区直接回读做分拣/解析/汇总（此前报「路径不在允许的白名单目录内」，Agent 只能退回处理压缩包本身）；`_extract_generated_files`（产物下载）白名单**仍不含** workspace（中间区不生成下载卡片）。已新增单测 `tests/test_archive_unpack.py::test_resolve_input_workspace_whitelist`（workspace 内允许、越界仍拒绝）
- **路径统一**：全部本地函数工具统一写入 `settings.exports_dir`（`qr_tool`/`text_diff`/`table_extract`/`doc_compress`/`mindmap_gen`/`pdf_convert` 原用 `os.getenv("DATA_DIR")` 拼接，已全部改为 `settings.exports_dir`；`table_extract` 临时目录用 `settings.temp_dir`）；`settings.data_dir` 启动时经 `model_post_init` 绝对路径化，`main.py` lifespan 预创建 uploads/agent-uploads/exports/parse-results/temp 目录。
- **`output_path` 白名单**：`pdf_tools._make_output_path` 仅接受 `exports_dir` 内的路径，模型/调用方传入越界路径自动回退默认 uuid 路径并告警（防止产物落在可下载目录之外）。
- **登记帮助函数**：`src/tools/_export.py#export_file()` 一行把产物收敛到 `exports_dir`（已在目录内原样引用、否则复制 + uuid 前缀、目标名取 basename 防目录逃逸），未来工具推荐使用；文档见 `docs/founction/Agent工具配置说明.md` 第 12 章「产物输出规范」。
- **大工具结果归档（2026-08 上下文管理）**：与「生成文件」正式产物并列的**中间结果全文归档**——`large_result.py#maybe_externalize_result` 把工具返回的大文本/大 JSON（单字段 > `context_large_result_threshold`(8K) 或整体 > `context_large_json_threshold`(16K)）写入 `exports/_context/{session_id}/`（**在** exports 白名单内、可经 `/api/v2/exports/{path}` 下载），但**不参与** `_extract_generated_files` 的返回结构识别（大文本已被替换为 `{__external_ref__, preview}`，不会重复生成「生成文件」卡片）；SSE tool_result 携带 `preview_only` + `external_ref`，前端展示 preview + 「下载完整结果」；落盘失败自动降级内联展示。`cleanup.py` 按 `context_external_retention_days`(7) 清理该目录。
- **前端**：`AgentMessage` 新增 `notice` 字段透传，`AgentView.vue` tool_result 卡片渲染 `tool-result-notice` 提示块。
- **模型约束**：`BASE_SYSTEM_PROMPT` 规则 9 禁止模型编造/复述文件路径（见 §5.2）。

### 5.11 智能助手文件上传与压缩

- 多文件 prompt 策略：`backend/src/graphs/agent.py` 的 `_build_system_prompt` 在检测到 `file_refs` 时，会追加「重点阅读 → 思考 → 采纳 → 总结输出」的强指令，要求 Agent 按文件类型调用工具读取、分析相关性、吸收关键依据后再给出结构化总结；涉及数据/表格/条款时优先引用原文
- 前端 `src/utils/compress.ts` 使用 `browser-image-compression` 对图片进行客户端压缩，文档类文件保持原样
- `AgentView.vue` 展示每个附件的压缩/上传进度条、原始大小 → 压缩后大小与图片预览；`src/api/agent.ts` 的 `agentApi.upload(files, onProgress)` 通过 axios `onUploadProgress` 回报上传百分比
- **压缩进度实时性**：`PendingFile` 必须以 `reactive()` 创建后再 push 进 `pendingFiles`（ref 数组）。直接 push 普通对象再修改其字段不会触发数组内 proxy 的响应式，会导致进度条不刷新、卡片显示「已就绪」但 `hasUnreadyPendingFiles` 计算属性不更新、发送仍被拦截
- **就绪门控**：存在未就绪附件（`status` 非 `done`/`error`）时，回车与发送按钮均拦截并提示「请等待所有文件处理完成后再发送」
- **生成中可停止**：生成期间输入框发送按钮切换为红色停止按钮（`VideoPause` 图标），点击调用 `agentStore.abort()` 中断当前 SSE；中断后已生成内容保留，可直接继续提问。聊天头部同时保留一个小的停止按钮
- 上传完成后文件进入「待发送区」，用户输入问题并点击发送后，才将 `fileIds` 一并提交给 `/api/v2/agent/chat`
- **附件上下文跨轮次保留**：`sendMessage` 结束后不再清空 `session.uploadedDocs`；`fileIds` 从 `session.uploadedDocs` 与历史消息 `attachments` 汇总去重，同一会话后续提问持续携带此前上传的全部文件；消息附件持久化在 `agent_sessions.messages` 中，刷新页面后仍可从历史消息恢复 `fileId`。仅在清空会话或新建会话时清空
- `/api/v2/agent/chat` 接收 `fileIds` 参数；后端查询对应文件后，将文件引用注入 Agent 的 system prompt，由 Agent 自行决定调用哪些工具
- 发送成功后，消息气泡会展示已发送的图片/文件；图片通过 `GET /api/v2/documents/{id}/download?t=<token>` 从后端持久化读取，切换会话或刷新页面后仍可显示
- **对话中附件点击预览**：消息气泡中的图片/文件均支持点击，调用 `DocumentPreviewDialog` 弹窗预览；支持图片、PDF、文本、DOCX、XLSX；不支持的类型显示下载按钮
- **与文档中心隔离**：Agent 上传的文件保存到 `data/agent-uploads`，创建 `source='agent_chat'` 的 `Document` 记录，文档中心列表只显示 `source='document_center'` 的文件
- **自动清理**：超过 `AGENT_FILE_RETENTION_DAYS`（默认 90 天，与 `DATA_RETENTION_DAYS` 一致）的 Agent 附件，由 `backend/src/tasks/cleanup.py` 每天自动删除物理文件和数据库记录；清理范围还包括过期文档、解析/提取结果、会话、任务与审计日志

### 5.12 文档中心已移除（v3.2.0 批处理工具化）

**2026-08-09（v3.2.0）文档中心已从前后端彻底删除**，其「解析工作台 / 信息提取 / 任务中心」能力由批处理通用工具取代（见 §5.27）：

- **前端删除**：`DocumentsLayout/DocumentView/ParseView/ExtractView/TaskView` 五个视图、路由 `/documents` 段、TopBar「文档中心」导航项（主导航只剩「智能助手」）、`documentStore/taskStore`、`api/documents.ts/tasks.ts`（含废弃的 `ChatView/HomeView/ToolView/AgentView.vue.bak` 旧 chat 链路一并清理）；`/documents` `/parse` `/extract` `/tasks` 路由重定向到 `/agent`
- **后端裁剪**：`db/models.py` 删除 `Folder/ParseResult/ExtractResult` 三模型（`Template` 保留表结构停用 UI）；`api/documents.py` 精简为仅 `/{doc_id}/download` 与 `/{doc_id}/preview`（Agent 附件链路依赖）；旧 `parse_document_task/extract_information_task` Celery 任务删除；Alembic 迁移 `c9e1f2a3b4d5` drop `folders/parse_results/extract_results` 三表
- **保留**：`documents` 表（`source='agent_chat'` 附件 + 下载/预览端点）、`tasks` 表与 Socket.IO 进度通道、Admin 数据看板（`/admin/*` 独立）、`document_parse`/`information_extract` 等单文件工具（被批处理工具复用）
- `Document` 表仍保留 `is_parsed`/`is_extracted` 布尔字段（决策：保留不用，减少迁移面）

### 5.13 系统状态探测与模型连通性测试

`GET /api/v2/system/status`：

- 4 秒超时探测默认对话模型对应的 `/v1/models` 端点
- 超时或不可达时标记 LLM 为未连接
- 返回 `ollama.connected`、`llm.connected`、`models` 供前端状态徽标使用

**模型连通性测试**：

- 设置页「可用模型池」每个模型右侧显示连通状态，页面加载后自动批量探测
- 提供「测试」按钮，可随时手动重新探测单个模型
- 后端 `POST /api/v2/models/available/{model_id}/test` 读取数据库存储的 API Key（解密后）进行探测
- `src/models/providers.py#test_connection` 优先通过 `httpx` 探测 `/v1/models` 与 `/api/tags`，再回退 OpenAI SDK，兼容 SiliconFlow、百炼等平台的模型列表接口

### 5.14 LLM 服务配置与模型接入

- **LLM 服务配置**：「模型配置」页面中 LLM 服务卡片支持编辑服务地址与默认对话模型，保存后写入 `SystemConfig`（`ollama_host`、`default_chat_model`）并同步到 `settings-store`
- **服务端默认模型同步**：`GET /api/v2/system/config` 对所有登录用户返回 `ollamaHost` 与 `defaultChatModel`；`App.vue` 加载时、`LoginView.vue` 登录成功后、`SettingsView.vue` 进入设置页时均会同步到 `settings-store`，避免普通用户因本地 localStorage 过期模型配置无回复
- **Agent 未指定模型时不传 model**：`agent-store.sendMessage` 仅在显式传入模型时才加入请求体；未指定时由后端使用 `default_chat_model`
- **不内置模型服务**：`docker-compose.yml` 不再包含 Ollama 服务，所有 AI 能力完全依赖用户在「可用模型池」中配置的 OpenAI-compatible 端点
- **支持任意 OpenAI-compatible 端点**：Ollama（`http://localhost:11434/v1`）、SiliconFlow（`https://api.siliconflow.cn/v1`）、阿里云百炼（`https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1`，需替换业务空间 ID 与地域）、DeepSeek、vLLM、OpenAI 等。只需配置 Base URL + API Key + 模型名即可。
- **自定义请求头**：`available_models.extra_headers` 字段存储 JSON 对象（如 `{"TSAK-Authorization": "应用密钥"}`），在 `build_chat_model()` 中通过 `model_kwargs={"extra_headers": ...}` 传入 `ChatOpenAI`，同时兼容标准 OpenAI 接口和甲方私有化网关。前端「可用模型池」添加/编辑模型时可在「自定义请求头」中填写。

### 5.15 API Key 加密密钥管理

- **加密位置**：用户在前端「可用模型池」输入的 API Key 以明文发送到后端，由后端 `backend/src/auth/api_key_encryption.py` 使用 Fernet 对称加密后存入 PostgreSQL `available_models.api_key`
- **密钥来源优先级**：
  1. 环境变量 `API_KEY_ENCRYPTION_KEY`（若设置且有效则优先使用）
  2. 文件 `${DATA_DIR}/logs/.api_key_fernet`（自动生成并持久化）
- **生产/迁移建议**：在 `.env` 或 docker-compose 中显式设置 `API_KEY_ENCRYPTION_KEY`，保证容器重建、换机部署或清理 volume 后仍能解密已有 API Key。生成方式：
  ```bash
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```
- **兼容性**：未设置环境变量时完全保持原有行为；已加密数据只要使用同一密钥（无论来自环境变量还是文件）即可正常解密

### 5.16 Admin 数据看板

- **后端接口**：`backend/src/api/admin.py` 挂载到 `/api/v2/admin`，包含：
  - `GET /api/v2/admin/overview`：用户数、活跃用户数、文档数、任务数、Agent 会话数统计
  - `GET /api/v2/admin/filter-options`：返回筛选维度选项（用户、来源、文件类型、任务状态、任务类型）
  - `GET /api/v2/admin/documents`：全量文档分页列表，支持 `search` / `fileType` / `source` / `isParsed` / `username` / `createdAfter` / `createdBefore`
  - `GET /api/v2/admin/tasks`：全量任务分页列表，支持 `search` / `status` / `type` / `username` / `createdAfter` / `createdBefore`
  - `GET /api/v2/admin/agent/sessions`：全量 Agent 会话分页列表，支持 `search` / `username` / `createdAfter` / `createdBefore`，仅返回消息数，不返回消息内容
- **权限控制**：所有接口强制 `Depends(require_admin)`，非 admin 用户访问返回 403
- **前端页面**：`src/views/AdminDashboardView.vue` 通过 `/admin/dashboard` 路由访问，路由守卫 `requiresAdmin` 会在非 admin 用户手动输入 URL 时重定向
- **筛选栏**：每个标签页顶部提供下拉筛选框，文档 tab 支持「所属用户 / 来源 / 创建时间」，任务 tab 支持「所属用户 / 状态 / 类型 / 创建时间」，会话 tab 支持「所属用户 / 创建时间」
- **数据范围**：返回跨用户元数据（文档名、任务状态、会话标题、消息数等），不暴露消息正文或文档原始内容

### 5.17 Agent 工具管理 Skill 化改造

借鉴 Claude Code 的 Tool/Skill/Plugin/MCP 分层思想，SoLa Agent 工具管理已完成以下改造：

**后端改造**

- `agent_tools` 表新增 Skill 化字段：`when_to_use`（何时使用）、`examples`（示例问题）、`variables`（变量定义）、`icon`、`color`、`is_clonable`、`usage_count`、`last_used_at`。
- 内置工具 `backend/src/agent_tools/builtins.py` 全部补充 Skill 化元数据，启动时自动同步到数据库。
- 新增工具模板库 `backend/src/agent_tools/templates.py`：合同风险审查、简历信息提取、会议纪要生成、邮件草稿生成、日报/周报生成、文档摘要、表格转 JSON。
- 新增 API（均挂载在 `/api/v2/admin`）：
  - `GET /tools/templates` / `GET /tools/templates/{id}`：模板列表与详情
  - `POST /tools/generate`：NL2Tool，根据自然语言描述生成工具配置草稿
  - `POST /tools/{tool_id}/clone`：克隆工具
  - `POST /tools/import`：从 JSON/Markdown 导入工具
  - `GET /tools/{tool_id}/export`：导出为 JSON 或 Markdown（Skill 格式）
  - `POST /tools/match`：增强匹配测试，返回匹配分数与命中原因
- 工具执行器 `backend/src/agent_tools/executor.py` 引入轻量治理 pipeline：
  - 输入参数按 `parameters` JSON Schema 校验（必填、类型；非必填参数的 `None` 值视为未提供，跳过类型校验）
  - 工具级权限检查：API 型工具禁止访问本地/内网地址（基础 SSRF 防护）
  - Prompt 型工具支持 `{{var|default}}` 变量插值
  - **Prompt 型工具文件引用自动读取（2026-08-13）**：params 中指向平台可访问文件（exports / agent-uploads / workspace / `ALLOWED_LOCAL_DIRS`，与 stats_analysis `resolve_input` 白名单口径一致）的路径，执行时由 `_load_prompt_file_refs` 只读读取内容（csv/xlsx 经 pandas 转表格文本，txt/md/json 读原文，单文件截断 12000 字符）注入 `user_content.file_contents`，供 LLM 直接分析——解决 `data_analysis(data_ref=/data/exports/xxx.xlsx)` 等 Prompt 工具拿不到文件内容、要求用户手动粘贴的问题；越界/不存在/不可读类型跳过并在返回值记录原因，绝不写文件
  - 执行后自动更新 `usage_count` / `last_used_at`
  - 结果标准化（未命中 response_schema 时自动包装）
- **MCP 运行时发现与执行**：
  - 新增 `backend/src/mcp_client/` 模块，基于官方 `mcp` Python SDK 封装 stdio/sse transport 连接、工具发现与调用
  - `POST /api/v2/admin/mcp-servers/{id}/discover` 真实连接 MCP Server，调用 `list_tools()`，将每个工具转换为 `agent_tools` 记录（`implementation_type="mcp"`）
  - 转换后的工具 `runtime_config` 记录 `mcp_server_id` 与 `mcp_tool_name`；执行时通过 `call_tool()` 调用外部 Server
  - 删除 MCP Server 时，关联的 MCP 工具自动停用
  - 前端新增 `McpServersView.vue` 与 `/admin/mcp-servers` 路由，TopBar 设置下拉新增「MCP Server 管理」入口
  - `ToolForm.vue` 支持展示 MCP 工具，禁止修改实现类型，参数 Schema 来自 MCP Server 的 `inputSchema`

**前端改造**

- `src/views/AgentToolsView.vue` 全面重构：
  - 顶部 NL2Tool 自然语言创建入口
  - 卡片视图 + 列表视图切换
  - 工具卡片展示图标、主题色、描述、调用次数、优先级、启用开关
  - 新增工具分步向导：步骤1选择模板 → 步骤2填写配置 → 保存
  - 一键克隆、导入、导出 JSON/Markdown
  - 调用沙盒：选择工具、填入参数、显示模型路由、执行并查看原始输出
  - 匹配测试显示综合分数与命中原因
  - 工具按 `scope` 分类管理：卡片与列表视图展示「本体专属」徽标及归属本体，筛选栏支持按作用域（通用/本体专属）过滤
- `src/components/agent-tools/ToolForm.vue`：
  - 表单按 `el-collapse` 分组折叠（基础信息/触发与发现/实现与路由/Schema/高级设置）
  - 按 `implementation_type` 动态显示字段（Prompt 显示 instructions；Function 显示 module/function/文件类型；API 显示 URL/method/headers/超时）
- `src/components/agent-tools/SchemaEditor.vue`：JSON Schema 可视化编辑器，支持添加/删除字段、类型选择、必填勾选，可切换原始 JSON 编辑。
- `src/components/agent-tools/DynamicIcon.vue`：根据图标名动态渲染 Element Plus 图标。

**迁移文件**

- `backend/alembic/versions/81760c3d836d_enhance_agent_tools_for_skill_market.py`：扩展 `agent_tools` 表字段。
- `backend/alembic/versions/0f51558ba388_add_mcp_server_configs.py`：新增 `mcp_server_configs` 表。
- `backend/alembic/versions/b3d9f2a17c54_add_scope_to_agent_tools.py`：为 `agent_tools` 新增 `scope`/`bound_ontology` 作用域字段。

**配置指南**：详见 `docs/Agent工具配置说明.md`，涵盖 Skill / Function / API / MCP / Function Calling 的设计理念、配置字段、分步教程与真实案例。

### 5.18 前端生产构建与缓存策略

前端使用 Vite 构建，构建产物中 JS/CSS 文件名包含内容哈希（如 `index-C5a450W4.js`），可安全长期缓存；`index.html` 则通过 `Dockerfile` 中的 nginx 配置显式禁用缓存，避免发版后浏览器仍加载旧入口：

```nginx
location = /index.html {
    add_header Cache-Control "no-store, no-cache, must-revalidate, proxy-revalidate";
    add_header Pragma "no-cache";
    add_header Expires "0";
    try_files $uri =404;
}
```

- 开发环境（`npm run dev`）无缓存问题。
- Docker 部署更新前端后，执行 `docker compose up -d --force-recreate frontend` 即可生效；用户端刷新页面会重新请求最新 `index.html`，并加载新的 hash 资源。
- **前端镜像构建两条路径**（2026-08-13）：
  - **方案 A（完整构建，正常网络/CI）**：`docker build -t sola-frontend:latest .`——镜像内 node 阶段 `npm install`（已配置 `registry.npmmirror.com`）+ `npm run build` 再进 nginx 阶段。
  - **方案 B（受限网络环境，当前机器正式方案）**：Docker Desktop 构建网络被系统代理（Clash）掐断时，镜像内 `npm install` 无论 npmjs 还是 npmmirror 都 `EIDLETIMEOUT`（宿主机 `npm ping npmmirror` 正常，纯 Docker 网络层问题，见已知问题 #21）。改用 `npm run build`（宿主机）→ `docker build -f Dockerfile.frontend-dist -t sola-frontend:latest .`——直接打包宿主机 dist，nginx 配置与方案 A 完全一致（`/api/`、`/socket.io/` 反代 backend、`index.html` 禁缓存头、`client_max_body_size 2G`）。
  - 根目录 `.dockerignore` 已排除 `daochu` 等大目录防 build context 膨胀。

### 5.19 全局 UI 设计系统改造

前端已按根目录 `DESIGN.md` 完成全局样式与设计系统落地：

- **CSS 变量体系**：新增 `--bg-0/1/2/3`、`--border-*`、`--teal`/`--teal-dim`/`--teal-glow`、`--t1/t2/t3/t4`、`--shadow-*`、`--r-sm/md/lg/xl` 等 token，覆盖背景、边框、文字、阴影、圆角
- **排版系统**：基础字号 13px，历史会话标题等低至 10px；使用 Noto Sans SC / PingFang SC / Microsoft YaHei 字体栈
- **TopBar**：S 徽章 + "SOLA 多模态本地AI助手" 文字，主导航仅保留「智能助手」「文档中心」
- **AgentView 会话侧边栏**：简洁白色背景，会话标题 10px，创建新聊天按钮使用 SVG 图片 `src/assets/images/创建新聊天.svg`
- **消息气泡**：AI 消息使用 bg-1 卡片，用户消息使用 bg-3，深度思考面板独立折叠
- **组件规范**：按钮、输入框、开关、下拉菜单、树节点、文件卡片、工具卡片等均按 DESIGN.md token 重新校准

### 5.20 本体论驱动 Agent（Ontology）

新增 `backend/src/ontology/` 模块，用于将复杂业务知识编码为 OWL 本体，Agent 根据本体检索结果生成结构化执行计划，替代完全自由的 ReAct 推理。

**核心流程**：

1. **查询分类**（`classifier.py`）：用户 query 经规则分类为 `simple` / `medium` / `complex`；复杂查询根据关键词路由到对应业务本体，其余仍走原有 ReAct。
2. **流程解析**（`engine.py`）：`OntologyEngine` 加载 `.ttl` 本体，通过 SPARQL 提取 `ReviewProcess` 及其排序后的 `ReviewStep`；`.ttl` 先经 rdflib 转 RDF/XML 兼容 Owlready2，未指定 IRI 时自动探测。
3. **计划生成**（`planner.py`）：将本体步骤转换为执行计划，支持 `tool` / `user_input` 两类步骤、`{{var}}` 变量插值、`options`/`validation` 表单定义。
4. **状态机执行**（`fsm.py`）：`run_plan_fsm_stream` 顺序执行工具步骤，遇到 `user_input` 时暂停并持久化到 `ontology_session_states` 表；用户回复后恢复执行，最终输出结果。
5. **执行包装**（`api/agent.py`）：`/api/v2/agent/chat` 在复杂查询时动态解析 `process_iri` 对应的本体命名空间、加载本体、生成计划、流式执行；任意环节失败自动降级到 `create_react_agent`。
6. **前端表单交互**（`AgentView.vue` / `agent.ts`）：SSE 收到 `type: "form"` 时渲染选择框/文本框，用户提交后作为普通 chat 消息回传，FSM 恢复执行。
7. **本体维护**（`maintenance.py` / `patch.py`）：admin 可通过自然语言指令让 LLM 生成本体补丁（add_class / add_data_property / add_step 等），系统生成候选文件、计算 diff、验证一致性、备份并应用；支持回退。
8. **生产级辅助**（`metrics.py` / `retry.py` / `concurrency.py`）：提供轻量内存指标、异步重试、per-session 与 per-ontology 并发锁，并已接入 engine / fsm / executor / maintenance。

**数据库模型**：

- `ontologies`：本体元数据（namespace、version、file_path、status、is_system）
- `ontology_changes`：变更提案历史（operations、diff、candidate_path、backup_path）
- `ontology_session_states`：FSM 状态持久化（plan、context、current_step_index、waiting_for）

**注意事项**：

- 内置多业务本体：`contract_review.ttl`（合同审查）、`procurement_review.ttl`（采购审查）与 `doc_pipeline.ttl`（文档批量处理可选剧本，12 步：解压→密码幂等重试→分拣→批量解析/提取→失败重试→汇总，见 §5.27）；`ppt_design_flow.ttl` 已移除（2026-08-10，见下条）；启动时自动复制到数据目录并写入 `ontologies` 表。
- **已移除（2026-08-10）——PPT 设计生成流程（`ppt_design_flow.ttl`，10 步）**：原流程为 需求确认 → 主题选择（8 套预置主题 + 自定义）→ 设计文档（`pptx_design_doc`）→ 设计确认 → 内容大纲（`pptx_outline_gen`）→ 大纲确认 → 页面编写（`pptx_page_writer`，输出 JSON 页面包）→ 校验（`pptx_generate` 的 `check_only` 模式）→ 审查修复（`pptx_result_handler` 输出 ok/retry）→ 定稿转换（`pptx_finalize` 按 ok/retry 选择页面包、注入主题、文件名取演示标题）；路由规则原为「演示文稿名词（ppt/幻灯片/演示文稿）+ 创建动词（做/生成/制作等）」组合，避免"看看这个ppt"类查询误入。该本体及配套工具已整体移除：`classifier.py`/`llm_classifier.py` 的 PPT 路由关键词、`main.py` 注册块均已删除（`pptx_generate` 原新增的 `package`/`check_only` 参数说明一并删除）；`api/agent.py` 的 `_enrich_fsm_chunk` 为 FSM `tool_result` 事件补充 `generated_files` 下载链接的能力仍保留，供其他流程产物使用。
- 本体文件变更后需调用 `OntologyEngineCache.invalidate()` 使引擎缓存失效；维护操作会自动失效。
- 复杂查询分类采用「LLM 分类 + 规则兜底」混合模式：开启 `LLM_CLASSIFIER_ENABLED` 时优先使用 LLM，失败/低置信度/未开启时回退规则分类。
- FSM 使用 per-session 执行锁，防止同一会话被并发恢复/执行；状态持久化在 `ontology_session_states` 表，支持多轮对话断点续传。
- `OntologyEngineCache` 提供带 TTL（默认 300s）、全局加载信号量、重试机制的异步缓存，避免多请求重复加载同一本体；维护操作后会自动失效缓存。
- 本体维护支持自然语言生成提案、Diff 预览、确认应用、版本回退；前端「本体管理」页面可查看流程步骤、指标、变更历史、Diff 详情并一键回退。
- 新增 `/api/v2/admin/ontology-metrics` 监控端点，输出 FSM 执行、引擎缓存、本体维护等计数指标。
- 已补充回归测试：`tests/test_ontology_classifier.py`、`test_ontology_engine.py`、`test_ontology_maintenance.py`、`test_ontology_poc.py`（共 18 项通过）。
- 数据库初始化兼容 Alembic：`src/db/engine.py` 检测到 `alembic_version` 表存在时跳过 `create_all`；否则创建表并自动 `alembic stamp head`，确保 Docker 首次启动与迁移共存。
- 执行计划内部工具调用仍依赖 `agent_tools` registry。

### 5.21 LLM 查询分类器

复杂查询路由已从纯规则分类升级为「LLM 分类 + 规则兜底」的混合模式。

**开启方式**

- 环境变量 `LLM_CLASSIFIER_ENABLED=true` 开启，默认关闭以保持原有行为。
- `LLM_CLASSIFIER_TASK_TYPE` 指定使用的模型路由任务类型（默认 `classification`），为空则依次尝试 `chat` 路由、首个可用模型。
- `LLM_CLASSIFIER_THRESHOLD` 为置信度阈值（默认 `0.7`），低于阈值自动降级到规则分类。
- `LLM_CLASSIFIER_MAX_TOKENS` 控制单次分类输出长度（默认 `256`）。

**实现路径**

- `backend/src/ontology/llm_classifier.py#classify_with_llm`：使用轻量 System Prompt 要求模型输出 JSON `{query_class, process_iri, reason, confidence}`。
- `backend/src/ontology/classifier.py#classify_query_async`：异步入口，优先调用 LLM 分类器，失败/低置信度/未开启时回退规则分类。
- `src/api/agent.py` 在 SSE 事件流中调用 `classify_query_async(query, db)`，complex 且返回 `process_iri` 时直接进入本体驱动路径。

**降级策略**

- 未开启 LLM 分类器 → 规则分类。
- 规则已判定为 `simple` 的问候/常识查询 → 绕过 LLM，降低调用成本。
- 模型未配置/调用异常/JSON 解析失败/置信度不足 → 全部降级到规则分类器。
- 本体驱动路径执行失败 → 降级到 ReAct，保持原有体验。

### 5.22 Prometheus 监控端点

本体论模块的内存计数器已接入 `prometheus-client`，并新增 `/metrics` 端点供 Prometheus 抓取。

**指标来源**

- `src/ontology/metrics.py` 维护 9 项计数器：
  - `ontology_fsm_started_total`
  - `ontology_fsm_completed_total`
  - `ontology_fsm_failed_total`
  - `ontology_fsm_waiting_input_total`
  - `ontology_maintenance_proposed_total`
  - `ontology_maintenance_applied_total`
  - `ontology_maintenance_reverted_total`
  - `ontology_engine_cache_hits_total`
  - `ontology_engine_cache_loads_total`
- 调用 `get_metrics().inc(name)` 会同时递增内存计数器与 Prometheus Counter。
- `/metrics` 端点返回 Prometheus exposition 格式，包含上述指标及 `prometheus-client` 默认注册的进程/CPU/GC 指标。

**依赖与部署**

- 新增依赖 `prometheus-client>=0.20`，已写入 `pyproject.toml`、`requirements.txt` 及增量 Dockerfile。
- 默认 `/metrics` 公开访问，便于 Prometheus 抓取；如需鉴权，可在 Nginx 或 Prometheus scrape config 中配置 basic auth。
- 原有 `/api/v2/admin/ontology-metrics` JSON 端点继续保留，供前端「本体管理」页面展示。

### 5.23 并发控制与压测

本体论模块已在关键路径引入并发控制，并补充了回归压测。

**并发控制机制**

- `src/ontology/concurrency.py`：
  - `get_session_lock(session_id)`：每个 FSM 会话一把 `asyncio.Lock`，防止同一会话被并发恢复或重复执行。
  - `get_ontology_lock(ontology_id)`：本体维护写锁，防止并发 apply/revert 同一本体。
  - `get_load_semaphore(max_concurrent=4)`：全局限制本体并发加载数量，避免 IO  Burst。
- `src/ontology/retry.py`：`run_with_retry` 为工具调用、本体加载等提供指数退避重试。

**压测覆盖**

新增 `tests/test_ontology_concurrency.py`：

- `test_session_lock_prevents_concurrent_execution`：同一 session 并发启动 FSM，第二个请求被锁拒绝。
- `test_concurrent_multi_session_fsm_recovery`：3 个独立 session 并发启动并暂停在 `user_input`，再并发恢复，全部正常完成。
- `test_concurrent_ontology_engine_cache_loads_once`：20 个并发请求加载同一本体，仅实际加载 1 次，其余 19 次为缓存命中。

**使用建议**

- FSM 调用方应保证同一会话的请求串行化；若前端/网络重试导致并发，`run_plan_fsm_stream` 会返回友好的锁冲突提示。
- 本体维护操作（apply/revert）建议由单 admin 串行操作，或在前端增加操作状态锁，避免后端锁等待。

### 5.24 Markdown 代码块渲染优化

前端 `MarkdownRenderer.vue` / `ChatMessage.vue` 对代码块渲染做了以下调整：

- 代码块内容区固定 `max-height: 200px`，超出时内部纵向滚动，避免长代码撑开消息气泡。
- 关闭自动折叠行为，用户可点击代码块头部手动折叠/展开。
- 保留复制按钮与语言标签显示。

### 5.25 前端生产构建缓存增强（增量更新）

针对 Docker 增量更新场景，`Dockerfile.frontend-update` 与 Nginx 配置做了以下强化：

- 复制新 `dist` 前执行 `rm -rf /usr/share/nginx/html/*`，避免旧产物与新产物共存。
- 为 `index.html` 增加 `etag off` 与 `if_modified_since off`，并给 `Cache-Control / Pragma / Expires` 响应头追加 `always`，确保禁用缓存头对 200/304 均生效，防止浏览器复用旧入口。

### 5.26 自然语言生成本体

admin 可在「本体管理」页面通过自然语言描述直接生成新的业务本体。

**后端**

- `backend/src/ontology/generator.py#generate_ontology_from_description`：调用 LLM 输出完整 Turtle，写入临时 `.ttl` 文件，使用 `OntologyEngine` 校验存在 `ReviewProcess` 与 `ReviewStep` 后再落盘。
- **工具复用注入**：创建时可传 `tool_ids` 指定优先复用的通用工具；后端 `_load_reuse_tools` 加载全部 `scope=general` 工具与选中工具的完整定义（描述 + 参数 Schema），`_build_tools_context` 注入生成 Prompt，引导 LLM 优先复用已注册工具名而非编造占位名。
- `backend/src/api/ontologies.py` 新增 `POST /api/v2/admin/ontologies`：接收 `{name, namespace?, description, instruction, tool_ids?}`，优先使用 `ontology_generation` 任务路由，未配置则回退到 `chat` 路由。
- 生成成功后写入 `ontologies` 表（`is_system=false, status=active`），并在 `ontology_changes` 中记录 `change_type="create"` 审计。

**前端**

- `src/views/OntologyView.vue` 新增「新建本体」对话框，填写名称、命名空间、描述与流程要求后调用 `ontologyApi.create()`；「复用工具」多选下拉从 `GET /api/v2/admin/tools` 加载并仅列出 `scope=general` 工具，选中项作为 `tool_ids` 提交。
- 生成成功后自动刷新本体列表并选中新生成的本体。

### 5.27 文档批量处理工具链（v3.2.0，文档中心工具化）

**定位**：6 个独立的通用能力工具（`scope=general`，参与自由对话匹配），是单文件工具的「大规模/多轮」版本——一次执行循环处理大量文件，结果**存储**（`workspace/{job_id}/` + `manifest.json` 中间区）或**输出**（`export_file()` 收敛到 exports 下载卡片）。工具各自独立可用、可自由组合，**不依赖任何编排器**（ReAct 链式调用与 doc-pipeline 剧本只是两种可选用法）。

| tool_id | 名称 | 说明 | task_type |
|---|---|---|---|
| `archive_unpack` | 压缩包解包 | zip/tar/7z/rar 解包到工作区；加密检测/密码重试、Zip Slip/压缩炸弹拦截、危险扩展名隔离、嵌套包递归；幂等（job_id 续用且已解压过则跳过） | unpack |
| `file_sort_rename` | 文件分拣重命名 | 三级分拣（扩展名规则→magic bytes→LLM 精读）+ 按内容标题/日期重命名；`dry_run` 预览；**可选工具**（"先分拣再解析"由 batch 的 `file_filter` 覆盖，不强制） | sort_rename |
| `batch_parse` | 批量解析 | 规则解析优先（PDF/DOCX/Excel）+ 图片视觉模型降级链；单文件失败不阻塞整批；`only_failed` 重试 | parse |
| `batch_extract` | 批量信息提取 | 按 `fields` 定义批量提取 JSON，完成后自动聚合 xlsx 交付 | extract |
| `task_manage` | 任务管理 | list/status/retry/cancel 批处理作业（读 Task 表 + manifest） | — |
| `pipeline_finalize` | 批处理汇总报告 | 汇总 manifest 生成 Markdown 报告 → `export_file()` 下载卡片 | — |

**关键机制**：
- **双入口参数**：每个批处理工具支持「直接入口」（`file_path` / `file_id` / `files` 列表）与「组合入口」（`job_id` 续用前序工具的工作区）；`fields` 兼容字符串（逗号分隔）与 list[dict]
- **`wait` 参数**（默认 `true`）：`true` 提交 Celery 任务后轮询 Task 表直到完成（`_batch_utils.wait_task`，超时 `BATCH_TOOL_TIMEOUT` 默认 1800s）；`false` 秒回 `{job_id, task_id}` 由 `task_manage` 异步跟进
- **workspace 数据契约**：`{DATA_DIR}/workspace/{job_id}/{inbox,sorted,results}/manifest.json`；manifest 是唯一事实源（文件清单/状态/统计/历史）；`_workspace.py` 提供 create/load/save/update/`workspace_summary`（紧凑摘要防上下文膨胀）；workspace 目录**不进** `_extract_generated_files` 白名单（中间区），最终交付物经 `export_file()` 进 exports（交付区）；工具文件路径白名单（`archive_unpack.py#resolve_input`）含 `workspace_dir`，可对解压后的 inbox/sorted 等中间区直接回读分拣（2026-08-10，详见 §5.10）
- **Celery 任务**：`src/workers/pipeline_tasks.py`（`unpack_archive_task` / `batch_parse_task` / `batch_extract_task`），结果写 manifest 不写业务表；**必须在 `celery_app.py` 显式 import**（见已知问题 #22）
- **FSM 心跳**（`fsm.py`）：工具步骤执行时 `asyncio.wait` 竞速 + 每 `FSM_HEARTBEAT_INTERVAL`（默认 15s）yield 心跳 content 保活 SSE，前端永不触发 300s 静默中断；秒级工具不触发，既有 3 个本体行为不变
- **planner JSON 路径**：`render_step_parameters` 支持 `{{var.key1.key2}}` 从 JSON 字符串提取嵌套字段（剧本步骤间传递 job_id）
- **可选剧本 `doc_pipeline.ttl`**：12 步线性剧本（来源确认→解压→密码确认/幂等重试→分拣预览/确认/执行→字段收集→批量解析→批量提取→失败重试→汇总），classifier 关键词「解压/压缩包/批量解析/批量提取/分拣/整理文件」+ 压缩包名词×处理动词组合路由；`next_action` 等分支逻辑仅存在于剧本层，工具层已通过自包含参数绕开线性约束
- **配置项**（`config.py`）：`workspace_retention_days`(7) / `unpack_max_bytes`(10GB) / `unpack_max_files`(5000) / `unpack_max_depth`(2) / `batch_tool_timeout`(1800) / `batch_file_timeout`(120) / `sort_llm_enabled` / `sort_llm_concurrency`(3) / `allowed_local_dirs`(`/data/local-inbox`) / `fsm_heartbeat_interval`(15)
- **依赖**：`py7zr` / `rarfile`（三处同步：pyproject + requirements + 增量 Dockerfile）；镜像系统包 `p7zip-full` / `unar`
- **清理**：`cleanup.py` 新增 `cleanup_old_workspaces()`（按 `workspace_retention_days` 删过期 job 目录）

### 5.28 SOLA's Computer — Agent 右侧工作区面板（v3.2.0）

智能助手（`AgentView`）右侧的可视化工作区（组件 `AgentPanel.vue`，入口为会话头部 Monitor 按钮，`agentStore.panelOpen` 控制开合），把智能体的「思考与执行过程」从黑盒变为可见、可交互的工作台。面板宽度为视口 **40%**（`min-width: 380px` 保留；2026-08-10 由 60% 收窄，让位给对话区）。**4 个 tab**：

| Tab | 内容 | 数据源 |
|---|---|---|
| 文件 | 本会话上传的文件（点击预览） | `session.uploadedDocs` + 消息 `attachments` |
| 执行 | **工具时间线 + 详情 + 断点输入**（原「清单」已并入）：工具调用序列（执行中●/成功✓/失败✗）、点击展开输出/错误、⏸ 流程断点输入区 + 停止按钮 | `executionStore`（pushToolCall/pushToolResult/`rebuildFromMessages` 从持久化消息重建）+ `flowWaiting` |
| 工作区 | 批处理作业中间产物文件树（inbox/sorted/results + manifest 统计），**自动关联当前会话的 tool_result 事件携带的 `job_id`**（下拉选择作业），无批处理作业时显示引导文案 | `GET /api/v2/agent/workspace/{job_id}/tree` + `/file`（realpath 防穿越） |
| 产物 | 会话全部「生成文件」聚合列表（下载/预览） | `GET /api/v2/agent/sessions/{id}/artifacts`（从 `agent_sessions.messages` 的 `generated_files` 聚合去重） |

**后端支撑**：
- SSE `tool_result` 事件新增 `job_id` 字段（ReAct 路径 `api/agent.py` 内联提取 + FSM 路径 `_enrich_fsm_chunk`，从 `data.job_id` 或 `data.result.job_id`），前端持久化到消息 `job_id` 字段，工作区 tab 据此自动关联
- `src/api/workspace.py`：`GET /api/v2/agent/workspace/{job_id}/tree`（递归目录树，深度≤5/条目≤2000）与 `/{job_id}/file?path=&preview=`（文本/图片 base64 预览；realpath 校验防穿越），挂载到 `/api/v2/agent/workspace`
- `agent_sessions.py` 新增 `GET /{session_id}/artifacts`
- **执行 tab 配对协议**（2026-08-10）：`executionStore.pushToolCall` 以 `toolCallIdOf`（`id → tool_call_id → data.id → data.exec_id → data.tool_id`）标识工具调用，`pushToolResult` 以 `tool_call_id`（ReAct）或 `data.exec_id`（FSM）精确配对后置为 success/error，无匹配时沿用最近 calling 步骤的工具名（完整协议见 §5.2）
- **产物 tab 实时同步**（2026-08-10）：产物 tab 的 watch 从仅 `currentSessionId` 扩展为 `[currentSessionId, generated_files 签名]`，tool_result 到达即自动重新拉取 `/agent/sessions/{id}/artifacts`，无需刷新浏览器；**落库竞态修复**（2026-08-10）：tool_result push 触发 watch 时 `saveSession` 的 PUT 尚未落库会读到旧数据，改为 `localArtifacts()` 本地聚合优先展示（与后端聚合逻辑等价）+ 与后端对账、缺失时延迟 600ms 重试一次

**高亮联动**：消息气泡工具卡片 ↔ 执行 tab 列表 ↔ 执行详情共享同一选中态（`agentStore.activeToolCallId` ↔ `executionStore.activeStepId`）。

**明确不移植**（Lumi 专题中的另一套代码库机制）：沙箱执行、`delivery_report` 自检、`debug_info` 持久化、`agent_tasks` 表——SOLA 以「工具产物 export_file() 收敛 + agent_sessions 消息持久化 + Task 表」替代。详见 `update/SOLA's Computer（AgentPanel 右侧工作区）改造设计.md`。

---

## 6. 已知问题与注意事项

1. **bcrypt 原生 API**：密码哈希直接使用 `bcrypt.hashpw` / `bcrypt.checkpw`，不依赖 passlib；`pyproject.toml` 已移除 `passlib` 依赖
2. **Windows 事件循环**：uvicorn 0.49 在 Windows 上默认返回 `ProactorEventLoop`，与 psycopg 不兼容。`backend/run.py` 通过 monkey-patch `uvicorn.loops.asyncio.asyncio_loop_factory` 强制返回 `asyncio.SelectorEventLoop`（已在 `run.py` 处理）
3. **模型首次加载延迟**：本地模型首次加载到显存需 10-30 秒。通过「模型预热」功能缓解
4. **PDF/DOCX 解析**：纯本地方案下，非图片格式由 `pymupdf`/`python-docx` 直接处理
5. **旧数据 user_id**：历史数据的 `user_id` 为 NULL，管理员可手动分配或通过脚本批量填充
6. **SINGLE_USER_MODE**：生产环境如不需要多用户，设置 `SINGLE_USER_MODE=true` 可简化部署
7. **数据库初始化宽容**：开发环境数据库不可用时，后端仍可启动（返回 503）
8. **Worker 连接池清理**：`backend/src/workers/document_tasks.py` 中每个 Celery 任务结束后调用 `await engine.dispose()`，避免 `async_to_sync` 跨 event loop 复用 asyncpg 连接导致 `cannot perform operation: another operation is in progress`
9. **格式转换已废弃**：前端文档中心已移除「格式转换」入口，后端 `/documents/{id}/convert` 接口、`convert_document_task` Celery 任务、`ConvertResult` 模型及 `convert_results` 表已通过 Alembic 迁移 `97f445866cd2_drop_convert_results_table.py` 清理完毕。格式转换功能由解析工作台输出 markdown/json 覆盖
10. **Worker 镜像需单独构建**：`docker-compose.yml` 中 `worker` 服务使用镜像 `sola-worker:latest`，修改后端代码后需要单独执行 `docker build -t sola-worker:latest backend/`，否则 worker 会运行旧代码导致任务失败
11. **安全部署**：生产环境必须设置强 `SECRET_KEY` 并关闭 `SINGLE_USER_MODE`；后端已内置安全响应头、IP 速率限制、CORS 默认收紧、文件上传白名单、模型测试 SSRF 防护。当前 `docker-compose.yml` 已默认 `SINGLE_USER_MODE=false`
12. **admin 全量数据看板已实现**：后端 `/api/v2/admin/*` 接口统一使用 `Depends(require_admin)`，前端 `/admin/dashboard` 页面仅 admin 可访问；返回数据为跨用户元数据（文档名、任务状态、会话标题、消息数等），不暴露消息正文与文档原始内容
13. **服务间调用走 Docker 网络**：`docker-compose.yml` 已定义 `Sola_network`，后端/Worker/数据库/缓存均通过服务名互相访问；前端 WebSocket 默认使用 `window.location.origin`，生产环境 Nginx 同时代理 `/api/` 与 `/socket.io/` 到 backend（已开启 WebSocket upgrade 头），部署到其他电脑时无需硬编码后端地址
14. **电力审计模块已移除**：包括 `backend/src/power/`、`backend/src/api/power_audit.py`、前端 `PowerAudit*.vue`、Milvus（etcd/minio/standalone）基础设施及相关依赖
15. **本体论驱动 Agent**：已实现合同审查、采购审查两类内置本体（PPT 设计生成类已移除（2026-08-10））；复杂查询分类采用「LLM 分类 + 规则兜底」混合模式；admin 可通过「本体管理」页面用自然语言生成新本体或维护现有本体，维护变更需 admin 确认后应用，避免自动覆盖生产本体
16. **Docker 首次启动数据库初始化**：`src/db/engine.py` 会检测 `alembic_version` 表。若已存在则信任 Alembic 迁移；若不存在则使用 SQLAlchemy `create_all` 建表并自动 `alembic stamp head`。生产环境仍建议先执行 `docker compose run --rm backend python -m alembic upgrade head` 再启动后端
17. **kimi_ppt_dsl.pyz 依赖运行环境**：**已移除（2026-08-10）——PPT 生成工具已整体移除**。原描述：PPTX 转换器 pyz 仅打包自身代码与字体，第三方依赖（`ruamel.yaml`、`python-pptx`、`latex2mathml`、`Pillow`、`lxml`、`matplotlib`、`fontTools`）由后端容器的 Python 环境提供，已写入 `backend/requirements.txt` 与 `backend/Dockerfile.update` / `Dockerfile.worker-update`。自建镜像或迁移环境时若缺这些依赖，`pptx_generate` 会报 `ModuleNotFoundError`（2026-07-20 曾因增量镜像未包含这三个包导致该故障，重建 backend/worker 镜像后恢复）
18. **PPT 页面 YAML 自动清洗**：**已移除（2026-08-10）——PPT 生成工具已整体移除**。原描述：`pptx_generate.py#sanitize_page_yaml` 在落盘 .page 前自动修正 LLM 产生的非法键（三层清洗——元素通用层/文本内容层/形状层），覆盖 15+ 类已知幻觉键与必填字段补缺。checker 对未知键仅报 WARNING，但 converter 对 `fontWeight`/`shapeType`/`cornerRadius` 等键致命失败、缺失 `shapeName` 则 ERROR 阻断；清洗层确保转换成功率。新增 PPTD 非法键时需同步更新清洗器 + `builtins.py` 禁用键指令 + `PPTD_GUIDE.md`。
19. **Docker 卷已标准化**：`agent-uploads` 与 `exports` 已从 Windows 绝对路径 bind mount 改为 Docker 命名卷，`docker-compose.yml` 可跨平台直接部署，无需修改路径。
20. **产物下载依赖白名单目录**：平台只认 `settings.exports_dir` 与 `settings.agent_uploads_dir` 内的文件——工具生成的产物必须写入 `exports_dir`（本地开发未设 `DATA_DIR` 时已由 `model_post_init` 统一为绝对路径 `backend/data`）；`pdf_tools` 等接受 `output_path` 的工具已做越界回退 + 告警。排查「生成了但无下载」：看后端日志 `疑似产物路径无法下载` 的 warning，或前端 tool_result 卡片的 notice 提示（见 `docs/founction/Agent工具配置说明.md` 第 12 章）。
21. **Docker Desktop 代理构建坑**：本机开系统代理（Clash 7890/7892）时，Docker Desktop 自动配置构建代理 `http.docker.internal:3128`，apt/pip 大文件下载被掐断导致 `docker build` 反复失败（Connection failed / 502 / connection forcibly closed，与 aliyun/tuna 源无关，两源实测可达）。**构建 backend/worker 必须带 `--build-arg HTTP_PROXY= --build-arg HTTPS_PROXY= --build-arg ALL_PROXY= --build-arg "NO_PROXY=*"`**，或直接用根目录 `build-images.ps1`（已封装，构建失败红字中止不会误用旧镜像）。不要改 Docker Desktop 配置关代理（`ProxyHTTPMode: manual` + 空值实测不生效；多次强杀/重启 Docker Desktop 会引发崩溃循环，需 `wsl --terminate docker-desktop` 干净重置恢复）。永久方案：Docker Desktop → Settings → Resources → Proxies 关闭自动检测后重启。
22. **Celery 任务模块必须显式 import**（2026-08-09 批处理工具 E2E 走查发现）：`celery_app.py` 的 `app.autodiscover_tasks(["src.workers"])` 只发现 `<包名>.tasks` 模块，**不会**自动加载 `src.workers` 包内的其他模块（如 `pipeline_tasks.py`）。新增任务模块后必须在 `celery_app.py` 末尾显式 `import src.workers.<模块>`，否则 worker 启动正常（不报错）但投递的任务卡 pending，worker 日志报 `KeyError: '<task name>'`。
23. **backend/worker 数据卷必须一致**（2026-08-09 E2E 走查发现）：backend 与 worker 容器各自挂载命名卷，**新数据目录必须同时加到两个服务的 volumes**，否则出现「backend 能写、worker 读不到」的诡异故障（如解压任务报 `manifest 不存在: /data/workspace/...`，因为 worker 容器没有 `workspace_data` 卷；解压源文件 `file not found`，因为 worker 缺 `agent_uploads_data` 卷）。2026-08-09 已补齐：backend/worker 均挂 `uploads/agent-uploads/parse-results/exports/logs/workspace` 六个卷。**注意 worker 不执行 main.py lifespan，目录不会自动预创建**，依赖命名卷自动建目录。
24. **上下文管理（2026-08 三阶段）注意事项**：
    - `event_stream` 闭包变量遮蔽：函数内对 `messages` 重新赋值（自动压缩分支）会使其成为局部变量，未触发压缩时访问外层变量抛 `UnboundLocalError`（SSE 500）——已在开头显式绑定 `stream_messages`/`stream_query`；**改 `event_stream` 时不要在压缩分支外直接赋值给 `messages`/`query`**。
    - 大工具结果落盘（`exports/_context/`）依赖 exports 卷可写；落盘失败会自动降级为内联展示，不中断对话（`_try_externalize`）。若长期不用该功能可设 `CONTEXT_AUTO_COMPACT_ENABLED=false`，落盘功能随 `context_large_result_threshold` 调大而几乎不触发。
    - 自动压缩使用 `summarize` 任务路由（2026-08-29 起 seed 不再预置，需在「模型配置」手动配置），未配置时回退 `chat` 路由；短对话/低 token 时摘要开销可能大于原文（属预期，长对话才有收益）。
    - 压缩会 `adelete_thread` 重建 checkpoint 线程；FSM 暂停/恢复状态在 `ontology_session_states` 表（独立于 checkpoint），不受影响。
    - `context_*` 配置项调整后需重建 backend/worker 镜像生效。

---

## 7. 常用命令

```bash
# 前端（根目录）
npm run dev          # 开发服务器（端口 6577）
npm run build        # 生产构建

# 后端（backend/ 目录）
cd backend
python run.py        # 启动后端（端口 9553，含热重载 + Windows EventLoop monkey-patch）
uvicorn src.main:asgi_app --host 0.0.0.0 --port 9553  # 直接启动

# Celery Worker
celery -A src.workers.celery_app worker -l info

# Docker 基础设施（完整部署）
docker compose up -d

# 完全重新部署所有服务
docker compose up -d --build

# 一键重建 backend/worker 镜像并重启容器（推荐；已封装 Docker Desktop 代理清空参数）
.\build-images.ps1
# 等价于：docker build --build-arg HTTP_PROXY= --build-arg HTTPS_PROXY= --build-arg ALL_PROXY= --build-arg "NO_PROXY=*" -t sola-backend:latest backend/ && docker tag sola-backend:latest sola-worker:latest && docker compose up -d --force-recreate backend worker
```

> **⚠️ Docker Desktop 代理构建坑**：本机开系统代理（Clash 7890/7892）时，Docker Desktop 自动配置构建代理 `http.docker.internal:3128`，apt/pip 大文件下载被掐断导致 `docker build` 反复失败（Connection failed / 502 / connection forcibly closed，与 aliyun/tuna 源无关）。**构建 backend/worker 必须清空代理参数**（即上面 `--build-arg` 或直接用 `build-images.ps1`）；不要改 Docker Desktop 配置关代理（实测不生效且会引发崩溃循环）。详见 `docs/项目代码移交.md` §11.1 与已知问题 #21。
