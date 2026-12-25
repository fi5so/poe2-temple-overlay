// Мост между сайтом Temple Solver и temple.py: принимает снимки, жмёт кнопки сайта, отдаёт план для оверлея.
(() => {
  if (location.search !== '?overlay') return // слушается программу только её собственная страница
  const $ = (s, root = document) => root.querySelector(s)
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const text = (el) => (el?.innerText || el?.textContent || '').replace(/\s*\n\s*/g, ' ').replace(/\s+/g, ' ').trim()
  const modal = () => $('#modal')
  const primary = () => $('.controls .cta .primary') || $('.controls .cta button')
  const alternative = () => $('.controls .content > .finish')
  const reviewing = () => $('#app').classList.contains('reviewing')
  const src = (el) => $('img', el)?.getAttribute('src')?.replace(/^\.\//, '') || ''
  const EXITS = ['NE', 'SE', 'SW', 'NW']
  const maskOf = (hint) => EXITS.reduce((m, d, bit) => (hint.split(' · ').includes(d) ? m | (1 << bit) : m), 0)

  let geometry = null
  let scan = null
  let rewards = null // экран наград Архитектора
  let lastHand = JSON.parse(localStorage.getItem('bridge-hand') || 'null')
  let busy = false
  let fixing = false
  let picking = false // ждём, на какую клетку нажмут для правки
  let kept = null // правим тот же снимок: уже сделанные правки сохраняем
  let stuck = false // сайт ждёт действия, которое снимок сам не закрыл
  const ids = {} // название комнаты на сайте -> id
  import('/rooms.mjs').then(({ rooms }) => { for (const id in rooms) ids[rooms[id].name] = id })
  // очистка под змею: сайт такого режима не знает, считаем сами его же правилами
  let clean = false
  let solver = null
  Promise.all(['engine', 'layouts', 'state', 'encounters', 'rooms'].map((m) => import(`/${m}.mjs`))).then(([engine, layouts, turns, encounters, rooms]) => { solver = { engine, layouts, turns, encounters, ...rooms } })
  let art = null
  import('/icons.mjs').then((m) => { art = m })

  // Сайт сам разбирает снимок в фоновом потоке. Забираем координаты и поправляем то, что верно для полного экрана игры.
  const NativeWorker = window.Worker
  window.Worker = class extends NativeWorker {
    constructor(...args) {
      super(...args)
      this.addEventListener('message', ({ data }) => {
        if (!data || typeof data !== 'object' || !('uncertain' in data) || !data.geometry) return
        const { x, y, dx, dy } = data.geometry
        const w = data.width
        geometry = { x: x / w, y: y / w, dx: dx / w, dy: dy / w }
        if (kept) for (const key of ['board', 'hand', 'inventory', 'uncertain', 'conflicts', 'hidden']) data[key] = kept.raw[key]
        // список медальонов виден целиком: один-два медальона это не «обрезанный список»
        if (data.inventory) data.inventory.partial = false
        else data.inventory = { items: [], positions: [], partial: false }
        // Sacrifice Room не ставится на пустую клетку, планировщику хода она не нужна: вынимаем и советуем про неё отдельно
        let altar = kept ? kept.altar : false
        const drop = data.hand?.items.findIndex((c) => c?.id === 'sacrificial') ?? -1
        if (drop >= 0) {
          altar = true
          data.hand.items.splice(drop, 1)
          data.hand.positions.splice(drop, 1)
          if (!data.hand.items.length) data.hand = null
        }
        scan = {
          raw: data,
          altar,
          // карты запоминаем как прочитаны, без правок: по ним узнаём повторный снимок того же хода
          hand: kept ? kept.hand : (data.hand?.items || []).map((c) => (c ? c.id + ':' + (c.mask ?? '') : '?')),
          hidden: data.hidden?.length || 0,
          spots: (data.hand?.positions || []).map((p) => [p.x / w, p.y / w, p.size / w]),
        }
      })
    }
  }

  const post = (body) =>
    fetch('/__report', { method: 'POST', headers: { 'X-Temple': '1' }, body: JSON.stringify(body) }).catch(() => {})

  async function until(test, ms = 15000) {
    const end = Date.now() + ms
    while (Date.now() < end) {
      const v = test()
      if (v) return v
      await sleep(40)
    }
    return null
  }

  function subset(small, big) {
    const rest = [...big]
    return small.every((c) => {
      const i = rest.indexOf(c)
      if (i < 0) return false
      rest.splice(i, 1)
      return true
    })
  }

  // какой карте на снимке соответствует ход: её место на экране
  function cardOf(name, hint, taken) {
    if (!scan || hint.startsWith('Use')) return null
    const id = ids[name]
    const key = id === 'path' ? 'path:' + maskOf(hint) : id
    const n = scan.hand.findIndex((c, i) => !taken.has(i) && (id === 'path' ? c : c.split(':')[0]) === key)
    if (n < 0) return null
    taken.add(n)
    return scan.spots[n] || null
  }

  function boardMarks(future) {
    const rooms = {}
    const taken = new Set()
    for (const b of document.querySelectorAll('.controls .move')) {
      const i = Number(b.dataset.act?.split(':')[1])
      const label = $(':scope > span:not(.glyph)', b)
      const name = label?.firstChild?.textContent.trim() || ''
      const hint = text($('small', label))
      const path = ids[name] === 'path'
      rooms[i] = { name, icon: src(b), at: text($('strong', b)), mask: path ? maskOf(hint) : 0,
        hint: path ? '' : hint, card: future ? null : cardOf(name, hint, taken) }
    }
    const marks = []
    document.querySelectorAll('.grid .cell').forEach((c, i) => {
      const n = $('b[data-order]', c)?.dataset.order
      if (n) marks.push({ i, n: Number(n), ...rooms[i] })
      else if (!future && c.classList.contains('upgrade')) marks.push({ i, up: true, name: '', icon: src(c) })
    })
    return marks.sort((a, b) => (a.n || 99) - (b.n || 99))
  }

  function advice() {
    const rows = []
    const add = (el, warn) => {
      const line = text(el)
      if (line) rows.push({ text: line, warn, icon: el.matches('.use') || $('.use', el) ? src(el) : '' })
    }
    if (reviewing()) {
      for (const el of $('.controls .actions')?.children || []) {
        const title = el.matches('.chips') ? text(el.previousElementSibling) : ''
        if (['Loot this run', 'Behind the Architect'].includes(title)) // уже подключены ко входу: после забега обычно пропадают
          rows.push({ text: title + ': ' + [...el.children].map(text).join(', '), warn: title === 'Loot this run', icon: src(el) })
        if (el.matches('.move, .order, .chips')) continue
        if (el.matches('.preserve')) for (const d of el.querySelectorAll(':scope > div')) add(d, true)
        else add(el, el.matches('.warning, .skip, .danger'))
      }
    } else for (const el of document.querySelectorAll('.controls .rushNote strong')) add(el, false)
    return rows
  }

  // ---------- правка прочитанного, вместо окна сайта ----------
  const iconOf = (key, v) => {
    if (!art || !v) return ''
    if (key === 'inventory' && !v.startsWith('add:')) return 'assets/' + art.medallionArt[v] + '.webp'
    const file = art.artwork[v.replace('add:', '')]
    return file ? 'assets/' + file + '.webp' : ''
  }

  function place(key, i) {
    const { raw } = scan
    const w = raw.width
    if (key !== 'board') {
      const p = raw[key]?.positions?.[i]
      return p ? [p.x / w, p.y / w, p.size / w] : null
    }
    const g = geometry
    return [g.x + ((i % 9) - Math.floor(i / 9)) * g.dx, g.y + ((i % 9) + Math.floor(i / 9)) * g.dy, g.dx * 2]
  }

  // открытая карточка правки: что выбрать и из чего
  let current = null
  function editor() {
    const select = $('#shotType', modal())
    if (!select || !current || !scan) return null
    const [key, i] = current
    const source = $('#shotSource', modal())
    const buttons = (kind) => [...modal().querySelectorAll(`#shotDetail [data-shot^="${kind}:"]`)].map((b) => ({
      v: Number(b.dataset.shot.split(':')[1]), label: text(b), on: b.classList.contains('active') }))
    return {
      key, i, at: key === 'board' ? 'ABCDEFGHI'[i % 9] + (Math.floor(i / 9) + 1) : String(i + 1),
      spot: place(key, i), type: select.value,
      choices: [...select.options].filter((o) => o.value).map((o) => ({ v: o.value, name: o.text, icon: iconOf(key, o.value) })),
      masks: buttons('mask'), tiers: buttons('tier'),
      source: source ? { value: source.value, must: [...source.options].some((o) => !o.value) } : null,
      save: !$('[data-shot="save"]', modal())?.disabled,
      clear: !!$('[data-shot="clear"]', modal()), keep: !!$('[data-shot="keep"]', modal()),
    }
  }

  // всё, на что можно нажать на снимке
  function targets() {
    if (!picking || !scan || !$('.capture-preview', modal())) return null
    return [...modal().querySelectorAll('[data-shot]')].flatMap((b) => {
      const [key, n] = b.dataset.shot.split(':')
      if (n === undefined || b.disabled || !['board', 'hand', 'inventory'].includes(key)) return []
      const spot = place(key, Number(n))
      return spot ? [{ act: b.dataset.shot, key, spot, title: b.title, empty: / · Empty$/.test(b.title), check: b.classList.contains('check') }] : []
    })
  }

  function open(act) {
    const b = $(`[data-shot="${act}"]`, modal())
    if (!b || b.disabled) return
    const [key, i] = act.split(':')
    current = [key, Number(i)]
    b.click()
  }

  function quit() {
    picking = fixing = false
    current = null
    if (modal().open) modal().close()
  }

  async function correct(kind) {
    const [cmd, ...rest] = kind.split(':')
    const value = rest.join(':')
    if (cmd === 'cancel') { quit(); return say('') }
    if (cmd === 'edit') { open(value); return report() }
    if (cmd === 'apply') {
      picking = false
      busy = true
      try { return await proceed() } finally { busy = false }
    }
    const before = editor()
    if (!before) return
    if (cmd === 'type' || cmd === 'source') {
      const el = $(cmd === 'type' ? '#shotType' : '#shotSource', modal())
      el.value = value
      el.dispatchEvent(new Event('change', { bubbles: true }))
    } else {
      if (cmd === 'back') picking = true // выбрать другую клетку
      const b = $(`[data-shot="${kind}"]`, modal())
      if (b && !b.disabled) b.click()
    }
    // выбирать больше нечего: сохраняем без лишнего клика
    const now = editor()
    const last = cmd === 'mask' || cmd === 'tier' || (cmd === 'source' && before.source?.must) ||
      (cmd === 'type' && now && !now.masks.length && !now.tiers.length)
    if (now?.save && last) $('[data-shot="save"]', modal()).click()
    report()
  }

  // медальоны, которые совет велит нажать на конкретную клетку: замок или улучшение
  function medals(rows) {
    return rows.flatMap((r) => {
      const at = r.icon && r.text.match(/\b([A-I])([1-9])\b/)
      const kind = /PreventDeletion/.test(r.icon) ? 'lock' : /LevelUp/.test(r.icon) ? 'up' : ''
      return at && kind ? [{ i: 'ABCDEFGHI'.indexOf(at[1]) + (at[2] - 1) * 9, kind }] : []
    })
  }

  // Как стоит Архитектор. После убийства он встаёт на случайную пустую клетку, поэтому сравниваем его место со всеми пустыми.
  let judged = {}
  function tenant(rows) {
    const told = rows.map((r) => r.text.match(/^(Skip|Fight) the Architect/)?.[1]).find(Boolean) // дорога до него есть уже в этом ходу
    const state = JSON.parse(localStorage.getItem('temple-solver-v1') || '{}')
    const key = JSON.stringify([told, state.board, state.hand, state.farm, state.snake])
    if (judged.key !== key) judged = { key, row: housing(state, solver, told) }
    return judged.row
  }
  function housing(state, { engine, turns }, told) {
    const { adj, coord, linked, reachable, chainFor } = engine
    const { board } = state
    const LONG = 32 // с такой длины цепочки решатель считает, что Архитектор её замыкает
    const boss = board?.findIndex((c) => c?.id === 'architect') ?? -1
    if (boss < 0) return null
    const bare = board.slice()
    bare[boss] = null
    const depth = new Map([[76, 0]])
    for (const [i, d] of depth) for (const j of linked(bare, i)) if (!depth.has(j)) depth.set(j, d + 1)
    const active = reachable(bare)
    const room = (wall) => { // сколько пустых клеток цепочка ещё может занять
      const seen = new Set()
      for (const i of active) for (const j of adj[i]) if (!bare[j] && j !== wall) seen.add(j)
      for (const i of seen) for (const j of adj[i]) if (!bare[j] && j !== wall) seen.add(j)
      return seen.size
    }
    const all = room(-1)
    const flaw = (i) => {
      const next = bare.slice()
      next[i] = board[boss]
      const chain = chainFor(next, state)
      if (chain && !chain.adaptive) // змейка по готовой схеме: ей нужна одна клетка, мешают клетки на пути
        return i !== chain.plan.anchor && chain.plan.route.has(i) ? 'он на пути змейки' : ''
      if (chain?.anchored) return ''
      const near = linked(next, i).filter((j) => depth.has(j)).map((j) => depth.get(j) + 1)
      if (near.length && Math.max(...near) < LONG) return 'цепочка упёрлась в него слишком рано'
      const lost = all - 1 - room(i)
      return lost >= 4 ? 'он отрезает место для комнат: ' + lost : ''
    }
    const why = flaw(boss)
    if (!why) return null
    const free = bare.flatMap((c, i) => (c || i === boss ? [] : [i]))
    const chance = Math.round((100 * free.filter((i) => !flaw(i)).length) / Math.max(1, free.length))
    const at = 'Архитектор на ' + coord(boss) + ' стоит плохо: ' + why + '. '
    if (!told && turns.skipFight(board, state, 'architect')) return null // дороги к нему нет, и вести её рано
    if (told === 'Skip') return { text: at + 'Пока не убивай: потеря комнат дороже.', icon: '' }
    if (chance < 50 && !chainFor(board, state)?.relocating) return { text: at + 'Но переезд вряд ли поможет: шанс ' + chance + '%.', icon: '' }
    return { text: at + (told ? 'Убей его, он переедет.' : 'Доведи дорогу и убей, он переедет.') + ' Шанс на место лучше: ' + chance + '%.', warn: true, icon: '' }
  }

  // Карта Sacrifice Room: убирает комнату и поднимает уровень Sacrificial Chamber. Какую отдать, решает планировщик сайта.
  let given = {}
  function sacrifice(marks, medals) {
    const state = JSON.parse(localStorage.getItem('temple-solver-v1') || '{}')
    const key = JSON.stringify([state.board, state.rush, state.smithies, marks.map((m) => [m.i, m.name]), medals])
    if (given.key !== key) given = { key, plan: offer(state, solver, marks, medals) }
    return given.plan
  }
  function offer(state, { engine, encounters, rooms }, marks, medals) {
    const rules = engine.atlasRules(state)
    const placed = marks.filter((m) => m.n && ids[m.name])
    let board = state.board
    for (const m of placed) board = engine.place(board, m.i, engine.tile(ids[m.name], engine.minimum(ids[m.name]), m.mask || 15), rules.cap)
    const say = (text, clear = []) => ({ row: { text, warn: true, icon: 'assets/' + art?.artwork.sacrificial + '.webp' }, clear })
    const altar = encounters.chamber(board)
    if (altar < 0) return say('Карту Sacrifice Room не применяй: нет подключённого Sacrificial Chamber ниже III.')
    const busy = [...placed, ...medals].map((m) => m.i) // только что поставленное и защищённое не отдаём
    let tiles = board.flatMap((_, i) => (!busy.includes(i) && encounters.canMark(board, 'altar', i) ? [i] : []))
    const pick = () => encounters.encounterPlan(board, { kind: 'altar', tiles }, state.atlasReady, state.rush, rules, state.farm).moves[0]?.i
    const best = pick()
    if (best === undefined) return say('Карту Sacrifice Room не применяй: выгодной комнаты нет.')
    tiles = tiles.filter((i) => i !== best)
    const spare = pick()
    const at = (i) => rooms[board[i].id].name + ' на ' + engine.coord(i)
    return say('Карта Sacrifice Room: отдай ' + at(best) + ', ' + at(altar) + ' станет ' + 'I'.repeat(board[altar].t + 1) + '.' +
      (spare === undefined ? '' : ' Если игра не даёт, то ' + at(spare) + '.'), [{ i: best, loot: false, give: true }])
  }

  let swept = {}
  // Что должно исчезнуть, чтобы решатель начал строить змею, и какой дорогой дойти до мешающих хранилищ.
  function sweep() {
    const state = JSON.parse(localStorage.getItem('temple-solver-v1') || '{}')
    const key = JSON.stringify([state.board, state.hand])
    if (swept.key === key) return swept.plan
    const { engine, layouts, rooms, restricted } = solver
    const { coord, adj, reachable } = engine
    const { board } = state
    const st = { ...state, snake: true, smithies: false, rush: false, recovering: false, hand: [], inventory: [] }
    const mixed = (b) => !!engine.chainFor(b, st)?.adaptive
    const vault = (c) => restricted.includes(c?.id) && c.id !== 'access'
    const boss = board.findIndex((c) => c?.id === 'architect')
    let free = board.slice()
    let gone = []
    if (mixed(board)) {
      const all = board.flatMap((c, i) => (c && i !== 76 && i !== boss && !restricted.includes(c.id) ? [i] : []))
      for (const i of all) free[i] = null
      // возвращаем всё, что змее не мешает: сначала дороги, потом комнаты уровнем выше
      if (mixed(free)) gone = all
      else for (const i of all.sort((a, b) => (board[b].id === 'path') - (board[a].id === 'path') || board[b].t - board[a].t)) {
        const next = free.slice()
        next[i] = board[i]
        if (mixed(next)) gone.push(i)
        else free = next
      }
    }
    const { blocked, plan } = layouts.chooseLayout(free, boss, [])
    const block = blocked.filter((i) => vault(board[i]))
    const active = reachable(board)
    const goals = block.filter((i) => !active.has(i))
    // Дорога одной цепочкой из карт в руке: чем больше хранилищ, тем лучше, потом чем короче.
    let best = null
    let budget = 15000
    const cards = (state.hand || []).filter((c) => c.id === 'path')
    const gap = (now, i) => Math.min(...goals.filter((q) => !now.has(q)).map((q) => Math.abs((q % 9) - (i % 9)) + Math.abs(Math.floor(q / 9) - Math.floor(i / 9))))
    // комнаты уже ушли, а карт до хранилища не хватает: подводим дорогу ближе, дойдём в следующих забегах
    const part = !gone.length
    const first = goals.length ? Math.min(...[...active].map((i) => gap(active, i))) : 0
    const walk = (b, now, from, left, steps) => {
      const got = goals.filter((i) => now.has(i)).length
      const score = got * 100 - steps.length - 3 * steps.filter((s) => plan.route.has(s.i) && !plan.road.includes(s.i)).length
      const near = part && !got && steps.length ? 5 * (first - gap(now, steps.at(-1).i)) + score : 0
      if ((got || near > 0) && (!best || (got ? score + 1000 : near) > best.score)) best = { score: got ? score + 1000 : near, steps, active: now }
      if (!left.length || goals.every((i) => now.has(i))) return
      for (const i of from) {
        if (b[i]) continue
        if (!part && gap(now, i) > left.length) continue
        const near = adj[i].filter((j) => now.has(j))
        for (const mask of new Set(left.map((c) => c.mask))) {
          const card = left.find((c) => c.mask === mask)
          if (budget-- < 0) return
          if (!engine.eligible(b, i, card, near, now)) continue
          const next = b.slice()
          next[i] = engine.tile('path', 1, mask)
          walk(next, reachable(next), adj[i], left.filter((c) => c !== card), [...steps, { i, mask }])
        }
      }
    }
    if (goals.length) walk(board, active, [...engine.options(board, active).keys()], cards, [])
    const now = best?.active || active
    const at = (list) => list.map((i) => (vault(board[i]) ? rooms[board[i].id].name + ' · ' : '') + coord(i)).join(', ')
    const loot = board.flatMap((c, i) => (vault(c) && now.has(i) ? [i] : []))
    const later = block.filter((i) => !now.has(i))
    const rows = []
    const row = (text, warn = false) => rows.push({ text, warn, icon: '' })
    if (gone.length) row('Мешают змее, должны исчезнуть: ' + gone.length + '. Новые комнаты не ставь.')
    else if (block.length) row('Комнаты змее больше не мешают, остались хранилища. Новые комнаты не ставь.')
    if (loot.length) row('Забери в этом забеге: ' + at(loot), true)
    if (later.length) row((best && !loot.length ? 'Веди дорогу ближе к хранилищам: ' : 'Дороги из этих карт сюда нет, оставь на потом: ') + at(later))
    if (gone.length && now.has(boss)) row('Убей Архитектора на ' + coord(boss) + ': пропадёт больше комнат.', true)
    if (gone.length || block.length) row('Зажми Ctrl и жми Run Temple: лишние карты сгорят. После забега закрой храм.')
    swept = { key, plan: {
      title: 'Очистка под змею', view: 'plan', route: [], undo: false, primary: '', alt: '', rows,
      marks: (best?.steps || []).map((s, n) => ({ i: s.i, n: n + 1, name: 'Path', icon: '', at: coord(s.i), mask: s.mask, hint: '', card: null })),
      clear: [...gone.map((i) => ({ i, loot: false })), ...loot.map((i) => ({ i, loot: true }))],
      cleaned: !gone.length && !block.length,
    } }
    return swept.plan
  }

  // Что останется в сумке после этого хода: отсюда список медальонов знает, чего уже хватает.
  let bag = null
  // Карты кончились, а медальоны ещё нажимают: новый снимок план не меняет, но видно, что уже сделано.
  let live = null
  const TIER = { I: 1, II: 2, III: 3, IV: 4 }
  function pressed(row) {
    const kind = Object.keys(art?.medallionArt || {}).find((k) => k !== 'add' && row.icon?.endsWith('/' + art.medallionArt[k] + '.webp'))
    if (!kind) return false
    if (!live.items.includes(kind)) return true
    const m = row.text.match(/→ (I+V?|IV) ([A-I])([1-9]) with/)
    return !!m && (live.board['ABCDEFGHI'.indexOf(m[2]) + (m[3] - 1) * 9]?.t || 0) >= TIER[m[1]]
  }
  function pouch(body) {
    if (body.view !== 'plan' || rewards || !scan) return bag
    const left = [...(live?.items || JSON.parse(localStorage.getItem('temple-solver-v1') || '{}').inventory || [])]
    const drop = (item) => left.includes(item) && left.splice(left.indexOf(item), 1)
    if (!clean) {
      for (const r of body.rows) for (const k in art?.medallionArt || {}) if (k !== 'add' && r.icon?.endsWith('/' + art.medallionArt[k] + '.webp')) drop(k)
      if (!live) for (const m of body.marks) if (m.hint?.startsWith('Use')) drop('add:' + ids[m.name])
    }
    return (bag = left)
  }

  let sent = ''
  function report(extra = {}) {
    const app = $('#app')
    if (!app || !$('.controls h2')) return
    const open = modal()?.open
    const view = reviewing() ? $('.switch [data-act^="view:"].active')?.dataset.act.slice(5) || 'plan' : ''
    const future = view === 'goal'
    const showing = view === 'plan' || future
    const guided = app.classList.contains('guided')
    const main = primary()
    const act = main?.dataset.act || ''
    const cells = [...document.querySelectorAll('.grid .cell')]
    const body = {
      mode: $('.strategy .active')?.dataset.act || '',
      modes: Object.fromEntries([...document.querySelectorAll('.strategy button')].map((b) => [b.dataset.act, src(b)])),
      view,
      guided,
      undo: !$('.maptop [data-act="undo"]')?.disabled,
      title: text($('.controls h2')),
      loading: !!view && !!$('.controls [role="status"]'),
      marks: showing ? boardMarks(future) : [],
      rows: showing || !guided ? advice() : [],
      route: showing ? cells.flatMap((c, i) => (c.classList.contains('bossRoute') ? [[i, c.classList.contains('filled') ? 1 : 0]] : [])) : [],
      rooms: showing ? cells.slice(0, 81).flatMap((c, i) => (c.classList.contains('filled') ? [i] : [])) : [],
      // «готово», ответы про босса и сверка не нужны: всё это делает следующий снимок
      primary: open || main?.disabled || (!stuck && (guided || !['solve', 'reroll'].includes(act))) ? '' : text(main),
      alt: open || guided || !alternative() ? '' : text(alternative()),
      dialog: open ? text($('#dialogtitle')) : '',
      edit: open ? editor() : null,
      pick: open ? targets() : null,
      geometry,
      ...(rewards ? { rewards: true, unseen: rewards.unseen.length, marks: rewards.marks, optional: rewards.optional, rows: rewards.rows, route: [], rooms: [], view: '', undo: false, primary: '', alt: '', title: 'Rewards', loading: false } : {}),
      ...(clean ? { mode: 'clean' } : {}),
      ...(clean && rewards ? { marks: [], optional: [], unseen: 0, rows: [{ text: 'Награды не ставь: они займут место змеи. Закрывай консоль.', warn: true, icon: '' }] } : {}),
      ...(clean && solver && !rewards && !open && showing && reviewing() ? sweep() : {}),
      ...extra,
    }
    if (live && body.view === 'plan' && !clean && !rewards) {
      body.rows = body.rows.filter((r) => !pressed(r))
      const still = medals(body.rows)
      body.marks = body.marks.filter((m) => !m.up || still.some((t) => t.i === m.i))
    }
    body.medals = body.view === 'plan' && !clean ? medals(body.rows) : []
    if (body.view === 'plan' && body.mode === 'farm' && !clean && !rewards && !open && solver && reviewing()) {
      const row = tenant(body.rows)
      if (row) body.rows = [...body.rows.filter((r) => r.text !== 'Move the Architect'), row]
    }
    if (scan?.altar && body.view === 'plan' && !clean && !rewards && !open && solver && reviewing() && !body.loading) {
      const { row, clear } = sacrifice(body.marks, body.medals)
      body.rows = [row, ...body.rows]
      body.clear = clear
    }
    body.bag = pouch(body)
    const key = JSON.stringify(body)
    if (key === sent && !Object.keys(extra).length) return
    sent = key
    post(body)
  }
  const say = (message, level = 'info') => queued || report({ message, level, done: true }) // ответ на устаревший снимок не нужен

  // ---------- награды Архитектора ----------
  let kit = null
  async function recognizer() {
    if (kit) return kit
    const [match, rooms, engine, encounters, icons] = await Promise.all(
      ['capture-match', 'rooms', 'engine', 'encounters', 'icons'].map((m) => import(`/${m}.mjs`)))
    const decode = async (blob) => {
      const bitmap = await createImageBitmap(blob)
      const c = new OffscreenCanvas(bitmap.width, bitmap.height).getContext('2d', { willReadFrequently: true })
      c.drawImage(bitmap, 0, 0)
      return match.imageData(c.getImageData(0, 0, bitmap.width, bitmap.height))
    }
    const all = await match.loadTemplates(async (p) => decode(await (await fetch(p)).blob()))
    const cards = all.filter((t) => t.kind === 'room').map((t) => ({ ...t, pts: t.smoothed }))
    return (kit = { match, rooms, engine, encounters, icons, decode, cards })
  }

  // Клетка, куда игра разрешает поставить карту: тонкая зелёная рамка и слабое свечение от краёв.
  // Смотрим средний цвет: у пустой клетки он серый, у комнат и дорог красного больше, чем зелёного.
  function green({ w, h, pixels }, cx, cy, dx, dy) {
    const sum = [0, 0, 0]
    let all = 0
    for (let y = Math.ceil(cy - dy); y <= cy + dy; y++)
      for (let x = Math.ceil(cx - dx); x <= cx + dx; x++) {
        if (x < 0 || y < 0 || x >= w || y >= h || Math.abs(y - cy) / dy + Math.abs(x - cx) / dx > 1) continue
        const k = 4 * (y * w + x)
        for (let c = 0; c < 3; c++) sum[c] += pixels[k + c]
        all++
      }
    return !!all && (sum[1] - sum[2]) / all > 6 && (sum[1] - sum[0]) / all > 1
  }

  // before: прошлый снимок этих же наград. Подсказка карты закрывает часть храма, поэтому клетки собираем с нескольких снимков.
  async function readRewards(blob, before) {
    const k = await recognizer()
    const image = await k.decode(blob)
    const s = image.w / scan.raw.width
    const g = Object.fromEntries(Object.entries(scan.raw.geometry).map(([n, v]) => [n, v * s]))
    const cards = []
    for (let row = -11; row <= 11; row++) {
      const y = g.y + 8 * g.dy + row * 1.035 * g.dx
      if (y < g.dx || y > image.h - g.dx) continue
      const [name, score, x0, y0] = k.match.bestMatch(image, k.cards, g.x - 13.03 * g.dx, y,
        [0.74, 0.8, 0.86, 0.92].map((r) => r * g.dx), Math.ceil(g.dx * 0.12))
      const id = k.cards.find((t) => t.name === name).id
      if (score > 0.7 && k.rooms.restricted.includes(id))
        cards.push({ id, spot: [x0 / image.w, y0 / image.w, (2.2 * g.dx) / image.w] })
    }
    const old = (before?.cards || []).map((c) => c.id)
    const same = cards.every(({ id }) => {
      const n = old.indexOf(id)
      if (n >= 0) old.splice(n, 1)
      return n >= 0
    })
    if (!same) before = null
    if (cards.length < (before ? 1 : 2)) return null
    const hidden = scan.raw.hidden || []
    const board = Array.from({ length: 81 }, (_, i) => scan.raw.board[i] || (hidden.includes(i) && before?.board[i]) || null)
    const unseen = hidden.filter((i) => !board[i] && (!before || before.unseen.includes(i)))
    const tiles = (before?.tiles || []).filter((i) => !board[i])
    for (let i = 0; i < 81; i++) {
      if (board[i] || tiles.includes(i)) continue
      const cx = g.x + ((i % 9) - Math.floor(i / 9)) * g.dx
      const cy = g.y + ((i % 9) + Math.floor(i / 9)) * g.dy
      if (green(image, cx, cy, g.dx * 0.94, g.dy * 0.94)) tiles.push(i)
    }
    return { cards, tiles, picks: [], board, unseen: unseen.filter((i) => !tiles.includes(i)) }
  }

  function planRewards() {
    const { rooms, engine, encounters, icons } = kit
    const { cards, tiles, picks } = rewards
    const icon = (id) => 'assets/' + icons.artwork[id] + '.webp'
    const name = (id) => rooms.rooms[id].name
    const at = (i) => 'ABCDEFGHI'[i % 9] + (Math.floor(i / 9) + 1)
    rewards.marks = []
    rewards.optional = []
    if (!tiles.length) {
      rewards.rows = [
        { text: 'Наведи в игре курсор на карту награды, чтобы в храме загорелись зелёные клетки, и сними храм ещё раз.', warn: true, icon: '' },
        ...cards.map((c) => ({ text: name(c.id), warn: false, icon: icon(c.id) })),
      ]
      return
    }
    const state = JSON.parse(localStorage.getItem('temple-solver-v1') || '{}')
    const board = Array.from({ length: 81 }, (_, i) => {
      const c = rewards.board[i]
      return c ? engine.tile(c.id, c.t || engine.minimum(c.id), c.mask ?? 15) : null
    })
    // На экране наград храм уже после забега. Планировщик сайта ждёт храм до него, с живым Архитектором у дороги:
    // нового закрываем заглушкой, а «побеждённого» ставим на пустую клетку, которую планировщик сам освободит.
    const real = board.findIndex((c) => c?.id === 'architect')
    if (real >= 0) board[real] = engine.tile('gems')
    const fake = board.findIndex((c, i) => {
      if (c || tiles.includes(i)) return false
      const next = board.slice()
      next[i] = engine.tile('architect')
      return engine.reachable(next).has(i)
    })
    if (fake >= 0) board[fake] = engine.tile('architect')
    else if (real >= 0) board[real] = engine.tile('architect')
    const event = { ...encounters.newEncounter('console', true), cards: cards.map(({ id }) => ({ id })), tiles, picks, review: true }
    const plan = encounters.planEncounter({ ...state, board, encounter: event })
    const mark = (m, n) => ({ i: m.i, n: n + 1, name: name(m.card.id), icon: icon(m.card.id), at: at(m.i), mask: 0, hint: '',
      card: cards[m.index].spot, pick: m.optional ? m.index : null })
    rewards.marks = plan.moves.map(mark)
    rewards.optional = (plan.optional || []).map((m) => ({ index: m.index, name: name(m.card.id), icon: icon(m.card.id), at: at(m.i) }))
    rewards.rows = plan.noSafeSlot ? [{ text: 'Royal Access не бери: безопасной клетки нет.', warn: true, icon: '' }]
      : plan.moves.length ? [] : [{ text: 'Обязательных наград нет, выбери по желанию.', warn: false, icon: '' }]
    if (state.rush && plan.moves.some((m) => m.card.id === 'access'))
      rewards.rows.unshift({ text: 'Royal Access ставь обязательно: без неё к Атзири не попасть.', warn: true, icon: icon('access') })
    if (rewards.unseen.length)
      rewards.rows.push({ text: 'Подсказка закрывает клетки: ' + rewards.unseen.length + '. Наведи на карту выше или ниже, чтобы проверить и их.', warn: true, icon: '' })
  }

  // ---------- снимок ----------
  // Ответы про босса не нужны: храм после забега видно на самом снимке.
  async function settle() {
    for (let n = 0; n < 4; n++) {
      const b = $('.controls [data-act="exitEvent"]') || $('.controls [data-act="skipBoss"]')
      if (!b) return
      b.click()
      await sleep(40)
    }
  }

  // отдаём снимок сайту и ждём предпросмотр
  async function read(blob) {
    if (modal().open) modal().close()
    await sleep(30)
    modal().innerHTML = '' // иначе за ответ примется прошлый предпросмотр
    const files = new DataTransfer()
    files.items.add(new File([blob], 'temple.png', { type: blob.type || 'image/png' }))
    scan = null
    document.body.dispatchEvent(new ClipboardEvent('paste', { clipboardData: files, bubbles: true }))
    const seen = await until(() => $('.capture-preview', modal()) || $('.capture [role="alert"]', modal()))
    if (!seen) return 'Сайт не ответил. Попробуй ещё раз.'
    if (seen.matches('.capture-preview')) return ''
    modal().close()
    return 'Храм не найден. Открой консоль храма так, чтобы был виден Атзири или вход.'
  }

  // после чтения снимка: спорная плитка, применение, расчёт хода
  async function proceed() {
    const go = $('.capture-actions .primary', modal())
    if (!go || go.disabled) {
      const why = text($('.capture .warning', modal()))
      if (!why) {
        quit()
        return say('Ничего не изменилось.')
      }
      picking = true
      return say(/duplicate/.test(why) ? 'Что-то прочитано неверно: две одинаковые особые комнаты или лишняя карта. Нажми на неё.' : why, 'warn')
    }
    if (go.dataset.shot === 'check') {
      fixing = true
      picking = false
      const spots = [...modal().querySelectorAll('[data-shot].check')]
      const first = spots.find((b) => b.dataset.shot.startsWith('board:')) || spots[0]
      if (first) open(first.dataset.shot) // сразу к спорной плитке
      await sleep(30)
      return say('')
    }
    fixing = picking = false
    const covered = scan?.hidden || 0
    const solving = go.hasAttribute('data-solve')
    live = null
    go.click() // руку запомнит обработчик клика ниже
    if (!solving) {
      await sleep(60)
      const save = $('.controls [data-act="saveRun"], .controls .primary[data-act="unchanged"]')
      if (save && !save.disabled) save.click()
      await sleep(60)
      const solve = $('.controls [data-act="solve"]')
      if (solve && !solve.disabled) solve.click()
      await sleep(60)
    }
    if (!reviewing()) {
      stuck = true
      return say('Снимок принят, но для расчёта нужен ещё шаг: нажми кнопку ниже.', 'warn')
    }
    const ready = await until(() => $('.controls .actions') || $('.controls .primary[data-act="edit"]'), 40000)
    if (!ready) return say('Расчёт затянулся. Попробуй снять ещё раз.', 'warn')
    say(covered ? 'Подсказка закрыла ' + covered + ' плиток. Убери курсор с храма и сними ещё раз.' : '', covered ? 'warn' : 'info')
  }

  let queued = false // F7 нажали, пока читался прошлый снимок
  async function runScan(again = false) {
    if (busy) {
      queued = queued || !again
      return
    }
    busy = true
    kept = again ? scan : null
    stuck = picking = fixing = false
    const before = rewards
    rewards = null
    try {
      const blob = await (await fetch('/__shot?' + Date.now())).blob()
      if (modal().open) modal().close()
      await settle()
      let error = await read(blob)
      if (error) return say(error, 'error')
      const hand = scan.hand
      if (!hand.length && !again) {
        const found = await readRewards(blob, before)
        if (found) {
          rewards = found
          modal().close()
          planRewards()
          return say('')
        }
        if (before) {
          modal().close()
          return say('Награды разложены, закрывай консоль.')
        }
        if (reviewing()) {
          live = { items: (scan.raw.inventory?.items || []).filter(Boolean), board: scan.raw.board }
          modal().close()
          return say('Карт больше нет, запускай храм. После забега сними снова.')
        }
      }
      // Новая рука = прошлый ход сыгран. Та же рука или её остаток = повторный снимок этого хода.
      const isNew = !again && hand.length && !(lastHand && subset(hand, lastHand))
      if (isNew && !$('#shotFinished', modal()) && reviewing()) {
        // в прошлом ходу был босс: закрываем ход и читаем снимок заново
        modal().close()
        $('.controls [data-act="confirm"]')?.click()
        await sleep(60)
        await settle()
        error = await read(blob)
        if (error) return say(error, 'error')
      }
      const followed = $('#shotFinished', modal())
      if (followed && !followed.checked && isNew) followed.click()
      await sleep(30)
      if (again) {
        picking = true
        return say('')
      }
      await proceed()
    } catch (e) {
      say('Ошибка: ' + e.message, 'error')
    } finally {
      busy = false
      if (queued) {
        queued = false
        setTimeout(runScan, 0)
      }
    }
  }

  // ---------- кнопки панели ----------
  const MODES = ['farm', 'smithies', 'rush']
  const ALLOWED = [...MODES, 'clean', 'undo', 'view:plan', 'view:goal']

  async function choose(act) {
    if (act === 'clean') {
      clean = true
      act = 'farm'
      if ($('.strategy .active')?.dataset.act === 'farm') return report()
    } else if (MODES.includes(act)) {
      const was = clean
      clean = false
      if (was && $('.strategy .active')?.dataset.act === act) return report()
    }
    if (!rewards && act.startsWith('view:') && !reviewing()) return
    const b = $(`[data-act="${act}"]`)
    if (!b || b.disabled) return report() // сейчас не сменить: программа повторит после снимка
    b.click()
    await sleep(60)
    const solve = $('.controls [data-act="solve"]') // карты уже есть: считаем сразу
    if (MODES.includes(act) && solve && !solve.disabled && $('#hand .chip')) solve.click()
    if (rewards) planRewards()
    report()
  }

  function press(kind) {
    if (busy) return
    if (kind.startsWith('pick:')) {
      if (!rewards) return
      const n = Number(kind.slice(5))
      rewards.picks = rewards.picks.includes(n) ? rewards.picks.filter((p) => p !== n) : [...rewards.picks, n]
      planRewards()
      return report()
    }
    if (kind === 'fix') return scan ? runScan(true) : say('Сначала сними храм.')
    if (modal().open) {
      if (editor() || targets()) return correct(kind).catch((e) => say('Ошибка: ' + e.message, 'error'))
      modal().close()
    }
    if (!/^(edit|type|mask|tier|source):|^(save|clear|keep|back|apply|cancel)$/.test(kind)) stuck = false
    if (ALLOWED.includes(kind)) return choose(kind)
    if (kind !== 'alt' && kind !== 'done') return // правка уже закрыта, лишнего не нажимаем
    const b = kind === 'alt' ? alternative() : primary()
    if (!b || b.disabled) return say('Сейчас нажимать нечего.')
    b.click()
    setTimeout(() => report(), 80)
  }

  addEventListener('DOMContentLoaded', () => {
    // поправил плитку: идём к следующей или сразу считаем
    document.addEventListener('click', (e) => {
      if (!fixing || picking || !e.target.closest?.('[data-shot="save"], [data-shot="clear"], [data-shot="keep"]')) return
      setTimeout(async () => {
        if (busy || !$('.capture-preview', modal())) return
        busy = true
        try { await proceed() } catch (err) { say('Ошибка: ' + err.message, 'error') } finally { busy = false }
      }, 30)
    })
    // снимок принят, программой или вручную после правки: запоминаем карты этого хода
    document.addEventListener('click', (e) => {
      if (!e.target.closest?.('[data-shot="apply"], [data-shot="only"]') || !scan?.hand.length) return
      lastHand = scan.hand
      localStorage.setItem('bridge-hand', JSON.stringify(lastHand))
    }, true)
    let timer
    new MutationObserver(() => {
      clearTimeout(timer)
      timer = setTimeout(() => busy || report(), 80)
    }).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'open', 'hidden', 'disabled'] })
    const events = new EventSource('/__events')
    events.onopen = () => { sent = ''; report() }
    events.onmessage = ({ data }) => (data === 'scan' ? runScan() : press(data))
  })
})()
