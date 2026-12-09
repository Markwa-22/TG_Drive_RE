"""
Воркер очереди TG Drive RE.

Живёт в том же asyncio-лупе, что и Pyrogram-клиент (см. main.py).
Одна задача за раз; пауза проверяется между заданиями, стоп — внутри
исполнителя через store.stop_requested().

executor(job, progress_cb) -> dict
    {'status': 'done'|'skipped'|'failed'|'canceled', 'error': str|None, 'size': int|None}
"""

import asyncio
import time

from queue_core import (
    STATUS_CANCELED,
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_QUEUED,
    STATUS_RUNNING,
    STATUS_SKIPPED,
)

PROGRESS_MIN_INTERVAL = 1.0  # секунд между записями прогресса на диск


class QueueRunner:
    def __init__(self, store, executor, on_event=None):
        self.store = store
        self.executor = executor          # async callable
        self.on_event = on_event          # колбэк для UI (eel), может быть None
        self._task = None
        self._current_id = None
        self._last_save = 0.0

    # ---------- управление ----------

    def start(self):
        """Создать фоновую задачу в текущем лупе (вызывать внутри корутины)."""
        if self._task is None or self._task.done():
            self._task = asyncio.get_event_loop().create_task(self._loop())
        return self._task

    async def stop_runtime(self):
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    def notify_ui(self, payload):
        if self.on_event:
            try:
                self.on_event(payload)
            except Exception:
                pass

    # ---------- основной цикл ----------

    async def _loop(self):
        while True:
            try:
                if self.store.is_paused():
                    await asyncio.sleep(0.5)
                    continue

                job = self.store.next_queued()
                if not job:
                    await asyncio.sleep(1.0)
                    continue

                await self._run_job(job)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # цикл не должен умирать
                print(f"⚠️ Очередь: ошибка цикла: {exc}")
                await asyncio.sleep(2)

    async def _run_job(self, job):
        job_id = job["id"]
        self._current_id = job_id
        started = time.time()
        self.store.update(
            job_id,
            status=STATUS_RUNNING,
            started_at=started,
            progress=0,
            error=None,
        )
        self.notify_ui({"type": "started", "job": job_id, "name": job.get("name")})
        print(f"▶️ Очередь: старт [{job.get('name')}] ({job.get('kind')})")

        last_size = {"value": 0, "time": started}
        self._last_save = 0.0

        def progress_cb(current, total):
            current = current or 0
            total = total or 0
            pct = (current * 100.0 / total) if total else 0.0
            elapsed = time.time() - last_size["time"]
            speed = None
            eta = None
            if elapsed >= 0.5:
                delta = current - last_size["value"]
                if delta >= 0:
                    speed = delta / elapsed
                last_size["value"] = current
                last_size["time"] = time.time()
            if speed and total and current:
                eta = int((total - current) / speed) if speed > 0 else None
            now = time.monotonic()
            if now - self._last_save >= PROGRESS_MIN_INTERVAL:
                self._last_save = now
                self.store.set_progress(job_id, pct, speed=speed, eta=eta)
                self.notify_ui(
                    {
                        "type": "progress",
                        "job": job_id,
                        "progress": round(pct, 1),
                        "speed": speed,
                        "eta": eta,
                    }
                )

        result = {}
        try:
            result = await self.executor(job, progress_cb) or {}
        except asyncio.CancelledError:
            self.store.update(job_id, status=STATUS_QUEUED, progress=0)
            raise
        except Exception as exc:
            result = {"status": STATUS_FAILED, "error": str(exc)}

        status = result.get("status") or STATUS_DONE
        error = result.get("error")
        size = result.get("size")

        if status == STATUS_CANCELED:
            # Стоп: задание вернётся в очередь после «Продолжить»
            error = "остановлено"
        if status == STATUS_DONE:
            self.store.update(
                job_id,
                status=STATUS_DONE,
                progress=100,
                finished_at=time.time(),
                error=None,
                **({"size": size} if size else {}),
            )
        elif status == STATUS_SKIPPED:
            self.store.update(job_id, status=STATUS_SKIPPED, finished_at=time.time(), error=error)
        else:
            self.store.update(job_id, status=status, finished_at=time.time(), error=error)

        self._current_id = None
        print(f"⏹ Очередь: [{job.get('name')}] -> {status}" + (f" ({error})" if error else ""))
        self.notify_ui(
            {
                "type": "finished",
                "job": job_id,
                "name": job.get("name"),
                "status": status,
                "error": error,
            }
        )
        # Дыхание между заданиями, чтобы не ловить FloodWait пачкой
        await asyncio.sleep(2)
