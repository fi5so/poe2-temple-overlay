// Мост между сайтом Temple Solver и temple.py: принимает снимки, жмёт кнопки сайта, отдаёт план для оверлея.
(() => {
  if (location.search !== '?overlay') return // слушается программу только её собственная страница
  const $ = (s, root = document) => root.querySelector(s)
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const saved = () => JSON.parse(localStorage.getItem('temple-solver-v1') || '{}') // состояние сайта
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
  let busy = false
  let fixing = false
  let picking = false // ждём, на какую клетку нажмут для правки
  let kept = null // считаем тот же снимок: уже сделанные правки сохраняем
  let fixed = null // что было прочитано до правки: вернём, если её отменили
  let stuck = false // сайт ждёт действия, которое снимок сам не закрыл
  const ids = {} // название комнаты на сайте -> id
  import('/rooms.mjs').then(({ rooms }) => { for (const id in rooms) ids[rooms[id].name] = id })
  let solver = null
  Promise.all(['engine', 'rooms', 'snake'].map((m) => import(`/${m}.mjs`))).then(([engine, rooms, snake]) => { solver = { engine, snake, ...rooms } })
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
        if (kept) for (const key of ['board', 'hand', 'inventory', 'uncertain', 'rivals', 'hidden', 'rewards', 'lit']) data[key] = kept.raw[key]
        // список медальонов виден целиком: один-два медальона это не «обрезанный список»
        if (data.inventory) data.inventory.partial = false
        else data.inventory = { items: [], positions: [], partial: false }
        scan = {
          raw: data,
          altar: !!data.hand?.items.some((c) => c?.id === 'sacrificial'), // карта Sacrifice Room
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

  const placing = (marks) => marks.some((m) => !m.up) // в плане есть что поставить

  const LISTS = ['Loot this run', 'Behind the Architect', 'Loot behind Royal Access', 'Worth running', 'Run these to reach the Architect', 'Run these to reach Atziri']
  function advice() {
    const rows = []
    const add = (el, warn) => {
      const line = text(el)
      if (line) rows.push({ text: line, warn, icon: el.matches('.use') || $('.use', el) ? src(el) : '' })
    }
    if (reviewing()) {
      for (const el of $('.controls .actions')?.children || []) {
        const title = el.matches('.chips') ? text(el.previousElementSibling) : ''
        if (LISTS.includes(title)) rows.push({ text: title + ': ' + [...el.children].map((c) => text($(':scope > span', c) || c)).join(', '), warn: title.startsWith('Loot'), icon: src(el) })
        // про карту Sacrifice Room говорим сами, «не подошло в игре» нажимать не из чего
        if (el.matches('.move, .order, .chips, .sacrifice, .refusals')) continue
        if (el.matches('.preserve')) for (const d of el.querySelectorAll(':scope > div')) add(d, true)
        else if (el.matches('.waystone')) rows.push({ text: text($('button', el)), warn: false, icon: src(el) })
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
    if (!picking || !scan || !solver) return null
    const { engine, rooms, roman } = solver
    const { raw } = scan
    const called = (c) => !c ? '' : typeof c === 'string' ? (c.startsWith('add:') ? 'Uromoti · ' + rooms[c.slice(4)].name : c)
      : rooms[c.id].name + (c.id !== 'path' && rooms[c.id].max > 1 && c.t ? ' ' + ['', 'I', 'II', 'III', 'IV'][c.t] : '')
    const one = (key, i, name, lost) => ({ act: key + ':' + i, key, spot: place(key, i), title: name, empty: / · Empty$/.test(name), check: lost })
    const list = Array.from({ length: 81 }, (_, i) => i).filter((i) => i !== 76).map((i) => {
      const hidden = raw.hidden?.includes(i)
      const lost = raw.uncertain.includes(i) && !raw.board?.[i]
      return one('board', i, engine.coord(i) + ' · ' + (hidden ? 'Hidden by tooltip' : lost ? 'Check tile' : called(raw.board?.[i]) || 'Empty'), lost)
    })
    for (const key of ['hand', 'inventory']) (raw[key]?.items || []).forEach((c, i) => list.push(one(key, i, called(c) || 'Check slot ' + (i + 1), !c)))
    return list.filter((t) => t.spot)
  }

  // Сайт сам спрашивает про место, которое не распознал. Чтобы он спросил про нужное, стираем прочитанное и отдаём снимок ещё раз.
  async function open(act) {
    const [key, n] = act.split(':')
    const i = Number(n)
    const raw = { ...scan.raw, board: { ...scan.raw.board }, uncertain: scan.raw.uncertain.filter((j) => j !== i || key !== 'board') }
    for (const k of ['hand', 'inventory']) if (raw[k]) raw[k] = { ...raw[k], items: [...raw[k].items] }
    if (key === 'board') {
      delete raw.board[i]
      raw.uncertain.push(i)
      raw.hidden = (raw.hidden || []).filter((j) => j !== i)
    } else raw[key].items[i] = null
    fixed ??= scan
    kept = { ...scan, raw }
    picking = false
    await again()
  }

  // тот же снимок ещё раз: с правкой, с другой жертвой или в другом режиме
  async function again() {
    const error = await read(await (await fetch('/__shot?' + Date.now())).blob())
    return error ? say(error, 'error') : proceed()
  }

  function quit() {
    picking = false
    current = null
    if (fixed) scan = fixed
    fixed = null
    if (modal().open) modal().close()
  }

  async function correct(kind) {
    const [cmd, ...rest] = kind.split(':')
    const value = rest.join(':')
    if (cmd === 'cancel') { quit(); return say('') }
    if (cmd === 'edit' || cmd === 'apply') {
      busy = true
      window.fresh = true
      try {
        if (cmd === 'edit') return await open(value)
        picking = false
        return say('')
      } finally {
        window.fresh = busy = false
      }
    }
    if (cmd === 'back') { quit(); picking = true; return report() } // выбрать другую клетку
    const before = editor()
    if (!before) return
    if (cmd === 'type' || cmd === 'source') {
      const el = $(cmd === 'type' ? '#shotType' : '#shotSource', modal())
      el.value = value
      el.dispatchEvent(new Event('change', { bubbles: true }))
    } else {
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

  // Мешает ли Архитектор змейке, решает сайт. Мы добавляем только шанс: после убийства он встаёт на случайную пустую клетку.
  let judged = {}
  function tenant(rows) {
    if (!rows.some((r) => /^(Move|Fight) the Architect/.test(r.text))) return null
    const state = saved()
    const key = JSON.stringify([state.board, state.hand, state.inventory, state.farm, state.snake])
    if (judged.key !== key) judged = { key, row: moving(state, solver.engine) }
    return judged.row
  }
  function moving(state, { layoutFor, coord }) {
    const { board } = state
    const boss = board.findIndex((c) => c?.id === 'architect')
    if (boss < 0 || !layoutFor?.(state)?.moveBoss) return null
    const free = board.flatMap((c, i) => (c ? [] : [i]))
    const good = free.filter((i) => {
      const next = board.slice()
      next[i] = board[boss]
      next[boss] = null
      return !layoutFor({ ...state, board: next })?.moveBoss
    })
    const chance = Math.round((100 * good.length) / Math.max(1, free.length))
    return { text: 'Архитектор на ' + coord(boss) + ' мешает змейке: убей его, и он переедет. Шанс на место лучше: ' + chance + '%.', warn: true, icon: '' }
  }

  // Карта Sacrifice Room: убирает комнату и поднимает уровень Sacrificial Chamber. Кого отдать, решает сайт. Называем это последним:
  // игра обводит то, что можно отдать, только когда карту взяли. Клетки приходят в given.
  let given = null
  const offer = () => $('.controls .actions .sacrifice[data-act="cut"]')
  const victim = () => {
    const at = text($('strong', offer())).match(/^([A-I])([1-9])$/)
    return at ? 'ABCDEFGHI'.indexOf(at[1]) + (at[2] - 1) * 9 : -1
  }
  // что ставят до карты: комнаты под ней на странице встают на освободившееся место
  const before = (el) => !!(offer() && el.compareDocumentPosition(offer()) & Node.DOCUMENT_POSITION_FOLLOWING)
  function sacrifice(marks) {
    const { engine, rooms } = solver
    const { board } = saved()
    const say = (text, clear = [], more = {}) => ({ row: { text, warn: true, icon: 'assets/' + art?.artwork.sacrificial + '.webp' }, clear, ...more })
    const early = [...document.querySelectorAll('.controls .move')].filter((el) => !offer() || before(el))
    if (placing(marks) && early.length) return say('Карту Sacrifice Room оставь напоследок: сначала разложи комнаты.', [], { later: true })
    const altar = board.findIndex((c) => c?.id === 'sacrifice')
    if (altar < 0 || !engine.reachable(board).has(altar)) return say('Карту Sacrifice Room не применяй: нет подключённого Sacrificial Chamber.')
    if (!offer()) return say('Карту Sacrifice Room не применяй: выгодной комнаты нет.')
    if (!given) return say('Возьми карту Sacrifice Room: игра выделит, что можно отдать, и я скажу, что выбрать.', [], { ask: true })
    const i = victim()
    const at = (j) => rooms[board[j].id].name + ' на ' + engine.coord(j)
    const { t } = board[altar]
    return say('Карта Sacrifice Room: отдай ' + at(i) + (t < 3 ? ', ' + at(altar) + ' станет ' + 'I'.repeat(t + 1) : '') + '.', [{ i }])
  }
  // Сайт выбрал клетку, которую игра не обвела: жмём его же «Not offered in game», и он выбирает другую.
  async function haggle() {
    for (let n = 0; given && offer() && n < 60; n++) {
      const i = victim()
      if (given.includes(i)) return
      offer().click()
      const b = await until(() => $(`[data-act="unoffered:${i}"]`, modal()), 2000)
      if (!b) return
      b.click()
      if (!(await until(ready, 20000))) return
    }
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
    const left = [...(live?.items || saved().inventory || [])]
    const drop = (item) => left.includes(item) && left.splice(left.indexOf(item), 1)
    for (const r of body.rows) for (const k in art?.medallionArt || {}) if (k !== 'add' && r.icon?.endsWith('/' + art.medallionArt[k] + '.webp')) drop(k)
    if (!live) for (const m of body.marks) if (m.hint?.startsWith('Use')) drop('add:' + ids[m.name])
    return (bag = left)
  }

  // храм после того, как встанут все карты из плана
  function built(state, marks) {
    const { engine } = solver
    let { board } = state
    for (const m of marks) if (m.n && ids[m.name] && !board[m.i]) board = engine.place(board, m.i, engine.tile(ids[m.name], engine.minimum(ids[m.name]), m.mask || 15), engine.atlasRules(state).cap)
    return board
  }

  // Сколько уже собрано. Готовой схемы у сайта больше нет: змейка растёт из того, что есть, до самого Архитектора.
  // Путь до него берём у сайта. В кузницах змейки нет, там считаем комнаты: на 30 храм без змейки, по словам сайта, перестаёт расти.
  let grown = { key: '', value: null }
  function progress(marks) {
    const state = saved()
    if (state.rush || !state.board) return null
    const key = JSON.stringify([state.board, state.smithies, state.snake, state.atlasReady, marks.map((m) => [m.i, m.name])])
    if (grown.key === key) return grown.value
    const { engine, snake } = solver
    const look = (board) => {
      const found = engine.atlasRules(state).snake && snake.findSnake(board)
      if (!found) return { stands: [...engine.reachable(board)].filter((i) => !['path', 'architect'].includes(board[i].id)), total: 30 }
      const stands = found.arms.flatMap(snake.builtTiles).filter((i) => board[i].id !== 'path')
      return { stands, total: stands.length + found.arms.flatMap(({ tiles, built }) => tiles.slice(built)).length }
    }
    const now = look(state.board)
    const after = look(built(state, marks))
    const value = { kind: state.smithies || !engine.atlasRules(state).snake ? 'rooms' : 'snake', done: now.stands.length, total: Math.max(now.total, now.stands.length),
      gain: after.stands.filter((i) => !now.stands.includes(i)) }
    grown = { key, value }
    return value
  }

  // Сумка полная: что выбросить ради нового медальона. Первое слово за сайтом, остальное добавит temple.py.
  let spare = []
  let grew = null
  function spares(left) {
    if (left.length < 6) return []
    const { inventory } = saved()
    return [...document.querySelectorAll('.controls .actions > [data-act^="spare:"]')].map((b) => ({
      item: inventory[Number(b.dataset.act.split(':')[1])], why: text($('small', b)) })).filter((m) => left.includes(m.item))
  }

  let sent = ''
  let giving = false // пересчёт того же снимка: промежуточное не показываем
  function report(extra = {}) {
    const app = $('#app')
    if (!app || !$('.controls h2') || (giving && !extra.done)) return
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
      loading: !!view && !!$('.controls [role="status"]:not(.heard)'),
      marks: showing ? boardMarks(future) : [],
      rows: showing || !guided ? advice() : [],
      route: showing ? cells.flatMap((c, i) => (c.classList.contains('bossRoute') ? [[i, c.classList.contains('filled') ? 1 : 0]] : [])) : [],
      rooms: showing ? cells.slice(0, 81).flatMap((c, i) => (c.classList.contains('filled') ? [i] : [])) : [],
      // «готово», ответы про босса и сверка не нужны: всё это делает следующий снимок
      primary: open || main?.disabled || (!stuck && (guided || !['solve', 'reroll'].includes(act))) ? '' : text(main),
      alt: open || guided || !alternative() ? '' : text(alternative()),
      dialog: open ? text($('#dialogtitle')) : '',
      edit: open ? editor() : null,
      pick: targets(),
      geometry,
      ...(rewards ? { rewards: true, unseen: rewards.unseen.length, marks: rewards.marks, optional: rewards.optional, rows: rewards.rows, route: [], rooms: [], view: '', undo: false, primary: '', alt: '', title: 'Rewards', loading: false } : {}),
      atlas: !!saved().atlasReady,
      ...extra,
    }
    if (live && body.view === 'plan' && !rewards) {
      body.rows = body.rows.filter((r) => !pressed(r))
      const still = medals(body.rows)
      body.marks = body.marks.filter((m) => !m.up || still.some((t) => t.i === m.i))
    }
    body.medals = body.view === 'plan' ? medals(body.rows) : []
    if (body.view === 'plan' && body.mode === 'farm' && !rewards && !open && solver && reviewing()) {
      const row = tenant(body.rows)
      if (row) body.rows = [...body.rows.filter((r) => r.text !== 'Move the Architect'), row]
    }
    if (scan?.altar && body.view === 'plan' && !rewards && !open && !picking && solver && reviewing() && !body.loading) {
      const { row, clear, ask, later } = sacrifice(body.marks)
      body.rows = later ? [...body.rows, row] : [row, ...body.rows]
      body.clear = clear
      if ((offer() || given) && !later) body.altar = given || [] // оверлей ждёт зелёных рамок: подсказка игры могла закрыть часть
      if (ask) Object.assign(body, { rows: [row], marks: [], medals: [], route: [] }) // от жертвы зависит весь ход
    }
    body.bag = pouch(body)
    if (body.view === 'plan' && !rewards && !body.loading) spare = spares(body.bag || [])
    body.spare = spare
    if (body.view === 'plan' && !rewards && !guided && !body.loading && solver) grew = progress(body.marks)
    body.progress = showing && !rewards ? grew : null
    if (body.progress) body.rows = body.rows.filter((r) => !r.text.startsWith('Build your Snake ·')) // это уже в счётчике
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
    const [rooms, engine, encounters, icons] = await Promise.all(['rooms', 'engine', 'encounters', 'icons'].map((m) => import(`/${m}.mjs`)))
    return (kit = { rooms, engine, encounters, icons })
  }

  // last: прошлый снимок этих же наград. Подсказка карты закрывает часть храма, поэтому клетки собираем с нескольких снимков.
  async function readRewards(last) {
    await recognizer()
    const { raw } = scan
    const w = raw.width
    const cards = raw.rewards.items.flatMap((c, i) => {
      const p = raw.rewards.positions[i]
      return c ? [{ id: c.id, spot: [p.x / w, p.y / w, p.size / w] }] : []
    })
    const old = (last?.cards || []).map((c) => c.id)
    const same = cards.every(({ id }) => {
      const n = old.indexOf(id)
      if (n >= 0) old.splice(n, 1)
      return n >= 0
    })
    if (!same) last = null
    const hidden = raw.hidden || []
    const board = Array.from({ length: 81 }, (_, i) => raw.board?.[i] || (hidden.includes(i) && last?.board[i]) || null)
    const tiles = [...new Set([...(last?.tiles || []), ...(raw.lit || [])])].filter((i) => !board[i])
    const unseen = hidden.filter((i) => !board[i] && !tiles.includes(i) && (!last || last.unseen.includes(i)))
    return { cards, tiles, picks: [], board, unseen }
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
    const state = saved()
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
  const ready = () => reviewing() && $('.controls .actions') && !$('.controls [role="status"]:not(.heard)')

  // Отдаём снимок сайту. Он читает его и сразу применяет, а если места не распознал, спрашивает про них по одному.
  async function read(blob) {
    if (modal().open) modal().close()
    await sleep(30)
    modal().innerHTML = '' // иначе за ответ примется прошлый вопрос
    const files = new DataTransfer()
    files.items.add(new File([blob], 'temple.png', { type: blob.type || 'image/png' }))
    scan = null
    document.body.dispatchEvent(new ClipboardEvent('paste', { clipboardData: files, bubbles: true }))
    const trouble = () => $('.capture [role="alert"]', modal())
    if (!(await until(() => trouble() || (scan && (!modal().open || $('#shotType', modal())))))) return 'Сайт не ответил. Попробуй ещё раз.'
    if (!trouble()) return ''
    if (scan?.raw.rewards) return '' // награды считаем сами: сайт ждёт, что ему показывали и прошлый ход
    const why = text(trouble())
    modal().close()
    return why.startsWith('No temple found') ? 'Храм не найден. Открой консоль храма так, чтобы был виден Атзири или вход.' : why
  }

  // после чтения снимка: спорное место или расчёт хода
  async function proceed() {
    const asked = modal().open && $('#shotType', modal()) && text($('#dialogtitle')).match(/^What’s at (?:([A-I])([1-9])|(card|medallion) (\d+))\?$/)
    fixing = !!asked
    if (asked) {
      current = asked[1] ? ['board', 'ABCDEFGHI'.indexOf(asked[1]) + (asked[2] - 1) * 9] : [asked[3] === 'card' ? 'hand' : 'inventory', asked[4] - 1]
      return say('')
    }
    if (modal().open) {
      const why = text($('.capture [role="alert"]', modal()))
      modal().close()
      return say(why || 'Сайт не ответил. Попробуй ещё раз.', 'error')
    }
    current = fixed = null
    const covered = scan?.hidden || 0
    if (!reviewing()) {
      if (!scan?.hand.length) return say('Карт больше нет, запускай храм. После забега сними снова.')
      stuck = true
      return say('Снимок принят, но для расчёта нужен ещё шаг: нажми кнопку ниже.', 'warn')
    }
    if (!(await until(ready, 40000))) return say('Расчёт затянулся. Попробуй снять ещё раз.', 'warn')
    if (!scan?.hand.length) return say('Карт больше нет, запускай храм. После забега сними снова.')
    await haggle()
    say(covered ? 'Подсказка закрыла ' + covered + ' плиток. Убери курсор с храма и сними ещё раз.' : '', covered ? 'warn' : 'info')
  }

  let queued = false // F7 нажали, пока читался прошлый снимок
  async function runScan() {
    if (busy) {
      queued = true
      return
    }
    busy = true
    kept = fixed = given = null
    stuck = picking = fixing = false
    const last = rewards
    rewards = null
    try {
      const error = await read(await (await fetch('/__shot?' + Date.now())).blob())
      if (error) return say(error, 'error')
      if (scan.raw.rewards) {
        rewards = await readRewards(last)
        if (modal().open) modal().close()
        planRewards()
        return say('')
      }
      if (last && !scan.hand.length) {
        if (modal().open) modal().close()
        return say('Награды разложены, закрывай консоль.')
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

  // Игра выделила комнаты для карты Sacrifice Room, или сменился режим: считаем тот же снимок заново.
  async function give(tiles) {
    if (busy) return setTimeout(give, 100, tiles)
    if (!scan?.altar || rewards || modal().open) return
    given = tiles || null
    busy = giving = true
    kept = scan
    try {
      await again()
    } catch (e) {
      say('Ошибка: ' + e.message, 'error')
    } finally {
      busy = giving = false
      report()
      if (queued) {
        queued = false
        setTimeout(runScan, 0)
      }
    }
  }

  // ---------- кнопки панели ----------
  const MODES = ['farm', 'smithies', 'rush']
  const ALLOWED = [...MODES, 'undo', 'view:plan', 'view:goal']

  async function choose(act) {
    if (!rewards && act.startsWith('view:') && !reviewing()) return
    const b = $(`[data-act="${act}"]`)
    if (!b || b.disabled) return report() // сейчас не сменить: программа повторит после снимка
    b.click()
    await sleep(60)
    if (MODES.includes(act) && scan?.altar && !rewards) return give() // жертву для Sacrifice Room в другом режиме сайт выбирает заново
    const solve = $('.controls [data-act="solve"]') // карты уже есть: считаем сразу
    if (MODES.includes(act) && solve && !solve.disabled && $('#hand .chip')) solve.click()
    if (rewards) planRewards()
    report()
  }

  // «Взяты все 36 очков Атласа»: на сайте это кнопка в справке, без неё он не предлагает комнаты IV уровня
  function atlas(on) {
    if (!!saved().atlasReady === on || modal().open) return report()
    const b = document.createElement('button')
    b.dataset.act = 'ready'
    b.hidden = true
    document.body.append(b)
    b.click()
    b.remove()
    if (scan?.altar && !rewards) return give()
    setTimeout(report, 80)
  }

  function press(kind) {
    if (busy) return
    if (kind.startsWith('atlas:')) return atlas(kind === 'atlas:1')
    if (kind.startsWith('pick:')) {
      if (!rewards) return
      const n = Number(kind.slice(5))
      rewards.picks = rewards.picks.includes(n) ? rewards.picks.filter((p) => p !== n) : [...rewards.picks, n]
      planRewards()
      return report()
    }
    if (kind === 'fix') {
      if (!scan) return say('Сначала сними храм.')
      picking = true
      return report()
    }
    if (modal().open || picking) {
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
    // ответил про место: сайт спрашивает про следующее или сразу считает
    document.addEventListener('click', (e) => {
      if (!fixing || !e.target.closest?.('[data-shot="save"], [data-shot="clear"], [data-shot="keep"]')) return
      setTimeout(async () => {
        if (busy) return
        busy = true
        try { await proceed() } catch (err) { say('Ошибка: ' + err.message, 'error') } finally { busy = false }
      }, 30)
    })
    let timer
    new MutationObserver(() => {
      clearTimeout(timer)
      timer = setTimeout(() => busy || report(), 80)
    }).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'open', 'hidden', 'disabled'] })
    const events = new EventSource('/__events')
    events.onopen = () => { sent = ''; report() }
    // сайт обновился: перезагружаемся, когда не заняты снимком и правкой
    const reload = () => (busy || modal().open || rewards || picking ? setTimeout(reload, 1000) : location.reload())
    events.onmessage = ({ data }) => (data === 'scan' ? runScan() : data === 'reload' ? reload() : data.startsWith('give:') ? give(data.slice(5).split(',').map(Number)) : press(data))
  })
})()
