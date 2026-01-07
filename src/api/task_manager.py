from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional


@dataclass
class TaskInfo:
    id: str
    status: str  # pending|running|succeeded|failed
    progress: int  # 0-100
    message: str = ""
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    result: Optional[Any] = None
    error: Optional[str] = None


class TaskManager:
    """
    超轻量任务队列（内存 + 线程）：
    - 适合单机 PoC / 内网部署
    - 不保证进程重启后任务可恢复
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tasks: Dict[str, TaskInfo] = {}

    def create(self) -> TaskInfo:
        tid = uuid.uuid4().hex
        info = TaskInfo(id=tid, status="pending", progress=0)
        with self._lock:
            self._tasks[tid] = info
        return info

    def get(self, task_id: str) -> Optional[TaskInfo]:
        with self._lock:
            return self._tasks.get(task_id)

    def update(self, task_id: str, **kwargs: Any) -> None:
        with self._lock:
            t = self._tasks.get(task_id)
            if not t:
                return
            for k, v in kwargs.items():
                setattr(t, k, v)

    def run_in_thread(self, task_id: str, fn: Callable[[Callable[[int, str], None]], Any]) -> None:
        """
        fn 接受一个 progress 回调：progress(percent, message)
        """

        def progress(pct: int, msg: str = "") -> None:
            pct = max(0, min(100, int(pct)))
            self.update(task_id, progress=pct, message=msg)

        def target() -> None:
            self.update(task_id, status="running", started_at=time.time(), progress=1, message="started")
            try:
                res = fn(progress)
                self.update(task_id, status="succeeded", finished_at=time.time(), progress=100, result=res, message="done")
            except Exception as e:
                self.update(task_id, status="failed", finished_at=time.time(), error=str(e), message="failed")

        th = threading.Thread(target=target, daemon=True)
        th.start()


