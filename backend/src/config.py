from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal, Optional


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    env: Literal["development", "production", "test"] = "development"
    port: int = 9553
    log_level: Literal["debug", "info", "warning", "error"] = "info"
    cors_origin: str = "*"

    # Database
    database_url: str = "postgresql+asyncpg://sola:sola@postgres:5432/sola"
    database_pool_size: int = 20
    database_max_overflow: int = 10

    # Redis
    redis_url: str = "redis://redis:6379/0"

    # Embedding / reranker API (OpenAI-compatible, e.g. SiliconFlow)
    embedding_api_base: str = ""
    embedding_api_key: str = ""
    rerank_api_base: str = ""
    rerank_api_key: str = ""
    embedding_model: str = "BAAI/bge-large-zh-v1.5"
    embedding_dim: int = 1024
    rerank_model: str = "BAAI/bge-reranker-v2-m3"

    # Storage
    data_dir: str = "./data"
    max_file_size: int = 2 * 1024 * 1024 * 1024  # 默认 2GB，可通过 MAX_FILE_SIZE 环境变量覆盖

    # Auth
    secret_key: str = "dev-secret-key-change-in-production"
    access_token_expire_minutes: int = 60 * 24  # 1 day
    single_user_mode: bool = False

    # API Key encryption
    # If set, this Fernet key (base64-urlsafe, 32 bytes) is used to encrypt/decrypt
    # stored model API keys. It survives container rebuilds and makes encrypted keys
    # recoverable as long as the same value is provided.
    api_key_encryption_key: Optional[str] = None

    # Web Search
    web_search_api_key: Optional[str] = None
    web_search_provider: Literal["tavily", "searxng"] = "tavily"
    web_search_api_base: Optional[str] = None  # 用于 SearXNG 自建实例

    # Agent
    agent_max_context_rounds: int = 10
    agent_file_retention_days: int = 90  # 智能助手附件保留天数

    # Data retention
    data_retention_days: int = 90  # 通用用户数据保留天数（文档、聊天、任务、审计日志等）

    # Pipeline / workspace（文档流水线批处理工具）
    workspace_retention_days: int = 7  # workspace 中间产物保留天数
    unpack_max_bytes: int = 10 * 1024**3  # 解压上限（压缩炸弹拦截）
    unpack_max_files: int = 5000  # 解压文件数上限
    unpack_max_depth: int = 2  # 嵌套压缩包最大递归深度
    batch_tool_timeout: int = 1800  # 批处理工具轮询封顶（秒）
    batch_file_timeout: int = 120  # 单文件处理超时（秒）
    sort_llm_enabled: bool = True  # 分拣 LLM 精读开关
    sort_llm_concurrency: int = 3  # 分拣 LLM 精读并发限流
    allowed_local_dirs: str = "/data/local-inbox"  # 本地路径直读白名单根，逗号分隔
    fsm_heartbeat_interval: int = 15  # FSM 长任务心跳间隔（秒）

    # LLM Classifier (for ontology routing)
    llm_classifier_enabled: bool = False  # 是否启用 LLM 分类器（false 则使用规则分类）
    llm_classifier_task_type: str = "classification"  # 使用的模型路由任务类型，为空则尝试 chat 路由
    llm_classifier_threshold: float = 0.7  # 置信度低于此值降级到规则分类
    llm_classifier_max_tokens: int = 256  # 分类器单次输出最大 token

    # Celery
    celery_broker_url: str = "redis://redis:6379/1"
    celery_result_backend: str = "redis://redis:6379/2"
    parse_queue_concurrency: int = 2
    extract_queue_concurrency: int = 3

    # ---- Context Management（上下文管理，三阶段，见 docs/上下文管理改造方案.md）----
    context_window_default: int = 128_000          # 未知模型默认上下文窗口
    context_compact_output_reserve: int = 16_000   # 为摘要输出预留的 token（effectiveWindow = 窗口 - 该值）
    context_compact_buffer: int = 13_000           # 自动压缩缓冲（触发阈值 = effectiveWindow - buffer）
    context_compact_percent: Optional[float] = None  # 自动压缩阈值按 effectiveWindow 百分比覆盖（如 80=80%）；None 保持默认绝对值
    context_blocking_buffer: int = 3_000           # 阻塞硬停缓冲（blockingLimit = effectiveWindow - buffer，超限阻止干活）
    context_warning_buffer: int = 20_000           # 预警缓冲（percent_left 分档用）
    context_keep_recent_rounds: int = 3            # 压缩后保留的最近轮数（user/assistant 轮）
    context_compact_max_failures: int = 3          # 连续自动压缩失败熔断次数
    context_auto_compact_enabled: bool = True      # 自动压缩总开关
    context_large_result_threshold: int = 8_000    # 工具结果单文本字段落盘阈值（字符）
    context_large_json_threshold: int = 16_000     # 工具结果整体序列化落盘阈值（字符）
    context_preview_length: int = 4_000            # 落盘后 preview 保留长度（字符）
    context_micro_gap_minutes: int = 60            # 闲置微压缩阈值（分钟）
    context_micro_keep_recent: int = 1             # 闲置清理保留的最近工具结果数
    context_external_retention_days: int = 7       # exports/_context 落盘文件清理天数
    context_summary_max_output_tokens: int = 6_000 # 摘要生成单次输出上限
    # 工具调用超时卸载（2026-08-18，借鉴 Claude Code 工具不可用降级）
    agent_tool_timeout: int = 60            # 单次工具调用超时（秒）；超时后该工具从本会话可用列表卸载
    agent_tool_timeout_unload: bool = True  # 超时后是否从上下文卸载（下一轮不再加载该工具）
    # 工具描述注入 system prompt 的预算（借鉴 Claude Code SkillTool，防提示词膨胀）
    context_tool_desc_budget_percent: float = 0.01  # 工具描述列表占上下文窗口的比例（Claude Code 默认 1%）
    context_tool_desc_chars_per_token: int = 4      # 字符/token 换算（Claude Code CHARS_PER_TOKEN）
    context_tool_desc_max_chars: int = 250          # 单条工具描述硬上限（Claude Code MAX_LISTING_DESC_CHARS）
    context_tool_desc_min_length: int = 20          # 描述可截断到的最小长度，低于则只留工具名
    context_tool_desc_budget_floor: int = 1_000     # 预算下限（字符），防止窗口过小时工具列表消失

    @property
    def uploads_dir(self) -> str:
        return f"{self.data_dir}/uploads"

    @property
    def agent_uploads_dir(self) -> str:
        return f"{self.data_dir}/agent-uploads"

    @property
    def parse_results_dir(self) -> str:
        return f"{self.data_dir}/parse-results"

    @property
    def exports_dir(self) -> str:
        return f"{self.data_dir}/exports"

    @property
    def temp_dir(self) -> str:
        return f"{self.data_dir}/temp"

    @property
    def workspace_dir(self) -> str:
        return f"{self.data_dir}/workspace"

    @property
    def context_dir(self) -> str:
        """大工具结果落盘目录（exports 子目录，复用 /api/v2/exports 下载端点）。"""
        return f"{self.exports_dir}/_context"

    def model_post_init(self, __context) -> None:
        # 统一为绝对路径：防止相对路径（默认 "./data"）因进程工作目录不同，
        # 导致工具产物/上传目录与 _extract_generated_files 的白名单目录漂移。
        self.data_dir = str(Path(self.data_dir).expanduser().resolve())


settings = Settings()
