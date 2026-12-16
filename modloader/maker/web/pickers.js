// Pickers: cards (with pictures and filters), any named thing (packs, duelists, relics, decks), and the deck builder.
import { h, modal, fold, debounce } from './ui.js';
import { cardImage } from './api.js';
import { state } from './state.js';

export const card = id => state.cardById.get(Number(id));
export const cardByName = name => state.cardByName.get(name);
export const isMonster = c => /Monster/.test(c[2]);
export const isExtra = c => !!c[10];

export function cardTile(id, { onclick, small = false, badge = '' } = {}) {
  const c = card(id);
  const name = c ? c[1] : 'Unknown card ' + id;
  const img = h('img', { src: cardImage(id, small ? 120 : 200), alt: '', loading: 'lazy', onerror: e => e.target.replaceWith(h('div', { class: 'noart' }, name)) });
  return h('button', { type: 'button', class: 'tile' + (small ? ' small' : ''), title: c ? `${c[1]}\n${c[2]}${c[3] ? ' · ' + c[3] : ''}${isMonster(c) ? ` · ATK ${c[6]} / DEF ${c[7]}` : ''}` : name, onclick },
    img, h('span', { class: 'tile-name' }, name), badge ? h('span', { class: 'badge' }, badge) : null);
}

function cardFilters(onchange) {
  const q = h('input', { type: 'search', placeholder: 'Search name or text…', oninput: debounce(onchange) });
  const kind = h('select', { onchange }, h('option', { value: '' }, 'All cards'), ['Monster', 'Spell', 'Trap', 'Extra Deck'].map(x => h('option', { value: x }, x)));
  const era = h('select', { onchange }, h('option', { value: '' }, 'All eras'), state.schema.eras.map(([v, n]) => h('option', { value: v }, n)));
  const arch = h('select', { onchange }, h('option', { value: '' }, 'All archetypes'), state.archetypeNames.map(n => h('option', { value: n }, n)));
  const attr = h('select', { onchange }, h('option', { value: '' }, 'All Attributes'), ['DARK', 'LIGHT', 'EARTH', 'WATER', 'FIRE', 'WIND', 'DIVINE'].map(x => h('option', { value: x }, x)));
  const own = h('select', { onchange }, h('option', { value: '' }, 'Every source'), h('option', { value: 'mod' }, 'Only this mod'), h('option', { value: 'base' }, 'Only the base game'), h('option', { value: 'deps' }, 'Only needed mods'));
  const test = c => {
    const s = fold(q.value.trim());
    if (s && !fold(c[1]).includes(s) && String(c[0]) !== s) return false;
    if (kind.value === 'Extra Deck' ? !isExtra(c) : kind.value && !c[2].includes(kind.value)) return false;
    if (era.value !== '' && String(c[8]) !== era.value) return false;
    if (arch.value && !c[9].includes(arch.value)) return false;
    if (attr.value && c[4] !== attr.value) return false;
    if (own.value === 'mod' && c[11] !== state.summary?.manifest?.name) return false;
    if (own.value === 'base' && c[11] !== 'Base game') return false;
    if (own.value === 'deps' && (c[11] === 'Base game' || c[11] === state.summary?.manifest?.name)) return false;
    return true;
  };
  return { el: h('div', { class: 'filters' }, q, kind, era, arch, attr, own), test };
}

// Resolves to a list of card ids (or one id with single), or null when cancelled.
export function pickCards({ title = 'Choose cards', single = false, initial = [], allowDupes = false, filter } = {}) {
  return new Promise(resolve => {
    const chosen = [...initial];
    let limit = 120;
    const grid = h('div', { class: 'grid' }), side = h('div', { class: 'chosen' }), count = h('span', { class: 'muted' });
    const f = cardFilters(() => { limit = 120; draw(); });
    const more = h('button', { class: 'ghost', onclick: () => { limit += 240; draw(); } }, 'Show more');
    const drawSide = () => {
      side.replaceChildren(h('h3', {}, `Chosen (${chosen.length})`), ...chosen.map((id, i) => h('div', { class: 'chosen-row' },
        h('span', {}, card(id)?.[1] ?? id), h('button', { class: 'icon', title: 'Remove', onclick: () => { chosen.splice(i, 1); drawSide(); } }, '×'))));
    };
    const draw = () => {
      const rows = state.catalog.cards.filter(c => (!filter || filter(c)) && f.test(c));
      count.textContent = `${rows.length} cards`;
      grid.replaceChildren(...rows.slice(0, limit).map(c => cardTile(c[0], {
        badge: chosen.filter(x => x === c[0]).length || '',
        onclick: () => {
          if (single) { resolve(c[0]); m.close(); return; }
          if (!allowDupes && chosen.includes(c[0])) chosen.splice(chosen.indexOf(c[0]), 1); else chosen.push(c[0]);
          drawSide(); draw();
        }
      })));
      more.hidden = rows.length <= limit;
    };
    const body = h('div', { class: 'picker' }, h('div', { class: 'picker-main' }, f.el, count, grid, more), single ? null : side);
    const m = modal(title, body, { wide: true, actions: single ? [['Cancel', () => resolve(null)]] : [['Cancel', () => resolve(null)], ['Use these cards', () => resolve(chosen), 'primary']] });
    m.box.querySelector('.modal-head button').addEventListener('click', () => resolve(null));
    draw(); drawSide();
  });
}

// Named things: packs, characters, relics, decks. options: [{key, name, sub}]
export function refOptions(kind, extra = []) {
  const list = (state.catalog[kind] || []).map(x => ({ key: x.key, name: x.name, sub: [x.own ? 'This mod' : x.source ? 'From ' + x.source : 'Game', x.era !== undefined ? eraName(x.era) : '', x.draft_only ? 'Character pack' : ''].filter(Boolean).join(' · ') }));
  return [...extra.map(([key, name]) => ({ key, name, sub: '' })), ...list];
}
export const eraName = v => (state.schema.eras.find(e => e[0] === Number(v)) || [v, String(v)])[1];
export const refName = (kind, key, extra = []) => (extra.find(e => e[0] === key) || [])[1] || (state.catalog[kind] || []).find(x => x.key === String(key))?.name || String(key);

export function pickRef(kind, { title, extra = [], multi = false, initial = [] } = {}) {
  return new Promise(resolve => {
    const opts = refOptions(kind, extra), chosen = new Set(initial);
    const q = h('input', { type: 'search', placeholder: 'Search…', oninput: debounce(() => draw()) });
    const own = h('label', { class: 'check' }, h('input', { type: 'checkbox', onchange: () => draw() }), 'Only this mod');
    const list = h('div', { class: 'ref-list' });
    const draw = () => {
      const s = fold(q.value);
      const rows = opts.filter(o => (!s || fold(o.name + ' ' + o.key).includes(s)) && (!own.firstChild.checked || o.sub.startsWith('This mod'))).slice(0, 400);
      list.replaceChildren(...rows.map(o => h('button', { type: 'button', class: 'ref-row' + (chosen.has(o.key) ? ' on' : ''), onclick: () => {
        if (!multi) { resolve(o.key); m.close(); return; }
        chosen.has(o.key) ? chosen.delete(o.key) : chosen.add(o.key); draw();
      } }, h('b', {}, o.name), h('span', { class: 'muted' }, o.sub))));
    };
    const m = modal(title || 'Choose', h('div', {}, h('div', { class: 'filters' }, q, own), list),
      { actions: multi ? [['Cancel', () => resolve(null)], ['Done', () => resolve([...chosen]), 'primary']] : [['Cancel', () => resolve(null)]] });
    m.box.querySelector('.modal-head button').addEventListener('click', () => resolve(null));
    draw();
  });
}

// The deck builder: Main, Extra and Side Deck with pictures. Resolves to {main, extra, side} or null.
export function deckBuilder(sections, title = 'Deck builder') {
  return new Promise(resolve => {
    const deck = { main: [...(sections.main || [])], extra: [...(sections.extra || [])], side: [...(sections.side || [])] };
    let limit = 90;
    const f = cardFilters(() => { limit = 90; drawPool(); });
    const pool = h('div', { class: 'grid' }), more = h('button', { class: 'ghost', onclick: () => { limit += 180; drawPool(); } }, 'Show more');
    const zones = h('div', { class: 'zones' }), status = h('p', { class: 'muted' });
    const copies = id => [...deck.main, ...deck.extra, ...deck.side].filter(x => card(x)?.[1] === card(id)?.[1]).length;
    const add = (id, side = false) => {
      const c = card(id); if (!c) return;
      if (copies(id) >= 3) return status.textContent = `${c[1]}: 3 copies at most.`;
      (side ? deck.side : isExtra(c) ? deck.extra : deck.main).push(id); drawDeck(); drawPool();
    };
    const drawPool = () => {
      const rows = state.catalog.cards.filter(f.test);
      pool.replaceChildren(...rows.slice(0, limit).map(c => cardTile(c[0], { small: true, badge: copies(c[0]) || '', onclick: e => add(c[0], e.shiftKey) })));
      more.hidden = rows.length <= limit;
    };
    const drawDeck = () => {
      const zone = (key, label, lo, hi) => h('div', { class: 'zone' },
        h('h3', {}, `${label} (${deck[key].length}${hi ? ` / ${lo}–${hi}` : ''})`),
        h('div', { class: 'grid tight' }, deck[key].map((id, i) => cardTile(id, { small: true, onclick: () => { deck[key].splice(i, 1); drawDeck(); drawPool(); } }))));
      zones.replaceChildren(zone('main', 'Main Deck', 40, 60), zone('extra', 'Extra Deck', 0, 15), zone('side', 'Side Deck', 0, 15));
      const problems = [];
      if (deck.main.length < 40) problems.push('The Main Deck needs at least 40 cards.');
      if (deck.main.length > 60) problems.push('The Main Deck has more than 60 cards.');
      if (deck.extra.length > 15) problems.push('The Extra Deck has more than 15 cards.');
      status.textContent = problems.join(' ') || 'Click a card to add it (Shift+click: Side Deck). Click a card in the deck to take it out.';
    };
    const sort = () => { for (const k of ['main', 'extra', 'side']) deck[k].sort((a, b) => { const x = card(a), y = card(b); const r = c => isMonster(c) ? 0 : /Spell/.test(c[2]) ? 1 : 2; return r(x) - r(y) || String(x[1]).localeCompare(y[1]); }); drawDeck(); };
    const body = h('div', { class: 'builder' }, h('div', { class: 'builder-pool' }, f.el, pool, more), h('div', { class: 'builder-deck' }, h('div', { class: 'row' }, h('button', { class: 'ghost', onclick: sort }, 'Sort')), status, zones));
    const m = modal(title, body, { wide: true, actions: [['Cancel', () => resolve(null)], ['Use this deck', () => resolve(deck), 'primary']] });
    m.box.querySelector('.modal-head button').addEventListener('click', () => resolve(null));
    drawPool(); drawDeck();
  });
}
