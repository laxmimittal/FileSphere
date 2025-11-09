# scheduler.py
"""
Simple scheduler used by dashboard.py.

API:
- s = Scheduler()
- s.add(name=..., kind='cleanup'|'compress', when=None, every_minutes=60, args={...}) -> dict(task)
- s.remove(task_id)
- s.list() -> list of task dicts
- s.start(callback) -> callback(task) will be called in a background thread when a task fires
- s.stop()
"""
import threading
import time
import uuid

class Scheduler:
    def __init__(self):
        # tasks: id -> dict with keys: id, name, kind, every_minutes, args, thread_control
        self._tasks = {}
        self._lock = threading.Lock()
        self._running = False
        self._callback = None

    def add(self, name="task", kind="cleanup", when=None, every_minutes=60, args=None):
        with self._lock:
            tid = int(time.time() * 1000)  # simple numeric id
            task = {
                "id": tid,
                "name": name,
                "kind": kind,
                "every_minutes": int(every_minutes or 60),
                "args": args or {},
                "next_run": time.time() + (every_minutes or 60) * 60,
                "cancel": False,
            }
            self._tasks[tid] = task
            # if scheduler already running, spawn a monitor thread for this task
            if self._running:
                t = threading.Thread(target=self._monitor_task, args=(task,), daemon=True)
                t.start()
            return task

    def remove(self, task_id):
        with self._lock:
            if task_id in self._tasks:
                self._tasks[task_id]["cancel"] = True
                del self._tasks[task_id]

    def list(self):
        with self._lock:
            return list(self._tasks.values())

    def start(self, callback):
        """Start scheduler. 'callback' will be called as callback(task) in a background thread when triggered."""
        with self._lock:
            if self._running:
                return
            self._running = True
            self._callback = callback
            # start monitor thread for each task
            for task in self._tasks.values():
                t = threading.Thread(target=self._monitor_task, args=(task,), daemon=True)
                t.start()

    def stop(self):
        with self._lock:
            self._running = False
            # mark tasks as cancelled
            for task in self._tasks.values():
                task["cancel"] = True
            self._tasks.clear()

    def _monitor_task(self, task):
        try:
            while self._running and not task.get("cancel"):
                now = time.time()
                next_run = task.get("next_run", now + task["every_minutes"] * 60)
                wait = max(0.5, next_run - now)
                # sleep in small increments so we can cancel quickly
                waited = 0.0
                while waited < wait and self._running and not task.get("cancel"):
                    time.sleep(min(1.0, wait - waited))
                    waited += min(1.0, wait - waited)
                if not self._running or task.get("cancel"):
                    break
                # time to run
                try:
                    if callable(self._callback):
                        # call callback in a separate thread so this monitor can continue
                        threading.Thread(target=self._safe_call_callback, args=(task,), daemon=True).start()
                except Exception:
                    pass
                # schedule next run
                task["next_run"] = time.time() + max(1, int(task.get("every_minutes", 60))) * 60
        except Exception:
            pass

    def _safe_call_callback(self, task):
        try:
            self._callback(dict(task))  # give a copy
        except Exception:
            pass
