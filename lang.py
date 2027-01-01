"""Тексты на двух языках. Свои пишем по-русски, сайт отдаёт английские: переводим и то и другое на выбранный."""
import ctypes
import re

language = 'ru'

SITE = {
    'Rerolled in game': 'Карты перекрутил', 'Skip reroll': 'Не перекручивать', 'Solve turn': 'Посчитать ход',
    'Solve rush': 'Посчитать ран', 'Solve now': 'Посчитать', 'Update your temple': 'Забег', 'After Atziri': 'Забег',
    'The Architect': 'Забег', 'Atziri': 'Забег', 'Match your temple': 'Новый храм', 'Future route': 'Что дальше', 'Boss route': 'Дорога к боссу',
    'Rewards': 'Награды Архитектора', 'Keep building on your chain': 'Продолжай цепочку',
    'Eight mods active': 'на храме уже восемь модов', 'Save space for the boss route': 'место нужнее для дороги к боссу',
    'Waystone mods off': 'моды карт на храм выключены', 'Spare copy': 'лишняя копия', 'Keep space for Smithies': 'место нужнее для кузниц',
    'No help reaching the boss': 'до босса дойти не поможет', 'Doesn’t close a gap': 'разрыв на пути не закроет', 'No use for your Smithies': 'кузницам не пригодится', 'Not needed in your layout': 'в схеме не нужен', 'No good spot for it': 'некуда ставить', 'Makes room for a better one': 'место нужнее для лучшего',
    'Eight modifiers active': 'на храме уже восемь модов', 'No help in Rush': 'в забеге к Атзири не поможет', 'No reward to reroll': 'нечего перекручивать', 'No Architect fight planned': 'боя с Архитектором не будет', 'Save a slot for room cards': 'место нужнее для комнат',
    'One per Architect': 'на Архитектора хватит одного', 'Duplicate room': 'такая комната уже есть', 'Keep two rerolls': 'хватит двух',
    'Make room for a reroll': 'место нужнее для Puhuarte', 'Keep one for the boss route': 'на дорогу к боссу хватит одного',
    'Use Uromoti first': 'сначала Uromoti', 'Enter replacement cards': 'Новые карты', 'Current layout': 'Храм сейчас',
    'Mark the Architect or Royal Access': 'Не вижу Архитектора', 'Route blocked · Check the layout': 'Дорога перекрыта',
    'Matches my temple': 'Всё совпадает', 'Nothing changed': 'Ничего не изменилось', 'Skipped the fight': 'Босса пропустил',
    'Atziri defeated': 'Атзири убита', 'Architect defeated': 'Архитектор убит', 'Edit layout': 'Исправить храм',
    'Place Architect': 'Отметить Архитектора', 'Lock layout': 'Готово', 'Back to this turn': 'Назад к ходу', 'Show this turn': 'Назад к ходу',
    'Reconnect the chain': 'Соедини цепочку: часть комнат отрезана от входа', 'Keep the Architect alive': 'Архитектора не убивай',
    'Extend the Smithy chain': 'Продолжай цепочку кузниц', 'Leave lost Paths empty': 'Клетки пропавших дорог оставь пустыми',
    'Route around the blockage': 'Обойди преграду', 'Wait for a Sacrificial Chamber': 'Жди карту Sacrificial Chamber',
    'Reach the Architect from E4': 'Веди дорогу к Архитектору от E4', 'Build along the edges': 'Строй вдоль краёв',
    'Skip Atziri': 'Атзири пропусти: из-за неё пропадут лишние комнаты',
    'Mark the Architect from your Temple Console.': 'Не вижу Архитектора: сними храм ещё раз',
    'Route blocked. Tap Edit to check your layout against the game.': 'Дорога перекрыта: проверь, верно ли прочитан храм',
    'No single card closes this gap. Build around it.': 'Одной картой этот разрыв не закрыть, строй в обход',
    'Connect Royal Access at E1.': 'Подключи Royal Access на E1',
}
SITE_RULES = [
    (r'^(?:Plan turn|Turn) (\d+)$', r'Ход \1'),
    (r'^Upgrade (.+?) (I+V?) → (I+V?) (\w\d) with (\w+)$', r'Улучши \1 до \3 на \4 (медальон \5)'),
    (r'^Protect · (\w+) (\w\d)$', r'Защити комнату на \2 (медальон \1)'),
    (r'^Reroll (\d+) cards? · (\w+)$', r'Перекрути остальные карты: \1 (медальон \2)'),
    (r'^Leave the central vault closed (.+)$', r'Не открывай центральный сундук: \1'),
    (r'^Don’t enter the Alchemy Lab III, the doors lock: (.+)$', r'Не заходи в Alchemy Lab III, двери запрутся: \1'),
    (r'^Don’t use the (.+?) ((?:\w\d(?: · )?)+)$', r'Не трогай \1: \2'),
    (r'^Build toward (\w\d)$', r'Веди цепочку к \1'),
    (r'^Move the Architect$', 'Архитектор мешает цепочке: убей его, чтобы он переехал'),
    (r'^Skip this hand.*$', 'Эту руку пропусти: зажми Ctrl и жми Run Temple'),
    (r'^No changes needed\.$', 'Менять ничего не нужно'),
    (r'^Spymaster at risk · (.+)$', r'Spymaster может пропасть: \1'),
    (r'^Complete the ritual at (\w\d)\. Enter at (\w\d) and defeat Atziri\..*', r'Пройди ритуал на \1, войди через \2 и убей Атзири. Её медальоном открой хранилище.'),
    (r'^E1 connected\. Royal Access at (\w\d) is next\.$', r'E1 подключена. Дальше Royal Access на \1'),
    (r'^Connect the Architect at (\w\d) in a level 75\+ temple\.$', r'Веди дорогу к Архитектору на \1 (храм 75+)'),
    (r'^Defeat the Architect at (\w\d)\.\s*Open the console and choose Royal Access\.$', r'Убей Архитектора на \1 и возьми в наградах Royal Access'),
    (r'^Don’t open the temple yet\..*$', 'Не запускай храм: сначала подключи дверь Атзири на E1'),
]
# Змейка, схема и запертые двери боссов
SITE_RULES += [
    (r'^Build your Snake · (\d+) of (\d+)$', r'Строй змейку: готово \1 из \2'),
    (r'^(?:Snake|Layout) complete$', 'Змейка готова: добавляй комнаты сбоку, они берут потери на себя'),
    (r'^(Atziri|Architect) · Door locked$', lambda m: WHO[m[1]] + ': дверь заперта'),
    (r'^The Architect’s door is locked · (\w\d)$', r'Дверь Архитектора на \1 заперта: пройди больше комнат перед ним'),
    (r'^Connect (a room|more rooms) to open the Architect’s door\..*$', lambda m: f'Дверь Архитектора откроется, если подключить {ROOMS[m[1]]}. В этом забеге он заперт'),
    (r'^Connect (a room|more rooms) before you open the temple\..*$', lambda m: f'Не запускай храм: сначала подключи {ROOMS[m[1]]}, иначе Royal Access будет заперт и может пропасть'),
    (r'^E1 connected\. Place (a room|more rooms) before you connect Royal Access at (\w\d)\..*$', lambda m: f'E1 подключена. Поставь {ROOMS[m[1]]}, потом подключай Royal Access на {m[2]}'),
    (r'^Don’t connect Royal Access at (\w\d) until you can reach E1 and have (a room|more rooms)\.(.*)$', lambda m: f'Не подключай Royal Access на {m[1]}, пока нет дороги к E1 и нужно ещё подключить {ROOMS[m[2]]}{REACH.get(m[3].strip(), "")}'),
]
# Остальные подсказки решателя. Куски бывают и без пробела между ними, поэтому \s*
SITE_RULES += [
    (r'^Loot this run: (.+)$', lambda m: 'Забери в этом забеге: ' + loot(m[1])),
    (r'^Behind the Architect: (.+)$', lambda m: 'За Архитектором, без его убийства не пройти: ' + loot(m[1])),
    (r'^(Atziri|Architect) · Detour needed$', lambda m: WHO[m[1]] + ': нужен обход'),
    (r'^(Atziri|Architect) · Route open$', lambda m: WHO[m[1]] + ': дорога открыта'),
    (r'^(Atziri|Architect) · (\d+) gaps?$', lambda m: f'{WHO[m[1]]}: осталось клеток {m[2]}'),
    (r'^Leave (\w\d) open if it clears$', r'Если \1 освободится, оставь её пустой'),
    (r'^Save Uromoti for (\w\d) to (\w\d)$', r'Прибереги Uromoti для дороги от \1 до \2'),
    (r'^Reach (\w\d)$', r'Дотяни цепочку до \1'),
    (r'^Finish the chain to (\w\d)$', r'Доведи цепочку до \1'),
    (r'^(\d+) Paths block the Snake.*$', r'Дороги мешают цепочке: \1. Убийство босса может их убрать, но заодно и комнаты'),
    (r'^Paths block the Snake at ((?:\w\d(?: · )?)+).*$', r'Дороги мешают цепочке: \1. Убийство босса может их убрать, но заодно и комнаты'),
    (r'^(\d+) Paths crowd your temple.*$', r'В храме слишком много дорог: \1. Убийство босса может их убрать, но заодно и комнаты'),
    (r'^Run for space.*$', 'Ставить некуда: пройди храм, после закрытия место появится'),
    (r'^Keep your farm.*$', 'Боссов пропусти, пройди храм как обычно'),
    (r'^Boss route blocked.*$', 'Дорога к боссу перекрыта: проверь, верно ли прочитан храм'),
    (r'^Skip the Architect · (\w\d)$', r'Архитектора на \1 пропусти: из-за него пропадут лишние комнаты'),
    (r'^Fight the Architect · (\w\d)$', r'Убей Архитектора на \1: он даст новые награды'),
    (r'^Don’t connect Royal Access at (\w\d) until you can reach E1\.(.*)$', lambda m: f'Не подключай Royal Access на {m[1]}, пока нет дороги к E1{REACH.get(m[2].strip(), "")}'),
    (r'^Connect the Architect at (\w\d) in a level 75\+ temple\.\s*Reach the Architect this turn\.$', r'Веди дорогу к Архитектору на \1 (храм 75+), этим ходом дойдёшь'),
    (r'^E1 connected\. Royal Access at (\w\d) is next\.\s*Reach Atziri this turn\.$', r'E1 подключена. Дальше Royal Access на \1, этим ходом дойдёшь'),
    (r'^Connect Royal Access at E1\.\s*Reach Atziri this turn\.$', 'Подключи Royal Access на E1, этим ходом дойдёшь'),
    (r'^No single card closes this gap\. Build around it\.\s*Reach .*$', 'Одной картой этот разрыв не закрыть, строй в обход'),
    (r'^Complete the ritual at (\w\d)\. Defeat Atziri\..*$', r'Пройди ритуал на \1 и убей Атзири. Её медальоном открой хранилище.'),
    (r'^Reach (?:Atziri|the Architect) this turn\.$', 'Этим ходом дойдёшь'),
    (r'^Zantipi\s*Random Waystone mod.*$', 'Можно нажать Zantipi: случайный мод на храм'),
    (r'^Use Zantipi( ×\d+)?\s*(\d) → (\d)$', lambda m: f'Нажми Zantipi{m[1] or ""}: модов станет {m[3]}'),
    (r'^Estazunti · Architect\s*Use before opening the temple\s*(\w\d)$', r'Нажми Estazunti на Архитектора \1 до запуска храма'),
    (r'^Hayoxi · (.+?)\s*Reroll before opening the temple\s*(\w\d)$', r'Нажми Hayoxi на \1 \2 до запуска храма'),
    (r'^Remove (.+?)\s*6/6 · .*$', r'Медальонов 6 из 6: выкинь \1'),
    (r'^Build your Snake · (\d+) rooms?$', r'Строй змейку: в ней уже комнат \1'),
    (r'^Clear every room.*$', 'Зачищай все комнаты: храм уже большой, это окупится добычей и медальонами'),
    (r'^Nothing worth running.*$', 'Зачищать нечего: зайди, выйди и закрой храм, новые карты придут всё равно'),
    (r'^Worth running: (.+)$', lambda m: 'Зачищать стоит, по порядку: ' + loot(m[1])),
    (r'^Run these to reach (the Architect|Atziri): (.+)$', lambda m: f'Чтобы дверь {"Атзири" if m[1] == "Atziri" else "Архитектора"} открылась, пройди: {loot(m[2])}'),
    (r'^Loot behind Royal Access: (.+)$', lambda m: 'За Royal Access, забери после ритуала и до боя с Атзири: ' + loot(m[1])),
    (r'^Run the temple.*$', 'Всё на месте, запускай храм'),
    (r'^Discard (.+)$', lambda m: 'Выброси ' + next((m[1][:-len(k)].strip() + ': ' + v for k, v in SITE.items() if m[1].endswith(' ' + k)), m[1])),
    (r'^Skip both bosses.*$', 'Обоих боссов пропусти: из-за них пропадут лишние комнаты'),
    (r'^Take (Atziri|the Architect) too$', lambda m: f'Убей заодно и {"Атзири" if m[1] == "Atziri" else "Архитектора"}: второй босс лишних комнат не стоит'),
    (r'^Leave the Architect alive$', 'Архитектора не убивай'),
    (r'^Move the Architect (?:to|off) (\w\d)$', 'Архитектор мешает: убей его, чтобы он переехал'),
    (r'^Defeat the Architect at (\w\d)\. Select a card on his console.*$', r'Убей Архитектора на \1. В его консоли наведи курсор на карту награды'),
    (r'^Pick Lineage Supports in Forest Mastery on your Atlas\.$', 'В Forest Mastery на Атласе выбери Lineage Supports: храм считается лесом'),
    (r'^Atziri is down\. Time to switch your strategy\.$', 'Атзири убита. Пора переключаться на «Строим храм» или «Кузницы»'),
    (r'^(\d+) Paths in the way\? Keep building\.$', r'Дорог в храме много (\1), но строй дальше: они пропадают первыми'),
    (r'^Your card list is cut off\..*$', 'Список карт обрезан: открой консоль храма целиком и сними ещё раз.'),
    (r'^This doesn’t fit your temple\..*$', 'Снимок не похож на твой храм: проверь, что консоль видна целиком, и сними ещё раз.'),
    (r'^Many tiles are hard to read\..*$', 'Много клеток не разобрать. Выключи HDR и сними ещё раз.'),
    (r'^The room icons didn’t load\..*$', 'Не загрузились значки комнат. Проверь интернет и попробуй ещё раз.'),
]


def loot(rooms):
    return rooms.replace('Infusers + boss', 'инфузеры и босс').replace('Infuser ·', 'инфузер ·')


ROOMS = {'a room': 'ещё комнату', 'more rooms': 'ещё комнаты'}
WHO = {'Atziri': 'Атзири', 'Architect': 'Архитектор'}
REACH = {'Reach Atziri this turn.': '. Этим ходом дойдёшь'}
SLOTS = (('Check tile', 'не распознано'), ('Hidden by tooltip', 'закрыто подсказкой'), ('Empty', 'пусто'),
         ('Check slot', 'Не распознано, место'), ('Used to be a room', 'была комнатой'))

OWN = {
    # панель
    'Храм': 'Temple', 'Правка': 'Fix', 'Строим храм': 'Build temple', 'Кузницы': 'Smithies', 'Атзири': 'Atziri run',
    'Считаю ход…': 'Solving the turn…', 'Читаю храм…': 'Reading the temple…', 'Улучшить комнату': 'Upgrade room', 'Улучшить': 'Upgrade', 'Защитить': 'Protect',
    'По желанию, нажми чтобы добавить:': 'Optional, click to add:', 'Этот ход': 'This turn', 'Что дальше': 'Future route',
    'Отмена': 'Undo', 'Исправить': 'Fix', 'Закрыть': 'Cancel', 'Готово': 'Done', 'Готово, посчитать': 'Done, solve',
    'Клетка': 'Tile', 'Карта': 'Card', 'Медальон': 'Medallion', 'что здесь?': 'what is it?', 'Что здесь?': 'What is it?',
    'Куда ведёт дорога? Сверь с картинкой.': 'Where does the path lead? Match the picture.',
    'Сначала выбери, откуда эта дорога:': 'First choose where this path came from:',
    'Карта дороги': 'Path card', 'Была комнатой': 'Used to be a room', 'какой уровень?': 'which tier?', 'Выбери картинку': 'Pick a picture',
    'Пусто': 'Empty', 'Убрать': 'Remove', 'Как было': 'Keep saved', 'Другая клетка': 'Another tile',
    'Нажми на клетку, карту или медальон, который прочитан неверно.': 'Click the tile, card or medallion that was read wrong.',
    'Наведи мышь, чтобы увидеть, как это прочитано': 'Hover to see how it was read',
    # сообщения
    'Окно игры не найдено или свёрнуто.': 'The game window is missing or minimised.',
    'Снимок чёрный. Включи в игре оконный режим без рамки.': 'The capture is black. Switch the game to borderless windowed mode.',
    'Змейка собрана': 'Snake built', 'Кузницы собраны': 'Smithies built', 'Комнат подключено': 'Rooms connected',
    'Запускаюсь, пара секунд…': 'Starting, a couple of seconds…',
    'Сайт не ответил. Попробуй ещё раз.': 'The solver did not answer. Try again.',
    'Храм не найден. Открой консоль храма так, чтобы был виден Атзири или вход.': 'No temple found. Open the temple console with Atziri or the entrance in view.',
    'Ничего не изменилось.': 'Nothing changed.', 'Сейчас нажимать нечего.': 'Nothing to press right now.', 'Сначала сними храм.': 'Scan the temple first.',
    'Что-то прочитано неверно: две одинаковые особые комнаты или лишняя карта. Нажми на неё.': 'Something was read wrong: a duplicate special room or an invalid card. Click it.',
    'Снимок принят, но для расчёта нужен ещё шаг: нажми кнопку ниже.': 'The scan is in, but one more step is needed: press the button below.',
    'Расчёт затянулся. Попробуй снять ещё раз.': 'Solving takes too long. Scan again.',
    'Карт больше нет, запускай храм. После забега сними снова.': 'No cards left, run the temple. Scan again after the run.',
    'Наведи в игре курсор на карту награды, чтобы в храме загорелись зелёные клетки, и сними храм ещё раз.': 'Hover a reward card in the game so the tiles light up green, then scan again.',
    'Наведи в игре курсор на карту награды, чтобы в храме загорелись зелёные клетки.': 'Hover a reward card in the game so the tiles light up green.',
    'Награды разложены, закрывай консоль.': 'Rewards are placed, close the console.',
    'Royal Access не бери: безопасной клетки нет.': 'Do not take Royal Access: there is no safe tile.',
    'Обязательных наград нет, выбери по желанию.': 'No must-have rewards, pick what you like.',
    # настройки
    'Обновления ставит Microsoft Store.': 'Microsoft Store installs the updates.',
    'Взяты все 36 очков Атласа для храма': 'All 36 Temple Atlas points earned',
    'Настройки': 'Settings', 'Общее': 'General', 'Клавиши': 'Hotkeys', 'О программе': 'About', 'Режим': 'Mode', 'Язык': 'Language',
    'Показывать на стриме и записи экрана': 'Show on streams and screen recordings',
    'Номера комнат на храме': 'Room numbers on the temple',
    'Счётчик кристаллов на экране': 'Crystal counter on screen',
    'Как часто смотреть на экран, раз в … секунд': 'Check the screen every … seconds',
    'Реже: меньше нагрузка, но табличку маяка на карте можно пропустить. В консоли храма число прочитается всегда.':
        'Less often means less load, but a beacon tooltip on a map can be missed. The Temple Console is always read.',
    'Пока открыты настройки, счётчик можно перетащить мышкой.': 'While the settings are open, you can drag the counter with the mouse.',
    'пора в храм': 'time to run', 'открой консоль храма': 'open the Temple Console',
    'Список ходов рядом с храмом': 'Move list next to the temple', 'Размер панели': 'Panel size',
    'Вернуть всё на место': 'Reset positions', 'Новый режим сработает со следующего снимка храма.': 'The mode applies from the next temple scan.',
    'Что делать с остатком': 'What to do with the rest', 'Удали': 'Discard', 'Придержи': 'Keep',
    'После этого хода медальонов не останется.': 'No medallions left after this turn.',
    'Открой консоль храма: посмотрю, что лежит в сумке.': 'Open the Temple Console: I will check your bag.',
    'на руку без хороших ходов': 'for a hand without good moves', 'на комнату, которой не хватает уровня': 'for a room that lacks a tier',
    'на ценную комнату, перед запуском храма': 'for a valuable room, before you run the temple', 'на Архитектора, которого будешь убивать': 'for an Architect you plan to kill',
    'или нажми перед запуском: даст случайный мод': 'or use it before the run: adds a random modifier', 'сейчас не пригодится, только занимает место': 'no use now, it only takes a slot',
    'закроет разрыв на пути к боссу': 'closes a gap on the boss route', 'главная комната для этого режима': 'a key room for this mode',
    'запасная, чтобы починить разрыв': 'a spare to repair a gap', 'такая комната уже есть': 'you already have this room',
    'запасная комната, нужна меньше остальных': 'a spare room, matters less than the rest', 'пригодится только на одного Архитектора': 'only useful for one Architect',
    'всё остальное ещё полезнее': 'everything else is more useful', 'Остальные': 'The rest',
    'Нашёл медальон нужнее? Выбрасывай по порядку': 'Found a better one? Discard in this order',
    'Какие медальоны брать': 'Which medallions to take', 'Медальоны': 'Medallions', 'бери': 'take', 'хватит': 'enough', 'не бери': 'skip',
    'добавляет комнату': 'adds a room', 'меняет неразложенные карты': 'rerolls unplaced cards', '+1 уровень комнате': '+1 tier to a room',
    'защищает комнату от пропажи': 'keeps a room from vanishing', 'ещё одна награда Архитектора': 'one more Architect reward',
    'меняет награду Архитектора': 'rerolls an Architect reward', 'случайный мод карты на храм': 'random Waystone modifier on the temple',
    'Любая комната пригодится, чтобы закрыть разрыв на пути.': 'Any room helps to close a gap on the way.',
    'Сворачивание и закрытие': 'Minimizing and closing', 'Крестик сворачивает всё в трей': 'Close button (X) hides everything to the tray',
    'Выключаться после закрытия игры': 'Quit after the game is closed',
    'Выключить сразу: правой кнопкой по сундуку у часов, потом «Выход».': 'To quit now: right-click the chest icon near the clock, then Quit.',
    'Храм ещё открыт. Закрой его кнопкой внизу, и я посчитаю следующий ход.': 'The temple is still open. Close it with the button below and I will solve the next turn.',
    'Больше ставить нечего. Зажми Ctrl и жми Run Temple.': 'Nothing more to place. Hold Ctrl and press Run Temple.',
    'Больше ставить нечего. Осталось нажать медальоны, потом с зажатым Ctrl Run Temple.': 'Nothing more to place. Use the medallions, then hold Ctrl and press Run Temple.',
    'Всё стоит, жми Run Temple.': 'All placed, press Run Temple.', 'Забег идёт. Вернёшься, открой храм.': 'The run is on. When you are back, open the temple.',
    'После убийства Архитектора обязательно': 'After killing the Architect you must',
    'Убей Архитектора и возьми в консоли карту Royal Access. Наведи на неё курсор: покажу, куда поставить.': 'Kill the Architect and take the Royal Access card in the console. Hover it: I will show where to place it.',
    'Возьми в консоли карту Royal Access, это ключ к Атзири. Наведи на неё курсор: покажу, куда поставить.': 'Take the Royal Access card in the console, it is the key to Atziri. Hover it: I will show where to place it.',
    'Не закрывай храм без Royal Access: убей Архитектора, вернись к консоли и возьми эту карту.': 'Do not close the temple without Royal Access: kill the Architect, return to the console and take that card.',
    'Royal Access ставь обязательно: без неё к Атзири не попасть.': 'You must place Royal Access: there is no way to Atziri without it.',
    'Комнаты стоят. Осталось нажать медальоны и Run Temple.': 'Rooms are placed. Use the medallions, then press Run Temple.',
    'Прочитать храм': 'Read the temple', 'Окно настроек': 'Settings window', 'Спрятать или вернуть план': 'Hide or show the plan',
    'Главная кнопка хода': 'Main turn button', 'Вторая кнопка хода': 'Second turn button', 'Этот ход / что дальше': 'This turn / future route',
    'Исправить клетку': 'Fix a tile', 'Отменить ход': 'Undo turn', 'Режим «Строим храм»': 'Mode: Build temple', 'Режим «Кузницы»': 'Mode: Smithies', 'Режим «Атзири»': 'Mode: Atziri run',
    'Нажми на строку, потом на новую клавишу. Esc отменяет.': 'Click a row, then press the new key. Esc cancels.',
    'Клавиши работают, только когда игра впереди.': 'Hotkeys work only while the game is in front.',
    'нажми клавишу…': 'press a key…', 'нет': 'none', 'занята': 'taken', 'Вернуть клавиши как были': 'Reset hotkeys',
    'Букве, цифре или пробелу нужен Ctrl или Alt, иначе они перестанут работать в игре.': 'Letters, digits and Space need Ctrl or Alt, otherwise they stop working in the game.',
    'Эта клавиша не подходит, попробуй другую.': 'This key cannot be used, try another one.',
    'Без этой клавиши не обойтись: выбери другую.': 'This hotkey is required: choose another key.',
    'Обновить сейчас': 'Update now', 'Скачиваю обновление…': 'Downloading the update…', 'Перезапускаюсь…': 'Restarting…',
    'Не получилось обновить. Скачай новую версию вручную.': 'Could not update. Download the new version by hand.',
    'Проверить обновления': 'Check for updates', 'Обновлять при запуске': 'Update on start', 'Проверяю…': 'Checking…', 'У тебя последняя версия.': 'You have the latest version.',
    'Опубликованных версий пока нет.': 'No published versions yet.', 'Не получилось проверить: нет связи с GitHub.': 'Could not check: GitHub is unreachable.',
    'Открыть страницу загрузки': 'Open the download page',
    'Показывает прямо в игре, какую комнату храма куда ставить.': 'Shows right in the game which temple room goes where.',
    'Программа только смотрит на экран: в игре ничего не нажимает и память не читает.': 'It only looks at the screen: it never presses anything in the game or reads its memory.',
    'Ходы считает Temple Solver, автор HonorCodes.': 'Moves are solved by Temple Solver by HonorCodes.',
    'Лицензия MPL-2.0. Проект не связан с Grinding Gear Games.': 'MPL-2.0 licence. Not affiliated with Grinding Gear Games.',
    'Страница программы': 'Project page', 'храм': 'temple', 'медальоны': 'medallions', 'настройки': 'settings', 'Выход': 'Quit',
    'Программа уже запущена: её значок у часов. Если значка нет, порт занят (port в config.json).': 'Already running: see the icon near the clock. If there is no icon, the port is taken (port in config.json).',
    'Не найден Chrome или Edge: в нём идёт расчёт.': 'Chrome or Edge was not found: the solver runs in it.',
}
OWN['Отдай'] = 'Sacrifice'
OWN['Карту Sacrifice Room оставь напоследок: сначала разложи комнаты.'] = 'Keep the Sacrifice Room card for last: place the rooms first.'
OWN['Возьми карту Sacrifice Room: игра выделит, что можно отдать, и я скажу, что выбрать.'] = 'Pick up the Sacrifice Room card: the game highlights what you can give up, and I will tell you which one.'
OWN['Карту Sacrifice Room не применяй: выгодной комнаты нет.'] = "Don't use the Sacrifice Room card: no room is worth giving up."
OWN['Карту Sacrifice Room не применяй: нет подключённого Sacrificial Chamber.'] = "Don't use the Sacrifice Room card: no connected Sacrificial Chamber."
OWN_RULES = [
    (r'^Архитектор на (\w\d) мешает змейке: убей его, и он переедет\. Шанс на место лучше: (.*)$', r'The Architect at \1 blocks the Snake: kill him and he will move. Chance of a better spot: \2'),
    (r'^Карта Sacrifice Room: отдай ([^,]+) на (\w\d)\.$', r'Sacrifice Room card: give up \1 at \2.'),
    (r'^Карта Sacrifice Room: отдай (.+) на (\w\d), (.+) на (\w\d) станет (I+)\.$',
     lambda m: f'Sacrifice Room card: give up {m[1]} at {m[2]}, {m[3]} at {m[4]} becomes {m[5]}.'),
    (r'^Убей Архитектора и возьми в консоли карту Royal Access\. Наведи на неё курсор и нажми (.*): покажу, куда поставить\.$', r'Kill the Architect and take the Royal Access card in the console. Hover it and press \1: I will show where to place it.'),
    (r'^Убил Архитектора\? Обязательно возьми карту Royal Access\. Наведи на неё курсор и нажми (.*): покажу, куда поставить\.$', r'Architect dead? You must take the Royal Access card. Hover it and press \1: I will show where to place it.'),
    (r'^Возьми в консоли карту Royal Access, это ключ к Атзири\. Наведи на неё курсор и нажми (.*): покажу, куда поставить\.$', r'Take the Royal Access card in the console, it is the key to Atziri. Hover it and press \1: I will show where to place it.'),
    (r'^После этого хода в сумке (\d+) из (\d+)$', r'\1 of \2 in the bag after this turn'),
    (r'^После этого хода в сумке (\d+) из (\d+): новые не влезут$', r'\1 of \2 in the bag after this turn: no room for new ones'),
    (r'^хватит (\d+)$', r'\1 is enough'),
    (r'^Лучше всего: (.*)$', r'Best: \1'), (r'^Уже хватает: (.*)$', r'Enough already: \1'),
    (r'^Подсказка закрыла (\d+) плиток\. Убери курсор с храма\.$', r'A tooltip covered \1 tiles. Move the cursor off the temple.'),
    (r'^Подсказка закрыла (\d+) плиток\..*$', r'A tooltip covered \1 tiles. Move the cursor off the temple and scan again.'),
    (r'^Подсказка закрывает клетки: (\d+)\..*$', r'The tooltip covers \1 tiles. Hover a card above or below to check them too.'),
    (r'^Ошибка: (.*)$', r'Error: \1'),
    (r'^Забег идёт\. Вернёшься, открой храм и нажми (.*)\.$', r'The run is on. When you are back, open the temple and press \1.'),
    (r'^Свернул в трей\. Вернуть: (.*)\.$', r'Hidden to the tray. Bring back: \1.'),
    (r'^Новый ход: нажми (.*)\.$', r'New turn: press \1.'),
    (r'^Храм закрыт\. Нажми (.*), посчитаю следующий ход\.$', r'The temple is closed. Press \1 for the next turn.'),
    (r'^Открой консоль храма и нажми (.*)\.$', r'Open the temple console and press \1.'),
    (r'^и ещё (\d+): номера на храме$', r'and \1 more: see the numbers on the temple'),
    (r'^Клавиша (.*) занята другой программой\. Поменяй её в настройках\.$', r'\1 is taken by another program. Change it in the settings.'),
    (r'^Скачиваю обновление: (.*)$', r'Downloading the update: \1'),
    (r'^Есть новая версия: (.*)\. Обновляюсь и перезапущусь сам\.$', r'New version available: \1. Updating, it will restart by itself.'),
    (r'^Есть новая версия: (.*)\. Нажми сюда, чтобы обновить\.$', r'New version available: \1. Click here to update.'),
    (r'^Есть новая версия: (.*)\. Нажми (.*), там кнопка «Обновить сейчас»\.$', r'New version available: \1. Press \2, then "Update now".'),
    (r'^Есть новая версия: (.*)$', r'New version available: \1'),
    (r'^Версия (.*)$', r'Version \1'),
    (r'^Estazunti · Architect\s*Use before opening the temple\s*(\w\d)$', r'Use Estazunti on the Architect at \1, then run the temple'),
    (r'^Прочитать храм  (.*)$', r'Read the temple  \1'),
]


def system():
    """Русский для русской, украинской и белорусской Windows, остальным английский."""
    return 'ru' if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF in (0x19, 0x22, 0x23) else 'en'


def tr(text):
    table, rules = (SITE, SITE_RULES) if language == 'ru' else (OWN, OWN_RULES)
    if text in table:
        return table[text]
    for pattern, to in rules:
        new, n = re.subn(pattern, to, text)
        if n:
            return new
    return text


def slot(title):
    if language == 'ru':
        for a, b in SLOTS:
            title = title.replace(a, b)
    return title
