import asyncio
import sys
import warnings
import threading

# Suppress all deprecation warnings
warnings.filterwarnings('ignore', category=DeprecationWarning)

# ------------------------------------------------------------------
# Один постоянный asyncio-луп в отдельном потоке.
# Раньше луп запускался на каждый вызов (run_until_complete), из-за чего
# не могла жить фоновая очередь: она замирала, как только UI ничего не ждал.
# Теперь Pyrogram-клиент и очередь живут в этом лупе, а eel-вызовы просто
# дожидаются результата, не блокируя gevent-хаб (см. run_async).
# ------------------------------------------------------------------
ASYNC_LOOP = None
_ASYNC_LOOP_READY = threading.Event()


def _async_loop_worker(loop):
	asyncio.set_event_loop(loop)
	loop.run_forever()


def _start_async_loop():
	global ASYNC_LOOP
	if ASYNC_LOOP is not None:
		return ASYNC_LOOP
	loop = asyncio.new_event_loop()
	threading.Thread(target=_async_loop_worker, args=(loop,), name="tgdrive-async", daemon=True).start()
	ASYNC_LOOP = loop
	_ASYNC_LOOP_READY.set()
	return loop


_start_async_loop()

from pyrogram import Client
from pyrogram.errors import FloodWait, BadRequest, UnknownError
from tkinter import Tk
from tkinter.filedialog import askopenfilenames, asksaveasfilename, askdirectory
import time
import eel
import os
import shutil
from PIL import Image
import cv2
import json
import tempfile
import subprocess
# --- Модули приложения лежат в scripts/ — добавляем папку в путь поиска ---
import os as _os, sys as _sys
_SCRIPTS_DIR = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "scripts")
if _SCRIPTS_DIR not in _sys.path:
	_sys.path.insert(0, _SCRIPTS_DIR)

from archiver import SevenZipManager, MultiVolumeArchiver
from pyrogram_optimizer import get_optimizer

phone = ""
started = False
previews_show = True
preview_only_images = False
global_lang = "RU"
PATH = []
current_path = "/"
current_sort = "by_alphabet"
__version__ = 1.6
current_file_size = 0  # For download progress tracking
custom_temp_folder = None  # Custom temp folder path

# Initialize archiver for large files
sz_manager = None
archiver = None
try:
	sz_manager = SevenZipManager()
	archiver = MultiVolumeArchiver(sz_manager, is_premium=False)
	print(f"✅ 7-Zip найден: {sz_manager.seven_zip_path}")
except Exception as e:
	print(f"⚠️ 7-Zip не найден. Файлы >2GB не будут поддерживаться. Установите 7-Zip: https://www.7-zip.org/")
	print(f"   Ошибка: {e}")

# Initialize optimizer for upload/download speed optimization
optimizer = get_optimizer()
print("✅ Оптимизатор загрузки инициализирован (адаптивные чанки + умный FloodWait)")

CONTENT_TYPES = ["text", "audio", "document", "photo", "sticker", "video", "video_note", "voice", "location", "contact",
                 "new_chat_members", "left_chat_member", "new_chat_title", "new_chat_photo", "delete_chat_photo",
                 "group_chat_created", "supergroup_chat_created", "channel_chat_created", "migrate_to_chat_id",
                 "migrate_from_chat_id", "pinned_message"]

HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/81.0.4044.138 Safari/537.36'}


def resource_path(relative_path):
    base_path = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)

def executable_path(to_where="folder"):
	_path = os.path.abspath(__file__)
	
	if to_where == "file":
		return _path

	_path = _path.split("\\")
	_path = _path[0:-1]

	final_path = ""
	for i in range(len(_path)):
		final_path += _path[i]
		if i != len(_path)-1:
			final_path += "\\"

	return final_path

def format_file_size(bytes_size):
	"""Format file size in human-readable format"""
	for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
		if bytes_size < 1024.0:
			return f"{bytes_size:.2f} {unit}"
		bytes_size /= 1024.0
	return f"{bytes_size:.2f} PB"

def get_temp_dir(prefix="tgdrive_"):
	"""Get temporary directory path (custom or system default)"""
	global custom_temp_folder
	if custom_temp_folder and os.path.exists(custom_temp_folder):
		temp_path = os.path.join(custom_temp_folder, prefix + os.urandom(8).hex())
		os.makedirs(temp_path, exist_ok=True)
		return temp_path
	else:
		return tempfile.mkdtemp(prefix=prefix)


# ============================================
# ОЧЕРЕДЬ ЗАДАНИЙ (jobs.json)
# ============================================

from queue_core import (
	JobStore,
	JobCanceled,
	KIND_UPLOAD,
	KIND_DOWNLOAD,
	STATUS_DONE,
	STATUS_SKIPPED,
	STATUS_FAILED,
	STATUS_CANCELED,
)
from queue_runner import QueueRunner

JOB_STORE = JobStore(os.path.join(executable_path(), "jobs.json"))
QUEUE_RUNNER = None          # создаётся в starting_async, когда поднят клиент
JOB_PROGRESS_HOOK = None     # выставляет QueueRunner на время задания
JOB_SIZE_REPORTED = None     # {'current': int, 'total': int}


def ui_alive():
	"""Есть ли открытое окно интерфейса (websocket)."""
	return bool(getattr(eel, "_websockets", None))


# ------------------------------------------------------------------
# Мост «фоновая очередь → UI».
# Вызывать eel напрямую из потока asyncio нельзя: gevent-сокеты не
# потокобезопасны, вызов подвисает и загрузка замирает. Поэтому задачи
# складываются в очередь, а выполняет их greenlet в главном потоке.
# ------------------------------------------------------------------
import queue as _queue

UI_OUTBOX = _queue.Queue()
UI_PUMP_STARTED = False


def _ui_pump():
	while True:
		try:
			task = UI_OUTBOX.get_nowait()
		except _queue.Empty:
			# Обязательно отдаём управление хабу: обычный blocking get()
			# заблокировал бы весь главный поток вместе с веб-сервером.
			eel.sleep(0.05)
			continue
		try:
			task()
		except Exception:
			pass


def start_ui_pump():
	global UI_PUMP_STARTED
	if UI_PUMP_STARTED:
		return
	try:
		eel.spawn(_ui_pump)
		UI_PUMP_STARTED = True
	except Exception as exc:
		print(f"⚠️ UI-мост не запущен: {exc}")


def ui_push(task):
	"""Отправить вызов в UI через главный поток. Без окна — молча пропустить."""
	if not ui_alive():
		return
	UI_OUTBOX.put(task)


def queue_notify_ui(payload):
	"""Пуш в интерфейс. Падения UI не должны ломать очередь."""
	ui_push(lambda: eel.queue_event(payload))


def queue_on_event(payload):
	"""Событие очереди: обновляем UI и (если включено) пишем в Saved Messages."""
	queue_notify_ui(payload)
	if payload.get("type") == "finished":
		try:
			notify_finished_job(payload)
		except Exception:
			pass


def notify_finished_job(payload):
	"""Короткое сообщение в «Избранное» о результате задания."""
	if not notify_setting_enabled():
		return
	job = JOB_STORE.get(payload.get("job"))
	if not job:
		return
	status = job.get("status")
	name = job.get("name")
	size = job.get("size")
	started, finished = job.get("started_at"), job.get("finished_at")
	duration = ""
	if started and finished:
		secs = int(finished - started)
		duration = f" / {secs // 60} мин {secs % 60} с" if secs >= 60 else f" / {secs} с"

	if status == STATUS_DONE:
		human = format_file_size(size) if size else "—"
		text = f"✅ {name} — {human}{duration}"
	elif status == STATUS_SKIPPED:
		text = f"⏭ {name} — уже есть в облаке"
	elif status == STATUS_FAILED:
		text = f"❌ {name} — {job.get('error') or 'ошибка'}"
	else:
		return

	async def _send():
		try:
			await app.send_message("me", text)
		except Exception as exc:
			print(f"⚠️ Не удалось отправить уведомление: {exc}")

	try:
		asyncio.ensure_future(_send(), loop=ASYNC_LOOP)
	except Exception:
		pass


def queue_start_if_needed():
	"""Поднять воркер очереди в лупе Pyrogram-клиента."""
	global QUEUE_RUNNER
	if QUEUE_RUNNER is None:
		QUEUE_RUNNER = QueueRunner(JOB_STORE, execute_job, on_event=queue_on_event)
		QUEUE_RUNNER.start()
	return QUEUE_RUNNER

# ============================================
# ASYNC HELPER FUNCTIONS
# ============================================

def _wait_task(task, timeout=None):
	"""Дождаться asyncio-задачи из чужого потока.

	Ожидание «gevent-дружелюбное»: пока задача работает, хаб eel успевает
	обслуживать другие вызовы (кнопки паузы/стопа живы даже во время
	многочасовой загрузки).
	"""
	import time as _time
	in_greenlet_thread = threading.current_thread() is threading.main_thread()
	gevent_mod = None
	if in_greenlet_thread:
		try:
			import gevent as gevent_mod
		except ImportError:
			gevent_mod = None

	deadline = None if timeout is None else _time.monotonic() + timeout
	while not task.done():
		if deadline is not None and _time.monotonic() > deadline:
			raise TimeoutError("run_async: превышено время ожидания")
		if gevent_mod is not None:
			gevent_mod.sleep(0.03)
		else:
			_time.sleep(0.03)

	if task.cancelled():
		raise asyncio.CancelledError("корутина отменена")
	exc = task.exception()
	if exc is not None:
		raise exc
	return task.result()


def run_async(coro):
	"""Выполнить корутину в постоянном лупе приложения и дождаться результата."""
	loop = ASYNC_LOOP
	if loop is None or not loop.is_running():
		# Аварийный путь — не должно случаться, но пусть лучше работает как раньше
		loop = asyncio.new_event_loop()
		asyncio.set_event_loop(loop)
		return loop.run_until_complete(coro)

	box = {}

	def _submit():
		try:
			box["task"] = loop.create_task(coro)
		except Exception as exc:  # луп мог закрыться между проверкой и вызовом
			box["error"] = exc

	loop.call_soon_threadsafe(_submit)
	while "task" not in box and "error" not in box:
		time.sleep(0.01)
	if "error" in box:
		raise box["error"]
	return _wait_task(box["task"])

async def run_in_executor(func, *args):
	"""Запустить синхронную функцию в executor"""
	loop = asyncio.get_event_loop()
	return await loop.run_in_executor(None, func, *args)

async def run_subprocess_async(cmd, **kwargs):
	"""Запустить subprocess асинхронно"""
	loop = asyncio.get_event_loop()
	return await loop.run_in_executor(None, lambda: subprocess.run(cmd, **kwargs))

def cleanup_old_temp_folders():
	"""Clean up old temporary folders left from previous sessions"""
	global custom_temp_folder
	import time
	
	# List of directories to check
	dirs_to_check = []
	
	# Add custom temp folder if set
	if custom_temp_folder and os.path.exists(custom_temp_folder):
		dirs_to_check.append(custom_temp_folder)
	
	# Add system temp folder
	dirs_to_check.append(tempfile.gettempdir())
	
	cleaned_count = 0
	for temp_base in dirs_to_check:
		try:
			for item in os.listdir(temp_base):
				# Check if it's a tgdrive temp folder
				if item.startswith("tgdrive_"):
					folder_path = os.path.join(temp_base, item)
					if os.path.isdir(folder_path):
						try:
							# Check if folder is older than 1 hour
							folder_age = time.time() - os.path.getmtime(folder_path)
							if folder_age > 3600:  # 1 hour
								shutil.rmtree(folder_path)
								cleaned_count += 1
								print(f"🧹 Удалена старая временная папка: {item}")
						except Exception as e:
							# Skip if we can't delete (might be in use)
							pass
		except Exception as e:
			# Skip if we can't access the directory
			pass
	
	if cleaned_count > 0:
		print(f"✅ Очищено старых временных папок: {cleaned_count}")
	else:
		print("✅ Старые временные папки не найдены")

def load_langs():
	global LANGUAGES
	with open(resource_path("Web\\languages.json"), 'r', encoding = 'utf-8') as file:
		lines = file.read().split("=")
		lines = '{"'+lines[0].replace(" ",'')+'":'+lines[1]+"}"
		lines = lines.replace("/", '')
		LANGUAGES = json.loads(lines)['LANGUAGES']
load_langs()

@eel.expose
def get_global_lang():
	global global_lang
	try:
		with open('settings.json', 'r', encoding = 'utf-8') as file:
			lines = json.loads(file.read())
			global_lang = lines["lang"]
			return lines["lang"]

	except:
		return

@eel.expose
def change_lang(lang):
	global global_lang
	try:
		with open('settings.json', 'r', encoding = 'utf-8') as file:
			lines = json.loads(file.read())

	except FileNotFoundError:
		lines = {}

	lines["lang"] = lang
	global_lang = lang
	with open('settings.json', 'w', encoding = 'utf-8') as file:
		file.write(json.dumps(lines, ensure_ascii=False, indent=2))	

@eel.expose
def show_preview_setting():
	global previews_show
	try:
		with open('settings.json', 'r', encoding = 'utf-8') as file:
			lines = json.loads(file.read())
			previews_show = lines["show_preview"]
			return lines["show_preview"]

	except:
		return True

@eel.expose
def save_preview_settings(val):
	global previews_show
	try:
		with open('settings.json', 'r', encoding = 'utf-8') as file:
			lines = json.loads(file.read())

	except FileNotFoundError:
		lines = {}

	lines["show_preview"] = val
	previews_show = val
	with open('settings.json', 'w', encoding = 'utf-8') as file:
		file.write(json.dumps(lines, ensure_ascii=False, indent=2))

@eel.expose
def get_preview_only_images():
	global preview_only_images
	try:
		with open('settings.json', 'r', encoding = 'utf-8') as file:
			lines = json.loads(file.read())
			preview_only_images = lines["preview_only_images"]
			return lines["preview_only_images"]

	except:
		return False

@eel.expose
def save_preview_only_images(val):
	global preview_only_images
	try:
		with open('settings.json', 'r', encoding = 'utf-8') as file:
			lines = json.loads(file.read())

	except FileNotFoundError:
		lines = {}

	lines["preview_only_images"] = val
	preview_only_images = val
	with open('settings.json', 'w', encoding = 'utf-8') as file:
		file.write(json.dumps(lines, ensure_ascii=False, indent=2))	

def save_sorting():
	try:
		with open('settings.json', 'r', encoding = 'utf-8') as file:
			lines = json.loads(file.read())

	except FileNotFoundError:
		lines = {}

	lines["sort_by"] = current_sort
	with open('settings.json', 'w', encoding = 'utf-8') as file:
		file.write(json.dumps(lines, ensure_ascii=False, indent=2))

@eel.expose
def sort_by(what):
	global current_sort
	if what == current_sort:
		current_sort = str(what) + "_reverse"
	else:
		current_sort = what
	save_sorting()

@eel.expose()
def get_curent_arrow():
	global current_sort
	try:
		with open('settings.json', 'r', encoding = 'utf-8') as file:
			lines = json.loads(file.read())
			current_sort = lines["sort_by"]

	except:
		current_sort = "by_alphabet"
	return current_sort

@eel.expose
def create_config(api_id, api_hash, phone_number):
	global phone
	phone = phone_number
	with open(executable_path()+'\\config.ini', 'w') as file:
		file.write('[pyrogram]\napi_id = ' + str(api_id) + "\napi_hash = "+ str(api_hash))


@eel.expose
def starting():
	"""Синхронная обертка для Eel"""
	return run_async(starting_async())

async def starting_async():
	"""Async версия инициализации"""
	global phone, started, app
	first_time = False
	if not started:
		# Load temp folder setting at startup
		load_temp_folder_setting()
		
		# ✅ ИЗМЕНЕНИЕ: Async очистка старых папок
		await run_in_executor(cleanup_old_temp_folders)
		
		# Read API credentials from config.ini
		config_path = executable_path() + '\\config.ini'
		api_id = None
		api_hash = None
		
		try:
			with open(config_path, 'r') as f:
				for line in f:
					if 'api_id' in line:
						api_id = line.split('=')[1].strip()
					elif 'api_hash' in line:
						api_hash = line.split('=')[1].strip()
		except FileNotFoundError:
			pass
		
		if phone == "":
			if api_id and api_hash:
				app = Client("TelegramCloud", api_id=api_id, api_hash=api_hash)
			else:
				app = Client("TelegramCloud")
		else:
			first_time = True
			if api_id and api_hash:
				app = Client("TelegramCloud", api_id=api_id, api_hash=api_hash, phone_number=phone)
			else:
				app = Client("TelegramCloud", phone_number=phone)
		started = True
		
		# ✅ ИЗМЕНЕНИЕ: Async start
		await app.start()
		
		# Поднимаем воркер очереди: он живёт в этом же лупе до закрытия приложения
		try:
			queue_start_if_needed()
		except Exception as _qe:
			print(f"⚠️ Не удалось запустить очередь: {_qe}")
		
		# Ensure client has loaded user info
		if app.me is None:
			try:
				# Force load user info
				await app.get_me()
			except:
				pass
		
		if first_time:
			await app.send_message('TelegCloudyBot', "/start")

@eel.expose
def check_theme():
	try:
		with open('settings.json', 'r', encoding = 'utf-8') as file:
			lines = json.loads(file.read())
			return lines["theme"]

	except:
		return

@eel.expose
def save_theme(theme_name):
	try:
		with open('settings.json', 'r', encoding = 'utf-8') as file:
			lines = json.loads(file.read())

	except FileNotFoundError:
		lines = {}

	lines["theme"] = theme_name
	with open('settings.json', 'w', encoding = 'utf-8') as file:
		file.write(json.dumps(lines, ensure_ascii=False, indent=2))

@eel.expose
def get_path():
	root = Tk()
	root.withdraw()
	root.wm_attributes('-topmost', 1)
	files = askopenfilenames(parent=root)
	return files

@eel.expose
def get_folder():
	"""Выбор папки для загрузки"""
	root = Tk()
	root.withdraw()
	root.wm_attributes('-topmost', 1)
	folder = askdirectory(parent=root)
	return folder if folder else None

@eel.expose
def get_multiple_items():
	"""Выбор нескольких файлов и папок для загрузки"""
	import tkinter as tk
	from tkinter import messagebox
	
	all_items = []
	
	# Создаем главное окно для диалогов
	root = Tk()
	root.withdraw()
	root.wm_attributes('-topmost', 1)
	
	# Шаг 1: Выбор файлов
	files = askopenfilenames(parent=root, title="Выберите файлы (или нажмите Отмена для пропуска)")
	if files:
		all_items.extend(list(files))
	
	# Шаг 2: Спросить, нужно ли добавить папки
	if messagebox.askyesno("Добавить папки?", "Хотите добавить папки к загрузке?", parent=root):
		while True:
			folder = askdirectory(parent=root, title="Выберите папку (или нажмите Отмена для завершения)")
			if folder:
				all_items.append(folder)
				# Спросить, добавить ли еще папки
				if not messagebox.askyesno("Добавить еще?", "Добавить еще одну папку?", parent=root):
					break
			else:
				break
	
	root.destroy()
	return all_items if all_items else None

@eel.expose
def get_temp_folder():
	"""Выбор кастомной папки для временных файлов"""
	root = Tk()
	root.withdraw()
	root.wm_attributes('-topmost', 1)
	folder = askdirectory(parent=root, title="Выберите папку для временных файлов")
	return folder if folder else None

@eel.expose
def save_temp_folder(folder_path):
	"""Сохранить путь к кастомной temp папке"""
	global custom_temp_folder, archiver, sz_manager
	try:
		with open('settings.json', 'r', encoding='utf-8') as file:
			lines = json.loads(file.read())
	except FileNotFoundError:
		lines = {}
	
	lines["temp_folder_path"] = folder_path
	custom_temp_folder = folder_path if folder_path else None
	
	# Reinitialize archiver with new temp folder
	if sz_manager:
		archiver = MultiVolumeArchiver(sz_manager, is_premium=False, custom_temp_folder=custom_temp_folder)
	
	with open('settings.json', 'w', encoding='utf-8') as file:
		file.write(json.dumps(lines, ensure_ascii=False, indent=2))
	
	return True

@eel.expose
def get_temp_folder_setting():
	"""Получить сохраненный путь к temp папке"""
	try:
		with open('settings.json', 'r', encoding='utf-8') as file:
			lines = json.loads(file.read())
			return lines.get("temp_folder_path", "")
	except:
		return ""

@eel.expose
def load_temp_folder_setting():
	"""Загрузить настройку temp папки при старте"""
	global custom_temp_folder, archiver, sz_manager
	try:
		with open('settings.json', 'r', encoding='utf-8') as file:
			lines = json.loads(file.read())
			temp_path = lines.get("temp_folder_path", "")
			if temp_path and os.path.exists(temp_path):
				custom_temp_folder = temp_path
				# Reinitialize archiver with custom temp folder
				if sz_manager:
					archiver = MultiVolumeArchiver(sz_manager, is_premium=False, custom_temp_folder=custom_temp_folder)
				print(f"📁 Используется кастомная temp папка: {temp_path}")
				return temp_path
	except:
		pass
	return ""

async def progress(current, total, client):
	global x, y, stop_transmit
	if JOB_PROGRESS_HOOK:
		JOB_PROGRESS_HOOK(current, total)
	if JOB_STORE.stop_requested():
		stop_transmit = True
	stop_transm = False
	percent = round(current * 100 / total, 1)
	idx, total_idx = x, y
	ui_push(lambda: eel.progres(idx, total_idx, percent))
	if stop_transmit:
		print(LANGUAGES[global_lang]["python"]["download_cancel"])
		stop_transmit = True
		client.stop_transmission()
	print(str(x) + "/" + str(y) + " : " + str(round(current * 100 / total, 1)) + "%")


def file_exists(file):
	global PATH
	for i in PATH:
		if i == file:
			return True
	return False


@eel.expose
def read_path():
	global PATH
	PATH = []
	try:
		with open('path.bd', 'r', encoding = 'utf-8') as file:
			F = file.readlines()
			for i in F:
				PATH.append(json.loads(i)[0])

		return PATH
	except:
		None

def create_preview(file):
	index = file.split(".")[-1].lower()
	type_of_file = ""
	for i in file_types:
		for x in i:
			if x == index:
				type_of_file = file_types_str[file_types.index(i)]
				break
	if type_of_file == "image":
		print(LANGUAGES[global_lang]["python"]["generating_preview"])
		try:
			os.makedirs("Temp")
		except:
			None
		img = Image.open(file)
		img = img.resize((int(400*img.width/img.height), 400))
		img.save('Temp\\resized_image.'+index)
		return 'Temp\\resized_image.'+index
	if not preview_only_images:
		if type_of_file == "video":
			print(LANGUAGES[global_lang]["python"]["generating_preview"])
			try:
				os.makedirs("Temp")
			except:
				None
			vidcap = cv2.VideoCapture(file)
			success,image = vidcap.read()
			cv2.imwrite("Temp\\frame.png", image)
			img = Image.open("Temp\\frame.png")
			img = img.resize((int(400*img.width/img.height), 400))
			img.save('Temp\\resized_image.png')
			return 'Temp\\resized_image.png'
	return

@eel.expose
def upload(array, path):
	"""Синхронная обертка для Eel"""
	return run_async(upload_async(array, path))

async def upload_async(array, path):
	"""Async версия загрузки файлов"""
	logs = []
	global x, y, PATH, stop_transmit, archiver, _UPLOAD_TRACK
	_UPLOAD_TRACK = {"status": None, "error": None}
	stop_transmit = False
	x = 1
	y = len(array)
	read_path()
	for i in array:
		splited = i.split('/')
		name = splited[-1]
		path_ = str(path) + str(name)

		if file_exists(path_):
			tmp_ = i.split("/")[-1]
			_UPLOAD_TRACK = {"status": STATUS_SKIPPED, "error": "такой файл уже есть, загрузка отменена"}
			logs.append(LANGUAGES[global_lang]["python"]["file"] + str(tmp_) + LANGUAGES[global_lang]["python"]["already_exist"])
			print("  "+LANGUAGES[global_lang]["python"]["file"] + str(i) + LANGUAGES[global_lang]["python"]["already_exist"])
			x+=1
			continue

		print(i)
		
		# Check if it's a directory
		is_directory = os.path.isdir(i)
		temp_dir = None
		multi_temp_dir = None
		volumes = []
		is_multivolume = False
		is_folder_archive = False
		split_done = False
		
		# If it's a directory, create archive first
		if is_directory:
			if not archiver:
				error_msg = f"❌ Невозможно загрузить папку {name}: 7-Zip не установлен"
				print(error_msg)
				logs.append(error_msg)
				x += 1
				continue
			
			is_folder_archive = True
			print(f"📁 Архивирование папки: {name}")

			# Заранее считаем размер папки: если она заведомо больше лимита —
			# сразу режем на тома прямо из папки, без промежуточного .7z
			# (иначе архив архивируется повторно и занимает двойное место).
			folder_size = await run_in_executor(local_dir_size, i)
			file_size = folder_size
			split_done = False
			if archiver and archiver.needs_splitting_size(folder_size):
				try:
					print(f"📦 Папка {format_file_size(folder_size)} — сразу многотомный архив")
					volumes, multi_temp_dir = await run_in_executor(archiver.create_archive, i, None, True, folder_compression_level())
					split_done = True
					is_multivolume = True
					file_size = folder_size
				except Exception as e:
					split_done = False
					volumes = []
					if multi_temp_dir and os.path.exists(multi_temp_dir):
						await run_in_executor(shutil.rmtree, multi_temp_dir)
					multi_temp_dir = None
					print(f"⚠️ Не удалось создать многотомный архив, пробуем обычный: {e}")

			if not split_done:
				# Create temporary archive of the folder
				temp_dir = get_temp_dir(prefix="tgdrive_folder_")
				archive_path = os.path.join(temp_dir, f"{name}.7z")

				try:
					# Create archive with compression
					cmd = [
						archiver.sz.seven_zip_path,
						"a",  # Add to archive
						"-mx=" + folder_compression_level(),  # уровень сжатия папок (настройка)
						"-mmt=on",  # Multi-threading
						archive_path,
						i + "\\*"  # All contents of folder
					]

					result = await run_subprocess_async(cmd, capture_output=True, timeout=3600)
					if result.returncode != 0:
						raise Exception(f"Ошибка архивирования: {result.stderr.decode('utf-8', errors='ignore')}")

					print(f"✅ Папка заархивирована: {format_file_size(os.path.getsize(archive_path))}")

					# Now use this archive as the file to upload
					i = archive_path
					file_size = os.path.getsize(i)

				except Exception as e:
					error_msg = f"❌ Ошибка архивирования папки {name}: {str(e)}"
					print(error_msg)
					logs.append(error_msg)
					if temp_dir and os.path.exists(temp_dir):
						await run_in_executor(shutil.rmtree, temp_dir)
					x += 1
					continue
		else:
			file_size = os.path.getsize(i)
		
		try:
			need_volumes = (not split_done) and bool(archiver) and archiver.needs_splitting(i)
			if split_done or need_volumes:
				is_multivolume = True
				if need_volumes:
					print(f"📦 Файл больше лимита ({format_file_size(file_size)}), создание многотомного архива...")

					# Create multi-volume archive
					volumes, multi_temp_dir = await run_in_executor(archiver.create_archive, i)
				
				# Загрузка томов (по одному тому за раз)
				print(f"🚀 Загрузка {len(volumes)} томов...")
				
				async def upload_volume(vol_idx, vol_path):
					"""Загрузить один том"""
					print(f"📤 Загрузка тома {vol_idx}/{len(volumes)}: {os.path.basename(vol_path)}")
					
					# ✅ ОПТИМИЗАЦИЯ: Используем оптимизированную загрузку для томов
					vol_message = await optimizer.upload_with_retry(
						app,
						'TelegCloudyBot',
						vol_path,
						caption=f"📦 {name} - Том {vol_idx}/{len(volumes)}",
						progress_callback=lambda c, t, s, stats: progress(c, t, app),
						use_adaptive_chunking=True,
						max_retries=5
					)
					
					return {
						'volume_number': vol_idx,
						'message_id': vol_message.id,
						'file_id': vol_message.document.file_id,
						'file_size': vol_message.document.file_size
					}
				
				# Загружаем все тома параллельно
				upload_tasks = [
					upload_volume(vol_idx, vol_path) 
					for vol_idx, vol_path in enumerate(volumes, 1)
				]
				
				volume_messages = await asyncio.gather(*upload_tasks)
				
				if stop_transmit:
					# Cleanup before returning
					if multi_temp_dir and os.path.exists(multi_temp_dir):
						await run_in_executor(shutil.rmtree, multi_temp_dir)
					if temp_dir and os.path.exists(temp_dir):
						await run_in_executor(shutil.rmtree, temp_dir)
					return logs
				
				# Save multivolume metadata to path.bd
				multivolume_data = {
					'is_multivolume': True,
					'is_folder': is_folder_archive,
					'original_name': name,
					'original_size': file_size,
					'volumes': volume_messages,
					'total_volumes': len(volumes)
				}
				
				# ✅ ИЗМЕНЕНИЕ: Async запись в файл
				import aiofiles
				async with aiofiles.open('path.bd', 'a', encoding='utf-8') as file:
					await file.write(json.dumps([path_, multivolume_data], ensure_ascii=False) + "\n")
				
				print(f"✅ Многотомный файл загружен: {name} ({len(volumes)} томов)")
				
				# Cleanup multi-volume temp dir
				if multi_temp_dir and os.path.exists(multi_temp_dir):
					await run_in_executor(shutil.rmtree, multi_temp_dir)
				
			else:
				# Normal upload for files < 2GB or small folders
				# Add folder indicator to caption if it's a folder archive
				caption = f"📁 {name}" if is_folder_archive else None
				
				# ✅ ОПТИМИЗАЦИЯ: Используем оптимизированную загрузку с адаптивными чанками и FloodWait
				print(f"🚀 Оптимизированная загрузка: {name}")
				message = await optimizer.upload_with_retry(
					app,
					'TelegCloudyBot',
					i,
					caption=caption,
					progress_callback=lambda c, t, s, stats: progress(c, t, app),
					use_adaptive_chunking=True,
					max_retries=5
				)
				if stop_transmit:
					# Cleanup before returning
					if temp_dir and os.path.exists(temp_dir):
						await run_in_executor(shutil.rmtree, temp_dir)
					return logs
				msg_id = message.id  # Pyrogram 2.x uses 'id' not 'message_id'
				
				# Initialize preview variables
				f2 = None
				preview_msg_id = None
				preview_file_id = None
				
				if previews_show and not is_folder_archive:
					f2 = create_preview(i)
					if f2:
						f2_ = open(str(f2), "rb")
						preview = await app.send_document('TelegCloudyBot', f2_)
						try:
							await run_in_executor(shutil.rmtree, "Temp\\")
						except:
							None
						preview_msg_id = preview.id  # Pyrogram 2.x uses 'id' not 'message_id'
						preview_file_id = preview.document.file_id
				
				# Extract file metadata from Pyrogram 2.x message object
				file_id = None
				size = None
				
				# Try to get document info (Pyrogram 2.x uses attributes, not dict access)
				if hasattr(message, 'document') and message.document:
					file_id = message.document.file_id
					size = message.document.file_size
				elif hasattr(message, 'video') and message.video:
					file_id = message.video.file_id
					size = message.video.file_size
				elif hasattr(message, 'audio') and message.audio:
					file_id = message.audio.file_id
					size = message.audio.file_size
				elif hasattr(message, 'photo') and message.photo:
					file_id = message.photo.file_id
					size = message.photo.file_size
				
				# Build message metadata
				if file_id and size:
					msg = {'file_id': file_id, 'file_size': size, 'message_id': msg_id, 'is_folder': is_folder_archive}
					if previews_show and f2 and preview_msg_id and preview_file_id:
						msg['preview_message_id'] = preview_msg_id
						msg['preview_file_id'] = preview_file_id
					
					import aiofiles
					async with aiofiles.open('path.bd', 'a', encoding='utf-8') as file:
						await file.write(json.dumps([path_, msg], ensure_ascii=False) + "\n")
				else:
					print(f"Warning: Could not extract file metadata for {name}")
				
				print(LANGUAGES[global_lang]["python"]["file"] + str(i) + LANGUAGES[global_lang]["python"]["uploaded"])
				logs.append(LANGUAGES[global_lang]["python"]["file"] + str(i.split("/")[-1]) + LANGUAGES[global_lang]["python"]["uploaded"])
				_UPLOAD_TRACK = {"status": STATUS_DONE, "error": None}
			
			x += 1
			
		except Exception as e:
			error_msg = f"❌ Ошибка загрузки {name}: {str(e)}"
			print(error_msg)
			logs.append(error_msg)
			_UPLOAD_TRACK = {"status": STATUS_FAILED, "error": str(e)}
			x += 1
			
		finally:
			# Cleanup temporary archive files
			if temp_dir and os.path.exists(temp_dir):
				try:
					await run_in_executor(shutil.rmtree, temp_dir)
				except:
					pass
			# Cleanup multi-volume temp dir if it wasn't cleaned up earlier
			if multi_temp_dir and os.path.exists(multi_temp_dir):
				try:
					await run_in_executor(shutil.rmtree, multi_temp_dir)
				except:
					pass

	return logs
		

@eel.expose
def get_saved_path():
	global current_path
	return current_path

@eel.expose
def save_current_path(path):
	global current_path
	current_path = path


@eel.expose
def build_path(path):
	global current_sort
	array = read_path()
	if array:
		temp_path = path.split("/")[1:-1]
		c = []
		for i in array:
			temp = i.split("/")[1:]
			if len(temp_path) == 0:
				c.append(temp)
			else:
				for x in range(len(temp)-1):
					try:
						if temp_path[x] == temp[x]:
							if x == len(temp_path)-1:
								c.append(temp)
						else:
							break
					except:
						break

		folders = []
		files = []
		for i in c:
			for x in range(len(temp_path)):
				i.pop(0)

			if len(i) == 1:
				if i[0] != "":
					files.append(i[0])
			else:
				if not i[0] in folders:
					folders.append(i[0])

		if current_sort == "by_alphabet":
			return {'folders': sorted(folders), 'files': sorted(files)}
		if current_sort == "by_alphabet_reverse":
			folders = sorted(folders)
			folders.reverse()
			files = sorted(files)
			files.reverse()
			return {'folders': folders, 'files': files}
		if current_sort == "by_date":
			return {'folders': folders, 'files': files}
		if current_sort == "by_date_reverse":
			folders.reverse()
			files.reverse()
			return {'folders': folders, 'files': files}

@eel.expose
def create_folder(path):
	with open('path.bd', 'a', encoding = 'utf-8') as file:
		file.write(json.dumps([path], ensure_ascii=False) + "\n")

@eel.expose
def get_folder_tree():
	"""Все папки хранилища одним списком (полное дерево, любой уровень вложенности).

	Нужна для выпадающего списка «Куда переместить?»: раньше он собирался
	запросами по одной папке и видел только два уровня, поэтому свежесозданная
	подпапка не попадала в список.
	"""
	entries = []
	try:
		with open('path.bd', 'r', encoding='utf-8') as file:
			for line in file:
				line = line.strip()
				if not line:
					continue
				try:
					obj = json.loads(line)
				except Exception:
					continue
				meta = obj[1] if len(obj) > 1 and isinstance(obj[1], dict) else {}
				entries.append((obj[0], meta))
	except Exception:
		return []

	folders = set()
	for path, meta in entries:
		# Только настоящие папки (созданные в приложении и хранящиеся как путь).
		# Загруженные папки-архивы (meta is_folder) — это файлы в чате, внутрь них
		# переместить ничего нельзя, поэтому в списке назначений их быть не должно.
		is_dir = path.endswith("/")
		parts = [p for p in path.split("/") if p]
		acc = ""
		for i, part in enumerate(parts):
			acc += "/" + part
			if i < len(parts) - 1 or is_dir:
				folders.add(acc + "/")
	return sorted(folders, key=lambda value: value.lower())


def path_index(path, PATH=None):
	"""Индекс записи в path.bd.
	Папки в базе хранятся с завершающим слэшем ('/Test/'), а интерфейс
	строит путь без него ('/Test/sosal 1'), поэтому пробуем несколько форм
	вместо PATH.index(path), который в такой ситуации падает с ValueError."""
	if PATH is None:
		PATH = read_path()
	if not PATH:
		return None
	for cand in (path, path + "/", path.rstrip("/"), path.rstrip("/") + "/"):
		try:
			return PATH.index(cand)
		except ValueError:
			continue
	return None


# ---------- удаление сообщений из чата с ботом ----------

CHAT_ID = "TelegCloudyBot"


def entry_message_ids(meta):
	"""Все message_id, относящиеся к записи path.bd (тома, файл, превью)."""
	ids = []
	if not isinstance(meta, dict):
		return ids
	if meta.get("is_multivolume"):
		for vol in meta.get("volumes") or []:
			if vol.get("message_id"):
				ids.append(vol["message_id"])
	elif meta.get("message_id"):
		ids.append(meta["message_id"])
	if meta.get("preview_message_id"):
		ids.append(meta["preview_message_id"])
	return ids


async def _delete_chat_messages_async(message_ids):
	"""Удалить сообщения бота. revoke=True — «удалить у всех»."""
	ids = [m for m in (message_ids or []) if m]
	if not ids:
		return True
	try:
		await app.delete_messages(CHAT_ID, ids, revoke=True)
		print(f"🗑️ Удалено сообщений из чата: {len(ids)}")
		return True
	except Exception as exc:
		print(f"⚠️ Удаление с revoke не удалось ({exc}), пробуем только у себя")
	try:
		await app.delete_messages(CHAT_ID, ids, revoke=False)
		print(f"🗑️ Удалено у себя: {len(ids)}")
		return True
	except Exception as exc:
		print(f"❌ Сообщения не удалены из Telegram: {exc}")
		return False


def delete_chat_entries(metas):
	"""Синхронная обёртка: удалить сообщения пачки записей."""
	ids = []
	for meta in metas:
		ids.extend(entry_message_ids(meta))
	if not ids:
		return True
	try:
		return run_async(_delete_chat_messages_async(ids))
	except Exception as exc:
		print(f"❌ delete_chat_entries: {exc}")
		return False


@eel.expose
def delete_file(path):
	PATH = read_path()
	with open('path.bd', 'r', encoding = 'utf-8') as file:
		F = file.readlines()

	idx = path_index(path, PATH)
	if idx is None:
		print("⚠️ delete_file: путь не найден в path.bd: " + str(path))
		return False
	file_data = json.loads(F[idx])[1]

	# 1) удаляем сообщения из чата (тома/файл/превью) — это async API Pyrogram,
	#    раньше вызов шёл без await, поэтому в чате оставались «призраки»
	removed = delete_chat_entries([file_data])
	if not removed:
		print("⚠️ Файл удалён из списка, но сообщения в чате удалить не удалось")

	# 2) убираем запись из path.bd
	F.pop(idx)
	str_ = ""
	for i in F:
		str_ += str(i)

	with open('path.bd', 'w', encoding = 'utf-8') as file:
		file.write(str_)

	return removed


@eel.expose
def delete_folder(path):
	array = read_path()

	temp_path = path.split("/")[1:-1]
	c = []
	for i in array:
		temp = i.split("/")[1:]
		if len(temp_path) == 0:
			c.append(temp)
		else:
			for x in range(len(temp)-1):
				try:
					if temp_path[x] == temp[x]:
						if x == len(temp_path)-1:
							c.append(temp)
					else:
						break
				except:
					break

	temp_str = []
	for i in range(len(c)):
		temp = "/"
		for x in c[i]:
			temp += str(x) + "/"
		temp = temp[:-1]
		temp_str.append(temp)


	with open('path.bd', 'r', encoding = 'utf-8') as file:
		F = file.readlines()

	PATH = array

	# Удаляем записи папки и всего, что внутри, а сообщения (включая тома
	# и превью) убираем из чата одним пакетом — с await, иначе остаются «призраки».
	prefix = path if path.endswith("/") else path + "/"
	prefix_nosl = prefix.rstrip("/")
	metas = []
	kept = []
	for line in F:
		if not line.strip():
			continue
		try:
			obj = json.loads(line)
			p = obj[0]
		except Exception:
			kept.append(line)
			continue
		inside = (p.rstrip("/") == prefix_nosl) or p.startswith(prefix)
		if inside:
			if len(obj) > 1:
				metas.append(obj[1])
		else:
			kept.append(line)

	if not delete_chat_entries(metas):
		print("⚠️ Папка удалена из списка, но не все сообщения удалось удалить из чата")

	with open('path.bd', 'w', encoding = 'utf-8') as file:
		file.writelines(kept)
	


@eel.expose
def rename_file(old, new):
	PATH = read_path()
	with open('path.bd', 'r', encoding = 'utf-8') as file:
		F = file.readlines()

	idx = path_index(old, PATH)
	if idx is None:
		print("⚠️ rename_file: путь не найден в path.bd: " + str(old))
		return False
	temp_el = json.loads(F[idx])
	temp_el[0] = new

	F[idx] = json.dumps(temp_el, ensure_ascii=False) + "\n"

	str_ = ""
	for i in F:
		str_ += str(i)

	with open('path.bd', 'w', encoding = 'utf-8') as file:
		file.write(str_)


@eel.expose
def rename_folder(old, new):
	array = read_path()

	temp_path = old.split("/")[1:-1]
	c = []
	for i in array:
		temp = i.split("/")[1:]
		if len(temp_path) == 0:
			c.append(temp)
		else:
			for x in range(len(temp)-1):
				try:
					if temp_path[x] == temp[x]:
						if x == len(temp_path)-1:
							c.append(temp)
					else:
						break
				except:
					break

	temp_str = []
	for i in range(len(c)):
		temp = "/"
		for x in c[i]:
			temp += str(x) + "/"
		temp = temp[:-1]
		temp_str.append(temp)

	new_arr = []
	for i in temp_str:
		x = i.split(old)
		new_arr.append(str(new) + x[1])


	with open('path.bd', 'r', encoding = 'utf-8') as file:
		F = file.readlines()

	PATH = array
	for i in range(len(temp_str)):
		temp_el = json.loads(F[PATH.index(temp_str[i])])
		temp_el[0] = new_arr[i]

		F[PATH.index(temp_str[i])] = json.dumps(temp_el, ensure_ascii=False) + "\n"

	str_ = ""
	for i in F:
		str_ += str(i)

	with open('path.bd', 'w', encoding = 'utf-8') as file:
		file.write(str_)


def srawn(array1, array2):
	for i in range(len(array1)):
		try:
			if array1[i] != array2[i]:
				return False
		except:
			None
	return True

@eel.expose
def delete_empty_folders(path):
	PATH = read_path()

	temp_path = path.split("/")[1:-1]
	c = []
	for i in PATH:
		temp = i.split("/")[1:]
		if temp[-1] == "":
			if srawn(temp, temp_path):
				if path != i:
					c.append(i)

	if len(c) != 0:
		with open('path.bd', 'r', encoding = 'utf-8') as file:
			F = file.readlines()

		for i in c:
			F.pop(PATH.index(i))
			PATH.pop(PATH.index(i))

		str_ = ""
		for x in F:
			str_ += str(x)

		with open('path.bd', 'w', encoding = 'utf-8') as file:
			file.write(str_)


archives = [
	'rar', 'zip', 'tar', 'gz'
]
audio = [
	'au', 'mp3', 'mp2', 'wav', 'midi', 'wma', 'flac', 'aac', 'ogg' 
]
image = [
	'gif', 'jpg', 'jpeg', 'png', 'svg', 'ico', 'webp', 'bmp', 'tif'
]
video = [
	'mp4', 'mpeg', 'mov', 'webm', 'avi', 'movie', 'mkv', 'mpg', 'flv', 'wmv'
]
code = [
	'php', 'scala', 'java', 'cpp', 'cs', 'js', 'json', 'css', 'csv', 'html', 'c', 'h', 'py', 'xml', 'xsl', 'bat'
]
binary = [
	'bin', 'dll', 'exe', 'o', 'pyc', 'pyo'
]
document = [
	'doc', 'pdf', 'xls', 'ppt', 'txt'
]

file_types = [archives, audio, image, video, code, binary, document]
file_types_str = ['archive', 'audio', 'image', 'video', 'code', 'binary', 'document']
file_types_image = ["images/archive.png", "images/audio.png", "images/image.png", "images/video.png", "images/code.png", "images/binary.png", "images/document.png"]


@eel.expose
def file_type(name):
	default = "images/file.png"
	
	# Check if this file is marked as a folder in the database
	try:
		PATH = read_path()
		# Try exact match first
		if name in PATH:
			with open('path.bd', 'r', encoding = 'utf-8') as file_:
				F = file_.readlines()
			temp = json.loads(F[PATH.index(name)])[1]
			if isinstance(temp, dict) and temp.get('is_folder', False):
				# Загруженная папка остаётся с иконкой папки (как и раньше);
				# её тип видно по значку 📁 у названия строки
				return "images/folder.png"
		else:
			# If not exact match, try to find by filename (for cases where only filename is passed)
			with open('path.bd', 'r', encoding = 'utf-8') as file_:
				F = file_.readlines()
			for idx, path in enumerate(PATH):
				# Check if the path ends with the given name
				if path.endswith("/" + name) or path == "/" + name:
					temp = json.loads(F[idx])[1]
					if isinstance(temp, dict) and temp.get('is_folder', False):
						return "images/folder.png"
					break
	except Exception as e:
		pass
	
	try:
		index = name.split(".")[-1].lower()
	except:
		return default
	for i in file_types:
		for x in i:
			if x == index:
				return file_types_image[file_types.index(i)]
	return default

@eel.expose
def download_dir(file):
	# Check if it's a folder from path.bd
	try:
		PATH = read_path()
		with open('path.bd', 'r', encoding='utf-8') as file_:
			F = file_.readlines()
		
		temp = json.loads(F[PATH.index(file)])[1]
		
		# Check if it's a folder (normal or multivolume)
		is_folder = False
		if isinstance(temp, dict):
			if temp.get('is_folder', False):
				is_folder = True
			elif temp.get('is_multivolume', False) and temp.get('is_folder', False):
				is_folder = True
	except:
		is_folder = False
	
	root = Tk()
	root.withdraw()
	root.wm_attributes('-topmost', 1)
	
	if is_folder:
		# For folders, use askdirectory to select destination folder
		folder_name = file.split("/")[-1]
		directory = askdirectory(parent=root, title=f"Выберите папку для сохранения '{folder_name}'")
		return directory if directory else None
	else:
		# For files, use asksaveasfilename
		type_ = file_type(file)
		type_name = type_.split('/')[-1].split(".")[0].title()
		try:
			type_format = '*.' + file.split(".")[-1]
		except:
			type_format = "*.*"
		
		askfile = asksaveasfilename(parent=root, initialfile=file.split("/")[-1], filetypes=[(type_name, type_format), ("All files", "*.*")])
		
		if askfile == "" or askfile == None:
			return None
		
		if askfile.split(".")[-1] == file.split(".")[-1]:
			return askfile
		else:
			return askfile + "." + file.split(".")[-1]

@eel.expose
def choose_directory(title=None):
	"""Диалог выбора папки — нужен для скачивания сразу нескольких файлов."""
	root = Tk()
	root.withdraw()
	root.wm_attributes('-topmost', 1)
	directory = askdirectory(parent=root, title=title or "Выберите папку для сохранения")
	return directory if directory else None


@eel.expose
def is_folder_entry(path):
	"""True, если запись — загруженная (упакованная) папка, а не обычный файл.
	Для таких записей второй аргумент download() — папка, а не путь к файлу."""
	try:
		PATH = read_path()
		with open('path.bd', 'r', encoding = 'utf-8') as file_:
			F = file_.readlines()
		idx = path_index(path, PATH)
		if idx is None:
			return False
		temp = json.loads(F[idx])[1]
		return bool(isinstance(temp, dict) and temp.get('is_folder', False))
	except:
		return False


def entry_markers(temp):
	"""Значки записи — тот же порядок, что в file_size():
	📦 — многотомный архив, 📁 — загруженная (упакованная) папка."""
	if not isinstance(temp, dict):
		return ""
	markers = ""
	if temp.get('is_multivolume', False):
		markers += "📦"
	if temp.get('is_folder', False):
		markers += " 📁"
	return markers.strip()


@eel.expose
def entry_badges(name):
	"""Значки 📁/📦 для строки списка (без размера) — дублируют то, что
	видно в окне предпросмотра, чтобы не открывать файл ради этого."""
	try:
		PATH = read_path()
		with open('path.bd', 'r', encoding = 'utf-8') as file_:
			F = file_.readlines()
		idx = None
		if name in PATH:
			idx = PATH.index(name)
		else:
			for i, p in enumerate(PATH):
				if p.endswith("/" + name) or p == "/" + name:
					idx = i
					break
		if idx is None:
			return ""
		return entry_markers(json.loads(F[idx])[1])
	except:
		return ""


def progress2(current, total, file_size=None):
	"""Progress callback для скачивания"""
	if JOB_PROGRESS_HOOK:
		JOB_PROGRESS_HOOK(current, file_size or total)
	if JOB_STORE.stop_requested():
		# Скачивание нельзя прервать флагом (нет аналога stop_transmission),
		# поэтому обрываем исключением — его поймает исполнитель очереди.
		raise JobCanceled("остановлено")
	if file_size and file_size > 0:
		x = round(current * 100 / file_size, 1)
	elif total and total > 0:
		x = round(current * 100 / total, 1)
	else:
		x = 0
	
	if x > 100:
		x = 100
	value = x
	ui_push(lambda: eel.change_progress(value))
	print(str(x) + "%")


@eel.expose
def download(file, directory):
	"""Синхронная обертка для Eel"""
	# directory is actually the askfile path from JavaScript (download_dir result)
	# or the directory for multivolume/folder files
	return run_async(download_async(file, directory, directory))

async def download_async(file, directory, askfile=None):
	"""Async версия скачивания файлов"""
	global current_file_size, archiver
	PATH = read_path()

	with open('path.bd', 'r', encoding = 'utf-8') as file_:
		F = file_.readlines()

	idx = path_index(file, PATH)
	if idx is None:
		print("⚠️ download: путь не найден в path.bd: " + str(file))
		return False
	temp = json.loads(F[idx])[1]
	
	# Check if this is a multivolume file
	if isinstance(temp, dict) and temp.get('is_multivolume'):
		print(f"📦 Обнаружен многотомный архив: {temp['original_name']}")
		print(f"   Томов: {temp['total_volumes']}, Размер: {format_file_size(temp['original_size'])}")
		
		is_folder = temp.get('is_folder', False)
		
		if not archiver:
			print("❌ 7-Zip не найден! Установите 7-Zip для распаковки многотомных архивов.")
			return False
		
		temp_dir = None
		extract_dir = None
		
		try:
			# Create temporary directory for volumes
			temp_dir = get_temp_dir(prefix="tgdrive_download_")
			
			# ✅ ИЗМЕНЕНИЕ: Последовательное скачивание томов (Pyrogram ограничение)
			volumes = temp['volumes']
			print(f"📥 Скачивание {len(volumes)} томов...")
			
			volume_paths = []
			for vol in volumes:
				vol_num = vol['volume_number']
				print(f"📥 Скачивание тома {vol_num}/{temp['total_volumes']}...")
				
				# ✅ ИСПРАВЛЕНИЕ: Получаем свежий file_id из сообщения
				try:
					message = await app.get_messages('TelegCloudyBot', vol['message_id'])
					fresh_file_id = message.document.file_id
					file_size = vol['file_size']
				except Exception as e:
					print(f"⚠️ Не удалось получить свежий file_id для тома {vol_num}, используем старый: {e}")
					fresh_file_id = vol['file_id']
					file_size = vol['file_size']
				
				# Download volume with optimization
				vol_path = os.path.join(temp_dir, f"{temp['original_name']}.7z.{vol_num:03d}")
				
				# ✅ ОПТИМИЗАЦИЯ: Используем оптимизированное скачивание
				await optimizer.download_with_retry(
					app,
					fresh_file_id,
					vol_path,
					progress_callback=lambda c, t, s, stats: progress2(c, t, file_size),
					use_adaptive_chunking=True,
					max_retries=5
				)
				
				print(f"✅ Том {vol_num}/{temp['total_volumes']} скачан")
				volume_paths.append(vol_path)
			
			print("📦 Распаковка архива...")
			
			# ✅ ИЗМЕНЕНИЕ: Распаковка асинхронно
			extract_dir = get_temp_dir(prefix="tgdrive_extract_")
			success = await run_in_executor(archiver.extract_archive, volume_paths[0], extract_dir)
			
			if not success:
				print("❌ Ошибка распаковки архива")
				return False
			
			# Check if we got a .7z file that needs second extraction
			extracted_items = os.listdir(extract_dir)
			print(f"🔍 Найдено элементов после распаковки: {len(extracted_items)}")
			for item in extracted_items:
				print(f"   - {item}")
			
			# If we got a single .7z file, extract it again
			if len(extracted_items) == 1 and extracted_items[0].endswith('.7z'):
				print("📦 Обнаружен вложенный архив, распаковка...")
				nested_archive = os.path.join(extract_dir, extracted_items[0])
				nested_extract_dir = get_temp_dir(prefix="tgdrive_nested_")
				
				success = await run_in_executor(archiver.extract_archive, nested_archive, nested_extract_dir)
				if not success:
					print("❌ Ошибка распаковки вложенного архива")
					return False
				
				# Replace extract_dir with nested extraction
				await run_in_executor(shutil.rmtree, extract_dir)
				extract_dir = nested_extract_dir
				extracted_items = os.listdir(extract_dir)
				print(f"🔍 После второй распаковки найдено: {len(extracted_items)}")
				for item in extracted_items:
					print(f"   - {item}")
			
			if extracted_items:
				if is_folder:
					# It's a folder - handle properly
					folder_name = temp['original_name']
					
					if len(extracted_items) == 1 and os.path.isdir(os.path.join(extract_dir, extracted_items[0])):
						# Single folder extracted - move it directly to destination
						extracted_item = os.path.join(extract_dir, extracted_items[0])
						destination_path = os.path.join(directory, extracted_items[0])
						print(f"📂 Перемещение папки: {extracted_item} -> {destination_path}")
						await run_in_executor(shutil.move, extracted_item, destination_path)
					else:
						# Multiple files/folders - create destination folder and move all
						destination_path = os.path.join(directory, folder_name)
						os.makedirs(destination_path, exist_ok=True)
						print(f"📂 Создание папки и перемещение содержимого: {destination_path}")
						
						# ✅ ИЗМЕНЕНИЕ: Параллельное перемещение файлов
						move_tasks = []
						for item in extracted_items:
							src = os.path.join(extract_dir, item)
							dst = os.path.join(destination_path, item)
							move_tasks.append(run_in_executor(shutil.move, src, dst))
						await asyncio.gather(*move_tasks)
					
					print(f"✅ Папка успешно скачана и распакована: {folder_name}")
				else:
					# It's a file
					extracted_file = os.path.join(extract_dir, extracted_items[0])
					await run_in_executor(shutil.move, extracted_file, directory)
					print(f"✅ Файл успешно скачан и распакован: {temp['original_name']}")
				return True
			else:
				print("❌ Не найдены распакованные файлы")
				return False
		
		except Exception as e:
			print(f"❌ Ошибка скачивания многотомного файла: {e}")
			return False
		
		finally:
			# Cleanup
			if temp_dir and os.path.exists(temp_dir):
				try:
					await run_in_executor(shutil.rmtree, temp_dir)
				except:
					pass
			if extract_dir and os.path.exists(extract_dir):
				try:
					await run_in_executor(shutil.rmtree, extract_dir)
				except:
					pass
	
	else:
		# Check if it's a folder archive (single file)
		is_folder = temp.get('is_folder', False)
		
		if is_folder and archiver:
			# Download and extract folder archive
			temp_dir = None
			extract_dir = None
			
			try:
				# Download archive to temp
				temp_dir = get_temp_dir(prefix="tgdrive_download_")
				archive_path = os.path.join(temp_dir, f"{file.split('/')[-1]}.7z")
				
				# ✅ ИСПРАВЛЕНИЕ: Получаем свежий file_id из сообщения
				try:
					message = await app.get_messages('TelegCloudyBot', temp['message_id'])
					file_id = message.document.file_id
					file_size = temp['file_size']
				except Exception as e:
					print(f"⚠️ Не удалось получить свежий file_id, используем старый: {e}")
					file_id = temp['file_id']
					file_size = temp['file_size']
				
				print(f"📥 Скачивание архива папки...")
				
				# ✅ ОПТИМИЗАЦИЯ: Используем оптимизированное скачивание
				await optimizer.download_with_retry(
					app,
					file_id,
					archive_path,
					progress_callback=lambda c, t, s, stats: progress2(c, t, file_size),
					use_adaptive_chunking=True,
					max_retries=5
				)
				
				print("📦 Распаковка папки...")
				extract_dir = get_temp_dir(prefix="tgdrive_extract_")
				success = await run_in_executor(archiver.extract_archive, archive_path, extract_dir)
				
				if not success:
					print("❌ Ошибка распаковки папки")
					return False
				
				# Move extracted folder to destination
				extracted_items = os.listdir(extract_dir)
				print(f"🔍 Найдено элементов после распаковки: {len(extracted_items)}")
				for item in extracted_items:
					print(f"   - {item}")
				
				if extracted_items:
					# Get folder name from file path
					folder_name = file.split('/')[-1]
					
					if len(extracted_items) == 1 and os.path.isdir(os.path.join(extract_dir, extracted_items[0])):
						# Single folder extracted - move it directly to destination
						extracted_folder = os.path.join(extract_dir, extracted_items[0])
						destination_path = os.path.join(directory, extracted_items[0])
						print(f"📂 Перемещение папки: {extracted_folder} -> {destination_path}")
						await run_in_executor(shutil.move, extracted_folder, destination_path)
					else:
						# Multiple files/folders - create destination folder and move all
						destination_path = os.path.join(directory, folder_name)
						os.makedirs(destination_path, exist_ok=True)
						print(f"📂 Создание папки и перемещение содержимого: {destination_path}")
						
						move_tasks = []
						for item in extracted_items:
							src = os.path.join(extract_dir, item)
							dst = os.path.join(destination_path, item)
							move_tasks.append(run_in_executor(shutil.move, src, dst))
						await asyncio.gather(*move_tasks)
					
					print(f"✅ Папка успешно скачана и распакована: {folder_name}")
					return True
				else:
					print("❌ Не найдены распакованные файлы")
					return False
					
			except Exception as e:
				print(f"❌ Ошибка скачивания папки: {e}")
				return False
				
			finally:
				# Cleanup
				if temp_dir and os.path.exists(temp_dir):
					try:
						await run_in_executor(shutil.rmtree, temp_dir)
					except:
						pass
				if extract_dir and os.path.exists(extract_dir):
					try:
						await run_in_executor(shutil.rmtree, extract_dir)
					except:
						pass
		else:
			# Normal single file download
			# ✅ ИСПРАВЛЕНИЕ: Получаем свежий file_id из сообщения
			try:
				message = await app.get_messages('TelegCloudyBot', temp['message_id'])
				file_id = message.document.file_id
				file_size = temp['file_size']
			except Exception as e:
				print(f"⚠️ Не удалось получить свежий file_id, используем старый: {e}")
				file_id = temp['file_id']
				file_size = temp['file_size']
			
			# Use the askfile path passed from sync wrapper
			if askfile:
				# ✅ ОПТИМИЗАЦИЯ: Используем оптимизированное скачивание
				await optimizer.download_with_retry(
					app,
					file_id,
					askfile,
					progress_callback=lambda c, t, s, stats: progress2(c, t, file_size),
					use_adaptive_chunking=True,
					max_retries=5
				)
				return True
			return False

# ============================================
# ИСПОЛНИТЕЛЬ ЗАДАНИЙ ОЧЕРЕДИ
# ============================================

def norm_target(target):
	"""Папка назначения в Telegram всегда с завершающим слэшем."""
	target = (target or "/").replace("\\", "/")
	if not target.startswith("/"):
		target = "/" + target
	if not target.endswith("/"):
		target += "/"
	return target


def local_dir_size(path):
	"""Быстрый подсчёт размера папки (без папок-симлинков)."""
	total = 0
	for root, _dirs, files in os.walk(path):
		for f in files:
			try:
				total += os.path.getsize(os.path.join(root, f))
			except OSError:
				pass
	return total


async def _execute_upload(job, progress_cb):
	global JOB_PROGRESS_HOOK, JOB_SIZE_REPORTED, _UPLOAD_TRACK

	path = job["path"]
	# upload_async исторически рассчитан на пути с прямыми слэшами (так их
	# отдаёт проводник), поэтому нормализуем перед передачей
	path_for_upload = os.path.normpath(path).replace("\\", "/")
	name = os.path.basename(path_for_upload.rstrip("\\/"))
	target = norm_target(job.get("target"))

	if not os.path.exists(path):
		return {"status": STATUS_FAILED, "error": "путь не найден: " + path}

	# дубль проверяем до архивирования — иначе зря потратим время на 7-Zip
	PATH_NOW = read_path() or []
	if (target + name) in PATH_NOW:
		return {"status": STATUS_SKIPPED, "error": "такой файл уже есть, загрузка отменена"}

	JOB_PROGRESS_HOOK = progress_cb
	_UPLOAD_TRACK = {"status": None, "error": None}
	try:
		await upload_async([path_for_upload], target)
	finally:
		JOB_PROGRESS_HOOK = None

	if JOB_STORE.stop_requested():
		return {"status": STATUS_CANCELED}

	track = _UPLOAD_TRACK or {}
	status = track.get("status") or STATUS_DONE
	size = None
	if status == STATUS_DONE:
		if os.path.isfile(path):
			try:
				size = os.path.getsize(path)
			except OSError:
				size = None
		else:
			try:
				size = local_dir_size(path)
			except Exception:
				size = None
	return {"status": status, "error": track.get("error"), "size": size}


async def _execute_download(job, progress_cb):
	global JOB_PROGRESS_HOOK, JOB_SIZE_REPORTED

	entry = job["path"]
	dest = job.get("target") or ""
	if not dest:
		return {"status": STATUS_FAILED, "error": "не задана папка для скачивания"}
	os.makedirs(dest, exist_ok=True)

	is_folder = False
	try:
		is_folder = bool(is_folder_entry(entry))
	except Exception:
		is_folder = False

	name = os.path.basename(entry.rstrip("/"))

	JOB_PROGRESS_HOOK = progress_cb
	try:
		if is_folder:
			ok = await download_async(entry, dest, dest)
		else:
			ok = await download_async(entry, dest, os.path.join(dest, name))
	finally:
		JOB_PROGRESS_HOOK = None

	if JOB_STORE.stop_requested():
		return {"status": STATUS_CANCELED}
	if ok is False:
		return {"status": STATUS_FAILED, "error": "скачивание не удалось (см. лог)"}
	return {"status": STATUS_DONE}


async def execute_job(job, progress_cb):
	try:
		if job.get("kind") == KIND_DOWNLOAD:
			return await _execute_download(job, progress_cb)
		return await _execute_upload(job, progress_cb)
	except JobCanceled:
		return {"status": STATUS_CANCELED}


# ---------- eel API очереди (UI, CLI-прокси) ----------

@eel.expose
def cancel_upload():
	"""Кнопка «Отменить» в интерфейсе: серверный флаг останова."""
	global stop_transmit
	stop_transmit = True
	return True


def folder_exists_in_cloud(target):
	"""Есть ли такая папка в облаке (по записям path.bd с завершающим слэшем)."""
	if not target or target == "/":
		return True
	wanted = target if target.endswith("/") else target + "/"
	try:
		with open('path.bd', 'r', encoding='utf-8') as file:
			for line in file:
				line = line.strip()
				if not line:
					continue
				try:
					obj = json.loads(line)
				except Exception:
					continue
				if obj[0] == wanted:
					return True
	except Exception:
		return False
	return False


@eel.expose
def queue_add(paths, target, kind=KIND_UPLOAD, source="ui"):
	"""Добавить пути в очередь. Каждый путь — отдельное задание."""
	if isinstance(paths, str):
		paths = [paths]
	target = norm_target(target) if kind == KIND_UPLOAD else target
	if kind == KIND_UPLOAD and not folder_exists_in_cloud(target):
		raise ValueError(
			f"папка «{target}» не существует в облаке. Посмотрите существующие (tgdrive ls) "
			f"или создайте её заранее (tgdrive mkdir \"{target}\")."
		)
	added = []
	for item in paths:
		size = None
		try:
			if kind == KIND_UPLOAD and os.path.isfile(item):
				size = os.path.getsize(item)
		except OSError:
			pass
		added.append(JOB_STORE.add(item, target, kind=kind, size=size, source=source))
	queue_notify_ui({"type": "added", "count": len(added)})
	return [{"id": j["id"], "name": j["name"], "size": j["size"]} for j in added]


@eel.expose
def queue_add_folder_contents(folder, target, source="ui"):
	"""Каждый элемент внутри папки — отдельное задание («загрузи всё из папки»)."""
	if not os.path.isdir(folder):
		return []
	items = [os.path.join(folder, n) for n in sorted(os.listdir(folder))]
	items = [i for i in items if os.path.isfile(i) or os.path.isdir(i)]
	return queue_add(items, target, KIND_UPLOAD, source)


@eel.expose
def queue_list():
	return JOB_STORE.jobs()


@eel.expose
def queue_summary():
	return JOB_STORE.summary()


@eel.expose
def queue_pause():
	JOB_STORE.pause()
	return JOB_STORE.summary()


@eel.expose
def queue_resume():
	global stop_transmit
	stop_transmit = False
	JOB_STORE.resume()
	return JOB_STORE.summary()


@eel.expose
def queue_stop():
	global stop_transmit
	stop_transmit = True
	JOB_STORE.request_stop()
	return JOB_STORE.summary()


@eel.expose
def queue_clear():
	JOB_STORE.clear_finished()
	return JOB_STORE.summary()


@eel.expose
def queue_remove(job_id):
	JOB_STORE.cancel(job_id)
	return JOB_STORE.summary()


@eel.expose
def queue_move_up(job_id):
	JOB_STORE.move_up(job_id)
	return JOB_STORE.jobs()


@eel.expose
def queue_retry(job_id):
	JOB_STORE.retry(job_id)
	return JOB_STORE.summary()


@eel.expose
def queue_hide(job_id):
	JOB_STORE.hide(job_id)
	return JOB_STORE.jobs()


# ============================================
# НАСТРОЙКИ + ЛОКАЛЬНЫЙ API (CLI / агент)
# ============================================

SETTINGS_FILE = "settings.json"


def load_settings():
	try:
		with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
			data = json.load(f)
		return data if isinstance(data, dict) else {}
	except Exception:
		return {}


def save_settings(data):
	tmp = SETTINGS_FILE + ".tmp"
	with open(tmp, "w", encoding="utf-8") as f:
		json.dump(data, f, ensure_ascii=False, indent=2)
	os.replace(tmp, SETTINGS_FILE)


def api_settings():
	"""Порт и токен API. Токен создаётся при первом запуске."""
	import secrets
	data = load_settings()
	api_cfg = data.get("api") or {}
	changed = False
	if "enabled" not in api_cfg:
		api_cfg["enabled"] = True
		changed = True
	if "port" not in api_cfg:
		api_cfg["port"] = 8765
		changed = True
	if not api_cfg.get("token"):
		api_cfg["token"] = secrets.token_hex(16)
		changed = True
	if changed:
		data["api"] = api_cfg
		save_settings(data)
	return api_cfg


def notify_setting_enabled():
	return bool((load_settings().get("notify_saved_messages") is not False))


# ---------- сжатие папок ----------

FOLDER_COMPRESSION_LEVELS = {
	"store": "0",   # без сжатия, только упаковка в контейнер
	"fast": "1",    # быстрое сжатие — лучший баланс для загрузки
	"max": "5",     # максимальное (старое поведение)
}


def folder_compression_level():
	"""Уровень 7-Zip для архивов папок. По умолчанию «быстро» (mx=1)."""
	value = load_settings().get("folder_compression") or "fast"
	return FOLDER_COMPRESSION_LEVELS.get(value, "1")


@eel.expose
def get_folder_compression():
	data = load_settings()
	return data.get("folder_compression") or "fast"


@eel.expose
def save_folder_compression(value):
	if value not in FOLDER_COMPRESSION_LEVELS:
		value = "fast"
	data = load_settings()
	data["folder_compression"] = value
	save_settings(data)
	return value


@eel.expose
def get_notify_setting():
	return notify_setting_enabled()


@eel.expose
def save_notify_setting(value):
	data = load_settings()
	data["notify_saved_messages"] = bool(value)
	save_settings(data)
	return notify_setting_enabled()


class ApiBackend:
	"""Всё, что умеет локальный API. Общие операции — через очередь."""

	def status(self):
		summary = JOB_STORE.summary()
		me = None
		try:
			if app and app.me:
				me = {"id": app.me.id, "name": app.me.first_name, "premium": bool(getattr(app.me, "is_premium", False))}
		except Exception:
			me = None
		return {
			"app_version": __version__,
			"api_version": 1,
			"user": me,
			"paused": summary["paused"],
			"counts": summary["counts"],
			"total": summary["total"],
			"queued_bytes": summary["queued_bytes"],
			"current": summary["current"],
			"notify_enabled": notify_setting_enabled(),
		}

	def jobs(self, status=None):
		return JOB_STORE.jobs(status)

	def job(self, job_id):
		return JOB_STORE.get(job_id)

	def add(self, paths, to, kind="upload"):
		added = queue_add(paths, to, kind, source="api") if kind == KIND_UPLOAD else []
		if kind == KIND_DOWNLOAD:
			added = []
			for entry in paths:
				job = JOB_STORE.add(entry, to, kind=KIND_DOWNLOAD, name=os.path.basename(entry.rstrip("/")), source="api")
				added.append({"id": job["id"], "name": job["name"]})
		return added

	def add_contents(self, folder, to):
		return queue_add_folder_contents(folder, to, source="api")

	def retry(self, job_id):
		return JOB_STORE.retry(job_id)

	def move_up(self, job_id):
		return JOB_STORE.move_up(job_id)

	def remove(self, job_id):
		return JOB_STORE.cancel(job_id)

	def hide(self, job_id):
		return JOB_STORE.hide(job_id)

	def unhide(self, job_id):
		return JOB_STORE.unhide(job_id)

	def pause(self):
		return JOB_STORE.pause() or JOB_STORE.summary()

	def resume(self):
		global stop_transmit
		stop_transmit = False
		JOB_STORE.resume()
		return JOB_STORE.summary()

	def stop(self):
		global stop_transmit
		stop_transmit = True
		JOB_STORE.request_stop()
		return JOB_STORE.summary()

	def clear(self):
		JOB_STORE.clear_finished()
		return JOB_STORE.summary()

	def folders(self):
		"""Все папки библиотеки: явные записи + промежуточные уровни путей."""
		paths = read_path() or []
		folders = set()
		for p in paths:
			if p.endswith("/"):
				folders.add(p.rstrip("/") or "/")
				continue
			parent = p.rsplit("/", 1)[0]
			while parent:
				folders.add(parent)
				parent = parent.rsplit("/", 1)[0]
		return sorted(f for f in folders if f)

	def search(self, text):
		text = (text or "").lower()
		if not text:
			return {"files": [], "folders": []}
		result = {"files": [], "folders": []}
		paths = read_path() or []
		for p in paths:
			if p.endswith("/"):
				if text in p.lower():
					result["folders"].append(p.rstrip("/"))
			elif text in p.lower():
				result["files"].append(p)
		return result

	def mkdir(self, target):
		target = norm_target(target) if not target.endswith("/") else target
		paths = read_path() or []
		if target in paths:
			return {"created": False, "path": target}
		create_folder(target)
		return {"created": True, "path": target}

	def download(self, entries, dest):
		added = []
		for entry in entries:
			job = JOB_STORE.add(entry, dest, kind=KIND_DOWNLOAD, name=os.path.basename(entry.rstrip("/")), source="api")
			added.append({"id": job["id"], "name": job["name"]})
		return added

	def delete_entries(self, paths):
		"""Удалить записи из облака: сообщения в чате + path.bd."""
		removed, errors = [], []
		for entry in paths:
			try:
				is_folder = entry.rstrip("/") != entry or (entry in (read_path() or []))
				if entry.rstrip("/") != entry:
					delete_folder(entry)
				else:
					ok = delete_file(entry)
					if ok is False:
						errors.append({"path": entry, "error": "не найдено в path.bd"})
						continue
				removed.append(entry)
			except Exception as exc:
				errors.append({"path": entry, "error": str(exc)})
		return {"removed": removed, "errors": errors}


API_SERVER = None


def start_api_server():
	global API_SERVER
	if API_SERVER is not None:
		return API_SERVER
	cfg = api_settings()
	if not cfg.get("enabled", True):
		return None
	try:
		from api_server import ApiServer
	except Exception as exc:
		print(f"⚠️ API-модуль не загружен: {exc}")
		return None
	API_SERVER = ApiServer(ApiBackend(), port=cfg.get("port", 8765), token=cfg.get("token", ""))
	API_SERVER.start()
	return API_SERVER


@eel.expose
def opendir(dir_):
	arr = dir_.split("/")
	str_ = ""
	for i in range(len(arr)):
		if i != len(arr)-1:
			str_ += arr[i] + "\\"
		else:
			str_ += arr[i]
	os.system(f'explorer /select, "{str_}"')


def size_str(bytes_size):
	if bytes_size > 1000000000:
		return str(round(bytes_size/1073741824, 2)) + LANGUAGES[global_lang]["python"]["GB"]
	elif bytes_size > 399999:
		return str(round(bytes_size/1048576, 2)) + LANGUAGES[global_lang]["python"]["MB"]
	elif bytes_size > 999:
		return str(int(bytes_size/1024)) + LANGUAGES[global_lang]["python"]["KB"]
	else:
		return str(bytes_size) + LANGUAGES[global_lang]["python"]["bites"]

@eel.expose
def file_size(file):
	PATH = read_path()
	with open('path.bd', 'r', encoding = 'utf-8') as file_:
		F = file_.readlines()

	temp = json.loads(F[PATH.index(file)])[1]
	
	# Check if multivolume
	if isinstance(temp, dict) and temp.get('is_multivolume'):
		folder_icon = " 📁" if temp.get('is_folder', False) else ""
		return size_str(temp['original_size']) + " 📦" + folder_icon
	elif isinstance(temp, dict) and temp.get('is_folder', False):
		return size_str(temp['file_size']) + " 📁"
	else:
		return size_str(temp['file_size'])

@eel.expose
def search(text):
	PATH = read_path()
	array = {"files":[], "folders":[]}
	text = text.lower()
	if PATH:
		for i in PATH:
			if text in i.lower():
				temp = i.split("/")
				if len(temp[-1]) > 0:
					if text in temp[-1].lower():
						array["files"].append(i)
				else:
					if text in temp[-2].lower():
						array["folders"].append(i)
	return array

@eel.expose
def sort_this(array):
	folders = []
	files = []
	for i in array:
		if i[0] == "file":
			files.append(i)
		if i[0] == "folder":
			folders.append(i)

	if current_sort == "by_alphabet":
		folders = sorted(folders)
		files = sorted(files)
		for i in files:
			folders.append(i)
		return folders
	if current_sort == "by_alphabet_reverse":
		folders = sorted(folders)
		folders.reverse()
		files = sorted(files)
		files.reverse()
		for i in files:
			folders.append(i)
		return folders
	if current_sort == "by_date":
		for i in files:
			folders.append(i)
		return folders
	if current_sort == "by_date_reverse":
		folders.reverse()
		files.reverse()
		for i in files:
			folders.append(i)
		return folders

@eel.expose
def show_preview(file):
	if preview_only_images:
		index = file.split(".")[-1]
		for i in file_types:
			for x in i:
				if x == index:
					type_of_file = file_types_str[file_types.index(i)]
					break
		if type_of_file != "image":
			return

	PATH = read_path()
	with open('path.bd', 'r', encoding = 'utf-8') as file_:
		F = file_.readlines()

	temp = json.loads(F[PATH.index(file)])[1]
	try:
		msg_pre_id = temp['preview_file_id']
		run_async(app.download_media(msg_pre_id, file_name="Web\\Temp\\file_preview."+file.split(".")[-1]))
		return "Temp\\file_preview."+file.split(".")[-1]
	except:
		return

@eel.expose
def delete_preview():
	try:
		shutil.rmtree("Web\\Temp\\")
	except:
		None

@eel.expose
def memory_used():
	full_size = 0
	try:
		with open('path.bd', 'r', encoding = 'utf-8') as file_:
			F = file_.readlines()
		for i in F:
			try:
				data = json.loads(i)[1]
				# Check if it's a multivolume archive
				if isinstance(data, dict) and data.get('is_multivolume'):
					# Use original_size for multivolume archives
					full_size += data.get('original_size', 0)
				elif isinstance(data, dict):
					# Regular dict entry (might be folder or single file)
					full_size += data.get('file_size', 0)
				else:
					# Old format: just file_size
					full_size += data.get('file_size', 0) if isinstance(data, dict) else 0
			except:
				None
	except FileNotFoundError:
		None
	return size_str(full_size)


eel.init(resource_path("Web"))


def _launch_ui():
	"""Запуск окна. Отдельной функцией — чтобы импорт модуля не поднимал UI."""
	# Локальный API поднимаем до окна: агент может стучаться, даже пока логинимся
	try:
		start_api_server()
	except Exception as exc:
		print(f"⚠️ API не стартовал: {exc}")

	# Мост «очередь → UI» (greenlet в главном потоке)
	start_ui_pump()

	if os.path.exists(executable_path()+'\\config.ini'):
		if not os.path.exists(resource_path("")+'config.ini'):
			shutil.copy(executable_path()+'\\config.ini', resource_path(""))
		if not os.path.exists(resource_path("")+'TelegramCloud.session'):
			shutil.copy(executable_path()+'\\TelegramCloud.session', resource_path(""))
		if not os.path.exists(resource_path("")+'path.bd'):
			try:
				shutil.copy(executable_path()+'\\path.bd', resource_path(""))
			except:
				None
		if not os.path.exists(resource_path("")+'settings.json'):
			try:
				shutil.copy(executable_path()+'\\settings.json', resource_path(""))
			except:
				None

		if check_theme() == "dark":
			eel.start("dark.html")
		else:
			eel.start("main.html")
	else:
		eel.start("login.html")


if __name__ == "__main__":
	_launch_ui()

