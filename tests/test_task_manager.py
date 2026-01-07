from __future__ import annotations

import time

from src.api.task_manager import TaskManager


def test_task_manager_runs_and_reports() -> None:
    tm = TaskManager()
    t = tm.create()

    def job(progress):
        progress(10, "a")
        time.sleep(0.01)
        progress(80, "b")
        return {"ok": True}

    tm.run_in_thread(t.id, job)

    # 等待完成（短轮询）
    for _ in range(200):
        cur = tm.get(t.id)
        assert cur is not None
        if cur.status in ("succeeded", "failed"):
            break
        time.sleep(0.01)

    cur = tm.get(t.id)
    assert cur is not None
    assert cur.status == "succeeded"
    assert cur.result == {"ok": True}
    assert cur.progress == 100


