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
    if mode == 'clean':  # защищать и открывать награды сейчас незачем
        limit.update(lock=1, extra=0)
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
    if len(bag) >= SLOTS and not drop:  # всё полезное, но новому медальону нет места: отдаём самое слабое
        spare = [k for k in keep if k[4].startswith('запасная')] or [k for k in keep if k[0] == 'add' and k[2] > 1]
        if spare:
            kind, name, have, _, why = spare[-1]
            keep.remove(spare[-1])
            drop.append((kind, name, 1, True, 'сумка полная, этот нужен меньше всех'))
            if have > 1:
                keep.append((kind, name, have - 1, False, why))
    return drop + keep
