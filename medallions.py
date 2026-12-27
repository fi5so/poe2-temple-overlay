"""Какие медальоны поднимать в забеге: список под режим и под то, что уже лежит в сумке."""
ART = {'add': 'BonusRoom', 'reroll': 'RerollRemainingRewardRoom', 'upgrade': 'LevelUpRoom', 'lock': 'PreventDeletionOfRoom',
       'extra': 'ExtraRewardRoom', 'reward': 'RerollRewardRoom', 'waystone': 'RandomWaystoneModifier'}
ROOMS = {'alchemy': 'Alchemy Lab', 'thaumaturge': 'Thaumaturge', 'corruption': 'Corruption Chamber', 'armoury': 'Armoury',
         'smithy': 'Smithy', 'golem': 'Golem Works', 'generator': 'Generator'}
NAMES = {**ROOMS, 'garrison': 'Garrison', 'commander': 'Commander', 'spymaster': 'Spymaster', 'synth': 'Synthflesh Lab', 'surgeon': 'Flesh Surgeon', 'vault': 'Treasure Vault'}
WANTED = {'smithies': ('smithy', 'golem', 'generator')}  # для змеи и обычного храма: звенья, на которых она держится
SNAKE = ('alchemy', 'thaumaturge', 'corruption', 'armoury')
SLOTS, SAME = 6, 2


def advice(mode, bag):
    """[(вид, имя, что делает, сколько есть, предел)]; предел 0 = не брать. Нужные идут первыми."""
    limit = {'add': SLOTS, 'reroll': 2, 'upgrade': SLOTS, 'lock': 2, 'extra': 1, 'reward': 0, 'waystone': 0}
    if mode == 'rush':
        limit.update(upgrade=1, lock=1)
    if mode == 'smithies':
        limit.update(extra=0)
    about = {'add': 'добавляет комнату', 'reroll': 'меняет неразложенные карты', 'upgrade': '+1 уровень комнате', 'lock': 'защищает комнату от пропажи',
             'extra': 'ещё одна награда Архитектора', 'reward': 'меняет награду Архитектора', 'waystone': 'случайный мод карты на храм'}
    names = {'add': 'Uromoti', 'reroll': 'Puhuarte', 'upgrade': 'Quipolatl', 'lock': 'Juatalotli', 'extra': 'Estazunti', 'reward': 'Hayoxi', 'waystone': 'Zantipi'}
    return [(k, names[k], about[k], sum(b.split(':')[0] == k for b in bag), limit[k]) for k in sorted(limit, key=lambda k: not limit[k])]


def rooms(mode, bag):
    """[(комната, сколько есть, хватит ли)] для Uromoti."""
    return [(ROOMS[r], bag.count('add:' + r), bag.count('add:' + r) >= SAME) for r in WANTED.get(mode, SNAKE)]


HOLD = {'reroll': 'на руку без хороших ходов', 'upgrade': 'на комнату, которой не хватает уровня', 'lock': 'на ценную комнату, перед запуском храма',
        'extra': 'на Архитектора, которого будешь убивать'}


def leftovers(mode, bag, names):
    """Что делать с медальонами, которые останутся после хода: [(вид, имя, сколько, удалить ли, почему)]. Удалить идут первыми."""
    drop, keep = [], []
    limits = {kind: (name, limit) for kind, name, _, _, limit in advice(mode, bag)}
    wanted = WANTED.get(mode, SNAKE)
    for item in dict.fromkeys(bag):
        kind, _, room = item.partition(':')
        name, limit = limits.get(kind, (kind, SLOTS))
        have = bag.count(item)
        if room:
            name, limit = f'{name} · {names.get(room, room)}', SAME
        if not limit:
            why = 'или нажми перед запуском: даст случайный мод' if kind == 'waystone' else 'сейчас не пригодится, только занимает место'
            drop.append((kind, name, have, True, why))
            continue
        if have > limit:
            drop.append((kind, name, have - limit, True, f'хватит {limit}'))
        why = HOLD.get(kind) or ('закроет разрыв на пути к боссу' if mode == 'rush' else 'главная комната для этого режима' if room in wanted else 'запасная, чтобы починить разрыв')
        keep.append((kind, name, min(have, limit), False, why))
    return drop + keep


def discard(mode, bag, names, site=(), most=3):
    """Сумка полная, а нужен новый медальон: что выбросить, по порядку [(вид, имя, почему)] и что тогда останется.
    Сначала выбор сайта (site), дальше самое слабое из оставшегося."""
    left, out = list(bag), []
    limits = {kind: (name, limit) for kind, name, _, _, limit in advice(mode, bag)}
    wanted = WANTED.get(mode, SNAKE)

    def take(item, why):
        left.remove(item)
        kind, _, room = item.partition(':')
        name = limits.get(kind, (kind, 0))[0]
        out.append((kind, f'{name} · {names.get(room, room)}' if room else name, why))

    def weak(item):
        """Чем меньше, тем раньше выбросить."""
        kind, _, room = item.partition(':')
        have, limit = left.count(item), SAME if room else limits.get(kind, (kind, 0))[1]
        if not limit:
            return 0, 'сейчас не пригодится, только занимает место'
        if have > limit:
            return 1, f'хватит {limit}'
        if room and have > 1:
            return 2, 'такая комната уже есть'
        if room and mode != 'rush' and room not in wanted:
            return 3, 'запасная комната, нужна меньше остальных'
        if kind == 'extra':
            return 4, 'пригодится только на одного Архитектора'
        if room and mode != 'rush':
            return 6, 'всё остальное ещё полезнее'
        return {'lock': 5, 'upgrade': 5 if mode == 'rush' else 8, 'reroll': 7}.get(kind, 9), 'всё остальное ещё полезнее'

    for s in site:
        if s['item'] in left and len(out) < most:
            take(s['item'], s['why'])
    while left and len(out) < most:
        item = min(reversed(left), key=lambda i: weak(i)[0])
        take(item, weak(item)[1])
    return out, left
