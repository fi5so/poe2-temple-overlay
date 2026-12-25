"""Какие медальоны поднимать в забеге: список под режим и под то, что уже лежит в сумке."""
ART = {'add': 'BonusRoom', 'reroll': 'RerollRemainingRewardRoom', 'upgrade': 'LevelUpRoom', 'lock': 'PreventDeletionOfRoom',
       'extra': 'ExtraRewardRoom', 'reward': 'RerollRewardRoom', 'waystone': 'RandomWaystoneModifier'}
ROOMS = {'alchemy': 'Alchemy Lab', 'thaumaturge': 'Thaumaturge', 'corruption': 'Corruption Chamber', 'armoury': 'Armoury',
         'smithy': 'Smithy', 'golem': 'Golem Works', 'generator': 'Generator'}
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
