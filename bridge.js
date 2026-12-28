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
  let lastHand = JSON.parse(localStorage.getItem('bridge-hand') || 'null')
  let busy = false
  let fixing = false
  let picking = false // ждём, на какую клетку нажмут для правки
  let kept = null // правим тот же снимок: уже сделанные правки сохраняем
  let stuck = false // сайт ждёт действия, которое снимок сам не закрыл
  const ids = {} // название комнаты на сайте -> id
  import('/rooms.mjs').then(({ rooms }) => { for (const id in rooms) ids[rooms[id].name] = id })
  let solver = null
  Promise.all(['engine', 'state', 'rooms', 'layouts', 'target'].map((m) => import(`/${m}.mjs`))).then(([engine, state, rooms, layouts, target]) => { solver = { engine, state, layouts, target, ...rooms } })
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
        scan = {
          raw: data,
          altar: !!data.hand?.items.some((c) => c?.id === 'sacrificial'), // карта Sacrifice Room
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

  const placing = (marks) => marks.some((m) => !m.up) // в плане есть что поставить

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

  // Карта Sacrifice Room: убирает комнату и поднимает уровень Sacrificial Chamber. Её применяют последней, когда комнаты
  // из руки уже стоят: жертву сайт ищет на достроенном храме. Выбор сделан его планировщиком при чтении снимка (FIXES в temple.py).
  function sacrifice() {
    const { engine, rooms } = solver
    const { board, altar, best, ask, later } = window.sacrificed || {}
    const say = (text, clear = []) => ({ row: { text, warn: true, icon: 'assets/' + art?.artwork.sacrificial + '.webp' }, clear })
    if (later) return say('Карту Sacrifice Room оставь напоследок: сначала разложи комнаты.')
    if (!board) return say('Карту Sacrifice Room не применяй: нет подключённого Sacrificial Chamber ниже III.')
    if (best === undefined) return say('Карту Sacrifice Room не применяй: выгодной комнаты нет.')
    if (ask) return say('Возьми карту Sacrifice Room: игра выделит, что можно отдать, и я скажу, что выбрать.')
    const at = (i) => rooms[board[i].id].name + ' на ' + engine.coord(i)
    return say('Карта Sacrifice Room: отдай ' + at(best) + ', ' + at(altar) + ' станет ' + 'I'.repeat(board[altar].t + 1) + '.', [{ i: best }])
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

  // Сколько комнат уже стоит так, как в готовом храме. Схему и счёт берём у сайта. Своей цепочке схема не нужна:
  // там сайт считает подключённые комнаты до цели.
  let grown = { key: '', value: null }
  function progress(marks) {
    const state = { ...saved(), hand: [] }
    if (state.rush || !state.board) return null
    const key = JSON.stringify([state.board, state.inventory, state.smithies, state.layout, state.snake, state.atlasReady, marks.map((m) => [m.i, m.name])])
    if (grown.key === key) return grown.value
    const { engine, layouts, target, restricted } = solver
    const chain = engine.chainFor(state.board, state)
    const cells = target.layoutOf(state) || (chain && !chain.adaptive ? layouts.layoutCells(chain.plan) : null)
    const wanted = new Set(cells ? target.roomsIn(cells) : [])
    const right = (board) => {
      const active = engine.reachable(board)
      const fits = cells ? (c, i) => wanted.has(i) && target.isMatch(cells[i], c) : (c) => c && !['path', 'architect', 'sacrificial', ...restricted].includes(c.id)
      return board.flatMap((c, i) => (active.has(i) && fits(c, i) ? [i] : []))
    }
    const now = right(state.board)
    const total = cells ? target.layoutStatus(state.board, cells).total : state.farm.target
    const value = { kind: cells ? (state.smithies || chain?.plan.forges ? 'smithies' : 'snake') : 'rooms', done: now.length, total, gain: right(built(state, marks)).filter((i) => !now.includes(i)) }
    grown = { key, value }
    return value
  }

  // Сумка полная: что выбросить ради нового медальона, по порядку. Выбирает сайт, мы лишь спрашиваем его несколько раз подряд.
  let spared = {}
  let spare = []
  let grew = null
  function spares(left, marks) {
    if (left.length < 6 || !solver) return []
    const state = saved()
    const key = JSON.stringify([left, state.board, state.rush, state.smithies, state.atlasReady, marks.map((m) => [m.i, m.name])])
    if (spared.key === key) return spared.list
    const board = built(state, marks)
    const items = [...left]
    const list = []
    const add = (item, why) => { items.splice(items.lastIndexOf(item), 1); list.push({ item, why }) }
    const shown = $('.controls [data-act^="spare:"]') // первый совет сайта уже на странице
    const first = shown && state.inventory[Number(shown.dataset.act.split(':')[1])]
    if (first && items.includes(first)) add(first, text($('small', shown)).replace(/^6\/6 · /, ''))
    while (list.length < 3) {
      const next = solver.state.spareMedallion({ ...state, board, inventory: [...items, ...Array(6 - items.length).fill('-')] })
      if (!next) break
      add(next.item, next.reason)
    }
    spared = { key, list }
    return list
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
    // в руке только эта карта: решать больше нечего, сайт расчёт не открывает
    const alone = scan?.altar && !reviewing() && !guided && saved().phase === 'plan' && !saved().hand.length
    if (alone) Object.assign(body, { view: 'plan', primary: '', alt: '' })
    if (scan?.altar && body.view === 'plan' && !rewards && !open && solver && (alone || reviewing()) && !body.loading) {
      const { row, clear } = sacrifice()
      const later = !!window.sacrificed?.later
      body.rows = later ? [...body.rows, row] : [row, ...body.rows]
      body.clear = clear
      if (window.sacrificed && !(later && placing(body.marks))) body.altar = window.sacrificed.seen // оверлей ждёт зелёных рамок
      if (window.sacrificed?.ask) Object.assign(body, { rows: [row], marks: [], medals: [], route: [] }) // от жертвы зависит весь ход
    }
    body.bag = pouch(body)
    if (body.view === 'plan' && !rewards && !body.loading) spare = spares(body.bag || [], body.marks)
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
    if (!reviewing() && scan?.altar && !saved().hand.length) return say('')
    if (!reviewing()) {
      stuck = true
      return say('Снимок принят, но для расчёта нужен ещё шаг: нажми кнопку ниже.', 'warn')
    }
    const ready = await until(() => $('.controls .actions') || $('.controls .primary[data-act="edit"]'), 40000)
    if (!ready) return say('Расчёт затянулся. Попробуй снять ещё раз.', 'warn')
    // ставить больше нечего: теперь очередь карты Sacrifice Room, считаем тот же снимок с ней
    const turn = scan?.altar && !rewards && window.sacrificed?.later
    if (turn && !placing(boardMarks(false)) && primary()?.dataset.act !== 'reroll') {
      const old = giving
      window.last = turn
      giving = true
      kept = scan
      try {
        const error = await read(await (await fetch('/__shot?' + Date.now())).blob())
        if (error) return say(error, 'error')
        return await proceed()
      } finally {
        giving = old
      }
    }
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

  // Игра выделила комнаты для карты Sacrifice Room, или сменился режим: считаем тот же снимок заново.
  async function give(tiles) {
    if (busy) return setTimeout(give, 100, tiles)
    if (!scan?.altar || rewards) return
    if (tiles) {
      window.given = { tiles, key: null }
      window.last = window.sacrificed?.later || window.last // карту уже взяли: дальше не откладываем
    } else window.last = null
    busy = giving = true
    kept = scan
    try {
      const blob = await (await fetch('/__shot?' + Date.now())).blob()
      if (modal().open) modal().close()
      await settle()
      const error = await read(blob)
      if (error) say(error, 'error')
      else await proceed()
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
    // сайт обновился: перезагружаемся, когда не заняты снимком и правкой
    const reload = () => (busy || modal().open || rewards ? setTimeout(reload, 1000) : location.reload())
    events.onmessage = ({ data }) => (data === 'scan' ? runScan() : data === 'reload' ? reload() : data.startsWith('give:') ? give(data.slice(5).split(',').map(Number)) : press(data))
  })
})()
