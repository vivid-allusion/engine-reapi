"""reAPI's one shape: a task you submit, then poll until it completes or fails."""

from __future__ import annotations

import time
from collections.abc import Callable

from .transport import ProviderError

RequestFn = Callable[..., dict]
EmitFn = Callable[[str], None]


def submit(request: RequestFn, path: str, body: dict, *,
           emit: EmitFn = lambda _msg: None, prefix: str = "") -> dict:
    """Create a task; returns ``{"id": ..., "status": ...}``."""
    record = request("POST", path, body)
    task_id = str(record.get("id") or "") if isinstance(record, dict) else ""
    if not task_id:
        raise ProviderError(200, "reAPI accepted the request but returned no task id")
    emit(f"{prefix} 🧾 Task {task_id} queued")
    return {"id": task_id, "status": record.get("status") or "processing"}


def await_task(request: RequestFn, job: dict, *, status_path: str, poll_interval: float,
               timeout: float, emit: EmitFn = lambda _msg: None, prefix: str = "") -> dict:
    job_id = str(job.get("id") or "")
    started = time.monotonic()
    last = str(job.get("status") or "")
    path = status_path.format(id=job_id)
    while True:
        if timeout and time.monotonic() - started > timeout:
            raise ProviderError(
                0,
                f"Task {job_id} did not finish within {timeout:.0f}s — it keeps "
                f"running at reAPI; collect it later with GET /tasks/{job_id}",
            )
        if poll_interval:
            time.sleep(poll_interval)
        record = request("GET", path)
        status = str(record.get("status") or "")
        if status != last:
            last = status
            emit(f"{prefix} ⏳ Task {status}")
        if status == "completed":
            emit(f"{prefix} ✅ Task completed")
            return record
        if status == "failed":
            error = record.get("error")
            detail = str(error.get("message") or "") if isinstance(error, dict) else str(error or "")
            raise ProviderError(200, f"Task {job_id} failed — {detail}" if detail else f"Task {job_id} failed")


def assets_from(record: dict) -> list[dict]:
    """The finished clip or picture: the first of ``output.video_urls`` or ``output.image_urls``."""
    output = record.get("output")
    urls = (output.get("video_urls") or output.get("image_urls")) if isinstance(output, dict) else None
    return [{"url": str(urls[0])}] if urls else []
