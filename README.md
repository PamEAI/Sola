# SoLa 智能文档助手

> 完全本地化部署的智能文档处理平台。基于 OpenAI 兼容协议接入任意大模型，数据本地存储，零云端依赖。

---

## 这是什么

SoLa 把大模型能力产品化、流程化、私有化：你提供模型端点，它负责文档解析、AI 对话、信息提取、批处理与权限隔离等全部工程层。支持 Ollama、DeepSeek、SiliconFlow、阿里云百炼、vLLM、OpenAI 等任意 OpenAI-compatible 端点，默认不内置任何模型服务。

**核心特性**

- 🔒 **完全本地化** — 数据不出本地，可离线运行
- 👥 **多用户隔离** — JWT 认证 + admin/user 角色，文档、任务、会话按用户隔离
- 🤖 **AI Agent** — 流式对话、37 个内置工具（文档解析 / OCR / 图片理解 / 信息提取 / 网页搜索 / 数据分析 / SQL / 办公文档生成等），上传文件后自动决策调用工具
- 🧩 **本体驱动流程** — 合同审查、采购审查、批量文档处理等多步骤业务由 OWL 本体编排，需确认的步骤自动暂停、回复后断点续传；admin 可在界面中维护本体、预览变更、版本回退
- 📦 **批处理工具链** — 压缩包解压 → 文件分拣 → 批量解析 → 批量提取 → 汇总报告，经工作区传递中间产物
- 🔌 **MCP 接入** — 通过官方 MCP SDK 接入 stdio/sse MCP Server，自动发现工具
- 🖥️ **SOLA's Computer** — Agent 面板右侧工作区，集中查看附件、工具执行时间线、批处理中间产物与生成文件
- 🧠 **上下文管理** — 大工具结果分级落盘、长对话自动摘要压缩、压缩历史归档回看，长对话不失控
- 🛡️ **运维能力** — 模型主备自动路由、Redis 缓存、Celery 队列、审计日志、Admin 数据看板、Prometheus 指标
- ⚙️ **灵活部署** — Docker Compose 一键部署，或本地直接运行；支持单用户模式

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue 3 + Vite + TypeScript + Element Plus + Pinia + Tailwind CSS |
| 后端 | Python 3.11 + FastAPI + LangGraph/LangChain + SQLAlchemy + Celery + Redis + Socket.IO |
| 数据库 | PostgreSQL 15（含 LangGraph checkpoint 持久化） |
| 搜索 | SearXNG（自托管）或 Tavily |
| 部署 | Docker Compose（PostgreSQL / Redis / SearXNG / backend / worker / frontend） |

默认端口：PostgreSQL `5433`、Redis `6380`、后端 `9553`、前端 `6577`。

---

## 快速开始

### 环境要求

Node.js ≥ 18、Python ≥ 3.11、PostgreSQL 15、Redis 7；Docker（可选，推荐）。

### Docker 部署（推荐）

```bash
git clone https://gitee.com/HK6538/Sola.git
cd Sola

cp .env.example .env       # 按注释填写强密码与密钥
docker compose up -d
```

访问 `http://localhost:6577`。首个注册用户自动成为 admin，登录后到「设置 → 模型配置 → 可用模型池」添加你的模型端点。

### 本地开发运行

```bash
# 基础设施（PostgreSQL / Redis / SearXNG）
docker compose up -d

# 后端
cd backend
pip install -e .
python run.py

# 前端（另开终端，项目根目录）
npm install
npm run dev
```

> 本地运行需先按 `backend/.env.example` 配置 `backend/.env`（数据库连接串等）。

---

## 配置要点

- **模型**：在前端「模型配置」中添加 OpenAI-compatible 端点、API Key 与模型名；支持自定义请求头以兼容私有网关。
- **密钥**：`.env` 中的 `SECRET_KEY`（JWT 签名）和 `API_KEY_ENCRYPTION_KEY`（加密模型 Key 的 Fernet 密钥）在生产环境必须替换为强随机值，且容器重建后保持不变。生成方式见 `.env.example` 注释。
- **网络**：`CORS_ORIGIN` 改为前端实际访问地址；多用户部署保持 `SINGLE_USER_MODE=false`。
- **数据**：上传、导出、工作区等运行时数据位于 `backend/data/`（Docker 下为 `/data` 卷），不随源码发布。

完整配置项见 `.env.example` 与 `backend/.env.example`。

---

## 许可证

本项目采用自定义授权协议：**个人使用免费；团队使用人数超过 5 人须联系作者取得书面授权**。完整条款见 `LICENSE`。联系方式：通过本仓库 Gitee 页面留言 / Issue。
