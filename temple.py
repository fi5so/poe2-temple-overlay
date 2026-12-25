"""Храм без ручных скриншотов: снимает окно PoE2 по клавише, отдаёт Temple Solver и рисует план поверх игры.

Программа только смотрит на экран. В игру она ничего не нажимает и память не читает.
"""
import atexit, ctypes, hashlib, io, json, mimetypes, os, queue, re, subprocess, sys, threading, time
import urllib.error, urllib.request
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

user32 = ctypes.windll.user32
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

import tkinter as tk
import win32gui
import win32job
from PIL import ImageGrab, ImageStat

import look

CODE = Path(__file__).resolve().parent  # файлы программы; в exe это временная папка
HERE = CODE                             # настройки, сохранённый сайт и прогресс
if getattr(sys, 'frozen', False):
    HERE = Path(os.environ['LOCALAPPDATA']) / 'TempleOverlay'
    HERE.mkdir(exist_ok=True)
    if not (HERE / 'config.json').exists():
        (HERE / 'config.json').write_bytes((CODE / 'config.json').read_bytes())
CFG = {**json.loads((CODE / 'config.json').read_text(encoding='utf-8')), **json.loads((HERE / 'config.json').read_text(encoding='utf-8-sig'))}
PORT = CFG['port']
ORIGIN = f'http://127.0.0.1:{PORT}'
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


def take_shot():
    h = game()
    if not h:
        return 'Окно игры не найдено или свёрнуто.'
    rect = game_rect(h)
    image = ImageGrab.grab(rect, all_screens=True).convert('RGB')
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
def fetch(path):
    """Файл сайта: свежий из сети, при обрыве связи берётся сохранённая копия."""
    if path in memory:
        return memory[path]
    saved = CACHE / hashlib.sha1(path.encode()).hexdigest()
    try:
        with urllib.request.urlopen(CFG['site'] + path, timeout=15) as r:
            body = r.read()
        saved.write_bytes(body)
    except urllib.error.HTTPError:
        raise
    except OSError:
        if not saved.exists():
            raise
        body = saved.read_bytes()
    memory[path] = body
    return body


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


def parse(key):
    *mods, last = key.lower().replace(' ', '').split('+')
    vk = 0x6F + int(last[1:]) if last[0] == 'f' and last[1:].isdigit() else ord(last.upper())
    return sum(MODS[m] for m in mods) | 0x4000, vk


def hotkeys():
    names = ['scan', 'overlay', 'done', 'alt']
    active = False
    msg = wintypes.MSG()
    while True:
        front = in_front() is not None
        if front != active:
            for n, name in enumerate(names, 1):
                if front:
                    if not user32.RegisterHotKey(None, n, *parse(CFG[name])):
                        ui.put(('toast', f'Клавиша {CFG[name]} занята другой программой, поменяй её в config.json', 'error'))
                else:
                    user32.UnregisterHotKey(None, n)
            active = front
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            if msg.message == 0x0312:
                ui.put(('key', names[msg.wParam - 1]))
        time.sleep(0.03)


# ---------- окна поверх игры ----------
MODES = [('farm', 'Строим храм'), ('smithies', 'Кузницы'), ('rush', 'Атзири')]
RU = {
    'Rerolled in game': 'Карты перекрутил', 'Skip reroll': 'Не перекручивать', 'Solve turn': 'Посчитать ход',
    'Solve rush': 'Посчитать ран', 'Solve now': 'Посчитать', 'Update your temple': 'Забег', 'After Atziri': 'Забег',
    'The Architect': 'Забег', 'Atziri': 'Забег', 'Match your temple': 'Новый храм', 'Future route': 'Что дальше',
    'Rewards': 'Награды Архитектора', 'Keep building on your chain': 'Продолжай цепочку',
    'Use Uromoti first': 'сначала Uromoti',
}
RULES = [
    (r'^Upgrade (.+?) (I+V?) → (I+V?) (\w\d) with (\w+)$', r'Улучши \1 до \3 на \4 (медальон \5)'),
    (r'^Protect · (\w+) (\w\d)$', r'Защити комнату на \2 (медальон \1)'),
    (r'^Reroll (\d+) cards? · (\w+)$', r'Перекрути остальные карты: \1 (медальон \2)'),
    (r'^Leave the central vault closed (.+)$', r'Не открывай центральный сундук: \1'),
    (r'^Don’t use the (.+?) ((?:\w\d(?: · )?)+)$', r'Не трогай \1: \2'),
    (r'^Build toward (\w\d)$', r'Веди цепочку к \1'),
    (r'^Move the Architect$', 'Архитектор мешает цепочке: убей его, чтобы он переехал'),
    (r'^Skip this hand.*$', 'Эту руку пропусти: зажми Ctrl и жми Run Temple'),
    (r'^No changes needed\.$', 'Менять ничего не нужно'),
    (r'^Spymaster at risk · (.+)$', r'Spymaster может пропасть: \1'),
    (r'^Complete the ritual at (\w\d)\. Enter at (\w\d) and defeat Atziri\.', r'Пройди ритуал на \1, войди через \2 и убей Атзири.'),
    (r'^E1 connected\. Royal Access at (\w\d) is next\.$', r'E1 подключена. Дальше Royal Access на \1'),
    (r'^Connect the Architect at (\w\d) in a level 75\+ temple\.$', r'Веди дорогу к Архитектору на \1 (храм 75+)'),
    (r'^Defeat the Architect at (\w\d)\. Open the console and choose Royal Access\.$', r'Убей Архитектора на \1 и возьми в наградах Royal Access'),
    (r'^Don’t open the temple yet\..*$', 'Не запускай храм: сначала подключи дверь Атзири на E1'),
]


def russian(text):
    if text.startswith('Turn ') and text[5:].isdigit():
        return 'Ход ' + text[5:]
    if text.startswith('Plan turn '):
        return 'Ход ' + text[10:]
    if text in RU:
        return RU[text]
    for pattern, to in RULES:
        new, n = re.subn(pattern, to, text)
        if n:
            return new
    return text


def russian_slot(title):
    for a, b in (('Check tile', 'не распознано'), ('Hidden by tooltip', 'закрыто подсказкой'), ('Empty', 'пусто'),
                 ('Check slot', 'Не распознано, место'), ('Used to be a room', 'была комнатой')):
        title = title.replace(a, b)
    return title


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


class Glass:
    """Прозрачное окно поверх игры, которое показывает готовую картинку и никогда не берёт фокус."""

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

    def show(self, image, x, y):
        if image.size != self.size or (x, y) != self.spot:
            self.win.geometry(f'{image.width}x{image.height}+{x}+{y}')
        self.size, self.spot = image.size, (x, y)
        if not self.shown:
            self.win.deiconify()
            self.win.update_idletasks()
            self.secret = bool(user32.SetWindowDisplayAffinity(self.hwnd, 0x11))  # на снимках окна не видно
            self.shown = True
        look.blit(self.hwnd, image, x, y)
        self.raise_()

    def raise_(self):
        user32.SetWindowPos(self.hwnd, -1, 0, 0, 0, 0, 0x0013)

    def hide(self):
        if self.shown:
            self.win.withdraw()
            self.shown = False


class Overlay:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.icons = look.Icons(fetch)
        front = user32.GetForegroundWindow()
        self.board, self.panel = Glass(self.root, False), Glass(self.root, True)
        self.picker = Glass(self.root, True)  # выбор клетки для правки прямо на храме
        if front and user32.GetForegroundWindow() != front:
            focus(front)  # создание окон забирает фокус, сразу возвращаем
        self.plan, self.toast = {}, None
        self.enabled = True         # панель разрешена
        self.forced = False         # открыта клавишей или кнопкой, даже если храма на экране нет
        self.visible_board = False  # храм сейчас на экране
        self.waiting = False
        self.target = None          # клетка под мышью в режиме правки
        self.browser, self.browser_at, self.seen_game = None, 0, None
        self.reference, self.misses = None, 0
        self.hover, self.hits, self.grip, self.drag = None, [], None, None
        self.board_key = self.panel_key = self.picker_key = None
        try:
            self.spot = json.loads((HERE / 'panel.json').read_text())
        except (OSError, ValueError):
            self.spot = [CFG['panel_x'], CFG['panel_y']]
        w = self.panel.win
        w.bind('<Motion>', self.on_move)
        w.bind('<Leave>', lambda e: self.set_hover(None))
        w.bind('<Button-1>', self.on_down)
        w.bind('<B1-Motion>', self.on_drag)
        w.bind('<ButtonRelease-1>', self.on_up)
        w = self.picker.win
        w.bind('<Motion>', lambda e: self.set_target(self.nearest(e)))
        w.bind('<Leave>', lambda e: self.set_target(None))
        w.bind('<ButtonRelease-1>', lambda e: self.nearest(e) and ui.put(('key', 'edit:' + self.nearest(e)['act'])))
        self.root.after(50, self.pump)
        self.root.after(400, self.watch)

    # ---------- мышь ----------
    def hit(self, e):
        return next((c for (x0, y0, x1, y1), c in self.hits if x0 <= e.x <= x1 and y0 <= e.y <= y1), None)

    def set_hover(self, command):
        if command != self.hover:
            self.hover = command
            self.panel.win.configure(cursor='hand2' if command else '')
            self.draw()

    def on_move(self, e):
        self.set_hover(self.hit(e))

    def on_down(self, e):
        g = self.grip
        if not self.hit(e) and g and g[0] <= e.x <= g[2] and g[1] <= e.y <= g[3]:
            self.drag = (e.x, e.y)

    def on_drag(self, e):
        h = in_front()
        if self.drag and h:
            x, y, *_ = game_rect(h)
            self.spot = [e.x_root - self.drag[0] - x, e.y_root - self.drag[1] - y]
            self.draw()

    def on_up(self, e):
        if self.drag:
            self.drag = None
            (HERE / 'panel.json').write_text(json.dumps(self.spot))
        elif self.hit(e):
            ui.put(('key', self.hit(e)))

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
            {'key': self.key, 'toast': self.say, 'report': self.report, 'quit': self.root.quit}[kind](*data)
        if self.toast and time.time() > self.toast[2]:
            self.toast, dirty = None, True
        if dirty:
            self.draw()
        self.root.after(30, self.pump)

    def say(self, message, level='info', seconds=8):
        self.toast = (message, level, time.time() + seconds) if message else None

    def key(self, name):
        if name == 'overlay':
            if self.panel.shown:
                self.enabled = self.forced = False
            else:
                self.enabled = self.forced = True
            return
        if not clients:
            self.enabled = self.forced = True
            self.waiting = name == 'scan'  # снимем сами, как только расчёт запустится
            return self.say('Запускаюсь, пара секунд…', 'info', 30)
        if name == 'scan':
            self.enabled, self.forced = True, False
            glass = (self.board, self.panel, self.picker)
            if not all(getattr(g, 'secret', True) for g in glass):
                for g in glass:
                    g.hide()
                self.root.update()
                time.sleep(0.08)
            error = take_shot()
            self.visible_board, self.reference = True, None
            if error:
                return self.say(error, 'error')
            self.say(READING, 'info', 45)
        send(name)

    def report(self, data):
        self.plan = data
        if self.waiting:
            self.waiting = False
            return self.key('scan')
        if data.get('done'):
            message = data.get('message', '')
            self.say(message, data.get('level', 'info'))
            self.remember()

    # ---------- открыт ли храм: сравниваем кусочек экрана со снимком ----------
    def remember(self):
        self.reference, self.misses = None, 0
        g, rect = self.plan.get('geometry'), shot['rect']
        if not g or not rect:
            return
        w, h = rect[2] - rect[0], rect[3] - rect[1]
        r = g['dx'] * w * 0.55
        for u, v in ((5, 3), (-5, 13), (0, 8)):  # Атзири, вход, центр
            x, y = (g['x'] + u * g['dx']) * w, (g['y'] + v * g['dy']) * w
            if r < x < w - r and r < y < h - r:
                box = tuple(int(k) for k in (x - r, y - r, x + r, y + r))
                self.reference = (box, small(shot['image'].crop(box)))
                return

    def watch(self):
        try:
            h = in_front()
            if h and self.reference and not (self.toast and self.toast[0] == READING):
                box, ref = self.reference
                x, y, *_ = game_rect(h)
                now = small(ImageGrab.grab((x + box[0], y + box[1], x + box[2], y + box[3]), all_screens=True))
                self.misses = 0 if similar(now, ref) > 0.6 else self.misses + 1
                self.visible_board = self.misses < 2
            self.draw()
            self.guard()
        except (OSError, win32gui.error):
            pass
        self.root.after(350, self.watch)

    def guard(self):
        """Фоновый расчёт держим живым; игру закрыли, и программа закрывается за ней."""
        now = time.time()
        if self.browser and self.browser.poll() is not None and now - self.browser_at > 10:
            self.browser, self.browser_at = open_site(), now
        if win32gui.FindWindow(None, CFG['game_title']):
            self.seen_game = now
        elif self.seen_game and now - self.seen_game > 120:
            self.root.quit()

    # ---------- рисование ----------
    def draw(self):
        h = in_front()
        rect = game_rect(h) if h else None
        temple = bool(h and self.enabled and self.visible_board)
        self.draw_picker(rect if temple and self.plan.get('pick') else None)
        self.draw_board(rect if temple and not self.plan.get('pick') else None)
        self.draw_panel(rect if temple or (h and ((self.enabled and self.forced) or self.toast)) else None)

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
            p = {**p, 'route': [], 'view': 'plan', 'marks': [{'i': edit['i'], 'ask': True, 'name': 'Что здесь?'}] if edit['key'] == 'board' else []}
        key = json.dumps([p.get('geometry'), p.get('marks'), p.get('route'), p.get('view'), rect])
        if key != self.board_key or not self.board.shown:
            self.board_key = key
            drawn = look.draw_board(p, rect[2] - rect[0], self.icons, shot['image'])
            if not drawn:
                return self.board.hide()
            image, x, y = drawn
            self.board.show(image, rect[0] + x, rect[1] + y)
            self.panel.shown and self.panel.raise_()

    def draw_panel(self, rect):
        if not rect:
            self.hover = None
            return self.panel.hide()
        x = rect[0] + max(0, min(self.spot[0], rect[2] - rect[0] - 150))
        y = rect[1] + max(0, min(self.spot[1], rect[3] - rect[1] - 60))
        p = {k: v for k, v in self.plan.items() if k not in ('geometry', 'route', 'message', 'level', 'done')}
        key = json.dumps([p, self.toast and self.toast[:2], self.hover, self.target, bool(clients), x, y])
        if key == self.panel_key and self.panel.shown:
            return
        self.panel_key = key
        self.panel.show(self.sheet((rect[3] - rect[1]) / 1440), x, y)

    def sheet(self, scale):
        p, s = self.plan, look.Sheet(max(.75, scale), self.icons, self.hover)
        icon = lambda path, size: self.icons.get(path, s.px(size))
        modes = p.get('modes') or {}
        fixing = p.get('edit') or p.get('pick')
        s.head('Правка' if fixing else russian(p.get('title', '')) or 'Храм', icon(modes.get(p.get('mode')), 30), 'overlay')
        if modes and not fixing:
            s.buttons([(label, name, 'on' if p.get('mode') == name else '', icon(modes.get(name), 24)) for name, label in MODES])
        if self.toast:
            s.text(self.toast[0], look.COLORS[self.toast[1]], bold=True)
        elif fixing:
            pass
        elif p.get('loading'):
            s.text('Считаю ход…', look.DIM)
        elif p.get('guided'):
            s.text(f"Забег идёт. Вернёшься, открой храм и нажми {CFG['scan']}.", look.DIM)
        elif not p.get('marks') and not p.get('rows') and not p.get('rewards'):
            s.text(f"Открой консоль храма и нажми {CFG['scan']}.", look.DIM)
        if p.get('edit') or p.get('pick'):
            (self.edit_sheet if p.get('edit') else self.pick_sheet)(s, icon)
            self.hits, self.grip = s.hits, s.grip
            return s.done()
        marks = p.get('marks', [])
        for m in marks[:8]:
            label = m.get('name') or 'Улучшить комнату'
            if m.get('hint'):
                label += ' · ' + russian(m['hint'])
            s.text(label, '#fff3d6', 16, True, icon=self.icons.mark(m, s.px(36), shot['image']), right=m.get('at', ''),
                   number=m.get('n', '▲'), command=f"pick:{m['pick']}" if m.get('pick') is not None else None)
        if len(marks) > 8:
            s.text(f'и ещё {len(marks) - 8}: номера на храме', look.DIM, 14)
        if p.get('optional'):
            s.text('По желанию, нажми чтобы добавить:', look.DIM, 14)
            for m in p['optional']:
                s.text(m['name'], icon=icon(m['icon'], 32), right=m['at'], plus='+', command=f"pick:{m['index']}")
        rows = p.get('rows', [])
        if marks and rows:
            s.line()
        for r in rows:
            s.text(russian(r['text']), look.WARN if r.get('warn') else look.TEXT, 14, icon=icon(r.get('icon'), 30))
        s.line()
        steps = [(russian(p[k]), c, st, None) for k, c, st in (('primary', 'done', 'main'), ('alt', 'alt', '')) if p.get(k)]
        if steps:
            s.buttons(steps)
        if p.get('view'):
            s.buttons([('Этот ход', 'view:plan', 'on' if p['view'] == 'plan' else '', None),
                       ('Что дальше', 'view:goal', 'on' if p['view'] == 'goal' else '', None)])
        s.buttons([(f"Снять храм  {CFG['scan']}", 'scan', 'main', None)] +
                  ([('Отмена', 'undo', '', None)] if p.get('undo') else []) +
                  ([('Исправить', 'fix', '', None)] if p.get('geometry') and not p.get('rewards') and not p.get('guided') else []))
        self.hits, self.grip = s.hits, s.grip
        return s.done()

    def edit_sheet(self, s, icon):
        e = self.plan['edit']
        kind = {'board': 'Клетка', 'hand': 'Карта', 'inventory': 'Медальон'}[e['key']]
        s.picture(f"{kind} {e['at']}: что здесь?", shot['image'], e['spot'])
        names = {f"type:{c['v']}": c['name'] for c in e['choices']}
        path = e['type'] == 'path'
        if path:
            s.text('Куда ведёт дорога? Сверь с картинкой.', look.DIM, 14)
            if e.get('source'):
                v = e['source']['value']
                if e['source']['must'] and not v:
                    s.text('Сначала выбери, откуда эта дорога:', look.WARN, 14)
                s.buttons([('Карта дороги', 'source:original', 'on' if v == 'original' else '', None),
                           ('Была комнатой', 'source:converted', 'on' if v == 'converted' else '', None)])
            s.tiles([(f"mask:{m['v']}", look.path_icon(m['v'], s.px(38)), m['on']) for m in e['masks']])
        elif e['tiers']:
            s.text(names.get('type:' + e['type'], '') + ': какой уровень?', look.TEXT, 15, True)
            s.buttons([(t['label'], f"tier:{t['v']}", 'on' if t['on'] else '', None) for t in e['tiers']])
        s.line()
        s.text(names.get(self.hover) or names.get('type:' + e['type']) or 'Выбери картинку', look.GOLD, 15, True)
        s.tiles([(f"type:{c['v']}", look.path_icon(15, s.px(36)) if c['v'] == 'path' else icon(c['icon'], 38), c['v'] == e['type'])
                 for c in e['choices']])
        s.line()
        extra = ([('Пусто' if e['key'] == 'board' else 'Убрать', 'clear', '', None)] if e['clear'] else []) + \
                ([('Как было', 'keep', '', None)] if e['keep'] else [])
        if extra:
            s.buttons(extra)
        s.buttons(([('Готово', 'save', 'main', None)] if e['save'] else []) +
                  [('Другая клетка', 'back', '', None), ('Отмена', 'cancel', '', None)])

    def pick_sheet(self, s, icon):
        s.text('Нажми на клетку, карту или медальон, который прочитан неверно.', look.TEXT, 15)
        t = self.target
        s.text(russian_slot(t['title']) if t else 'Наведи мышь, чтобы увидеть, как это прочитано', look.GOLD if t else look.DIM, 15, bool(t))
        s.line()
        s.buttons([('Готово, посчитать', 'apply', 'main', None), ('Отмена', 'cancel', '', None)])


READING = 'Читаю храм…'


def small(image):
    return image.convert('L').resize((32, 32))


def similar(a, b):
    a, b = list(a.tobytes()), list(b.tobytes())
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    a, b = [v - ma for v in a], [v - mb for v in b]
    size = (sum(v * v for v in a) * sum(v * v for v in b)) ** .5
    return sum(p * q for p, q in zip(a, b)) / size if size else 0


# ---------- запуск ----------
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
    user32.MessageBoxW(0, 'Не найден Chrome или Edge: в нём идёт расчёт.', 'Храм', 0x30)
    raise SystemExit


def make_job():
    job = win32job.CreateJobObject(None, '')
    info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    info['BasicLimitInformation']['LimitFlags'] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
    return job


JOB = make_job()


def tray():
    """Значок у часов: показать панель или выйти."""
    def message(h, msg, w, l):
        if l == 0x0202:    # левый клик
            ui.put(('key', 'overlay'))
        elif l == 0x0205:  # правый клик
            menu = win32gui.CreatePopupMenu()
            win32gui.AppendMenu(menu, 0, 1, f"Панель  {CFG['overlay']}")
            win32gui.AppendMenu(menu, 0, 3, 'Настройки')
            win32gui.AppendMenu(menu, 0, 2, 'Выход')
            win32gui.SetForegroundWindow(h)
            choice = win32gui.TrackPopupMenu(menu, 0x0100 | 0x0020, *win32gui.GetCursorPos(), 0, h, None)
            win32gui.DestroyMenu(menu)
            if choice == 3:
                subprocess.Popen(['notepad.exe', str(HERE / 'config.json')])
            elif choice:
                ui.put(('key', 'overlay') if choice == 1 else ('quit',))
        return 0
    c = win32gui.WNDCLASS()
    c.lpszClassName, c.lpfnWndProc = 'TempleTray', {0x0401: message}
    win32gui.RegisterClass(c)
    h = win32gui.CreateWindow('TempleTray', 'Храм', 0, 0, 0, 0, 0, 0, 0, 0, None)
    size = 32
    picture = win32gui.LoadImage(0, str(CODE / 'icon.ico'), 1, size, size, 0x10)
    icon = (h, 0, 1 | 2 | 4, 0x0401, picture, 'Храм PoE2')
    win32gui.Shell_NotifyIcon(0, icon)
    win32gui.Shell_NotifyIcon(1, (h, 0, 0x10, 0x0401, picture, 'Храм PoE2',
                                  f"Открой консоль храма в игре и нажми {CFG['scan']}. Выход здесь, правой кнопкой.", 10, 'Храм запущен'))
    atexit.register(lambda: win32gui.Shell_NotifyIcon(2, (h, 0)))
    win32gui.PumpMessages()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def handle_error(self, request, client_address):
        pass  # браузер оборвал загрузку, это не ошибка


def main():
    try:
        server = Server(('127.0.0.1', PORT), Handler)
    except OSError:
        user32.MessageBoxW(0, 'Программа уже запущена: её значок у часов. Если значка нет, порт занят (port в config.json).', 'Храм', 0x30)
        return
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=hotkeys, daemon=True).start()
    app = Overlay()
    app.browser, app.browser_at = open_site(), time.time()
    threading.Thread(target=tray, daemon=True).start()
    app.forced = True
    app.root.mainloop()


if __name__ == '__main__':
    main()
