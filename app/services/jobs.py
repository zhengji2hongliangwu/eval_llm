"""后台评测任务管理：线程池、取消事件与运行状态查询。"""
from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Dict, Optional

from ..settings import settings
from .evaluator import run_evaluation


class JobManager:
    def __init__(self, max_workers: int = 2):
        self.executor = ThreadPoolExecutor(max_workers=max(1, max_workers), thread_name_prefix="eval-runner")
        self._events: Dict[int, threading.Event] = {}
        self._futures: Dict[int, Future] = {}
        self._lock = threading.Lock()

    def submit(self, run_id: int) -> None:
        event = threading.Event()
        with self._lock:
            self._events[run_id] = event
            self._futures[run_id] = self.executor.submit(self._run, run_id, event)

    def _run(self, run_id: int, event: threading.Event) -> None:
        try:
            run_evaluation(run_id, event)
        finally:
            with self._lock:
                self._events.pop(run_id, None)

    def cancel(self, run_id: int) -> bool:
        with self._lock:
            event = self._events.get(run_id)
        if not event:
            return False
        event.set()
        return True

    def is_active(self, run_id: int) -> bool:
        with self._lock:
            fut = self._futures.get(run_id)
        return bool(fut and not fut.done())

    def wait(self, run_id: int, timeout: Optional[float] = None) -> bool:
        with self._lock:
            fut = self._futures.get(run_id)
        if not fut:
            return True
        try:
            fut.result(timeout=timeout)
            return True
        except Exception:  # noqa: BLE001
            return fut.done()

    def shutdown(self) -> None:
        with self._lock:
            for event in self._events.values():
                event.set()
        self.executor.shutdown(wait=False, cancel_futures=True)


jobs = JobManager(settings.run_workers)
