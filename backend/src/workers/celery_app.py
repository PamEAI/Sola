import os
from celery import Celery

broker_url = os.getenv("REDIS_URL", "redis://redis:6379/0")

app = Celery("sola", broker=broker_url, backend=broker_url)

app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_track_started=True,
    # 2026-08-09：由 600s 提高至 3600s——批处理工具（archive_unpack / batch_parse /
    # batch_extract）的 Celery 任务可能处理大量/大体积文件，10 分钟硬上限会被杀死
    # （计划 v2.0 决策 H）。pipeline 类任务可在定义时用 time_limit/soft_time_limit 单独覆盖。
    task_time_limit=3600,
    task_soft_time_limit=3540,
    worker_prefetch_multiplier=1,
    worker_concurrency=2,
)

app.autodiscover_tasks(["src.workers"])

# Explicitly import task modules so Celery registers them on worker startup.
import src.workers.document_tasks  # noqa: E402,F401
import src.workers.pipeline_tasks  # noqa: E402,F401  （批处理工具任务，2026-08-09）
