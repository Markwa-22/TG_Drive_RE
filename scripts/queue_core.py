"""
Очередь заданий TG Drive RE — чистое состояние, без eel/pyrogram.

Файл jobs.json — единый источник истины для UI, CLI и агента.
Хранится рядом с path.bd, пишется атомарно (tmp + os.replace).

Статусы задания:
    queued   — ждёт своей очереди
    running  — выполняется прямо сейчас
    done     — успешно загружено/скачано
    skipped  — уже есть на диске (дубль), ничего не делали
    failed   — ошибка; текст в поле error
    canceled — прервано пользователем (вернётся в queued при resume,
               чтобы можно было повторить)

Пауза — свойство очереди, не задания: queued-задания остаются queued.
"""

import json
import os
import threading
import time
import uuid


STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_DONE = "done"
STATUS_SKIPPED = "skipped"
STATUS_FAILED = "failed"
STATUS_CANCELED = "canceled"

TERMINAL = (STATUS_DONE, STATUS_SKIPPED, STATUS_FAILED, STATUS_CANCELED)

KIND_UPLOAD = "upload"      # локальный путь -> Telegram (папка или файл)
KIND_DOWNLOAD = "download"  # запись path.bd -> локальный путь


class JobCanceled(Exception):
    """Прерывание текущей передачи по кнопке «Стоп»."""


def now():
    return time.time()


def new_id():
    return uuid.uuid4().hex[:12]


class JobStore:
    """Потокобезопасное хранилище заданий в jobs.json."""

    def __init__(self, path):
        self.path = path
        self._lock = threading.RLock()
        self._data = {"version": 1, "paused": True, "stop_requested": False, "jobs": []}
        self.load()

    # ---------- низкий уровень ----------

    def load(self):
        with self._lock:
            if not os.path.exists(self.path):
                self._data = {"version": 1, "paused": True, "stop_requested": False, "jobs": []}
                return self._data
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    raise ValueError("jobs.json: ожидался объект")
                data.setdefault("version", 1)
                data.setdefault("stop_requested", False)
                data.setdefault("jobs", [])
                # После перезапуска приложения очередь всегда стоит на паузе:
                # никаких ночных автостартов на 170 папок без команды пользователя.
                data["paused"] = True
                data["stop_requested"] = False
                # Прерванные загрузки после падения приложения возвращаем в очередь
                for job in data["jobs"]:
                    if job.get("status") == STATUS_RUNNING:
                        job["status"] = STATUS_QUEUED
                        job["progress"] = 0
                        job["error"] = "прервано перезапуском приложения"
                self._data = data
            except Exception:
                # Битый файл не должен убивать приложение: уводим в .bad и стартуем пустыми
                try:
                    os.replace(self.path, self.path + ".bad")
                except OSError:
                    pass
                self._data = {"version": 1, "paused": True, "stop_requested": False, "jobs": []}
            return self._data

    def save(self):
        with self._lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)

    # ---------- задания ----------

    def jobs(self, status=None, include_hidden=False):
        with self._lock:
            items = list(self._data["jobs"])
        if not include_hidden:
            items = [j for j in items if not j.get("hidden")]
        if status:
            items = [j for j in items if j.get("status") == status]
        return items

    def hide(self, job_id):
        """Скрыть задание из списка (остаётся в jobs.json как история)."""
        with self._lock:
            for job in self._data["jobs"]:
                if job.get("id") == job_id:
                    job["hidden"] = True
                    self.save()
                    return True
        return False

    def unhide(self, job_id):
        with self._lock:
            for job in self._data["jobs"]:
                if job.get("id") == job_id:
                    job.pop("hidden", None)
                    self.save()
                    return True
        return False

    def get(self, job_id):
        with self._lock:
            for job in self._data["jobs"]:
                if job.get("id") == job_id:
                    return job
        return None

    def add(self, local_path, target, kind=KIND_UPLOAD, size=None, name=None, source="ui"):
        """Добавить одно задание. target — папка Telegram (upload) или локальная папка (download)."""
        with self._lock:
            job = {
                "id": new_id(),
                "kind": kind,
                "path": local_path,
                "target": target,
                "name": name or os.path.basename(local_path.rstrip("\\/")),
                "size": size,
                "status": STATUS_QUEUED,
                "progress": 0,
                "speed": None,
                "eta": None,
                "error": None,
                "source": source,
                "created_at": now(),
                "started_at": None,
                "finished_at": None,
            }
            self._data["jobs"].append(job)
            self.save()
            return job

    def add_many(self, items, target, kind=KIND_UPLOAD, source="ui"):
        """items — список локальных путей (или записей path.bd для download)."""
        added = []
        for item in items:
            added.append(self.add(item, target, kind=kind, source=source))
        return added

    def update(self, job_id, **fields):
        with self._lock:
            job = self.get(job_id)
            if not job:
                return None
            job.update(fields)
            self.save()
            return job

    def set_progress(self, job_id, progress, speed=None, eta=None):
        with self._lock:
            job = self.get(job_id)
            if not job:
                return
            job["progress"] = round(float(progress), 1)
            if speed is not None:
                job["speed"] = speed
            if eta is not None:
                job["eta"] = eta
            self.save()

    def next_queued(self):
        with self._lock:
            for job in self._data["jobs"]:
                if job.get("status") == STATUS_QUEUED:
                    return job
        return None

    def move_up(self, job_id):
        """Поднять задание выше всех queued (но не выше running)."""
        with self._lock:
            jobs = self._data["jobs"]
            idx = next((i for i, j in enumerate(jobs) if j.get("id") == job_id), None)
            if idx is None:
                return False
            job = jobs.pop(idx)
            first_queued = next(
                (i for i, j in enumerate(jobs) if j.get("status") == STATUS_QUEUED), len(jobs)
            )
            jobs.insert(first_queued, job)
            self.save()
            return True

    def retry(self, job_id):
        with self._lock:
            job = self.get(job_id)
            if not job or job.get("status") == STATUS_RUNNING:
                return False
            job["status"] = STATUS_QUEUED
            job["progress"] = 0
            job["error"] = None
            self.save()
            return True

    def clear_finished(self):
        with self._lock:
            self._data["jobs"] = [
                j for j in self._data["jobs"] if j.get("status") not in TERMINAL
            ]
            self.save()
            return len(self._data["jobs"])

    def cancel(self, job_id):
        """Снять queued-задание: оно не будет выполняться."""
        with self._lock:
            job = self.get(job_id)
            if not job:
                return False
            if job.get("status") in (STATUS_QUEUED,):
                job["status"] = STATUS_CANCELED
                job["error"] = "снято пользователем"
                self.save()
                return True
            return False

    # ---------- очередь целиком ----------

    def is_paused(self):
        with self._lock:
            return bool(self._data.get("paused", True))

    def pause(self):
        with self._lock:
            self._data["paused"] = True
            self._data["stop_requested"] = False
            self.save()

    def resume(self):
        with self._lock:
            self._data["paused"] = False
            self._data["stop_requested"] = False
            # отменённые из-за стопа возвращаем в очередь
            for job in self._data["jobs"]:
                if job.get("status") == STATUS_CANCELED and job.get("error") == "остановлено":
                    job["status"] = STATUS_QUEUED
                    job["progress"] = 0
                    job["error"] = None
            self.save()

    def stop_requested(self):
        with self._lock:
            return bool(self._data.get("stop_requested", False))

    def request_stop(self):
        """Оборвать текущую передачу и встать на паузу."""
        with self._lock:
            self._data["stop_requested"] = True
            self._data["paused"] = True
            self.save()

    def clear_stop(self):
        with self._lock:
            self._data["stop_requested"] = False
            self.save()

    # ---------- статистика для UI/агента ----------

    def summary(self):
        with self._lock:
            jobs = [j for j in self._data["jobs"] if not j.get("hidden")]
            counts = {}
            for job in jobs:
                counts[job.get("status")] = counts.get(job.get("status"), 0) + 1
            current = next((j for j in jobs if j.get("status") == STATUS_RUNNING), None)
            remaining = [j for j in jobs if j.get("status") == STATUS_QUEUED]
            return {
                "paused": bool(self._data.get("paused", True)),
                "total": len(jobs),
                "counts": counts,
                "queued": len(remaining),
                "queued_bytes": sum(j.get("size") or 0 for j in remaining),
                "current": current,
            }
