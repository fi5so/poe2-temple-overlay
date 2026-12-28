"""Внешний вид: рисуем картинками с прозрачностью, поэтому края гладкие и сквозь рамки видно игру."""
import ctypes, io
from ctypes import wintypes
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from lang import tr

user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
GOLD, TEXT, DIM, WARN, ERROR, TEAL, BLUE, GREEN = '#ffd35c', '#efe4cb', '#a2957d', '#ffb454', '#ff7a6b', '#3fe0c0', '#6ccfff', '#8ee06a'
BAN, RED = '#ff8a80', '#e5322d'  # запреты: текст и заливка
COLORS = {'info': TEXT, 'warn': WARN, 'error': ERROR}


@lru_cache(None)
def font(size, bold=False):
    return ImageFont.truetype(r'C:\Windows\Fonts\%s.ttf' % ('seguisb' if bold else 'segoeui'), int(size))


# ---------- окно с попиксельной прозрачностью ----------
class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('w', wintypes.LONG), ('h', wintypes.LONG), ('planes', wintypes.WORD),
                ('bits', wintypes.WORD), ('comp', wintypes.DWORD), ('image', wintypes.DWORD), ('xp', wintypes.LONG),
                ('yp', wintypes.LONG), ('used', wintypes.DWORD), ('important', wintypes.DWORD)]


class BLEND(ctypes.Structure):
    _fields_ = [('op', ctypes.c_byte), ('flags', ctypes.c_byte), ('alpha', ctypes.c_ubyte), ('format', ctypes.c_ubyte)]


for name in ('GetDC', 'CreateCompatibleDC', 'CreateDIBSection', 'SelectObject'):
    getattr(user32 if name == 'GetDC' else gdi32, name).restype = ctypes.c_void_p
gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
gdi32.CreateDIBSection.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, wintypes.DWORD]
gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
gdi32.DeleteObject.argtypes = gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.UpdateLayeredWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


def blit(hwnd, image, x, y):
    """Показать RGBA-картинку в окне hwnd на месте x, y."""
    w, h = image.size
    r, g, b, a = image.convert('RGBA').split()
    out = Image.merge('RGBA', [ImageChops.multiply(c, a) for c in (b, g, r)] + [a])  # Windows ждёт BGRA, умноженный на прозрачность
    head = BITMAPINFOHEADER(40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = ctypes.c_void_p()
    screen = user32.GetDC(None)
    dc = gdi32.CreateCompatibleDC(screen)
    bmp = gdi32.CreateDIBSection(screen, ctypes.byref(head), 0, ctypes.byref(bits), None, 0)
    ctypes.memmove(bits, out.tobytes(), w * h * 4)
    old = gdi32.SelectObject(dc, bmp)
    ok = user32.UpdateLayeredWindow(hwnd, screen, ctypes.byref(wintypes.POINT(x, y)), ctypes.byref(wintypes.SIZE(w, h)), dc,
                                    ctypes.byref(wintypes.POINT(0, 0)), 0, ctypes.byref(BLEND(0, 0, 255, 1)), 2)
    gdi32.SelectObject(dc, old)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(dc)
    user32.ReleaseDC(None, screen)
    return bool(ok)


# ---------- картинки комнат ----------
def path_icon(mask, size):
    """Плитка дороги с выходами NE, SE, SW, NW."""
    s = size * 4
    im = Image.new('RGBA', (s, s))
    d = ImageDraw.Draw(im)
    c, rx, ry = s / 2, s * .46, s * .40
    ends = [(c + rx / 2, c - ry / 2), (c + rx / 2, c + ry / 2), (c - rx / 2, c + ry / 2), (c - rx / 2, c - ry / 2)]
    for width, color in ((.26, '#d8b56a'), (.18, '#5a4523')):
        for bit, (x, y) in enumerate(ends):
            if mask & (1 << bit):
                d.line([(c, c), (x, y)], fill=color, width=int(s * width))
        d.ellipse([c - s * width / 2, c - s * width / 2, c + s * width / 2, c + s * width / 2], fill=color)
    return im.resize((size, size), Image.LANCZOS)


def card_icon(shot, spot, size):
    """Рисунок карты прямо со снимка игры, вырезанный ромбом."""
    w = shot.width
    x, y, full = (v * w for v in spot)
    a, b = full * .36, full * .31
    card = shot.crop(tuple(int(v) for v in (x - a, y - b, x + a, y + b))).convert('RGBA')
    card = card.resize((size, max(1, int(size * b / a))), Image.LANCZOS)
    mw, mh = card.size
    mask = Image.new('L', (mw * 3, mh * 3))
    ImageDraw.Draw(mask).polygon([(mw * 1.5, 0), (mw * 3, mh * 1.5), (mw * 1.5, mh * 3), (0, mh * 1.5)], fill=255)
    card.putalpha(mask.resize((mw, mh), Image.LANCZOS))
    return card


class Icons:
    def __init__(self, fetch):
        self.fetch, self.cache = fetch, {}

    def get(self, path, size):
        if not path:
            return None
        key = (path, int(size))
        if key not in self.cache:
            try:
                im = Image.open(io.BytesIO(self.fetch(path))).convert('RGBA')
                im = im.crop(im.getchannel('A').getbbox() or (0, 0, *im.size))
                z = size / max(im.size)
                im = im.resize((max(1, int(im.width * z)), max(1, int(im.height * z))), Image.LANCZOS)
            except (OSError, ValueError):
                return None
            self.cache[key] = im
        return self.cache[key]

    def mark(self, m, size, shot=None):
        """Значок хода: дорога, комната с сайта или карта со снимка."""
        if m.get('mask'):
            return path_icon(m['mask'], int(size))
        return self.get(m.get('icon'), size) or (card_icon(shot, m['card'], int(size)) if m.get('card') and shot else None)


def paste(im, icon, cx, cy):
    if icon:
        im.alpha_composite(icon, (max(0, int(cx - icon.width / 2)), max(0, int(cy - icon.height / 2))))


# ---------- разметка на храме ----------
def draw_board(plan, width, icons, shot):
    """Возвращает (картинка, x, y) в пикселях окна игры или None."""
    g = plan.get('geometry')
    marks, route = plan.get('marks', []), plan.get('route', [])
    medals, clear = plan.get('medals', []), plan.get('clear') or []
    given = {c['i'] for c in clear}  # новая комната на месте отданной: сначала крест, она появится после пересъёмки
    marks = [m for m in marks if m['i'] not in given]
    rooms, named = plan.get('rooms') or [], plan.get('named') or {}
    if not g or not (marks or route or medals or clear or rooms):
        return None
    gx, gy, dx, dy = (g[k] * width for k in ('x', 'y', 'dx', 'dy'))
    x0, y0 = int(gx - 9.6 * dx), max(0, int(gy - 1.9 * dy))
    W, H, S = int(19.2 * dx), int(20 * dy), 2
    im = Image.new('RGBA', (W * S, H * S))
    d = ImageDraw.Draw(im)
    spot = lambda i: ((gx + (i % 9 - i // 9) * dx - x0) * S, (gy + (i % 9 + i // 9) * dy - y0) * S)
    rhomb = lambda x, y, k: [(x, y - dy * k * S), (x + dx * k * S, y), (x, y + dy * k * S), (x - dx * k * S, y)]

    def outline(points, color, w, dash=0):
        points = points + points[:1]
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            n = dash or 1
            for q in range(n):
                t0, t1 = q / n, (q + (.55 if dash else 1)) / n
                d.line([(ax + (bx - ax) * t0, ay + (by - ay) * t0), (ax + (bx - ax) * t1, ay + (by - ay) * t1)], fill=color, width=w)
        if not dash:
            for px, py in points:
                d.ellipse([px - w / 2, py - w / 2, px + w / 2, py + w / 2], fill=color)

    def label(x, y, title, color):
        f = font(dx * .25 * S, True)
        b = d.textbbox((x, y), title, font=f, anchor='mm')
        d.rounded_rectangle([b[0] - 12, b[1] - 6, b[2] + 12, b[3] + 8], 12, fill=(21, 16, 10, 235), outline=color, width=2)
        d.text((x, y), title, font=f, fill='#fff3d6', anchor='mm')

    for i, filled in route:
        x, y = spot(i)
        d.polygon(rhomb(x, y, .8), fill=(63, 224, 192, 26 if filled else 48))
        outline(rhomb(x, y, .8), TEAL, 3 if filled else 5, 0 if filled else 7)

    future = plan.get('view') == 'goal'
    glow = Image.new('RGBA', im.size)
    if not future:
        gd = ImageDraw.Draw(glow)
        for m in marks:
            gd.polygon(rhomb(*spot(m['i']), 1.0), fill=(142, 224, 106, 120) if m.get('up') else (255, 200, 70, 120))
        im = Image.alpha_composite(glow.filter(ImageFilter.GaussianBlur(dx * .22)), im)
        d = ImageDraw.Draw(im)
    for m in marks:
        x, y = spot(m['i'])
        near = not future or m.get('n', 99) <= 6
        color = GREEN if m.get('up') else GOLD if near else '#a98d4a'
        if not m.get('up'):
            d.polygon(rhomb(x, y, .88), fill=(24, 18, 9, 0 if m.get('ask') else 215 if not future else 175))
        outline(rhomb(x, y, .88), color, 7 if not future else 5 if near else 3)
        if not m.get('up'):
            paste(im, icons.mark(m, dx * (1.15 if m.get('mask') else 1.0 if not future else .8) * S, shot), x, y)
    for m in marks:  # номера и подписи поверх всех рамок
        x, y = spot(m['i'])
        near = not future or m.get('n', 99) <= 6
        color = GREEN if m.get('up') else GOLD if near else '#c8ac68'
        r = dx * (.29 if not future else .2) * S
        x, ny = x - dx * .5 * S, y - dy * .5 * S  # на левой верхней грани, чтобы не спорить с подписью соседа
        d.ellipse([x - r, ny - r, x + r, ny + r], fill=color, outline='#15100a', width=4)
        if m.get('up'):
            d.polygon([(x, ny - r * .5), (x + r * .5, ny + r * .35), (x - r * .5, ny + r * .35)], fill='#15100a')
        else:
            d.text((x, ny), '?' if m.get('ask') else str(m['n']), font=font(r * 1.35, True), fill='#1b1305', anchor='mm')
        title = m.get('name') or (tr('Улучшить') if m.get('up') else '')
        x = spot(m['i'])[0]
        if title and not future and not m.get('mask'):
            label(x, y + dy * .98 * S, title, color)
    for m in clear:  # крест на комнате, которую отдаём карте Sacrifice Room
        x, y = spot(m['i'])
        outline(rhomb(x, y, .88), '#e0573f', 7)
        label(x, y + dy * .98 * S, tr('Отдай'), '#e0573f')
        for sign in (1, -1):
            d.line([x - dx * .42 * S, y - dy * .42 * S * sign, x + dx * .42 * S, y + dy * .42 * S * sign], fill='#e0573f', width=9)
    placed = {m['i']: m for m in marks}
    if rooms:  # номер клетки, как в подсказках: внизу внутри ромба, где нет других меток
        for i in sorted({*rooms, *placed}):
            x, y = spot(i)
            y += dy * .5 * S
            at = 'ABCDEFGHI'[i % 9] + str(i // 9 + 1)
            told = at in named
            f = font(dx * (.27 if told else .21) * S, True)
            b = d.textbbox((x, y), at, font=f, anchor='mm')
            edge = (GOLD, WARN, GREEN, RED)[named[at]] if told else None
            d.rounded_rectangle([b[0] - 9, b[1] - 6, b[2] + 9, b[3] + 6], 9, fill=edge or (21, 16, 10, 205))
            d.text((x, y), at, font=f, fill='#ffffff' if edge == RED else '#1b1305' if told else '#e6d9b8', anchor='mm')
    for m in medals:  # медальон на клетку: значок на правой верхней грани, номер хода остаётся слева
        mark, lock = placed.get(m['i']), m['kind'] == 'lock'
        if mark and mark.get('up') and not lock:
            continue  # эта клетка уже отмечена стрелкой
        x, y = spot(m['i'])
        color, r = BLUE if lock else GREEN, dx * .33 * S
        if not mark:  # комната уже стоит: обводим её саму
            outline(rhomb(x, y, .88), color, 7)
            label(x, y + dy * .98 * S, tr('Защитить' if lock else 'Улучшить'), color)
        medal(d, x + dx * .5 * S, y - dy * .5 * S, r, lock, color)
    return im.resize((W, H), Image.LANCZOS), x0, y0


def medal(d, x, y, r, lock, color):
    """Кружок с замком или стрелкой вверх."""
    dark = '#10202b' if lock else '#14230c'
    d.ellipse([x - r, y - r, x + r, y + r], fill=color, outline='#15100a', width=4)
    if lock:
        d.arc([x - r * .33, y - r * .66, x + r * .33, y + r * .1], 180, 360, fill=dark, width=int(r * .17))
        for side in (-1, 1):
            d.line([x + side * r * .25, y - r * .32, x + side * r * .25, y], fill=dark, width=int(r * .17))
        d.rounded_rectangle([x - r * .48, y - r * .08, x + r * .48, y + r * .6], r * .12, fill=dark)
        d.ellipse([x - r * .11, y + r * .12, x + r * .11, y + r * .34], fill=color)
    else:
        d.polygon([(x, y - r * .62), (x + r * .55, y), (x - r * .55, y)], fill=dark)
        d.rectangle([x - r * .2, y - r * .05, x + r * .2, y + r * .55], fill=dark)


def gems(count, note, full, k, free=False):
    """Плашка счётчика: красный кристалл, число и пояснение, если оно нужно."""
    px, big, small = lambda v: int(v * k), font(int(19 * k), True), font(int(15 * k))
    wide, more = big.getlength(count), small.getlength(note) + px(10) if note else 0
    im = Image.new('RGBA', (int(px(40) + wide + more + px(12)), px(34)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, im.width - 1, im.height - 1), px(8), (16, 13, 10, 225), GOLD if free else WARN if full else '#6b5836', px(2) if free else 1)
    x, y, r = px(21), im.height / 2, px(10)
    d.polygon([(x, y - r), (x + r * .7, y), (x, y + r), (x - r * .7, y)], '#d3222a', '#ff9a8a')
    d.text((px(37), y), count, WARN if full else TEXT, big, 'lm')
    if note:
        d.text((px(47) + wide, y), note, WARN if full else DIM, small, 'lm')
    return im


def draw_targets(targets, w, h):
    """Правка: рамки на всём, что можно нажать. Заливка почти невидимая, но мышь её чувствует."""
    im = Image.new('RGBA', (w * 2, h * 2))
    d = ImageDraw.Draw(im)
    tiles = [[v * w * 2 for v in t['spot']] for t in targets if t['key'] == 'board']
    if tiles:  # зазоры между клетками тоже ловят мышь, чтобы клик не ушёл в игру
        xs, ys, r = [t[0] for t in tiles], [t[1] for t in tiles], tiles[0][2] / 2
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        d.polygon([(cx, min(ys) - r), (max(xs) + r, cy), (cx, max(ys) + r), (min(xs) - r, cy)], fill=(0, 0, 0, 3))
    for t in targets:
        x, y, size = (v * w * 2 for v in t['spot'])
        if t['key'] == 'board':
            a, b = size * .5 * .9, size * .5 * .9 * 6 / 7
            shape = [(x, y - b), (x + a, y), (x, y + b), (x - a, y)]
        else:
            a = size * .46
            shape = [(x - a, y - a), (x + a, y - a), (x + a, y + a), (x - a, y + a)]
        color = (255, 122, 107, 255) if t.get('check') else (255, 211, 92, 90) if t.get('empty') else (255, 211, 92, 255)
        d.polygon(shape, fill=(255, 211, 92, 12))
        d.line(shape + shape[:1], fill=color, width=3 if t.get('empty') else 5, joint='curve')
    return im.resize((w, h), Image.BILINEAR)


# ---------- панель ----------
class Sheet:
    """Рисует панель сверху вниз и запоминает, где какие кнопки."""

    def __init__(self, scale, icons, hover, width=400):
        self.k, self.icons, self.hover = scale, icons, hover
        self.w = int(width * scale)
        self.pad = int(12 * scale)
        self.im = Image.new('RGBA', (self.w, int(1300 * scale)))
        self.d = ImageDraw.Draw(self.im)
        self.y = int(10 * scale)
        self.hits = []

    def px(self, v):
        return int(v * self.k)

    def wrap(self, text, f, width):
        lines, line = [], ''
        for word in text.split(' '):
            probe = (line + ' ' + word).strip()
            if line and self.d.textlength(probe, font=f) > width:
                lines.append(line)
                line = word
            else:
                line = probe
        return lines + [line]

    def text(self, text, color=TEXT, size=15, bold=False, icon=None, right='', number=None, command=None, plus=None, under='', ban=False):
        k, f = self.px, font(self.px(size), bold)
        x, box = self.pad + k(4), k(38) if (icon or number is not None or plus is not None) else 0
        if number is not None or plus is not None:
            x += k(26)
        if icon:
            x += k(44)
        lines = self.wrap(text, f, self.w - self.pad - x - (k(44) if right else k(4)))
        step = k(size * 1.4)
        low = self.wrap(under, font(k(13)), self.w - self.pad - x - k(4)) if under else []
        h = max(box, step * len(lines) + k(18) * len(low) + k(4))
        top, mid = self.y, self.y + h / 2
        if ban:  # запрет: красная подложка и полоса слева
            self.d.rounded_rectangle([self.pad - k(4), top, self.w - self.pad, top + h], k(4), fill=(150, 24, 20, 110))
            self.d.rectangle([self.pad - k(4), top, self.pad, top + h], fill=RED)
        if command:
            hot = self.hover == command
            self.d.rounded_rectangle([self.pad, top, self.w - self.pad, top + h], k(6), fill=(90, 70, 30, 150) if hot else (60, 48, 26, 90))
            self.hits.append(((self.pad, top, self.w - self.pad, top + h), command))
        if number is not None or plus is not None:
            cx, r = self.pad + k(15), k(11)
            done = number == '✓'  # такой буквы в шрифте нет, рисуем сами
            self.d.ellipse([cx - r, mid - r, cx + r, mid + r], fill=GREEN if done else GOLD if plus is None else None, outline=GREEN if done else GOLD, width=k(1.5))
            if done:
                self.d.line([cx - r * .45, mid + r * .05, cx - r * .1, mid + r * .4, cx + r * .5, mid - r * .35], fill='#14230c', width=k(2.5), joint='curve')
            self.d.text((cx, mid), '' if done else str(number) if plus is None else plus, font=font(k(14), True), fill='#1b1305' if plus is None else GOLD, anchor='mm')
        if icon:
            paste(self.im, icon, x - k(24), mid)
        for n, line in enumerate(lines):
            self.d.text((x, mid - k(9) * len(low) + (n - (len(lines) - 1) / 2) * step), line, font=f, fill=color, anchor='lm')
        for n, line in enumerate(low):
            self.d.text((x, mid + step * len(lines) / 2 + k(9) * (2 * n + 1 - len(low))), line, font=font(k(13)), fill=DIM, anchor='lm')
        if right:
            self.d.text((self.w - self.pad - k(8), mid), right, font=font(k(14), True), fill=DIM, anchor='rm')
        self.y += h + k(3)

    def progress(self, label, done, after, total):
        """Полоска: сколько уже стоит, светлее то, что добавит этот ход."""
        k, x0, x1 = self.px, self.pad + self.px(4), self.w - self.pad - self.px(4)
        self.d.text((x0, self.y + k(9)), label, font=font(k(14)), fill=TEXT, anchor='lm')
        self.d.text((x1, self.y + k(9)), f'{done} / {total}' + (f'  +{after - done}' if after > done else ''), font=font(k(15), True), fill=GOLD, anchor='rm')
        top, h = self.y + k(21), k(7)
        for part, color in ((1, '#3a2f1a'), (after / total, '#7d6a35'), (done / total, GOLD)):
            if part > 0:
                self.d.rounded_rectangle([x0, top, x0 + max(h, (x1 - x0) * min(1, part)), top + h], h // 2, fill=color)
        self.y += k(36)

    def buttons(self, items, h=34):
        """items: (подпись, команда, стиль, значок); стиль: '', 'on', 'main'."""
        k = self.px
        f = [font(k(15), style != '') for _, _, style, _ in items]
        need = [self.d.textlength(t, font=ff) + k(20) + (k(28) if icon else 0) for (t, _, _, icon), ff in zip(items, f)]
        gap = k(5)
        extra = (self.w - 2 * self.pad - gap * (len(items) - 1) - sum(need)) / len(items)
        x = self.pad
        for (label, command, style, icon), n, ff in zip(items, need, f):
            w, hot = n + extra, self.hover == command
            fill = {'': '#2b2214', 'on': '#5a4518', 'main': '#d9a93a'}[style]
            if hot:
                fill = {'': '#41331c', 'on': '#6b531f', 'main': '#f0c254'}[style]
            self.d.rounded_rectangle([x, self.y, x + w, self.y + k(h)], k(7), fill=fill,
                                     outline=GOLD if style == 'on' else '#57462a' if not style else None, width=max(1, k(1.2)))
            tw = n - k(20)
            tx, mid = x + (w - tw) / 2, self.y + k(h) / 2
            if icon:
                paste(self.im, icon, tx + k(12), mid)
                tx += k(28)
            self.d.text((tx, mid), label, font=ff, fill='#1b1305' if style == 'main' else '#fff3d6' if style else TEXT, anchor='lm')
            self.hits.append(((x, self.y, x + w, self.y + k(h)), command))
            x += w + gap
        self.y += k(h) + k(5)

    def row(self, title, value, command, on=False, bad=False, clear=None, dim=False):
        """Строка настройки: название слева, значение кнопкой справа, крестик убирает значение."""
        k, h = self.px, self.px(32)
        top, mid, right = self.y, self.y + h / 2, self.w - self.pad
        if self.hover in (command, clear) and self.hover:
            self.d.rounded_rectangle([self.pad, top, right, top + h], k(6), fill=(90, 70, 30, 90))
        self.d.text((self.pad + k(6), mid), title, font=font(k(15)), fill=TEXT, anchor='lm')
        self.hits.append(((self.pad, top, right, top + h), command))
        f = font(k(14), True)
        edge = right - k(30 if clear else 5)
        w = max(k(64), self.d.textlength(value, font=f) + k(20))
        self.d.rounded_rectangle([edge - w, top + k(3), edge, top + h - k(3)], k(6), fill='#5a4518' if on else '#2b2214',
                                 outline=ERROR if bad else GOLD if on else '#57462a', width=max(1, k(1.2)))
        self.d.text((edge - w / 2, mid), value, font=f, fill=ERROR if bad else DIM if dim and not on else '#fff3d6', anchor='mm')
        if clear:
            cx, r = right - k(14), k(4)
            for sign in (1, -1):
                self.d.line([cx - r, mid - r * sign, cx + r, mid + r * sign], fill='#ffffff' if self.hover == clear else DIM, width=k(2))
            self.hits.append(((right - k(28), top, right, top + h), clear))
        self.y += h + k(3)

    def check(self, title, command, on):
        """Галочка с подписью."""
        k, h = self.px, self.px(30)
        x, mid, r = self.pad + k(6), self.y + h / 2, k(9)
        if self.hover == command:
            self.d.rounded_rectangle([self.pad, self.y, self.w - self.pad, self.y + h], k(6), fill=(90, 70, 30, 90))
        self.d.rounded_rectangle([x, mid - r, x + 2 * r, mid + r], k(4), fill=GOLD if on else '#2b2214', outline=GOLD if on else '#8a6d33', width=max(1, k(1.5)))
        if on:
            self.d.line([x + r * .45, mid, x + r * .85, mid + r * .45, x + r * 1.55, mid - r * .5], fill='#1b1305', width=k(2.6), joint='curve')
        self.d.text((x + 2 * r + k(10), mid), title, font=font(k(15)), fill=TEXT, anchor='lm')
        self.hits.append(((self.pad, self.y, self.w - self.pad, self.y + h), command))
        self.y += h + k(2)

    def tiles(self, items, columns=8):
        """Сетка картинок-кнопок: (команда, картинка, выбрана)."""
        k, gap = self.px, self.px(4)
        size = (self.w - 2 * self.pad - gap * (columns - 1)) / columns
        for n, (command, icon, on) in enumerate(items):
            x, y = self.pad + n % columns * (size + gap), self.y + n // columns * (size + gap)
            hot = self.hover == command
            self.d.rounded_rectangle([x, y, x + size, y + size], k(6), fill='#5a4518' if on else '#41331c' if hot else '#241c11',
                                     outline=GOLD if on or hot else '#4a3c22', width=max(1, k(1.2)))
            paste(self.im, icon, x + size / 2, y + size / 2)
            self.hits.append(((x, y, x + size, y + size), command))
        self.y += int(-(-len(items) // columns) * (size + gap)) + k(3)

    def picture(self, title, shot, spot):
        """Кусочек снимка, о котором идёт речь, и вопрос рядом."""
        k, side = self.px, self.px(96)
        if shot and spot:
            x, y, r = spot[0] * shot.width, spot[1] * shot.width, spot[2] * shot.width / 2
            self.im.paste(shot.crop(tuple(int(v) for v in (x - r, y - r, x + r, y + r))).resize((side, side), Image.LANCZOS), (self.pad, self.y))
            self.d.rectangle([self.pad, self.y, self.pad + side, self.y + side], outline='#8a6d33', width=k(1.5))
        f = font(k(17), True)
        lines = self.wrap(title, f, self.w - side - 3 * self.pad)
        for n, line in enumerate(lines):
            self.d.text((self.pad * 2 + side, self.y + side / 2 + (n - (len(lines) - 1) / 2) * k(24)), line, font=f, fill='#fff3d6', anchor='lm')
        self.y += side + k(8)

    def head(self, title, icon, close):
        k = self.px
        x = self.pad + k(4)
        if icon:
            paste(self.im, icon, x + k(14), self.y + k(17))
            x += k(36)
        self.d.text((x, self.y + k(17)), title, font=font(k(20), True), fill=GOLD, anchor='lm')
        cx, cy, r = self.w - self.pad - k(12), self.y + k(17), k(5)
        color = '#ffffff' if self.hover == close else DIM
        self.d.line([cx - r, cy - r, cx + r, cy + r], fill=color, width=k(2))
        self.d.line([cx - r, cy + r, cx + r, cy - r], fill=color, width=k(2))
        self.hits.append(((cx - k(14), cy - k(14), cx + k(14), cy + k(14)), close))
        self.grip = (0, 0, cx - k(16), self.y + k(34))
        self.y += k(40)

    def line(self):
        self.d.line([self.pad, self.y + self.px(2), self.w - self.pad, self.y + self.px(2)], fill='#4a3c22', width=1)
        self.y += self.px(8)

    def done(self):
        h = self.y + self.px(7)
        back = Image.new('RGBA', (self.w * 2, h * 2))
        ImageDraw.Draw(back).rounded_rectangle([2, 2, self.w * 2 - 3, h * 2 - 3], self.px(24), fill=(20, 15, 9, 240), outline='#8a6d33', width=4)
        back = back.resize((self.w, h), Image.LANCZOS)
        back.alpha_composite(self.im.crop((0, 0, self.w, h)))
        return back
