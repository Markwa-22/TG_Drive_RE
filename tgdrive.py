#!/usr/bin/env python3
"""
tgdrive — консольный пульт TG Drive RE.

Работает через локальный API запущенного приложения (своей сессии Telegram
не открывает). Все операции попадают в ту же очередь, что и в интерфейсе.

Примеры
-------
  tgdrive status
  tgdrive add-folder "D:\\Files\\Game" --to /Files/ --start
  tgdrive add-contents "D:\\Files" --to /Files/ --start
  tgdrive add-files "C:\\Photos\\1.jpg" "C:\\Photos\\2.jpg" --to /Photos/
  tgdrive jobs
  tgdrive pause | resume | stop | clear
  tgdrive ls
  tgdrive search "text"
  tgdrive mkdir "/Files/New"
  tgdrive download "/Archive" --dest "D:\\Restored" --start
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(HERE, "settings.json")


def die(message, code=1):
    print(f"ошибка: {message}", file=sys.stderr)
    sys.exit(code)


def api_config():
    try:
        with open(SETTINGS, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        die("не найден settings.json — приложение ни разу не запускалось?")
    cfg = data.get("api") or {}
    if not cfg.get("enabled", True):
        die("локальный API отключён в настройках приложения")
    return cfg.get("port", 8765), cfg.get("token", "")


def request(method, path, body=None, params=None):
    port, token = api_config()
    url = f"http://127.0.0.1:{port}{path}"
    if params:
        from urllib.parse import urlencode
        url += "?" + urlencode(params)
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Api-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
            die(payload.get("error") or f"HTTP {exc.code}")
        except Exception:
            die(f"HTTP {exc.code}")
    except (urllib.error.URLError, ConnectionError):
        die("приложение не запущено (или API недоступен). Запусти TG Drive RE и повтори.")
    if not payload.get("ok"):
        die(payload.get("error") or "неизвестная ошибка")
    return payload.get("data")


def human_size(num):
    if not num:
        return "—"
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if num < 1024 or unit == "ТБ":
            return f"{num:.1f} {unit}" if unit != "Б" else f"{int(num)} Б"
        num /= 1024.0


def human_eta(seconds):
    if not seconds:
        return ""
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds} с"
    if seconds < 3600:
        return f"{seconds // 60} мин"
    return f"{seconds // 3600} ч {seconds % 3600 // 60} мин"


STATUS_ICON = {
    "queued": "…",
    "running": "▶",
    "done": "✓",
    "skipped": "⏭",
    "failed": "✗",
    "canceled": "⏹",
}


def print_jobs(jobs, as_json):
    if as_json:
        print(json.dumps(jobs, ensure_ascii=False, indent=2))
        return
    if not jobs:
        print("очередь пуста")
        return
    for job in jobs:
        icon = STATUS_ICON.get(job.get("status"), "?")
        progress = ""
        if job.get("status") == "running":
            progress = f" {job.get('progress', 0):.0f}%"
            if job.get("eta"):
                progress += f" ~{human_eta(job['eta'])}"
        size = human_size(job.get("size"))
        line = f"{icon} {job.get('name')}  [{size}]{progress}"
        if job.get("status") == "failed" and job.get("error"):
            line += f"  — {job['error']}"
        suffix = "" if job.get("kind") == "upload" else "  (скачивание)"
        print(line + suffix + f"   id={job.get('id')}")


def ensure_start(args):
    if getattr(args, "start", False):
        request("POST", "/queue/resume")


def cmd_status(args):
    data = request("GET", "/status")
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    user = data.get("user") or {}
    print(f"аккаунт: {user.get('name', '—')} (id {user.get('id', '—')})"
          f"{' • Premium' if user.get('premium') else ''}")
    counts = data.get("counts") or {}
    print("очередь: " + (", ".join(f"{k}={v}" for k, v in counts.items()) or "пусто"))
    print("состояние:", "на паузе" if data.get("paused") else "работает")
    current = data.get("current")
    if current:
        print(f"сейчас: {current.get('name')} — {current.get('progress', 0):.0f}%")
    print("уведомления в Избранное:", "вкл" if data.get("notify_enabled") else "выкл")


def cmd_jobs(args):
    jobs = request("GET", "/jobs", params={"status": args.status} if args.status else None)
    print_jobs(jobs, args.json)


def cmd_add(args):
    if not args.paths:
        die("укажите хотя бы один путь")
    missing = [p for p in args.paths if not os.path.exists(p)]
    if missing:
        die("не найдено: " + ", ".join(missing))
    data = request("POST", "/jobs", {"paths": args.paths, "to": args.to, "kind": "upload"})
    print(f"в очередь добавлено: {len(data)}")
    for item in data[:20]:
        print(f"  + {item['name']} ({human_size(item.get('size'))})")
    if len(data) > 20:
        print(f"  … и ещё {len(data) - 20}")
    ensure_start(args)


def cmd_add_folder(args):
    args.paths = [args.path]
    cmd_add(args)


def cmd_add_contents(args):
    folder = args.folder
    if not os.path.isdir(folder):
        die("не папка: " + folder)
    data = request("POST", "/jobs/contents", {"folder": folder, "to": args.to})
    print(f"в очередь добавлено: {len(data)} (содержимое {folder})")
    for item in data[:20]:
        print(f"  + {item['name']}")
    if len(data) > 20:
        print(f"  … и ещё {len(data) - 20}")
    ensure_start(args)


def cmd_simple(args, method, path):
    data = request(method, path)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print("готово")


def cmd_ls(args):
    folders = request("GET", "/folders")
    if args.json:
        print(json.dumps(folders, ensure_ascii=False, indent=2))
        return
    for folder in folders:
        print(folder)


def cmd_search(args):
    data = request("GET", "/search", params={"q": args.query})
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    for folder in data.get("folders", []):
        print("📁 " + folder)
    for file in data.get("files", []):
        print("📄 " + file)
    if not data.get("folders") and not data.get("files"):
        print("ничего не найдено")


def cmd_mkdir(args):
    data = request("POST", "/folders", {"path": args.path})
    print(("создана: " if data.get("created") else "уже есть: ") + data.get("path", ""))


def cmd_download(args):
    data = request("POST", "/downloads", {"entries": args.entries, "dest": args.dest})
    print(f"в очередь добавлено: {len(data)}")
    for item in data:
        print(f"  + {item['name']}")
    ensure_start(args)


def cmd_delete(args):
    data = request("POST", "/entries/delete", {"entries": args.entries})
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    for entry in data.get("removed", []):
        print("удалено: " + entry)
    for err in data.get("errors", []):
        print("ошибка: " + str(err.get("path")) + " — " + str(err.get("error")))
    if not data.get("removed") and not data.get("errors"):
        print("нечего удалять")


def build_parser():
    p = argparse.ArgumentParser(prog="tgdrive", description="Пульт TG Drive RE")
    p.add_argument("--json", action="store_true", help="машинный вывод (JSON)")

    sub = p.add_subparsers(dest="command", required=True)

    def with_json(sp):
        sp.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="машинный вывод (JSON)")
        return sp

    sp = with_json(sub.add_parser("status", help="состояние клиента и очереди"))
    sp.set_defaults(func=cmd_status)

    sp = with_json(sub.add_parser("jobs", help="список заданий очереди"))
    sp.add_argument("--status", help="фильтр: queued/running/done/skipped/failed/canceled")
    sp.set_defaults(func=cmd_jobs)

    sp = with_json(sub.add_parser("add", help="добавить пути (каждый путь = задание)"))
    sp.add_argument("paths", nargs="+", help="локальные файлы или папки")
    sp.add_argument("--to", required=True, help="папка в облаке, например /Files/")
    sp.add_argument("--start", action="store_true", help="сразу запустить очередь")
    sp.set_defaults(func=cmd_add)

    sp = with_json(sub.add_parser("add-folder", help="папка целиком одним архивом"))
    sp.add_argument("path")
    sp.add_argument("--to", required=True)
    sp.add_argument("--start", action="store_true")
    sp.set_defaults(func=cmd_add_folder)

    sp = with_json(sub.add_parser("add-contents", help="каждый элемент папки = задание"))
    sp.add_argument("folder")
    sp.add_argument("--to", required=True)
    sp.add_argument("--start", action="store_true")
    sp.set_defaults(func=cmd_add_contents)

    sp = with_json(sub.add_parser("add-files", help="файлы как есть (без архива)"))
    sp.add_argument("paths", nargs="+")
    sp.add_argument("--to", required=True)
    sp.add_argument("--start", action="store_true")
    sp.set_defaults(func=cmd_add)

    sp = with_json(sub.add_parser("pause", help="пауза после текущего файла"))
    sp.set_defaults(func=lambda a: cmd_simple(a, "POST", "/queue/pause"))

    sp = with_json(sub.add_parser("resume", help="продолжить очередь"))
    sp.set_defaults(func=lambda a: cmd_simple(a, "POST", "/queue/resume"))

    sp = with_json(sub.add_parser("stop", help="оборвать текущую передачу и встать на паузу"))
    sp.set_defaults(func=lambda a: cmd_simple(a, "POST", "/queue/stop"))

    sp = with_json(sub.add_parser("clear", help="убрать завершённые задания"))
    sp.set_defaults(func=lambda a: cmd_simple(a, "POST", "/queue/clear"))

    sp = with_json(sub.add_parser("rm", help="снять задание из очереди"))
    sp.add_argument("id")
    sp.set_defaults(func=lambda a: cmd_simple(a, "DELETE", f"/jobs/{a.id}"))

    sp = with_json(sub.add_parser("retry", help="повторить задание"))
    sp.add_argument("id")
    sp.set_defaults(func=lambda a: cmd_simple(a, "POST", f"/jobs/{a.id}/retry"))

    sp = with_json(sub.add_parser("up", help="поднять задание в очереди"))
    sp.add_argument("id")
    sp.set_defaults(func=lambda a: cmd_simple(a, "POST", f"/jobs/{a.id}/up"))

    sp = with_json(sub.add_parser("ls", help="папки в облаке"))
    sp.set_defaults(func=cmd_ls)

    sp = with_json(sub.add_parser("search", help="поиск по именам"))
    sp.add_argument("query")
    sp.set_defaults(func=cmd_search)

    sp = with_json(sub.add_parser("mkdir", help="создать папку в облаке"))
    sp.add_argument("path")
    sp.set_defaults(func=cmd_mkdir)

    sp = with_json(sub.add_parser("download", help="скачать записи облака на диск"))
    sp.add_argument("entries", nargs="+", help="пути в облаке, например \"/Files/Archive\"")
    sp.add_argument("--dest", required=True, help="куда сохранять на диске")
    sp.add_argument("--start", action="store_true")
    sp.set_defaults(func=cmd_download)

    sp = with_json(sub.add_parser("delete", help="удалить записи из облака (чат и список)"))
    sp.add_argument("entries", nargs="+", help="путь файла или папки (папку — со слэшем на конце)")
    sp.set_defaults(func=cmd_delete)

    return p


def main():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except Exception:
            pass
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
