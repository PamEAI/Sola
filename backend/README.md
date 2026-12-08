# SoLa Backend v3.0 (Python + LangGraph)

基于 FastAPI + LangGraph 的智能文档助手后端。

## 技术栈

- **Python 3.11+**
- **FastAPI** — Web 框架
- **LangGraph** — Agent 图编排
- **LangChain** — LLM 交互
- **SQLAlchemy 2.0** — ORM
- **Celery** — 异步任务队列
- **Socket.IO** — WebSocket 实时通信

## 快速开始

### 1. 安装依赖

```bash
cd backend
pip install -e .
```

### 2. 配置环境变量

复制 `.env.example` 到 `.env` 并根据需要修改：

```bash
cp .env.example .env
```

### 3. 启动基础设施（Docker）

```bash
docker-compose up -d postgres redis
```

### 4. 启动后端

```bash
python run.py
# 或
uvicorn src.main:asgi_app --host 0.0.0.0 --port 9553 --reload
```

### 5. 启动 Celery Worker

```bash
celery -A src.workers.celery_app worker -l info
```

## API 端点

| 路径 | 方法 | 说明 |
|---|---|---|
| `/health` | GET | 健康检查 |
| `/api/v2/agent/chat` | POST | Agent 流式对话 |
| `/api/v2/agent/tools` | GET | 列出可用工具 |
| `/api/v2/documents` | GET/POST | 文档列表/上传 |
| `/api/v2/documents/{id}` | GET/DELETE | 文档详情/删除 |
| `/api/v2/documents/batch` | POST | 批量删除 |
| `/api/v2/documents/folders` | GET/POST | 文件夹列表/创建 |
| `/api/v2/tasks` | GET | 任务列表 |
| `/api/v2/tasks/{id}` | GET/DELETE | 任务详情/取消 |
| `/api/v2/tasks/{id}/retry` | POST | 重试任务 |
| `/api/v2/models` | GET | 列出模型 |
| `/api/v2/models/routes` | GET/PUT | 模型路由配置 |
| `/api/v2/system` | GET/PUT | 系统配置 |

## 项目结构

```
backend/
├── src/
│   ├── api/              # FastAPI 路由
│   ├── graphs/           # LangGraph Agent 图
│   ├── models/           # 模型路由 + 供应商封装
│   ├── tools/            # Agent 工具
│   ├── workers/          # Celery 任务
│   ├── db/               # SQLAlchemy 模型
│   ├── state/            # LangGraph 状态定义
│   ├── memory/           # PostgresSaver 持久化
│   ├── config.py         # Pydantic Settings
│   ├── deps.py           # FastAPI 依赖
│   └── main.py           # 入口
├── run.py                # 启动脚本
├── pyproject.toml        # 依赖配置
└── .env                  # 环境变量
```

## 迁移说明

本后端替代了旧的 Node.js/Express 后端（`server/` 目录）。主要改进：

1. **LangGraph Agent**：使用 `create_react_agent` 实现原生工具调用
2. **真实文档解析**：使用 `pymupdf` + `python-docx` 替代模拟解析
3. **PostgresSaver**：对话状态持久化到 PostgreSQL
4. **OpenAI 兼容**：支持任意 OpenAI-compatible 端点
