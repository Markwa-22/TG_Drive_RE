"""
Локальный HTTP-API TG Drive RE.

Живёт внутри приложения, слушает только 127.0.0.1 и требует токен.
Никакой собственной логики: всё сводится к методам backend (main.py),
поэтому CLI, MCP и UI всегда работают с одной очередью и одним jobs.json.

Эндпойнты
---------
GET    /status                      состояние клиента и очереди
GET    /jobs[?status=queued]        список заданий
GET    /jobs/<id>                   одно задание
POST   /jobs                        {"paths": ["<путь>"], "to": "<путь в облаке>", "kind": "upload"}
POST   /jobs/contents               {"folder": "D:\\Files", "to": "/Files/"}
POST   /jobs/<id>/retry             повторить
POST   /jobs/<id>/up                поднять в очереди
DELETE /jobs/<id>                   снять queued-задание
POST   /queue/pause|resume|stop|clear
GET    /folders                     папки из path.bd (для агента)
GET    /search?q=                   поиск по именам
POST   /folders                     {"path": "<путь в облаке>"} — создать папку
POST   /downloads                   {"entries": ["/Files/Archive"], "dest": "D:\\Restored"}
"""

import json
import hmac
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

API_VERSION = 1


class ApiError(Exception):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


class ApiServer:
    def __init__(self, backend, port=8765, token="", host="127.0.0.1"):
        self.backend = backend
        self.port = int(port)
        self.token = token or ""
        self.host = host
        self.httpd = None
        self.thread = None

    # ---------- жизненный цикл ----------

    def start(self):
        if self.httpd is not None:
            return True
        server = self

        class Handler(_Handler):
            api = server

        try:
            self.httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        except OSError as exc:
            print(f"⚠️ API-сервер не запущен (порт {self.port}): {exc}")
            self.httpd = None
            return False
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="tgdrive-api", daemon=True)
        self.thread.start()
        print(f"🔌 API: http://{self.host}:{self.port} (токен {'задан' if self.token else 'НЕ ЗАДАН'})")
        return True

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd = None


class _Handler(BaseHTTPRequestHandler):
    api = None
    server_version = "TGDriveAPI/" + str(API_VERSION)

    # ---------- утилиты ----------

    def log_message(self, fmt, *args):
        pass

    def _send(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError):
            pass

    def _auth(self, query):
        expected = self.api.token
        if not expected:
            return True
        got = self.headers.get("X-Api-Token") or (query.get("token", [""])[0])
        return bool(got) and hmac.compare_digest(str(got), str(expected))

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            raise ApiError("тело запроса не JSON")
        if not isinstance(data, dict):
            raise ApiError("ожидался JSON-объект")
        return data

    # ---------- маршрутизация ----------

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def do_DELETE(self):
        self._route("DELETE")

    def _route(self, method):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        try:
            if not self._auth(query):
                raise ApiError("неверный токен", 401)
            data = self._body() if method in ("POST",) else {}
            result = self._dispatch(method, path, query, data)
            self._send({"ok": True, "data": result})
        except ApiError as exc:
            self._send({"ok": False, "error": str(exc)}, exc.code)
        except ValueError as exc:
            self._send({"ok": False, "error": str(exc)}, 400)
        except Exception as exc:
            self._send({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 500)

    def _dispatch(self, method, path, query, data):
        b = self.api.backend
        parts = [p for p in path.split("/") if p]

        if method == "GET" and path == "/status":
            return b.status()
        if method == "GET" and path == "/jobs":
            return b.jobs((query.get("status") or [None])[0])
        if method == "GET" and len(parts) == 2 and parts[0] == "jobs":
            job = b.job(parts[1])
            if job is None:
                raise ApiError("задание не найдено", 404)
            return job
        if method == "POST" and path == "/jobs":
            paths = data.get("paths") or ([data["path"]] if data.get("path") else [])
            if not isinstance(paths, list) or not paths:
                raise ApiError("paths: нужен непустой список путей")
            return b.add(paths, data.get("to") or "/", data.get("kind") or "upload")
        if method == "POST" and path == "/jobs/contents":
            folder = data.get("folder")
            if not folder:
                raise ApiError("folder: укажите папку")
            return b.add_contents(folder, data.get("to") or "/")
        if method == "POST" and len(parts) == 3 and parts[0] == "jobs":
            action = parts[2]
            if action == "retry":
                return b.retry(parts[1])
            if action == "up":
                return b.move_up(parts[1])
            if action == "hide":
                return b.hide(parts[1])
            if action == "unhide":
                return b.unhide(parts[1])
            raise ApiError("неизвестное действие", 404)
        if method == "DELETE" and len(parts) == 2 and parts[0] == "jobs":
            return b.remove(parts[1])
        if method == "POST" and len(parts) == 2 and parts[0] == "queue":
            action = parts[1]
            if action == "pause":
                return b.pause()
            if action == "resume":
                return b.resume()
            if action == "stop":
                return b.stop()
            if action == "clear":
                return b.clear()
            raise ApiError("неизвестное действие очереди", 404)
        if method == "GET" and path == "/folders":
            return b.folders()
        if method == "POST" and path == "/folders":
            target = data.get("path")
            if not target:
                raise ApiError("path: укажите папку")
            return b.mkdir(target)
        if method == "GET" and path == "/search":
            q = (query.get("q") or [""])[0]
            return b.search(q)
        if method == "POST" and path == "/downloads":
            entries = data.get("entries") or ([data["entry"]] if data.get("entry") else [])
            if not isinstance(entries, list) or not entries:
                raise ApiError("entries: нужен непустой список")
            dest = data.get("dest")
            if not dest:
                raise ApiError("dest: укажите папку для скачивания")
            return b.download(entries, dest)
        if method == "POST" and path == "/entries/delete":
            entries = data.get("entries") or ([data["entry"]] if data.get("entry") else [])
            if not isinstance(entries, list) or not entries:
                raise ApiError("entries: нужен непустой список")
            return b.delete_entries(entries)
        raise ApiError("неизвестный эндпойнт: " + path, 404)
