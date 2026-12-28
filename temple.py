"""Храм без ручных скриншотов: снимает окно PoE2 по клавише, отдаёт Temple Solver и рисует план поверх игры.

Программа только смотрит на экран. В игру она ничего не нажимает и память не читает.
"""
import atexit, ctypes, hashlib, io, json, mimetypes, os, queue, re, struct, subprocess, sys, threading, time
import urllib.error, urllib.request, webbrowser
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

user32 = ctypes.windll.user32
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

import tkinter as tk
import win32api
import win32gui
import win32job
from PIL import Image, ImageChops, ImageStat

import crystals
import lang
import look
import medallions
from lang import tr

VERSION = '1.6.12'
NAME = 'Temple Builder Overlay'

CODE = Path(__file__).resolve().parent  # файлы программы; в exe это временная папка
HERE = CODE                             # настройки, сохранённый сайт и прогресс
if getattr(sys, 'frozen', False):
    HERE = Path(os.environ['LOCALAPPDATA']) / 'TempleOverlay'
    HERE.mkdir(exist_ok=True)
CFG = json.loads((CODE / 'config.json').read_text(encoding='utf-8'))
MINE = HERE / 'settings.json'  # только то, что поменял сам пользователь
try:
    mine = json.loads(MINE.read_text(encoding='utf-8'))
    CFG.update({k: v for k, v in mine.items() if k in CFG and k != 'keys'})
    CFG['keys'].update({k: v for k, v in mine.get('keys', {}).items() if k in CFG['keys']})
except (OSError, ValueError):
    pass
if CFG['mode'] == 'clean':  # такого режима больше нет: змейка сама растёт вокруг старых комнат
    CFG['mode'] = 'farm'
lang.language = CFG['language'] or lang.system()
DEFAULT = json.loads((CODE / 'config.json').read_text(encoding='utf-8'))
DEFAULT_KEYS, DEFAULT_PANEL = DEFAULT['keys'], DEFAULT['panel']
PORT = CFG['port']
SITE = CODE / 'site'      # есть только в версии для Microsoft Store: сайт внутри, программа ничего не скачивает
STORE = SITE.exists()
ORIGIN = f'http://127.0.0.1:{PORT}'


def save(**changes):
    CFG.update(changes)
    keep = ('keys', 'language', 'mode', 'atlas', 'list', 'names', 'count', 'crystals', 'light', 'gems', 'tray', 'with_game', 'size', 'updates', 'stream', 'panel', 'bag')
    MINE.write_text(json.dumps({k: CFG[k] for k in keep}, ensure_ascii=False, indent=2), encoding='utf-8')


CACHE = HERE / 'cache'
CACHE.mkdir(exist_ok=True)

ui = queue.Queue()        # события для окна поверх игры
clients = []              # открытые страницы сайта
memory = {}               # файлы сайта за этот запуск
shot = {'png': b'', 'image': None, 'rect': None}


# ---------- игра ----------
def game():
    h = win32gui.FindWindow(None, CFG['game_title'])
    return h if h and not win32gui.IsIconic(h) else None


def game_rect(h):
    _, _, w, hgt = win32gui.GetClientRect(h)
    x, y = win32gui.ClientToScreen(h, (0, 0))
    return x, y, x + w, y + hgt


def grab(left, top, right, bottom):
    """Кусок экрана. Быстрее ImageGrab, который каждый раз снимает все мониторы целиком."""
    own = from_window() if CFG['stream'] else None
    if own:
        image, (x, y, *_) = own
        return image.crop((left - x, top - y, right - x, bottom - y))
    w, h = right - left, bottom - top
    return snap(w, h, lambda dc, screen: win32gui.BitBlt(dc, 0, 0, w, h, screen, left, top, 0x00CC0020))


last = {'time': 0, 'got': None}
last_lock = threading.Lock()


def from_window():
    """Окно игры без всего, что лежит поверх: оверлей виден на стриме, но не попадает на наши снимки.
    Кадр живёт десятую долю секунды, чтобы не снимать окно заново ради каждого кусочка."""
    with last_lock:
        if time.time() - last['time'] > .1:
            last.update(got=None)
            h = game()
            if h:
                rect = game_rect(h)
                w, hgt = rect[2] - rect[0], rect[3] - rect[1]
                if w > 0 and hgt > 0:
                    for _ in range(2):  # первый кадр только что открытого окна бывает чёрным
                        image = snap(w, hgt, lambda dc, _: user32.PrintWindow(h, ctypes.c_void_p(int(dc)), 3))
                        if max(ImageStat.Stat(image.resize((64, 36))).mean) >= 2:
                            last['got'] = image, rect
                            break
                        time.sleep(.03)
            last['time'] = time.time()
        return last['got']


def snap(w, h, paint):
    screen = win32gui.GetDC(0)
    dc = win32gui.CreateCompatibleDC(screen)
    bitmap = win32gui.CreateCompatibleBitmap(screen, w, h)
    old = win32gui.SelectObject(dc, bitmap)
    try:
        paint(dc, screen)
        win32gui.SelectObject(dc, old)
        head = struct.pack('<LllHHLLllLL', 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        data = ctypes.create_string_buffer(w * h * 4)
        ctypes.windll.gdi32.GetDIBits(ctypes.c_void_p(dc), ctypes.c_void_p(int(bitmap)), 0, h, data, head, 0)
    finally:
        win32gui.DeleteObject(bitmap)
        win32gui.DeleteDC(dc)
        win32gui.ReleaseDC(0, screen)
    return Image.frombuffer('RGB', (w, h), data, 'raw', 'BGRX', 0, 1)


def take_shot():
    h = game()
    if not h:
        return 'Окно игры не найдено или свёрнуто.'
    rect = game_rect(h)
    image = grab(*rect)
    if max(ImageStat.Stat(image).mean) < 2:
        return 'Снимок чёрный. Включи в игре оконный режим без рамки.'
    out = io.BytesIO()
    image.save(out, 'PNG', compress_level=1)
    shot.update(png=out.getvalue(), image=image, rect=rect)
    return None


def send(command):
    for q in list(clients):
        q.put(command)
    return bool(clients)


# ---------- сайт через локальный адрес ----------
# Правки касаются только чтения снимка и текста. Сам расчёт хода не меняем: совет должен совпадать с сайтом.
FIXES = [# Лаборатория III запирает двери. Выйти можно, только взяв предмет или вставив кор, и то и другое будит стража: комнату теряем.
         ("'Don’t use the ' + name,".encode(),
          "name === 'Soul Core Infuser' ? 'Don’t enter the Alchemy Lab III, the doors lock:' : 'Don’t use the ' + name,".encode()),
         # Карту Sacrifice Room в руке сайт не ждёт и путает с другими. Узнаём по красному ромбу внутри:
         # доля красного у неё 0.33, у остальных карт до 0.07 (проверено на 930 местах снимков).
         (b"          const [id, score] = roomIcon(x, y, size / 2.2)\n          if (score > 0.6) return offered",
          b"          if (redCard(image, x, y, size / 2.2)) return tile('sacrificial')\n"
          b"          const [id, score] = roomIcon(x, y, size / 2.2)\n          if (score > 0.6) return offered"),
         (b"function pathMask({ w, h, g }",
          b"function redCard({ w, h, pixels }, x, y, dx) {\n  let red = 0\n  let all = 1\n"
          b"  for (let j = -Math.floor(0.7 * dx); j <= 0.7 * dx; j++)\n    for (let i = -Math.floor(0.82 * dx); i <= 0.82 * dx; i++) {\n"
          b"      const d = Math.abs(i) / dx + Math.abs(j) / 0.84 / dx\n      const u = Math.round(x + i)\n      const v = Math.round(y + j)\n"
          b"      if (d < 0.5 || d > 0.8 || u < 0 || v < 0 || u >= w || v >= h) continue\n      const k = 4 * (v * w + u)\n"
          b"      red += pixels[k] - pixels[k + 1]\n      all += pixels[k] + pixels[k + 1] + pixels[k + 2]\n    }\n  return red / all > 0.2\n}\n\n"
          b"function pathMask({ w, h, g }"),
         # Каждый снимок считаем как первую вставку на чистом сайте. Иначе он помнит прошлые снимки: где дорога стоит вместо
         # комнаты, сколько пропало за забеги, и советует другое. Из памяти берём только плитки, закрытые подсказкой игры.
         # Карту Sacrifice Room откладываем, пока в руке есть что ставить: сайт решает руку без неё, а жертву уже на достроенном
         # храме. Когда ставить нечего, bridge.js присылает этот же ход в last. Для жертвы сайт просит отметить комнаты, которые даёт отдать игра.
         # Игра обводит их зелёным, когда карта выбрана: клетки приходят в given. Пока их нет, жертву не называем.
         (b"import { chamber, newEncounter } from './encounters.mjs'", b"import { canMark, chamber, newEncounter, planEncounter } from './encounters.mjs'"),
         (b"export function applyCapture(state, capture) {\n",
          b"export function applyCapture(state, capture) {\n"
          b"  const known = state.run ? runLayout(state).board : state.board\n"
          b"  const clean = {\n"
          b"    ...state,\n"
          b"    board: known.map((c, i) => (c && (i === 76 || !Object.hasOwn(capture.board ?? {}, i)) ? tile(c.id, c.t, c.mask) : null)),\n"
          b"    farm: { ...state.farm, history: [] },\n"
          b"    encounter: null,\n    run: null,\n    pending: null,\n    turnStart: null,\n"
          b"  }\n"
          b"  const next = readCapture(clean, capture)\n"
          b"  globalThis.sacrificed = null\n"
          b"  if (next === clean) return state\n"
          b"  const turn = JSON.stringify([next.board, next.hand])\n"
          b"  if (next.hand.length && capture.hand?.some((c) => c?.id === 'sacrificial') && globalThis.last !== turn) {\n"
          b"    globalThis.sacrificed = { later: turn, seen: [] }\n"
          b"    return { ...next, encounter: null }\n"
          b"  }\n"
          b"  if (next.encounter?.kind !== 'altar') return next\n"
          b"  const key = JSON.stringify(next.board)\n"
          b"  if (globalThis.given && (globalThis.given.key ??= key) !== key) globalThis.given = null\n"
          b"  const seen = globalThis.given?.tiles\n"
          b"  const tiles = next.board.flatMap((_, i) => (canMark(next.board, 'altar', i) && (!seen || seen.includes(i)) ? [i] : []))\n"
          b"  const plan = planEncounter({ ...next, encounter: { ...next.encounter, tiles } })\n"
          b"  const best = plan.moves[0]?.i\n"
          b"  const ask = !seen && best !== undefined\n"
          b"  globalThis.sacrificed = { board: next.board, altar: chamber(next.board), best, ask, seen: seen ?? [] }\n"
          b"  return { ...next, board: ask ? next.board : plan.board, encounter: null }\n"
          b"}\n\n"
          b"function readCapture(state, capture) {\n")]


# Чего нельзя делать в забеге: не открывать, не трогать, не убивать. Такие строки и клетки красные.
FORBIDDEN = re.compile(r'^(Don’t |Leave the central vault|Skip the Architect|Skip Atziri|Skip Royal Access|Keep the Architect alive)|не бери|не ставь')
LOOT = re.compile(r'^Loot this run')  # а это забрать обязательно: зелёным


def tone(row):
    """Цвет подсказки: 3 запрет, 2 забрать, 1 важное, 0 обычное."""
    return 3 if FORBIDDEN.search(row['text']) else 2 if LOOT.search(row['text']) else int(bool(row.get('warn')))


def named(rows):
    """Клетки из подсказок с их цветом. Если клетка названа дважды, остаётся строже."""
    cells = {}
    for r in rows:
        for c in re.findall(r'\b[A-I][1-9]\b', r['text']):
            cells[c] = max(tone(r), cells.get(c, 0))
    return cells


def download(path):
    with urllib.request.urlopen(CFG['site'] + path, timeout=15) as r:
        return r.read()


def patch(body):
    for old, new in FIXES:
        body = body.replace(old, new)
    return body


def fetch(path):
    """Файл сайта: свежий из сети, при обрыве связи берётся сохранённая копия. В версии для магазина всегда свой."""
    if path in memory:
        return memory[path]
    saved = SITE / (path or 'index.html') if STORE else CACHE / hashlib.sha1(path.encode()).hexdigest()
    try:
        if STORE:
            raise OSError
        body = download(path)
        saved.write_bytes(body)
    except urllib.error.HTTPError:
        raise
    except OSError:
        if not saved.exists():
            raise
        body = saved.read_bytes()
    memory[path] = body = patch(body)
    return body


def follow_site():
    """Сайт обновили, пока программа открыта: берём новый код целиком, иначе она считает по-старому, а сайт уже по-новому."""
    while True:
        time.sleep(600)
        try:
            fresh = {p: patch(download(p)) for p in list(memory) if p in ('', 'index.html') or p.endswith(('.mjs', '.js', '.css'))}
        except (OSError, ValueError):
            continue
        if any(memory[p] != body for p, body in fresh.items()):
            memory.update(fresh)
            send('reload')


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def reply(self, body, kind='text/plain; charset=utf-8', code=200):
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        if self.headers.get('Host') == f'127.0.0.1:{PORT}':
            return True
        self.reply(b'', code=403)
        return False

    def do_GET(self):
        if not self.local():
            return
        path = self.path.split('?')[0].lstrip('/')
        if path == '__events':
            return self.events()
        if path == '__shot':
            return self.reply(shot['png'], 'image/png')
        if path == '__bridge.js':
            return self.reply((CODE / 'bridge.js').read_bytes(), 'text/javascript; charset=utf-8')
        if '..' in path or ':' in path or '\\' in path:
            return self.reply(b'', code=404)
        try:
            body = fetch(path)
        except urllib.error.HTTPError as e:
            return self.reply(b'', code=e.code)
        except OSError:
            return self.reply('Нет связи с сайтом'.encode(), code=502)
        kind = 'text/javascript' if path.endswith(('.mjs', '.js')) else mimetypes.guess_type(path)[0]
        if path in ('', 'index.html'):
            kind = 'text/html'
            body = body.replace(b'<script type="module"', b'<script src="/__bridge.js"></script>\n    <script type="module"', 1)
        if path.endswith('.webp'):
            kind = 'image/webp'
        kind = kind or 'application/octet-stream'
        self.reply(body, kind + ('; charset=utf-8' if kind.startswith('text/') else ''))

    def do_POST(self):
        if not self.local():
            return
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        if self.path != '/__report' or self.headers.get('X-Temple') != '1':
            return self.reply(b'', code=403)
        ui.put(('report', json.loads(body)))
        self.reply(b'ok')

    def events(self):
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True
        q = queue.Queue()
        clients.append(q)
        try:
            self.wfile.write(b': hi\n\n')
            self.wfile.flush()
            while True:
                try:
                    line = f'data: {q.get(timeout=2)}\n\n'
                except queue.Empty:
                    line = ': ping\n\n'
                self.wfile.write(line.encode())
                self.wfile.flush()
        except OSError:
            pass
        finally:
            clients.remove(q)


# ---------- горячие клавиши (работают, только когда впереди игра) ----------
MODS = {'alt': 1, 'ctrl': 2, 'shift': 4}


NAMES = {'insert': 0x2D, 'delete': 0x2E, 'home': 0x24, 'end': 0x23, 'pageup': 0x21, 'pagedown': 0x22, 'pause': 0x13,
         'scrolllock': 0x91, 'space': 0x20, 'num*': 0x6A, 'num+': 0x6B, 'num-': 0x6D, 'num.': 0x6E, 'num/': 0x6F, '~': 0xC0,
         ';': 0xBA, '=': 0xBB, ',': 0xBC, '-': 0xBD, '.': 0xBE, '/': 0xBF, '[': 0xDB, '\\': 0xDC, ']': 0xDD, "'": 0xDE,
         **{f'num{n}': 0x60 + n for n in range(10)}, **{f'f{n}': 0x6F + n for n in range(1, 25)}}
TITLES = {'pageup': 'PageUp', 'pagedown': 'PageDown', 'scrolllock': 'ScrollLock'}
CODES = {vk: TITLES.get(name, name.capitalize()) for name, vk in NAMES.items()}
CODES.update({c: chr(c) for c in [*range(0x30, 0x3A), *range(0x41, 0x5B)]})
PLAIN = {0x20, *range(0xBA, 0xC0), *range(0xDB, 0xDF), *range(0x30, 0x3A), *range(0x41, 0x5B)}  # без Ctrl или Alt игра потеряла бы эти клавиши
taken = set()       # клавиши, которые держит другая программа
capture = None      # какую клавишу сейчас меняют в настройках


def parse(key):
    mods, vk = 0x4000, None
    parts = key.lower().replace(' ', '')
    while '+' in parts and parts.split('+')[0] in MODS:
        head, parts = parts.split('+', 1)
        mods |= MODS[head]
    vk = NAMES.get(parts) or (ord(parts.upper()) if len(parts) == 1 else None)
    return mods, vk


# Те же кнопки в русской и украинской раскладке. Храним всегда английское имя кнопки.
LATIN = {**dict(zip('йцукенгшщзхъфывапролджэячсмитьбюё', "qwertyuiop[]asdfghjkl;'zxcvbnm,.~")), '`': '~', 'і': 's', 'ї': ']', 'є': "'", 'ґ': '\\'}


def canonical(key):
    """«ctrl + П», «CTRL+g» и «Ctrl+G» это одна клавиша «Ctrl+G». Непонятную или опасную для игры не берём: None."""
    if not key:
        return ''
    parts = str(key).lower().replace(' ', '')
    mods = set()
    while '+' in parts and parts.split('+')[0] in MODS:
        head, parts = parts.split('+', 1)
        mods.add(head)
    vk = parse(LATIN.get(parts, parts))[1]
    if vk not in CODES or vk in PLAIN and not mods & {'ctrl', 'alt'}:
        return None
    return '+'.join([m.capitalize() for m in ('ctrl', 'alt', 'shift') if m in mods] + [CODES[vk]])


def clean_keys():
    """Настройки могли править руками: приводим к одному виду, непонятное и повторы возвращаем к исходным."""
    seen, keys = set(), {}
    for action, key in CFG['keys'].items():
        key = canonical(key)
        if key is None or not key and action in ('scan', 'settings'):
            key = DEFAULT_KEYS[action]
        keys[action] = '' if key in seen else key
        seen.add(key)
    CFG['keys'] = keys if keys['scan'] and keys['settings'] else dict(DEFAULT_KEYS)


def hotkeys():
    """Клавиши заняты нами, только пока игра впереди и пользователь не выбирает новую."""
    active, msg = {}, wintypes.MSG()
    while True:
        want = {n: k for n, (a, k) in enumerate(CFG['keys'].items(), 1) if k} if in_front() is not None and not capture else {}
        if want != active:
            for n in active:
                user32.UnregisterHotKey(None, n)
            taken.clear()
            for n, k in want.items():
                mods, vk = parse(k)
                if not vk or not user32.RegisterHotKey(None, n, mods, vk):
                    taken.add(k)
                    if k not in told:
                        told.add(k)
                        ui.put(('toast', f'Клавиша {k} занята другой программой. Поменяй её в настройках.', 'error'))
            active = want
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            if msg.message == 0x0312:
                ui.put(('key', list(CFG['keys'])[msg.wParam - 1]))
        time.sleep(0.03)


told = set()
clean_keys()


def listen(action):
    """Ждём новую клавишу для действия: смотрим, что зажато, в игру ничего не шлём."""
    global capture
    capture = action
    down = lambda vk: user32.GetAsyncKeyState(vk) & 0x8000
    end = time.time() + 10
    held = {vk for vk in [*CODES, 0x1B] if down(vk)}
    while capture == action and time.time() < end:
        held = {vk for vk in held if down(vk)}
        if down(0x1B) and 0x1B not in held:
            break
        vk = next((v for v in CODES if v not in held and down(v)), None)
        if vk:
            mods = [name for name, code in (('Ctrl', 0x11), ('Alt', 0x12), ('Shift', 0x10)) if down(code)]
            ui.put(('bind', action, '+'.join(mods + [CODES[vk]]), vk in PLAIN and not {'Ctrl', 'Alt'} & set(mods)))
            while down(vk) and time.time() < end:
                time.sleep(0.02)
            break
        time.sleep(0.015)
    if capture == action:
        capture = None
    ui.put(('refresh',))


# ---------- окна поверх игры ----------
MODES = [('farm', 'Строим храм', 'assets/IconVault.webp'), ('smithies', 'Кузницы', 'assets/IconSmithy.webp'), ('rush', 'Атзири', 'assets/IconAtziri.webp')]

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SetWindowLongPtrW.restype = ctypes.c_void_p
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
user32.CallWindowProcW.restype = ctypes.c_ssize_t
user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_procs = []


def never_activate(hwnd):
    """Клик по окну не делает его активным: игра остаётся впереди."""
    old = None

    def proc(h, msg, w, l):
        if msg == 0x0021:      # WM_MOUSEACTIVATE
            return 3           # MA_NOACTIVATE
        return user32.CallWindowProcW(old, h, msg, w, l)

    callback = WNDPROC(proc)
    _procs.append(callback)
    old = user32.SetWindowLongPtrW(hwnd, -4, ctypes.cast(callback, ctypes.c_void_p))


def focus(h):
    """Вернуть вперёд окно, которое было активным."""
    me = ctypes.windll.kernel32.GetCurrentThreadId()
    other = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
    user32.AttachThreadInput(me, other, True)
    user32.SetForegroundWindow(h)
    user32.AttachThreadInput(me, other, False)


def in_front():
    """Впереди игра или оверлей вроде Exiled Exchange 2: его окно лежит поверх игры."""
    h = game()
    if not h:
        return None
    f = user32.GetForegroundWindow()
    if f == h:
        return h
    return h if win32gui.GetWindowText(f) in CFG['friends'] else None


def auto():
    """Программа сама читает храм. На старой Windows наши окна попали бы в снимок, там остаётся клавиша."""
    return all(getattr(g, 'secret', True) for g in Glass.all)


class Glass:
    """Прозрачное окно поверх игры, которое показывает готовую картинку и никогда не берёт фокус."""
    all = []

    def __init__(self, root, clicks):
        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.update_idletasks()
        self.hwnd = user32.GetParent(self.win.winfo_id())
        style = user32.GetWindowLongW(self.hwnd, -20) | 0x80000 | 0x08000000 | 0x80  # прозрачное, без фокуса, не в Alt+Tab
        user32.SetWindowLongW(self.hwnd, -20, style | (0 if clicks else 0x20))
        for h in (self.hwnd, self.win.winfo_id()):
            never_activate(h)
        self.shown, self.spot, self.size = False, None, None
        Glass.all.append(self)

    def show(self, image, x, y):
        if image.size != self.size or (x, y) != self.spot:
            self.win.geometry(f'{image.width}x{image.height}+{x}+{y}')
        self.size, self.spot = image.size, (x, y)
        if not self.shown:
            self.win.deiconify()
            self.win.update_idletasks()
            self.veil()
            self.shown = True
        look.blit(self.hwnd, image, x, y)
        self.raise_()

    def veil(self):
        """Прячем окно от захвата экрана, чтобы оно не попало на снимок храма. Для стрима не прячем, а снимаем само окно игры."""
        hidden = bool(user32.SetWindowDisplayAffinity(self.hwnd, 0 if CFG['stream'] else 0x11))
        self.secret = bool(from_window()) if CFG['stream'] else hidden

    def through(self, on):
        """Клики проходят сквозь окно в игру или достаются ему."""
        style = user32.GetWindowLongW(self.hwnd, -20)
        user32.SetWindowLongW(self.hwnd, -20, style | 0x20 if on else style & ~0x20)

    def raise_(self):
        user32.SetWindowPos(self.hwnd, -1, 0, 0, 0, 0, 0x0013)

    def hide(self):
        if self.shown:
            self.win.withdraw()
            self.shown = False


class Pane(Glass):
    """Окно с кнопками: наведение, клик, перетаскивание за заголовок."""

    def __init__(self, root, redraw, moved):
        super().__init__(root, True)
        self.redraw, self.moved = redraw, moved
        self.hover, self.hits, self.grip, self.drag, self.key = None, [], None, None, None
        self.win.bind('<Motion>', lambda e: self.point(self.hit(e)))
        self.win.bind('<Leave>', lambda e: self.point(None))
        self.win.bind('<Button-1>', self.on_down)
        self.win.bind('<B1-Motion>', lambda e: self.drag and self.slide(e.x_root - self.drag[0], e.y_root - self.drag[1]))
        self.win.bind('<ButtonRelease-1>', self.on_up)

    def hit(self, e):
        return next((c for (x0, y0, x1, y1), c in reversed(self.hits) if x0 <= e.x <= x1 and y0 <= e.y <= y1), None)

    def point(self, command):
        if command != self.hover:
            self.hover = command
            self.win.configure(cursor='hand2' if command else '')
            self.redraw()

    def on_down(self, e):
        g = self.grip
        if not self.hit(e) and g and g[0] <= e.x <= g[2] and g[1] <= e.y <= g[3]:
            self.drag, self.slid = (e.x, e.y), False

    def slide(self, x, y):
        """Пока тащат, двигаем только готовое окно: перерисовка на каждое движение мыши даёт рывки."""
        if (x, y) != self.spot:
            self.slid, self.spot = True, (x, y)
            user32.SetWindowPos(self.hwnd, 0, x, y, 0, 0, 0x0015)

    def show(self, image, x, y):
        super().show(image, *(self.spot if self.drag and self.spot else (x, y)))

    def on_up(self, e):
        if self.drag:
            grip, self.drag = self.drag, None
            if self.slid:
                self.moved(e.x_root - grip[0], e.y_root - grip[1])
        elif self.hit(e):
            ui.put(('key', self.hit(e)))

    def sheet(self, sheet):
        self.hits, self.grip = sheet.hits, sheet.grip
        return sheet.done()

    def hide(self):
        self.hover = self.drag = None
        super().hide()


ACTIONS = [('scan', 'Прочитать храм'), ('settings', 'Окно настроек'), ('overlay', 'Спрятать или вернуть план'), ('medals', 'Какие медальоны брать'), ('done', 'Главная кнопка хода'),
           ('alt', 'Вторая кнопка хода'), ('goal', 'Этот ход / что дальше'), ('fix', 'Исправить клетку'), ('undo', 'Отменить ход'),
           ('farm', 'Режим «Строим храм»'), ('smithies', 'Режим «Кузницы»'), ('rush', 'Режим «Атзири»')]


class Overlay:
    """До F7 на экране нет ничего. План виден, пока открыт прочитанный храм; настройки открываются отдельно."""

    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.icons = look.Icons(fetch)
        front = user32.GetForegroundWindow()
        self.board = Glass(self.root, False)
        self.panel = Pane(self.root, self.draw, self.move_panel)
        self.setup = Pane(self.root, self.draw, self.move_setup)
        self.pouch = Pane(self.root, self.draw, self.move_pouch)
        self.pouch_open = False     # список медальонов: виден и в забеге
        self.picker = Glass(self.root, True)  # выбор клетки для правки прямо на храме
        if front and user32.GetForegroundWindow() != front:
            focus(front)  # создание окон забирает фокус, сразу возвращаем
        self.plan, self.toast = {}, None
        self.on_screen = False      # прочитанный храм сейчас открыт
        self.hidden = False         # план спрятали клавишей или крестиком
        self.references, self.lost = [], None
        self.waiting = self.fresh = self.covered = False
        self.mode_due = True        # сверить режим сайта с выбранным, как только сайт это позволит
        self.target = None          # клетка под мышью в режиме правки
        self.browser, self.browser_at, self.seen_game = None, 0, None
        self.board_key = self.picker_key = None
        self.console, self.before, self.base, self.scanned, self.tries = False, None, None, 0, 0  # авторежим
        self.finished = False       # забег пройден, но храм ещё не закрыт
        self.key_due = self.key_told = False    # в этом забеге надо забрать Royal Access, ключ к Атзири
        self.all_set = False        # карт в руке не осталось
        self.odd, self.asked = 0, 0
        self.offered = 0            # когда передавали клетки для карты Sacrifice Room
        self.lit, self.hover_y = set(), None    # подсвеченные клетки наград и где был курсор на прошлом снимке
        self.placed = []            # клетки плана, где комната уже стоит
        self.again = False          # всё поставили и перечитали остаток руки
        self.purse = self.seen = None  # медальоны на экране: на снимке и в прошлом кадре
        self.retry = None           # что было до такого перечитывания: вернёмся сюда, если снимок не прочтётся
        self.opened, self.tab, self.setup_spot, self.note, self.update = None, 'general', None, None, None
        w = self.picker.win
        w.bind('<Motion>', lambda e: self.set_target(self.nearest(e)))
        w.bind('<Leave>', lambda e: self.set_target(None))
        w.bind('<ButtonRelease-1>', lambda e: self.nearest(e) and ui.put(('key', 'edit:' + self.nearest(e)['act'])))
        self.gems, self.gems_free = Pane(self.root, self.draw, self.move_gems), None    # счётчик кристаллов; двигается, пока открыты настройки
        self.hello = Glass(self.root, False)  # «запущен» при старте, мышь проходит насквозь
        self.root.after(50, self.pump)
        self.root.after(150, self.greet)
        self.root.after(400, self.watch)

    def greet(self):
        """Короткая плашка сверху по центру: программа запустилась. Плавно появляется и сама исчезает."""
        h = in_front()
        rect = game_rect(h) if h else (0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))
        k, s = CFG['keys'], look.Sheet(self.scale(rect), self.icons, None, 380)
        names = [(k['scan'], 'храм'), (k['medals'], 'медальоны'), (k['settings'], 'настройки')]
        s.text(NAME, look.GOLD, 18, True, icon=Image.open(CODE / 'icon.ico').convert('RGBA').resize((s.px(34),) * 2, Image.LANCZOS),
               under='  ·  '.join(f'{key} {tr(name)}' for key, name in names if key))
        image = s.done()
        x, y = (rect[0] + rect[2] - image.width) // 2, rect[1] + int((rect[3] - rect[1]) * .06)
        alpha, begin = image.getchannel('A'), time.time()

        def step():
            t = time.time() - begin
            if t > 4.6:
                return self.hello.hide()
            k = min(1, t / .3, (4.6 - t) / .5)
            if k < 1 or not getattr(self.hello, 'still', False):
                frame = image.copy()
                frame.putalpha(alpha.point(lambda a: int(a * k)))
                self.hello.show(frame, x, y - int((1 - k) * 14 * self.scale(rect)))
                self.hello.still = k == 1
            self.root.after(20 if k < 1 else 100, step)
        step()

    # ---------- мышь ----------
    def move_panel(self, x, y):
        h = game()
        if h:
            left, top, *_ = game_rect(h)
            CFG['panel'] = [max(0, x - left), max(0, y - top)]
            save()
        self.draw()

    def move_pouch(self, x, y):
        h = game()
        if h:
            left, top, *_ = game_rect(h)
            CFG['bag'] = [max(0, x - left), max(0, y - top)]
            save()
        self.draw()

    def move_gems(self, x, y):
        h = game()
        if h:
            left, top, *_ = game_rect(h)
            CFG['gems'] = [max(0, x - left), max(0, y - top)]
            save()
        self.draw()

    def move_setup(self, x, y):
        self.setup_spot = (x, y)
        self.draw()

    def nearest(self, e):
        """На какую клетку, карту или медальон показывает мышь."""
        w = self.picker.size[0] if self.picker.size else 1
        best = min(self.plan.get('pick') or [], default=None,
                   key=lambda t: abs(e.x / w - t['spot'][0]) / t['spot'][2] + abs(e.y / w - t['spot'][1]) / t['spot'][2])
        return best if best and abs(e.x / w - best['spot'][0]) < best['spot'][2] / 2 and abs(e.y / w - best['spot'][1]) < best['spot'][2] / 2 else None

    def set_target(self, target):
        if target != self.target:
            self.target = target
            self.picker.win.configure(cursor='hand2' if target else '')
            self.draw()

    # ---------- события ----------
    def pump(self):
        dirty = False
        while True:
            try:
                kind, *data = ui.get_nowait()
            except queue.Empty:
                break
            dirty = True
            {'key': self.key, 'toast': self.say, 'report': self.report, 'quit': self.root.quit, 'bind': self.bind,
             'refresh': lambda: None, 'crystals': self.count, 'light': save, 'update': self.updated, 'look': self.look}[kind](*data)
        if self.toast and time.time() > self.toast[2]:
            self.toast, dirty = None, True
        if dirty:
            self.draw()
        self.root.after(30, self.pump)

    def count(self, number, limit, taking=0):
        """Прочитали число кристаллов. Табличка маяка показывает, сколько было до него: добавляем тот, что сейчас берут.
        Предел в табличке бывает закрыт, тогда он прежний."""
        limit = limit or (CFG['crystals'] or [0, 60])[1]
        number = min(number + taking, limit) if number <= limit else number
        if [number, limit] != CFG['crystals'] and number <= limit:
            save(crystals=[number, limit])

    def say(self, message, level='info', seconds=8):
        if self.hidden and message:
            return  # свёрнуты в трей: молчим
        self.toast = (message, level, time.time() + seconds) if message else None

    def key(self, name):
        if name in ('settings', 'settings:tray'):
            self.opened = None if self.opened else ('tray' if name.endswith('tray') else 'game')
            self.note = None
            if name.endswith('tray'):
                self.hidden = False
            return
        if name == 'medals':
            self.pouch_open = not self.pouch_open
            return
        if name == 'close:medals':
            self.pouch_open = False
            return
        if name.startswith('close:'):
            return self.close(name[6:])
        if name.startswith('set:'):
            return self.set(*name.split(':')[1:])
        if name == 'overlay':
            if not self.on_screen:
                self.hidden = False
                return self.say(f"Открой консоль храма и нажми {CFG['keys']['scan']}.")
            self.hidden = not self.hidden
            return
        if name in [m[0] for m in MODES]:
            save(mode=name)
            self.mode_due = not (clients and self.plan.get('mode'))  # во время забега сайт режим не меняет
            if not self.mode_due:
                send(name)
            return
        if name == 'goal':
            name = 'view:plan' if self.plan.get('view') == 'goal' else 'view:goal'
        if name == 'scan':
            self.hidden = self.on_screen = False
            if self.opened:
                self.opened = None
                self.setup.hide()
            glass = (self.board, self.panel, self.picker, self.setup, self.pouch)
            if not all(getattr(g, 'secret', True) for g in glass):
                for g in glass:
                    g.hide()
                self.root.update()
                time.sleep(0.08)
            error = take_shot()
            self.references, self.placed, self.base, self.scanned = [], [], None, time.time()
            self.purse = None
            if error:
                return self.say(error, 'error')
            self.finished = self.all_set = self.again = False
            self.retry = None
            if is_console(shot['image']) and not is_building(part(shot['image'], *BUTTON)) and time.time() - self.asked > 10:
                return self.temple_is_open()  # повторное нажатие сразу после этого всё равно прочитает храм
            self.waiting = not clients  # снимок уже есть, прочитаем его, как только расчёт запустится
            self.say('Запускаюсь, пара секунд…' if self.waiting else READING, 'info', 45)
            if self.waiting:
                return
            self.fresh = True
        elif not self.on_screen:
            return self.say(f"Открой консоль храма и нажми {CFG['keys']['scan']}.")
        send(name)

    def close(self, window):
        """Крестик. По настройке сворачивает в трей всё сразу или убирает только своё окно."""
        global capture
        if window == 'settings' or CFG['tray']:
            self.opened = capture = None
        if CFG['tray']:
            self.pouch_open = False
        if window == 'plan' or CFG['tray']:
            self.hidden = True
        if CFG['tray']:
            k = CFG['keys']
            back = f"Свернул в трей. Вернуть: {self.on_screen and k['overlay'] or k['scan']}."
            self.toast = (back, 'info', time.time() + 4)  # в игре
            if in_front() is None:
                notify(back)

    def temple_is_open(self):
        self.finished, self.on_screen, self.asked = True, False, time.time()
        if shot['image'] and SAMPLES:
            keep_sample('open')
        self.say(KEEP if self.key_due else OPEN, 'warn' if self.key_due else 'info', 12)

    def report(self, data):
        if self.retry and (data.get('edit') or data.get('pick') or data.get('done')):
            old, self.retry = self.retry, None
            if data.get('edit') or data.get('pick') or data.get('level') == 'error':  # перечитывали сами, правкой не мешаем
                self.plan, self.placed, self.again, self.base, self.all_set = old
                self.fresh, self.toast = False, None
                self.remember()
                self.on_screen = bool(self.references)
                return send('cancel')
            if (data.get('message') or '').startswith('Карт больше нет') and data.get('marks'):  # об этом скажет сама панель
                self.toast, self.fresh, self.plan = None, False, data
                self.all_set, self.placed = True, [m['i'] for m in data['marks'] if not m.get('up')] or old[1]
                self.remember()
                self.on_screen = bool(self.references)
                return
        self.plan = data
        if data.get('rewards') or data.get('mode') != 'rush':
            self.key_due = False
        elif (self.fresh or self.on_screen) and not (data.get('loading') or data.get('edit') or data.get('pick') or data.get('view') == 'goal'):
            self.key_due = any(KILL.search(r['text']) for r in data.get('rows', []))
        if self.waiting:
            self.waiting, self.fresh = False, True
            self.say(READING, 'info', 45)
            return send('scan')
        if data.get('done'):
            self.say(data.get('message', '').replace(' и сними ещё раз.', '.' if auto() else ' и сними ещё раз.'), data.get('level', 'info'))
            self.covered = (data.get('message') or '').startswith('Подсказка')
            if SAMPLES and data.get('rewards'):
                keep_sample()
            if self.fresh:  # ответ на снимок: показываем план, пока этот храм на экране
                self.fresh, self.mode_due = False, True
                self.remember()
                if (data.get('message') or '').startswith('Карт больше нет'):  # всё уже поставлено, старые метки не нужны
                    self.all_set, self.placed = True, [m['i'] for m in data.get('marks', []) if not m.get('up')]
                self.on_screen = bool(self.references) and data.get('level') != 'error'
        if data.get('altar') is not None and not auto() and data.get('geometry') and shot['image']:
            self.offer(shot['image'])  # сами за экраном не следим: рамки ищем на снимке
        if data.get('atlas', CFG['atlas']) != CFG['atlas'] and not (data.get('edit') or data.get('pick') or data.get('dialog')):
            send(f"atlas:{int(CFG['atlas'])}")
        now = data.get('mode')
        if self.mode_due and now and not data.get('edit') and not data.get('pick'):
            self.mode_due = False
            if CFG['mode'] and CFG['mode'] != now:
                send(CFG['mode'])

    # ---------- настройки ----------
    def set(self, what, value='', *_):
        global capture
        self.note = None
        if what == 'tab':
            self.tab, capture = value, None
        elif what == 'lang':
            lang.language = value
            save(language=value)
            tray_name()
        elif what == 'list':
            save(list=not CFG['list'])
            self.console, self.before, self.placed, self.tries = False, None, [], 0
        elif what == 'atlas':
            save(atlas=not CFG['atlas'])
            send(f"atlas:{int(CFG['atlas'])}")
        elif what in ('tray', 'with_game', 'names', 'count'):
            save(**{what: not CFG[what]})
        elif what == 'stream':
            save(stream=not CFG['stream'])
            for g in (self.board, self.panel, self.picker, self.setup, self.pouch, self.hello, self.gems):
                g.veil()
        elif what == 'size':
            save(size=int(value))
        elif what == 'panel':
            fresh = json.loads((CODE / 'config.json').read_text(encoding='utf-8'))
            save(panel=fresh['panel'], bag=fresh['bag'], gems=fresh['gems'])
        elif what == 'key':
            if capture == value:
                capture = None
            else:
                threading.Thread(target=listen, args=(value,), daemon=True).start()
        elif what == 'clear':
            if value in ('scan', 'settings'):
                self.note = ('Без этой клавиши не обойтись: выбери другую.', 'warn')
            else:
                CFG['keys'] = {**CFG['keys'], value: ''}
                save()
        elif what == 'keys':
            CFG['keys'] = dict(DEFAULT_KEYS)
            told.clear()
            save()
        elif what == 'updates':
            save(updates=not CFG['updates'])
        elif what == 'check':
            self.update = ('Проверяю…', 'info', None)
            threading.Thread(target=check_update, daemon=True).start()
        elif what == 'install':
            new = self.update and self.update[2]
            if isinstance(new, dict):  # второе нажатие уже ничего не запустит
                self.update = ('Скачиваю обновление…', 'info', 'busy')
                threading.Thread(target=install_update, args=(new,), daemon=True).start()
        elif what == 'open':
            webbrowser.open({'page': f"https://github.com/{CFG['project']}", 'solver': 'https://github.com/HonorCodes/a-temple-solver',
                             'new': f"https://github.com/{CFG['project']}/releases/latest"}[value])

    def bind(self, action, key, plain):
        if plain:
            self.note = ('Букве, цифре или пробелу нужен Ctrl или Alt, иначе они перестанут работать в игре.', 'warn')
            return
        owner = next((a for a, k in CFG['keys'].items() if k == key and a != action), None)
        if owner in ('scan', 'settings'):
            old = CFG['keys'][action]  # обязательную клавишу не отбираем, а меняемся с ней
            if not old:
                self.note = ('Без этой клавиши не обойтись: выбери другую.', 'warn')
                return
            CFG['keys'] = {**CFG['keys'], owner: old, action: key}
        else:
            CFG['keys'] = {**CFG['keys'], **({owner: ''} if owner else {}), action: key}
        told.discard(key)
        save()

    def updated(self, *result):
        self.update = result
        if UPDATING in result[0] and not self.opened:
            self.say(result[0], 'info', 15) if in_front() else notify(result[0])
        elif isinstance(result[2], dict) and not self.opened:  # нашли при запуске: предлагаем сами, настройки откроются сразу на кнопке
            self.tab = 'about'
            if in_front():
                self.say(f"{result[0]}. Нажми {CFG['keys']['settings']}, там кнопка «Обновить сейчас».", 'info', 15)
            else:
                notify(f'{result[0]}. Нажми сюда, чтобы обновить.')

    # ---------- авторежим ----------
    def look(self, image, cursor):
        """Сами решаем, когда читать храм: консоль открыли, пришла новая рука, поставили не то, выбрали награду."""
        p = self.plan
        if not auto():
            return  # на старой Windows наши метки попали бы в снимок
        if image is None:
            self.console, self.before, self.tries, self.lit, self.odd = False, None, 0, set(), 0
            self.hidden = False  # свернули до следующего открытия консоли
            return
        if self.opened or self.waiting or self.fresh or p.get('loading') or p.get('edit') or p.get('pick'):
            self.before = None
            return
        if not is_building(part(image, *BUTTON)):
            self.odd += 1
            if self.odd == 2:  # забег пройден, храм ждёт закрытия
                shot.update(image=image)
                self.temple_is_open()
            self.before, self.console = None, True
            return
        self.odd = 0
        if self.finished:
            self.finished = self.console = self.on_screen = False  # закрыли: читаем новый ход
        now = [part(image, ('left', 290, 440, 470, 1170), (32, 64)), part(image, ('center', 1235, 1365, 1345, 1400), (44, 14))]
        g = p.get('geometry')
        left, top, *_ = game_rect(in_front() or game())
        w_all = image.size[0]
        k, x, y = image.size[1] / 1440, cursor[0] - left, cursor[1] - top
        bright = lit(image, g) if g and self.on_screen else set()
        if bright and p.get('rewards'):  # навели на карту награды: подсветка мерцает, поэтому спокойного кадра не ждём
            moved = p.get('unseen') and (self.hover_y is None or abs(y - self.hover_y) > 90 * k)
            if (bright - self.lit or moved) and time.time() - self.scanned > 1:
                self.lit |= bright
                self.hover_y = y
                self.auto_scan()
            return
        if g and p.get('altar') is not None and self.on_screen and x < w_all - 330 * k and self.offer(image):
            return  # выбрана карта Sacrifice Room: игра обвела комнаты, которые можно отдать
        now += cells(image, g) if g else [part(image, ('center', 560, 80, 2010, 1230), (64, 64))]
        calm = self.before and len(self.before) == len(now) and all(apart(a, b) < 1 for a, b in zip(now, self.before))
        self.before = now
        if not calm:
            return  # что-то ещё движется: анимация, карта в руке, подсказка
        first, self.console = not self.console, True
        if first and not self.on_screen:
            return self.auto_scan()
        if not self.on_screen:  # прошлый снимок не удался: ещё пара попыток, дальше ждём игрока
            if self.tries < 3 and time.time() - self.scanned > 2:
                self.auto_scan()
            return
        if not g or not shot['image'] or shot['image'].size != image.size:
            return
        if self.base is None:
            old = shot['image']
            self.base = [part(old, ('left', 290, 440, 470, 1170), (32, 64)), part(old, ('center', 1235, 1365, 1345, 1400), (44, 14))] + cells(old, g)
        hand, count = apart(now[0], self.base[0]) > 2, apart(now[1], self.base[1]) > .6
        if count:
            return self.auto_scan()  # ход сыгран или пропущен: счётчик внизу другой
        w = image.size[0]
        u, v = (x / w - g['x']) / g['dx'], (y / w - g['y']) / g['dy']
        if self.purse is None:
            self.purse = part(shot['image'], *PURSE)
        purse, last = part(image, *PURSE), self.seen
        self.seen = purse
        away = not (abs(u) <= 9.5 and -1.5 <= v <= 17.5) and not x > w - 330 * k  # подсказка игры ничего не закрывает
        if away and last and not p.get('rewards') and apart(purse, self.purse) > 2.5 and apart(purse, last) < 1:
            return self.auto_scan(self.again, True)  # медальон нажали или выбросили: остаток и советы другие
        if self.all_set:
            return
        if self.covered:  # подсказка игры закрывала клетки: ждём, пока курсор уйдёт с храма
            if not (abs(u) <= 9.5 and -1.5 <= v <= 17.5) and any(apart(a, b) > 6 for a, b in zip(now[2:], self.base[2:])):
                self.auto_scan()
            return
        if bright or 0 <= x < 490 * k:
            return  # игрок выбирает карту: на храме подсветка и подсказка, комнаты ещё не поставлены
        under = {i for i in range(81) if abs(i % 9 - i // 9 - u) + abs(i % 9 + i // 9 - v) < 1.3}  # под курсором карта или подсказка
        empty = [i for i in range(81) if ImageStat.Stat(self.base[i + 2]).stddev[0] < 5]
        changed = {i for i in empty if i not in under and apart(now[i + 2], self.base[i + 2]) > 6} | (under & set(self.placed))
        if p.get('rewards'):
            if (hand or changed) and time.time() - self.scanned > 2:
                self.auto_scan()
            return
        if p.get('primary') and hand and not changed:
            return self.auto_scan()  # карты перекрутили
        if hand and any(c['i'] not in under and ImageStat.Stat(now[c['i'] + 2]).stddev[0] < 5 for c in p.get('clear') or []):
            return self.auto_scan(self.again)  # комнату отдали карте Sacrifice Room
        wanted = {m['i'] for m in p.get('marks', []) if not m.get('up')} if p.get('view') != 'goal' else set(self.placed)
        extra = changed - wanted
        if len(extra) > 3:
            return  # игра подсветила клетки или их закрыла подсказка
        if extra and hand and p.get('view') != 'goal':
            return self.auto_scan()  # поставили не туда: пересчитаем остаток
        if hand and not wanted and p.get('view') == 'plan':
            return self.auto_scan(self.again)  # рука изменилась без хода из плана, например отдали комнату карте Sacrifice Room
        self.placed = sorted(changed & wanted)
        if self.ready():
            self.auto_scan(True)  # всё стоит: вдруг для остатка руки нашлись ещё ходы

    def offer(self, image):
        """Видны ли комнаты, которые игра даёт отдать карте Sacrifice Room. Новые передаём сайту: жертву выбирает он."""
        p, known = self.plan, set(self.plan['altar'])
        new = {m['i'] for m in p.get('marks', []) if not m.get('up')}
        seen = framed(image, p['geometry'], (set(p.get('rooms') or []) - new) | known)
        if seen - known and time.time() - self.offered > 1:
            self.offered = time.time()
            send('give:' + ','.join(map(str, sorted(seen | known))))
        return bool(seen)

    def auto_scan(self, again=False, quiet=False):
        self.tries += 1
        hidden = self.hidden
        old = (self.plan, self.placed, self.again, self.base, again or self.all_set)
        self.key('scan')
        self.again, self.retry = again, old if (again or quiet) and self.fresh else None
        if hidden:  # свёрнутое само не вылезает
            self.hidden, self.toast = True, None

    def ready(self):
        """Все комнаты этого хода стоят."""
        rooms = [m['i'] for m in self.plan.get('marks', []) if not m.get('up')]
        return bool(auto() and rooms and self.plan.get('view') != 'goal' and not self.plan.get('rewards') and set(rooms) <= set(self.placed))

    # ---------- открыт ли храм: сравниваем кусочки экрана со снимком ----------
    def remember(self):
        self.references, self.lost = [], None
        g, rect = self.plan.get('geometry'), shot['rect']
        if not g or not rect:
            return
        w, h = rect[2] - rect[0], rect[3] - rect[1]
        r = g['dx'] * w * 0.55
        for u, v in ((5, 3), (-5, 13), (0, 8), (0, 0), (0, 16)):  # Атзири, вход, центр, углы
            x, y = (g['x'] + u * g['dx']) * w, (g['y'] + v * g['dy']) * w
            if r < x < w - r and r < y < h - r:
                box = tuple(int(k) for k in (x - r, y - r, x + r, y + r))
                piece = small(shot['image'].crop(box))
                if ImageStat.Stat(piece).stddev[0] > 4:  # ровная чернота ни о чём не говорит
                    self.references.append((box, piece))

    def temple_open(self, h):
        """Подсказка игры может закрыть один кусочек, поэтому хватает любого совпавшего."""
        x, y, *_ = game_rect(h)
        for box, ref in self.references:
            now = small(grab(x + box[0], y + box[1], x + box[2], y + box[3]))
            if similar(now, ref) > 0.75:
                return True
        return False

    def watch(self):
        try:
            h = in_front()
            if h and self.on_screen:
                if self.temple_open(h):
                    self.lost, self.key_told = None, False
                    self.stale(game_rect(h))
                elif self.lost is None:
                    self.lost = time.time()
                elif self.key_due and not self.key_told and 1.5 < time.time() - self.lost < 30:  # ушёл в забег
                    self.key_told = True
                    self.say(self.key_text('Убей Архитектора и возьми в консоли карту Royal Access.'), 'warn', 15)
                elif time.time() - self.lost > 30:
                    self.on_screen = False  # храм закрыт: план вернёт только новый снимок
                    if self.plan.get('edit') or self.plan.get('pick'):
                        send('cancel')
            elif h and self.key_due and not auto():
                self.remind(game_rect(h))
            elif h and self.finished and not auto():
                self.closed(game_rect(h))
            self.guard()
            self.draw()
        except (OSError, win32gui.error):
            pass
        self.root.after(250, self.watch)

    def stale(self, rect):
        """План на экране ещё к месту? После забега или нового хода его прячем. Ждём секунду: кнопку могла закрыть подсказка."""
        if auto() or self.fresh or not shot['image']:
            return
        run = not is_building(piece(rect, *BUTTON))
        played = apart(piece(rect, *COUNTER), part(shot['image'], *COUNTER)) > .6
        self.odd = self.odd + 1 if run or played else 0
        if self.odd >= 4:
            self.odd, self.on_screen = 0, False
            if run:
                self.temple_is_open()
                self.asked = 0
            else:
                self.say(f"Новый ход: нажми {CFG['keys']['scan']}.")

    @staticmethod
    def key_text(start):
        """Напоминание про ключ. В авторежиме клавиша не нужна: награды читаются сами."""
        return f"{start} Наведи на неё курсор{'' if auto() else ' и нажми ' + CFG['keys']['scan']}: покажу, куда поставить."

    def remind(self, rect):
        """Консоль открыли посреди забега, а ключ ещё не забран: напоминаем, пока награды не прочитаны."""
        if self.fresh or self.waiting or self.toast and self.toast[1] == 'error':
            return
        self.odd = self.odd + 1 if console_shown(rect) else 0
        if self.odd >= 2:
            here = is_building(piece(rect, *BUTTON))
            self.say(self.key_text('Убил Архитектора? Обязательно возьми карту Royal Access.') if here else KEEP, 'warn', 1)

    def closed(self, rect):
        """Ждём, пока храм закроют, чтобы напомнить про следующий ход."""
        self.odd = self.odd + 1 if console_shown(rect) and is_building(piece(rect, *BUTTON)) else 0
        if self.odd >= 3:
            self.odd, self.finished = 0, False
            self.say(f"Храм закрыт. Нажми {CFG['keys']['scan']}, посчитаю следующий ход.")

    def guard(self):
        """Фоновый расчёт держим живым; игру закрыли, и программа закрывается за ней."""
        now = time.time()
        if self.browser and self.browser.poll() is not None and now - self.browser_at > 10:
            self.browser, self.browser_at = open_site(), now
        if win32gui.FindWindow(None, CFG['game_title']):
            self.seen_game = now
        elif CFG['with_game'] and self.seen_game and now - self.seen_game > 120:
            self.root.quit()

    # ---------- рисование ----------
    def draw(self):
        h = in_front()
        rect = game_rect(h) if h else None
        temple = bool(h and self.on_screen and not self.hidden and (self.lost is None or time.time() - self.lost < 0.4))
        self.draw_picker(rect if temple and self.plan.get('pick') else None)
        self.draw_board(rect if temple and not self.plan.get('pick') else None)
        p = self.plan
        needed = CFG['list'] or p.get('edit') or p.get('pick') or p.get('primary') or p.get('alt') or p.get('rewards') or self.key_due or self.ready()
        self.draw_panel(rect if (temple and needed) or (h and self.toast and not self.opened) else None, temple)
        self.draw_pouch(rect if self.pouch_open else None)
        self.draw_gems(rect if CFG['count'] else None)
        self.draw_setup(rect)

    def draw_gems(self, rect):
        """Сколько кристаллов было, когда число видели последний раз. Внизу правее центра: там пусто и на карте, и в консоли."""
        if not rect:
            return self.gems.hide()
        number, limit = CFG['crystals'] or [None, 60]
        free = bool(self.opened)
        if free != self.gems_free:
            self.gems_free = free
            self.gems.through(not free)
            self.gems.win.configure(cursor='fleur' if free else '')
        key = json.dumps([number, limit, lang.language, CFG['size'], CFG['gems'], free, rect])
        if key != self.gems.key or not self.gems.shown:
            self.gems.key = key
            if number is None:
                text, note, full = f'?/{limit}', tr('открой консоль храма'), False
            else:
                full = number > max(limit - RUN, RUN - 1)
                text, note = f'{number}/{limit}', tr('пора в храм') if full else ''
            image = look.gems(text, note, full, self.scale(rect), free)
            self.gems.grip = (0, 0, *image.size)
            w, h = rect[2] - rect[0], rect[3] - rect[1]
            x, y = CFG['gems'] or (w // 2 + int(h * .175), h - image.height - int(h * .02))
            self.gems.show(image, rect[0] + max(0, min(x, w - image.width)), rect[1] + max(0, min(y, h - image.height)))

    def draw_pouch(self, rect):
        """Какие медальоны поднимать. Экран не читает: сумку знает по последнему снимку консоли."""
        if not rect:
            return self.pouch.hide()
        scale, mode, bag = self.scale(rect), CFG['mode'] or self.plan.get('mode'), self.plan.get('bag')
        spare = self.plan.get('spare') or []
        width = int(360 * scale)
        at = CFG['bag'] or [rect[2] - rect[0] - width - int(24 * scale), int((rect[3] - rect[1]) * .3)]
        x, y = rect[0] + min(at[0], rect[2] - rect[0] - width), rect[1] + min(at[1], rect[3] - rect[1] - int(60 * scale))
        key = json.dumps([mode, bag, spare, self.pouch.hover, lang.language, scale, x, y, bool(clients)])
        if key != self.pouch.key or not self.pouch.shown:
            self.pouch.key = key
            self.pouch.show(self.pouch_sheet(scale, mode, bag or [], bag is not None, spare), x, y)

    def pouch_sheet(self, scale, mode, bag, known, spare=()):
        s = look.Sheet(scale, self.icons, self.pouch.hover, 360)
        s.head(tr('Медальоны'), None, 'close:medals')
        full = len(bag) >= medallions.SLOTS
        if bag:
            s.text(tr(f'После этого хода в сумке {len(bag)} из {medallions.SLOTS}' + (': новые не влезут' if full else '')), look.WARN if full else look.DIM, 13)
        rest = bag
        if full:
            out, rest = medallions.discard(mode, bag, medallions.NAMES, spare)
            s.text(tr('Нашёл медальон нужнее? Выбрасывай по порядку'), look.GOLD, 16, True)
            for n, (kind, name, why) in enumerate(out, 1):
                s.text(f'{n}. {name}', look.BAN, 14, True, icon=self.icons.get(f'assets/Medallion{medallions.ART[kind]}.webp', s.px(30)), under=tr(why))
            s.line()
        for kind, name, about, have, limit in medallions.advice(mode, bag):
            enough = limit and have >= limit
            word, color = ('не бери', look.DIM) if not limit else ('хватит', look.WARN) if enough else ('бери', look.GREEN)
            count = f'{have}/{limit}' if limit and limit < medallions.SLOTS else f'×{have}' if have else ''
            s.text(f'{name}: {tr(word)}', color, 15, True, icon=self.icons.get(f'assets/Medallion{medallions.ART[kind]}.webp', s.px(30)), right=count, under=tr(about))
            if kind == 'add':
                if mode == 'rush':
                    s.text(tr('Любая комната пригодится, чтобы закрыть разрыв на пути.'), look.TEXT, 13)
                else:
                    good = [r + (f' ×{n}' if n else '') for r, n, done in medallions.rooms(mode, bag) if not done]
                    done = [r for r, _, done in medallions.rooms(mode, bag) if done]
                    if good:
                        s.text(tr('Лучше всего: ' + ', '.join(good)), look.TEXT, 13)
                    if done:
                        s.text(tr('Уже хватает: ' + ', '.join(done)), look.WARN, 13)
        s.line()
        s.text(tr('Остальные' if full else 'Что делать с остатком'), look.GOLD, 16, True)
        if not bag:
            s.text(tr('После этого хода медальонов не останется.' if known else 'Открой консоль храма: посмотрю, что лежит в сумке.'), look.DIM, 13)
        for kind, name, count, drop, why in medallions.leftovers(mode, rest, medallions.NAMES):
            s.text(f"{tr('Удали' if drop else 'Придержи')}: {name}" + (f' ×{count}' if count > 1 else ''), look.BAN if drop else look.GREEN, 14, True, under=tr(why), ban=drop)
        return self.pouch.sheet(s)

    def draw_picker(self, rect):
        if not rect:
            self.target = None
            return self.picker.hide()
        key = json.dumps([self.plan['pick'], rect])
        if key != self.picker_key or not self.picker.shown:
            self.picker_key = key
            self.picker.show(look.draw_targets(self.plan['pick'], rect[2] - rect[0], rect[3] - rect[1]), rect[0], rect[1])
            self.panel.shown and self.panel.raise_()

    def draw_board(self, rect):
        if not rect or not self.plan.get('geometry'):
            return self.board.hide()
        p, edit = self.plan, self.plan.get('edit')
        if edit:  # показываем, о какой клетке вопрос
            p = {**p, 'route': [], 'medals': [], 'clear': [], 'rooms': [], 'view': 'plan', 'marks': [{'i': edit['i'], 'ask': True, 'name': tr('Что здесь?')}] if edit['key'] == 'board' else []}
        if self.placed and p.get('view') != 'goal':  # поставленное больше не загораживаем
            p = {**p, 'marks': [m for m in p.get('marks', []) if m['i'] not in self.placed]}
        if not CFG['names']:
            p = {**p, 'rooms': []}
        # комнаты, о которых говорят подсказки, выделяем
        p = {**p, 'named': named(p.get('rows', []))}
        key = json.dumps([p.get('rooms'), p['named'], p.get('geometry'), p.get('marks'), p.get('medals'), p.get('route'), p.get('view'), p.get('clear'), lang.language, rect])
        if key != self.board_key or not self.board.shown:
            self.board_key = key
            drawn = look.draw_board(p, rect[2] - rect[0], self.icons, shot['image'])
            if not drawn:
                return self.board.hide()
            image, x, y = drawn
            self.board.show(image, rect[0] + x, rect[1] + y)
            self.panel.shown and self.panel.raise_()

    def draw_panel(self, rect, temple):
        if not rect:
            return self.panel.hide()
        # своё место между картами и храмом задано для высоты 1440, на других экранах сдвигаем вместе с интерфейсом игры
        k = (rect[3] - rect[1]) / 1440 if CFG['panel'] == DEFAULT_PANEL else 1
        x = rect[0] + max(0, min(int(CFG['panel'][0] * k), rect[2] - rect[0] - 150))
        y = rect[1] + max(0, min(int(CFG['panel'][1] * k), rect[3] - rect[1] - 60))
        p = {k: v for k, v in self.plan.items() if k not in ('geometry', 'route', 'rooms', 'message', 'level', 'done')} if temple else None
        key = json.dumps([p, self.key_due, self.toast and self.toast[:2], self.panel.hover, self.target, CFG['keys'], CFG['size'], self.placed, self.pouch_open, auto(), lang.language, rect, x, y])
        if key == self.panel.key and self.panel.shown:
            return
        self.panel.key = key
        self.panel.show(self.sheet(self.scale(rect), temple), x, y)

    @staticmethod
    def scale(rect):
        return max(.88, (rect[3] - rect[1]) / 1440) * CFG['size'] / 100  # на 1080p мельче .88 текст уже не прочесть

    def sheet(self, scale, temple):
        p, s = self.plan, look.Sheet(scale, self.icons, self.panel.hover)
        icon = lambda path, size: self.icons.get(path, s.px(size))
        if not temple:  # храма на экране нет: только короткое сообщение
            s.text(tr(self.toast[0]), look.COLORS[self.toast[1]], bold=True)
            s.grip = None
            return self.panel.sheet(s)
        mode = next((m for m in MODES if m[0] == p.get('mode')), None)
        fixing = p.get('edit') or p.get('pick')
        s.head(tr('Правка' if fixing else p.get('title') or 'Храм'), icon(mode and mode[2], 30), 'close:plan')
        if self.toast:
            s.text(tr(self.toast[0]), look.COLORS[self.toast[1]], bold=True)
        elif fixing:
            pass
        elif p.get('loading'):
            s.text(tr('Считаю ход…'), look.DIM)
        elif p.get('guided'):
            s.text(tr('Забег идёт. Вернёшься, открой храм.' if auto() else f"Забег идёт. Вернёшься, открой храм и нажми {CFG['keys']['scan']}."), look.DIM)
        elif self.again and p.get('view') == 'plan' and not p.get('rewards') and not [m for m in p.get('marks', []) if not m.get('up')]:
            s.text(tr('Больше ставить нечего. Осталось нажать медальоны, потом с зажатым Ctrl Run Temple.' if p.get('medals') else 'Больше ставить нечего. Зажми Ctrl и жми Run Temple.'), look.GREEN, 17, True)
        elif self.ready():
            s.text(tr('Комнаты стоят. Осталось нажать медальоны и Run Temple.' if p.get('medals') else 'Всё стоит, жми Run Temple.'), look.GREEN, 17, True)
        if fixing:
            (self.edit_sheet if p.get('edit') else self.pick_sheet)(s, icon)
            return self.panel.sheet(s)
        marks = p.get('marks', [])
        grown = p.get('progress')
        if grown and grown['total'] and not p.get('loading'):
            done = grown['done'] + len(set(grown['gain']) & set(self.placed))
            s.progress(tr({'snake': 'Змейка собрана', 'smithies': 'Кузницы собраны', 'rooms': 'Комнат подключено'}[grown['kind']]), done, grown['done'] + len(grown['gain']), grown['total'])
        for m in marks[:8]:
            label = m.get('name') or tr('Улучшить комнату')
            if m.get('hint'):
                label += ' · ' + tr(m['hint'])
            stands = m.get('i') in self.placed and p.get('view') != 'goal'
            s.text(label, look.DIM if stands else '#fff3d6', 16, True, icon=self.icons.mark(m, s.px(36), shot['image']), right=m.get('at', ''),
                   number='✓' if stands else m.get('n', '▲'), command=f"pick:{m['pick']}" if m.get('pick') is not None else None)
        if len(marks) > 8:
            s.text(tr(f'и ещё {len(marks) - 8}: номера на храме'), look.DIM, 14)
        if p.get('optional'):
            s.text(tr('По желанию, нажми чтобы добавить:'), look.DIM, 14)
            for m in p['optional']:
                s.text(m['name'], icon=icon(m['icon'], 32), right=m['at'], plus='+', command=f"pick:{m['index']}")
        rows = p.get('rows', [])
        if marks and rows:
            s.line()
        for r in rows:
            if self.again and r['text'].startswith('Skip this hand'):
                continue  # про это уже сказано сверху
            n = tone(r)
            s.text(tr(r['text'].replace(', и сними храм ещё раз', '') if auto() else r['text']), (look.TEXT, look.WARN, look.GREEN, look.BAN)[n],
                   15 if n > 1 else 14, n > 1, icon=icon(r.get('icon'), 30), ban=n == 3)
        if self.key_due and p.get('view') != 'goal':
            s.line()
            s.text(tr('После убийства Архитектора обязательно'), look.GOLD, 16, True)
            s.text(tr(self.key_text('Возьми в консоли карту Royal Access, это ключ к Атзири.')), look.WARN, 15)
        s.line()
        steps = [(tr(p[k]), c, st, None) for k, c, st in (('primary', 'done', 'main'), ('alt', 'alt', '')) if p.get(k)]
        if steps:
            s.buttons(steps)
        if p.get('view'):
            s.buttons([(tr('Этот ход'), 'view:plan', 'on' if p['view'] == 'plan' else '', None),
                       (tr('Что дальше'), 'view:goal', 'on' if p['view'] == 'goal' else '', None)])
        last = ([(tr('Отмена'), 'undo', '', None)] if p.get('undo') else []) + \
               ([(tr('Исправить'), 'fix', '', None)] if p.get('geometry') and not p.get('rewards') and not p.get('guided') else []) + \
               [(tr('Медальоны'), 'medals', 'on' if self.pouch_open else '', None), (tr('Настройки'), 'settings', '', None)]
        s.buttons(last)
        return self.panel.sheet(s)

    def draw_setup(self, rect):
        """Окно настроек: в игре по клавише или из значка у часов, когда игры на экране нет."""
        if not self.opened or (self.opened == 'game' and not rect):
            return self.setup.hide()
        screen = rect or (0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))
        scale = self.scale(screen)
        x, y = self.setup_spot or ((screen[0] + screen[2] - int(460 * scale)) // 2, screen[1] + int((screen[3] - screen[1]) * .14))
        key = json.dumps([self.tab, self.pouch_open, self.setup.hover, self.mode_due, CFG, lang.language, capture, sorted(taken), self.note, self.update, scale, x, y])
        if key == self.setup.key and self.setup.shown:
            return
        self.setup.key = key
        self.setup.show(self.setup_sheet(scale), x, y)

    def setup_sheet(self, scale):
        s = look.Sheet(scale, self.icons, self.setup.hover, 460)
        icon = lambda path, size: self.icons.get(path, s.px(size))
        s.head(tr('Настройки'), icon('assets/IconVault.webp', 30), 'close:settings')
        s.buttons([(tr(t), f'set:tab:{k}', 'on' if self.tab == k else '', None)
                   for k, t in (('general', 'Общее'), ('keys', 'Клавиши'), ('about', 'О программе'))])
        s.line()
        if self.tab == 'general':
            now = CFG['mode'] or self.plan.get('mode')
            s.text(tr('Режим'), look.DIM, 14)
            s.buttons([(tr(t), k, 'on' if now == k else '', icon(i, 24)) for k, t, i in MODES], 38)
            if CFG['mode'] and self.mode_due:
                s.text(tr('Новый режим сработает со следующего снимка храма.'), look.DIM, 13)
            s.check(tr('Взяты все 36 очков Атласа для храма'), 'set:atlas', CFG['atlas'])
            s.text(tr('Язык'), look.DIM, 14)
            s.buttons([(t, f'set:lang:{k}', 'on' if lang.language == k else '', None) for k, t in (('ru', 'Русский'), ('en', 'English'))])
            s.text(tr('Размер панели'), look.DIM, 14)
            s.buttons([(f'{n}%', f'set:size:{n}', 'on' if CFG['size'] == n else '', None) for n in (85, 100, 115, 130)])
            s.check(tr('Список ходов рядом с храмом'), 'set:list', CFG['list'])
            s.check(tr('Номера комнат на храме'), 'set:names', CFG['names'])
            s.check(tr('Счётчик кристаллов на экране'), 'set:count', CFG['count'])
            if CFG['count']:
                s.text(tr('Пока открыты настройки, счётчик можно перетащить мышкой.'), look.DIM, 13)
            s.check(tr('Показывать на стриме и записи экрана'), 'set:stream', CFG['stream'])
            s.line()
            s.text(tr('Сворачивание и закрытие'), look.DIM, 14)
            s.check(tr('Крестик сворачивает всё в трей'), 'set:tray', CFG['tray'])
            s.check(tr('Выключаться после закрытия игры'), 'set:with_game', CFG['with_game'])
            s.text(tr('Выключить сразу: правой кнопкой по сундуку у часов, потом «Выход».'), look.DIM, 13)
            s.line()
            s.buttons([(tr('Медальоны'), 'medals', 'on' if self.pouch_open else '', None), (tr('Вернуть всё на место'), 'set:panel', '', None)])
        elif self.tab == 'keys':
            s.text(tr(self.note[0]) if self.note else tr('Нажми на строку, потом на новую клавишу. Esc отменяет.'),
                   look.COLORS[self.note[1]] if self.note else look.DIM, 14)
            for action, title in ACTIONS:
                key = CFG['keys'][action]
                value = tr('нажми клавишу…') if capture == action else key + (f" ({tr('занята')})" if key in taken else '') if key else tr('нет')
                s.row(tr(title), value, f'set:key:{action}', on=capture == action, bad=key in taken,
                      clear=f'set:clear:{action}' if key and action not in ('scan', 'settings') else None, dim=not key)
            s.text(tr('Клавиши работают, только когда игра впереди.'), look.DIM, 13)
            s.buttons([(tr('Вернуть клавиши как были'), 'set:keys', '', None)])
        else:
            s.text(tr(f'Версия {VERSION}'), look.GOLD, 17, True)
            s.text(tr('Показывает прямо в игре, какую комнату храма куда ставить.'))
            s.text(tr('Программа только смотрит на экран: в игре ничего не нажимает и память не читает.'), look.DIM, 14)
            s.line()
            if self.update:
                s.text(tr(self.update[0]), look.COLORS[self.update[1]], bold=True)
            new = self.update and self.update[2]
            if STORE:
                s.text(tr('Обновления ставит Microsoft Store.'), look.DIM, 14)
            else:
                if new != 'busy':
                    s.buttons([(tr('Обновить сейчас'), 'set:install', 'main', None)] if isinstance(new, dict) else
                              [(tr('Открыть страницу загрузки'), 'set:open:new', 'main', None)] if new else [(tr('Проверить обновления'), 'set:check', 'main', None)])
                s.check(tr('Обновлять при запуске'), 'set:updates', CFG['updates'])
            s.line()
            s.text(tr('Ходы считает Temple Solver, автор HonorCodes.'), size=14)
            s.text(tr('Лицензия MPL-2.0. Проект не связан с Grinding Gear Games.'), look.DIM, 13)
            s.buttons([(tr('Страница программы'), 'set:open:page', '', None), ('Temple Solver', 'set:open:solver', '', None)])
        return self.setup.sheet(s)

    def edit_sheet(self, s, icon):
        e = self.plan['edit']
        kind = {'board': 'Клетка', 'hand': 'Карта', 'inventory': 'Медальон'}[e['key']]
        s.picture(f"{tr(kind)} {e['at']}: {tr('что здесь?')}", shot['image'], e['spot'])
        names = {f"type:{c['v']}": c['name'] for c in e['choices']}
        path = e['type'] == 'path'
        if path:
            s.text(tr('Куда ведёт дорога? Сверь с картинкой.'), look.DIM, 14)
            if e.get('source'):
                v = e['source']['value']
                if e['source']['must'] and not v:
                    s.text(tr('Сначала выбери, откуда эта дорога:'), look.WARN, 14)
                s.buttons([(tr('Карта дороги'), 'source:original', 'on' if v == 'original' else '', None),
                           (tr('Была комнатой'), 'source:converted', 'on' if v == 'converted' else '', None)])
            s.tiles([(f"mask:{m['v']}", look.path_icon(m['v'], s.px(38)), m['on']) for m in e['masks']])
        elif e['tiers']:
            s.text(names.get('type:' + e['type'], '') + ': ' + tr('какой уровень?'), look.TEXT, 15, True)
            s.buttons([(t['label'], f"tier:{t['v']}", 'on' if t['on'] else '', None) for t in e['tiers']])
        s.line()
        s.text(names.get(self.panel.hover) or names.get('type:' + e['type']) or tr('Выбери картинку'), look.GOLD, 15, True)
        s.tiles([(f"type:{c['v']}", look.path_icon(15, s.px(36)) if c['v'] == 'path' else icon(c['icon'], 38), c['v'] == e['type'])
                 for c in e['choices']])
        s.line()
        extra = ([(tr('Пусто' if e['key'] == 'board' else 'Убрать'), 'clear', '', None)] if e['clear'] else []) + \
                ([(tr('Как было'), 'keep', '', None)] if e['keep'] else [])
        if extra:
            s.buttons(extra)
        s.buttons(([(tr('Готово'), 'save', 'main', None)] if e['save'] else []) +
                  [(tr('Другая клетка'), 'back', '', None), (tr('Закрыть'), 'cancel', '', None)])

    def pick_sheet(self, s, icon):
        s.text(tr('Нажми на клетку, карту или медальон, который прочитан неверно.'), look.TEXT, 15)
        t = self.target
        s.text(lang.slot(t['title']) if t else tr('Наведи мышь, чтобы увидеть, как это прочитано'), look.GOLD if t else look.DIM, 15, bool(t))
        s.line()
        s.buttons([(tr('Готово, посчитать'), 'apply', 'main', None), (tr('Закрыть'), 'cancel', '', None)])


READING = 'Читаю храм…'


def small(image):
    return image.convert('L').resize((32, 32))


SAMPLES = False  # снимки на диск: только для проверки распознавания, у игроков ничего не сохраняем


def keep_sample(kind='rewards'):
    """Складываем последние снимки редких экранов на этом компьютере: по ним можно проверить, верно ли прочитано."""
    folder = HERE / 'samples'
    folder.mkdir(exist_ok=True)
    shot['image'].save(folder / time.strftime(kind + '-%m%d-%H%M%S.jpg'), quality=92)
    for old in sorted(folder.glob(kind + '-*.jpg'))[:-30]:
        old.unlink()


def similar(a, b):
    a, b = list(a.tobytes()), list(b.tobytes())
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    a, b = [v - ma for v in a], [v - mb for v in b]
    size = (sum(v * v for v in a) * sum(v * v for v in b)) ** .5
    return sum(p * q for p, q in zip(a, b)) / size if size else 0


# ---------- авторежим: что видно на экране ----------
# Края таблички «Temple Console», уменьшенные до 24 x 10 точек. Надписи в них нет, поэтому язык игры не важен.
FRAME = [Image.frombytes('L', (24, 10), bytes.fromhex(h)) for h in (
    '13110f1f2b35252a363e2f1412151623201e1d2426211e1d170e1914222c191e242422180d14191a1c1c1f1d1d2228210a0c15141a1d22202226201a'
    '10091010090f0e0c0c2724250b0c0d0c0c1e473913231e2e37302f3a2d192020111639310b0c0e101a225c411933292b3b3a314d3b201f3027263c33'
    '0b0c0d0f1b1c5439142b28292f2b2f3c33262125241c25350b0b0c0c1a1d2d2815252b2127191b39271313100b0e201a0b0b0e232a2e242939352725'
    '1a08122b1c11141412141e2e0c0b0e1d25221f242f281d1e101614262d1f362531323b340c0c0d151819181d1f2018160a0a0d1919161e181a1c1c1a',
    '0f1d2125241d1e20221715121740584f3d364d3d2c131213202b221d1d1f1c1c1a19140e2031343024223d301b1f0d15252e320a0c0f100a10100813'
    '232827202b2d201b141407033739161a2321182d3b2f2f3f3722202a442b2c0b060605053a43263b361f213b4e313a3d2d29322d32482c1f0b080606'
    '3f251b27252126333c2f2b2f29282b1b3860291c0b08070720280f0a11131327391b1927222b2516222d2419090707082e2416111313101c2b12081a'
    '2527353a28202f2a220b0609353b323124361f2d271315101d1d272e241f21251d0c0609191b1b19171e1719170a090a161820201d181919150a0707')]


PURSE = (('right', 2270, 660, 2550, 1055), (28, 40))  # список медальонов справа, ниже него уже мана


def part(image, box, size, mode='L'):
    """Место на экране в координатах 2560x1440: интерфейс игры растёт с высотой, x считаем от center, left или right."""
    side, x0, y0, x1, y1 = box
    w, h = image.size
    k = h / 1440
    zero = {'center': w / 2 - 1280 * k, 'left': 0, 'right': w - 2560 * k}[side]
    return image.crop(tuple(round(v) for v in (zero + x0 * k, y0 * k, zero + x1 * k, y1 * k))).convert(mode).resize(size)


def is_console(image):
    """Верх окна игры с рамкой консоли? У открытой консоли совпадение около 1, у остальных экранов ниже 0.4."""
    boxes = (('center', 870, 2, 1110, 78), ('center', 1450, 2, 1690, 78))
    return max(similar(part(image, b, (24, 10)), f) for b, f in zip(boxes, FRAME)) > .85


# Нижняя кнопка консоли, пока храм строится: «Place a Room» и «Run Temple». После забега там «Close Temple»:
# храм ещё открыт, и подсказки к следующему ходу появятся только после закрытия.
BUTTON = ('center', 1080, 1297, 1480, 1342), (50, 6), 'RGB'
DIGITS = ('center', 1262, 1370, 1330, 1396), (68, 26)      # число кристаллов в консоли
COUNTER = ('center', 1235, 1365, 1345, 1400), (44, 14)
RUN = 6     # кристаллов на один забег
OPEN = 'Храм ещё открыт. Закрой его кнопкой внизу, и я посчитаю следующий ход.'
KEEP = 'Не закрывай храм без Royal Access: убей Архитектора, вернись к консоли и возьми эту карту.'
KILL = re.compile('^Defeat the Architect at|Reach the Architect this turn')     # решатель ведёт к Архитектору в этом же забеге


def piece(rect, box, size, mode='L'):
    """То же, что part, но прямо с экрана: снимаем только нужное место."""
    side, x0, y0, x1, y1 = box
    w, k = rect[2] - rect[0], (rect[3] - rect[1]) / 1440
    zero = rect[0] + {'center': w / 2 - 1280 * k, 'left': 0, 'right': w - 2560 * k}[side]
    return grab(*(round(v) for v in (zero + x0 * k, rect[1] + y0 * k, zero + x1 * k, rect[1] + y1 * k))).convert(mode).resize(size)


def console_shown(rect):
    """То же, что is_console, но прямо с экрана."""
    sides = (('center', 870, 2, 1110, 78), ('center', 1450, 2, 1690, 78))
    return max(similar(piece(rect, b, (24, 10)), f) for b, f in zip(sides, FRAME)) > .85


def is_building(button):
    """Закрывает храм красная кнопка, остальные серые или оранжевые. По цвету узнаём на любом языке игры."""
    r, g, _ = ImageStat.Stat(button).mean
    return not (r > 40 and g < r * .46)


def apart(a, b):
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0]


def cells(image, g):
    """81 клетка храма маленькими картинками."""
    w, r, gray, out = image.size[0], g['dx'] * image.size[0] * .3, image.convert('L'), []
    for i in range(81):
        x, y = (g['x'] + (i % 9 - i // 9) * g['dx']) * w, (g['y'] + (i % 9 + i // 9) * g['dy']) * w
        out.append(gray.crop(tuple(int(v) for v in (x - r, y - r, x + r, y + r))).resize((16, 16)))
    return out


DIAMOND = Image.new('L', (24, 24))
DIAMOND.putdata([255 * (abs(i % 24 - 11.5) + abs(i // 24 - 11.5) <= 12) for i in range(576)])


def lit(image, g):
    """Клетки с зелёной рамкой: туда игра разрешает поставить карту под курсором. Та же мерка, что в bridge.js."""
    w, out = image.size[0], set()
    rx, ry = g['dx'] * w * .94, g['dy'] * w * .94
    for i in range(81):
        x, y = (g['x'] + (i % 9 - i // 9) * g['dx']) * w, (g['y'] + (i % 9 + i // 9) * g['dy']) * w
        tile = image.crop((int(x - rx), int(y - ry), int(x + rx), int(y + ry))).resize((24, 24), Image.BOX)
        r, gr, b = ImageStat.Stat(tile, DIAMOND).mean
        if gr - b > 6 and gr - r > 1:
            out.add(i)
    return out


def framed(image, g, cells):
    """Занятые клетки в зелёной рамке. У своей рамки комнаты красного больше, чем зелёного, у рамки игры наоборот.
    Рамка должна быть на всех четырёх сторонах: у соседей зелёная только общая."""
    w, h = image.size
    px, dx, dy, out = image.load(), g['dx'] * w, g['dy'] * w, set()

    def green(x, y):
        if not (0 <= x < w and 0 <= y < h):
            return False
        r, gr, b = px[x, y][:3]
        return gr - r > 3 and gr - b > 10

    for i in cells:
        cx, cy = g['x'] * w + (i % 9 - i // 9) * dx, g['y'] * w + (i % 9 + i // 9) * dy
        for sx, sy in ((1, -1), (1, 1), (-1, 1), (-1, -1)):
            hits = 0
            for t in range(2, 19):
                a, b = sx * t / 20 * dx, sy * (1 - t / 20) * dy
                hits += any(green(round(cx + a * k / 100), round(cy + b * k / 100)) for k in range(84, 102))
            if hits < 7:
                break
        else:
            out.add(i)
    return out


def eyes():
    """Дважды в секунду смотрим, открыта ли консоль. Весь экран снимаем, только если она открыта."""
    while True:
        time.sleep(.45)
        try:
            h = in_front() if auto() else None
            if h:
                rect = game_rect(h)
                # рамка вся в верхних 78 точках, остальное окно пока не снимаем
                strip = Image.new('RGB', (rect[2] - rect[0], rect[3] - rect[1]))
                top = grab(rect[0], rect[1], rect[2], rect[1] + round((rect[3] - rect[1]) * 80 / 1440))
                strip.paste(top, (0, 0))
                ui.put(('look', grab(*rect) if is_console(strip) else None, win32api.GetCursorPos()))
        except (OSError, win32gui.error, ValueError):
            pass


# ---------- запуск ----------
UPDATING = 'Обновляюсь и перезапущусь сам.'


def check_update(install=False):
    """Спрашиваем у GitHub номер последнего выпуска. Ничего о пользователе не передаём. При запуске обновляемся сразу, иначе по кнопке."""
    number = lambda v: [int(n) for n in re.findall(r'\d+', v)[:3]]
    try:
        ask = urllib.request.Request(f"https://api.github.com/repos/{CFG['project']}/releases/latest", headers={'User-Agent': 'TempleOverlay'})
        with urllib.request.urlopen(ask, timeout=10) as answer:
            release = json.loads(answer.read())
        tag = release['tag_name']
        new = number(tag) > number(VERSION)
        if new:
            file = next((a for a in release.get('assets', []) if a['name'] == 'TempleOverlay.exe'), {})
            sha = (file.get('digest') or '').partition('sha256:')[2]
            ok = getattr(sys, 'frozen', False) and sha and file['browser_download_url'].startswith(f"https://github.com/{CFG['project']}/")
            new = {'url': file['browser_download_url'], 'sha': sha, 'size': file['size']} if ok else 'page'
        if install and isinstance(new, dict):
            ui.put(('update', f"Есть новая версия: {tag.lstrip('v')}. {UPDATING}", 'info', 'busy'))
            return install_update(new)
        ui.put(('update', f"Есть новая версия: {tag.lstrip('v')}" if new else 'У тебя последняя версия.', 'info', new))
    except urllib.error.HTTPError as e:
        ui.put(('update', 'Опубликованных версий пока нет.' if e.code == 404 else 'Не получилось проверить: нет связи с GitHub.', 'info', None))
    except (OSError, ValueError, KeyError):
        ui.put(('update', 'Не получилось проверить: нет связи с GitHub.', 'warn', None))


def install_update(new):
    """Качаем новый exe рядом со старым, сверяем с суммой от GitHub, меняем местами и запускаем. Работающий exe
    Windows удалить не даёт, а переименовать даёт: старый удалит уже новая программа."""
    exe = Path(sys.executable)
    fresh, old = exe.with_name(exe.name + '.new'), exe.with_name(exe.name + '.old')
    moved = False
    try:
        ask, digest, got, told = urllib.request.Request(new['url'], headers={'User-Agent': 'TempleOverlay'}), hashlib.sha256(), 0, 0
        with urllib.request.urlopen(ask, timeout=30) as answer, open(fresh, 'wb') as file:
            while block := answer.read(1 << 18):
                file.write(block)
                digest.update(block)
                got += len(block)
                if got * 100 // new['size'] >= told + 5:
                    told = min(100, got * 100 // new['size'])
                    ui.put(('update', f'Скачиваю обновление: {told}%', 'info', 'busy'))
        if digest.hexdigest() != new['sha']:
            raise ValueError('checksum')
        ui.put(('update', 'Перезапускаюсь…', 'info', 'busy'))
        old.unlink(missing_ok=True)
        exe.rename(old)
        moved = True
        fresh.rename(exe)
        # новая программа распакуется сама, а не возьмёт файлы старой
        env = {k: v for k, v in os.environ.items() if not k.startswith(('_PYI', '_MEI', 'TCL_', 'TK_'))}
        subprocess.Popen([str(exe), '--updated'], cwd=exe.parent, env={**env, 'PYINSTALLER_RESET_ENVIRONMENT': '1'})
    except (OSError, ValueError):
        try:
            if moved:
                exe.unlink(missing_ok=True)
                old.rename(exe)
            fresh.unlink(missing_ok=True)
        except OSError:
            pass
        return ui.put(('update', 'Не получилось обновить. Скачай новую версию вручную.', 'warn', 'page'))
    ui.put(('quit',))


def clear_old():
    """После обновления: старый exe ещё пару секунд закрывается, потом его можно удалить."""
    old = Path(sys.executable + '.old')
    for _ in range(40):
        try:
            return old.unlink(missing_ok=True)
        except OSError:
            time.sleep(.5)


def open_site():
    """Расчёт сайта идёт в невидимом браузере. Job закроет его вместе с программой, даже если она упадёт."""
    for exe in (r'C:\Program Files\Google\Chrome\Application\chrome.exe',
                r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'):
        if Path(exe).exists():
            p = subprocess.Popen([
                exe, '--headless=new', f'--user-data-dir={HERE / "browser"}', '--no-first-run', '--no-default-browser-check',
                '--mute-audio', '--disable-extensions', '--disable-background-networking', '--disable-renderer-backgrounding',
                '--disable-background-timer-throttling', '--window-size=1500,1360', f'{ORIGIN}/?overlay'],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
            win32job.AssignProcessToJobObject(JOB, int(p._handle))
            return p
    user32.MessageBoxW(0, tr('Не найден Chrome или Edge: в нём идёт расчёт.'), NAME, 0x30)
    raise SystemExit


def make_job():
    job = win32job.CreateJobObject(None, '')
    info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    info['BasicLimitInformation']['LimitFlags'] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
    return job


JOB = make_job()


TRAY = None


def notify(text):
    """Сообщение у часов, когда игра не впереди."""
    if TRAY:
        win32gui.Shell_NotifyIcon(1, (TRAY[0], 0, 0x10, *TRAY[1:], NAME, tr(text), 10, NAME))


def tray_name():
    """Подпись значка на выбранном языке."""
    if TRAY:
        win32gui.Shell_NotifyIcon(1, (TRAY[0], 0, 4, *TRAY[1:], NAME))


def tray():
    """Значок у часов: настройки и выход."""
    def message(h, msg, w, l):
        if l in (0x0202, 0x0405):    # левый клик по значку или по сообщению у часов
            ui.put(('key', 'settings:tray'))
        elif l == 0x0205:  # правый клик
            menu = win32gui.CreatePopupMenu()
            win32gui.AppendMenu(menu, 0, 1, tr('Настройки'))
            win32gui.AppendMenu(menu, 0, 2, tr('Выход'))
            win32gui.SetForegroundWindow(h)
            choice = win32gui.TrackPopupMenu(menu, 0x0100 | 0x0020, *win32gui.GetCursorPos(), 0, h, None)
            win32gui.DestroyMenu(menu)
            if choice:
                ui.put(('key', 'settings:tray') if choice == 1 else ('quit',))
        return 0
    c = win32gui.WNDCLASS()
    c.lpszClassName, c.lpfnWndProc = 'TempleTray', {0x0401: message}
    win32gui.RegisterClass(c)
    h = win32gui.CreateWindow('TempleTray', 'Храм', 0, 0, 0, 0, 0, 0, 0, 0, None)
    size = 32
    picture = win32gui.LoadImage(0, str(CODE / 'icon.ico'), 1, size, size, 0x10)
    icon = (h, 0, 1 | 2 | 4, 0x0401, picture, NAME)
    win32gui.Shell_NotifyIcon(0, icon)
    global TRAY
    TRAY = (h, 0x0401, picture)
    atexit.register(lambda: win32gui.Shell_NotifyIcon(2, (h, 0)))
    win32gui.PumpMessages()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def handle_error(self, request, client_address):
        pass  # браузер оборвал загрузку, это не ошибка


console = {'shown': False}


def count_crystals():
    """Следит за числом кристаллов: в консоли оно внизу, на карте на долю секунды всплывает в табличке маяка."""
    checked = rested = 0
    while True:
        time.sleep(.05)     # табличка живёт меньше двух десятых секунды
        try:
            h = in_front() if CFG['count'] else None
            if not h:
                time.sleep(.4)
                continue
            rect, now = game_rect(h), time.time()
            if now - checked > .8:
                checked, console['shown'] = now, console_shown(rect)
                strip = console['shown'] and piece(rect, *DIGITS)
                got = strip and crystals.read(strip)
                if got and abs(crystals.light(strip) - CFG['light']) > .03:    # подстраиваемся под яркость экрана
                    CFG['light'] = crystals.light(strip)
                    ui.put(('light',))
            elif console['shown'] or now < rested:
                continue
            else:
                # низ экрана не нужен: там панель умений. Снимаем сам экран: снимок окна для стрима дороже
                w, hgt = rect[2] - rect[0], (rect[3] - rect[1]) * 5 // 6
                image = snap(w, hgt, lambda dc, screen: win32gui.BitBlt(dc, 0, 0, w, hgt, screen, rect[0], rect[1], 0x00CC0020))
                k = 1440 / (rect[3] - rect[1])
                got = crystals.beacon(image if k == 1 else image.convert('L').resize((round(w * k), round(hgt * k)), Image.BICUBIC), CFG['light'], 1 if k > 1 else 2)
                rested = now + 1 if got else 0
            if got:
                ui.put(('crystals', *got, 0 if console['shown'] else 1))
        except (OSError, ValueError, win32gui.error):
            time.sleep(1)


def warm():
    """Значки медальонов заранее, чтобы список открывался сразу."""
    for name in medallions.ART.values():
        try:
            fetch(f'assets/Medallion{name}.webp')
        except (OSError, ValueError):
            pass


def main():
    server, updated = None, '--updated' in sys.argv
    for _ in range(60 if updated else 1):  # после обновления прошлая программа ещё закрывается
        try:
            server = Server(('127.0.0.1', PORT), Handler)
            break
        except OSError:
            updated and time.sleep(.5)
    if not server:
        user32.MessageBoxW(0, tr('Программа уже запущена: её значок у часов. Если значка нет, порт занят (port в config.json).'), NAME, 0x30)
        return
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=hotkeys, daemon=True).start()
    app = Overlay()
    app.browser, app.browser_at = open_site(), time.time()
    threading.Thread(target=tray, daemon=True).start()
    threading.Thread(target=eyes, daemon=True).start()
    threading.Thread(target=count_crystals, daemon=True).start()
    if not STORE:
        threading.Thread(target=follow_site, daemon=True).start()
    if updated:
        threading.Thread(target=clear_old, daemon=True).start()
    if CFG['updates'] and not STORE:  # сразу после обновления второй раз не ставим, иначе ошибка в выпуске закружит программу
        threading.Thread(target=check_update, args=(not updated,), daemon=True).start()
    threading.Thread(target=warm, daemon=True).start()
    app.root.mainloop()


if __name__ == '__main__':
    main()
