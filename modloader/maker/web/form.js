// Forms drawn from the schema. Every widget edits the record in place and calls ctx.changed(). Nothing here asks the
// person to type JSON or code; the record's other fields stay as they are (Advanced shows them).
import { h, help, toast, modal } from './ui.js';
import { upload, assetImage, cardImage } from './api.js';
import { state } from './state.js';
import { pickCards, pickRef, refName, cardTile, card, cardByName, deckBuilder, eraName } from './pickers.js';

export const W = {};
export const WIDE = new Set(['gives', 'list', 'blocks', 'pack_cards', 'slot_weights', 'slot_foils', 'foil_weights', 'tiers', 'unlock', 'cards', 'cardnames', 'studio_effects', 'textarea']);
export function renderFields(fields, rec, ctx) {
  return fields.map(f => {
    const widget = W[f.type] || W.text;
    const body = widget(f, rec, ctx);
    if (f.type === 'bool') return h('div', { class: 'field' }, body, help(f.help));
    return h('div', { class: 'field' + (WIDE.has(f.type) ? ' wide' : '') },
      h('span', { class: 'label' }, f.label, f.required ? h('b', { class: 'req' }, ' *') : null), body, help(f.help));
  });
}
const set = (rec, f, v, ctx) => { rec[f.key] = v; ctx.changed(); };

W.text = (f, rec, ctx) => h('input', { value: rec[f.key] ?? '', placeholder: f.placeholder || '', oninput: e => set(rec, f, e.target.value, ctx) });
W.readonly = (f, rec) => h('code', { class: 'readonly' }, rec[f.key] ?? '');
W.textarea = (f, rec, ctx) => h('textarea', { rows: 4, oninput: e => set(rec, f, e.target.value, ctx) }, rec[f.key] ?? '');
const num = (f, rec, ctx, int) => h('input', { type: 'number', value: rec[f.key] ?? '', min: f.min, max: f.max, step: int ? 1 : 'any', placeholder: f.placeholder || '',
  oninput: e => set(rec, f, e.target.value === '' ? null : int ? parseInt(e.target.value, 10) : parseFloat(e.target.value), ctx) });
W.int = (f, rec, ctx) => num(f, rec, ctx, true);
W.number = (f, rec, ctx) => num(f, rec, ctx, false);
W.bool = (f, rec, ctx) => {
  if (rec[f.key] === undefined && f.default !== undefined) rec[f.key] = f.default;
  return h('label', { class: 'check' }, h('input', { type: 'checkbox', checked: !!rec[f.key], onchange: e => set(rec, f, e.target.checked, ctx) }), f.label);
};
W.select = (f, rec, ctx) => {
  if (rec[f.key] === undefined && f.default !== undefined) rec[f.key] = f.default;
  const s = h('select', { onchange: e => { const o = f.options.find(x => String(x[0]) === e.target.value); set(rec, f, o ? o[0] : null, ctx); } },
    (f.empty !== undefined || rec[f.key] === undefined) && !f.options.some(o => o[0] === '') ? h('option', { value: '' }, f.empty || '—') : null,
    f.options.map(([v, label]) => h('option', { value: v }, label)));
  s.value = rec[f.key] ?? '';
  return s;
};
W.era = (f, rec, ctx) => W.select({ ...f, options: state.schema.eras }, rec, ctx);

// ---- pictures ----------------------------------------------------------------------------------------------------
function previewPath(ctx, f, v) {
  if (!v) return '';
  if (f.dir) { const dir = f.dir.replace('{mod}', state.summary.manifest.id); return f.value === 'assets' ? 'assets/' + v : f.value === 'file' ? dir + '/' + v : v; }
  if (ctx.kind === 'packs' || ctx.kind === 'manifest') return v;
  if (ctx.kind === 'relics') return 'assets/relics/' + v;
  return 'assets/' + v;
}
function chooseFile(accept = 'image/*') {
  return new Promise(resolve => { const i = h('input', { type: 'file', accept, onchange: () => resolve(i.files[0] || null) }); i.click(); });
}
W.image = (f, rec, ctx) => {
  const wrap = h('div', { class: 'image-field' });
  const draw = (bust = '') => {
    const v = rec[f.key];
    wrap.replaceChildren(
      v ? h('img', { src: assetImage(previewPath(ctx, f, v), 300, bust), alt: '', onerror: e => e.target.replaceWith(h('div', { class: 'noart' }, 'Picture missing')) }) : h('div', { class: 'noart' }, 'No picture'),
      h('div', { class: 'col' },
        h('button', { type: 'button', onclick: async () => {
          const file = await chooseFile(); if (!file) return;
          try {
            const r = await upload(`upload?kind=${ctx.kind}&field=${f.key}&key=${encodeURIComponent(ctx.key)}`, file);
            rec[f.key] = r.value; ctx.changed(); draw(Date.now()); toast('Picture added.');
          } catch (e) { toast(e.message, 'error'); }
        } }, v ? 'Replace picture…' : 'Choose picture…'),
        v && !f.required ? h('button', { type: 'button', class: 'ghost', onclick: () => { delete rec[f.key]; ctx.changed(); draw(); } }, 'Remove') : null));
  };
  draw();
  return wrap;
};
W.relic_art = (f, rec, ctx) => {
  const wrap = h('div', {});
  const draw = (bust) => {
    const v = rec[f.key] || '';
    const isFile = /\.(png|jpe?g|webp|gif)$/i.test(v);
    const c = !isFile && v ? cardByName(v) : null;
    wrap.replaceChildren(h('div', { class: 'image-field' },
      isFile ? h('img', { src: assetImage('assets/relics/' + v, 300, bust), alt: '' }) : c ? h('img', { src: cardImage(c[0], 300), alt: '' }) : h('div', { class: 'noart' }, v || 'No picture'),
      h('div', { class: 'col' },
        h('button', { type: 'button', onclick: async () => { const id = await pickCards({ title: 'Use the artwork of a card', single: true }); if (id) { rec[f.key] = card(id)[1]; ctx.changed(); draw(); } } }, 'Use a card\'s artwork…'),
        h('button', { type: 'button', class: 'ghost', onclick: async () => {
          const file = await chooseFile(); if (!file) return;
          try { const r = await upload(`upload?kind=relics&field=art&key=${encodeURIComponent(ctx.key)}`, file); rec[f.key] = r.value; ctx.changed(); draw(Date.now()); }
          catch (e) { toast(e.message, 'error'); }
        } }, 'Upload own picture…'))));
  };
  draw();
  return wrap;
};

// ---- references --------------------------------------------------------------------------------------------------
W.ref = (f, rec, ctx) => {
  const wrap = h('div', { class: 'refs' });
  const draw = () => {
    const v = rec[f.key];
    if (!f.multi) {
      wrap.replaceChildren(h('button', { type: 'button', class: 'ref-pick', onclick: async () => {
        const k = await pickRef(f.kind, { title: f.label, extra: f.extra || [] }); if (k != null) { rec[f.key] = k; ctx.changed(); draw(); }
      } }, v ? refName(f.kind, v, f.extra) : 'Choose…'), v && !f.required ? h('button', { type: 'button', class: 'icon', title: 'Clear', onclick: () => { delete rec[f.key]; ctx.changed(); draw(); } }, '×') : null);
      return;
    }
    const list = Array.isArray(v) ? v : [];
    wrap.replaceChildren(
      ...list.map((k, i) => h('span', { class: 'chip' }, f.ordered ? h('i', {}, `${i + 1}.`) : null, refName(f.kind, k, f.extra),
        h('button', { type: 'button', class: 'icon', title: 'Remove', onclick: () => { list.splice(i, 1); rec[f.key] = list; ctx.changed(); draw(); } }, '×'))),
      (!f.max || list.length < f.max) ? h('button', { type: 'button', class: 'ghost', onclick: async () => {
        if (f.ordered) { const k = await pickRef(f.kind, { title: f.label, extra: f.extra || [] }); if (k != null) { list.push(k); rec[f.key] = list; ctx.changed(); draw(); } return; }
        const ks = await pickRef(f.kind, { title: f.label, extra: f.extra || [], multi: true, initial: list }); if (ks) { rec[f.key] = ks; ctx.changed(); draw(); }
      } }, '+ Add') : null);
  };
  draw();
  return wrap;
};

function cardList(f, rec, ctx, byName) {
  const wrap = h('div', {});
  const ids = () => (rec[f.key] || []).map(x => byName ? cardByName(x)?.[0] ?? x : x);
  const draw = () => {
    const list = rec[f.key] || [];
    wrap.replaceChildren(h('div', { class: 'grid tight' }, list.map((x, i) => {
      const id = byName ? cardByName(x)?.[0] : x;
      return id ? cardTile(id, { small: true, onclick: () => { list.splice(i, 1); ctx.changed(); draw(); } })
        : h('span', { class: 'chip warn' }, String(x), h('button', { type: 'button', class: 'icon', onclick: () => { list.splice(i, 1); ctx.changed(); draw(); } }, '×'));
    })), h('div', { class: 'row' },
      h('button', { type: 'button', class: 'ghost', onclick: async () => {
        const got = await pickCards({ title: f.label, initial: ids().filter(x => typeof x === 'number') });
        if (got) { rec[f.key] = byName ? got.map(id => card(id)[1]) : got; ctx.changed(); draw(); }
      } }, list.length ? 'Change cards…' : '+ Add cards'), list.length ? h('span', { class: 'muted' }, `${list.length} cards · click a card to take it out`) : null));
  };
  draw();
  return wrap;
}
W.cards = (f, rec, ctx) => cardList(f, rec, ctx, false);
W.cardnames = (f, rec, ctx) => cardList(f, rec, ctx, true);

// ---- unlock conditions -------------------------------------------------------------------------------------------
const SPECIAL = () => new Set(state.schema.metrics.slice(11).map(m => m[0]));
export function unlockText(u) {
  if (!u) return 'Open from the start';
  if (u.achievement) return 'Achievement ' + u.achievement;
  const m = String(u.metric || '');
  if (m.startsWith('won_as:')) return 'Win a run with ' + refName('characters', m.slice(7));
  const label = (state.schema.metrics.find(x => x[0] === m) || [m, m])[1];
  return SPECIAL().has(m) ? label : `${label}: ${u.target ?? 1}`;
}
W.unlock = (f, rec, ctx) => {
  if (f.sleeve) return sleeveRule(f, rec, ctx);
  const wrap = h('div', { class: 'unlock' });
  const modeOf = u => !u ? 'open' : u.achievement ? 'achievement' : String(u.metric || '').startsWith('won_as:') ? 'won_as' : SPECIAL().has(u.metric) ? 'special' : 'stat';
  const auto = u => !u.description || u.description === u._auto;
  const write = u => { if (u && auto(u)) { const t = unlockText(u); u.description = t; u._auto = t; } rec[f.key] = u ? clean(u) : null; ctx.changed(); };
  const clean = u => { const o = { ...u }; delete o._auto; return o; };
  let cur = rec[f.key] ? { ...rec[f.key], _auto: unlockText(rec[f.key]) } : null;
  const draw = () => {
    const mode = modeOf(cur);
    const modeSel = h('select', { onchange: e => {
      const m = e.target.value;
      cur = m === 'open' ? null : m === 'achievement' ? { achievement: '' } : m === 'won_as' ? { metric: 'won_as:', target: 1 } : m === 'special' ? { metric: [...SPECIAL()][0], target: 1 } : { metric: 'victories', target: 1 };
      write(cur); draw();
    } }, [['open', 'Open from the start'], ['stat', 'A number to reach (wins, runs, coins…)'], ['special', 'A special condition'], ['won_as', 'Win a run with a certain duelist'], ['achievement', 'An achievement']].map(([v, l]) => h('option', { value: v }, l)));
    modeSel.value = mode;
    const parts = [modeSel];
    if (mode === 'stat' || mode === 'special') {
      const opts = state.schema.metrics.filter(m => SPECIAL().has(m[0]) === (mode === 'special'));
      const ms = h('select', { onchange: e => { cur.metric = e.target.value; write(cur); draw(); } }, opts.map(([v, l]) => h('option', { value: v }, l)));
      ms.value = cur.metric; parts.push(ms);
      if (mode === 'stat') parts.push(h('label', { class: 'inline' }, 'Target', h('input', { type: 'number', min: 1, value: cur.target ?? 1, oninput: e => { cur.target = Math.max(1, parseInt(e.target.value || '1', 10)); write(cur); } })));
      else cur.target = 1;
    }
    if (mode === 'won_as') {
      const who = String(cur.metric).slice(7);
      parts.push(h('button', { type: 'button', class: 'ref-pick', onclick: async () => {
        const k = await pickRef('characters', { title: 'Win a run with…' });
        if (k != null) { const c = state.catalog.characters.find(x => x.key === k); cur.metric = 'won_as:' + (c?.mod_key || k); cur.target = 1; write(cur); draw(); }
      } }, who ? refName('characters', who) : 'Choose duelist…'));
      if (who) parts.push(h('span', { class: 'muted' }, 'Named by its fixed key ' + who));
    }
    if (mode === 'achievement') parts.push(h('input', { placeholder: 'Achievement id (from achievements.json, or mod:<mod>:<id>)', value: cur.achievement, oninput: e => { cur.achievement = e.target.value.trim(); write(cur); } }));
    if (cur) parts.push(h('label', { class: 'inline grow' }, 'Text players see', h('input', { value: cur.description || '', oninput: e => { cur.description = e.target.value; write(cur); } })));
    wrap.replaceChildren(...parts);
  };
  draw();
  return wrap;
};

// ---- booster odds ------------------------------------------------------------------------------------------------
const pct = (v, row) => { const t = Object.values(row).reduce((a, b) => a + (+b || 0), 0); return t ? Math.round(1000 * (+v || 0) / t) / 10 + ' %' : '–'; };
function weightTable(rows, cols, labels, onchange) {
  const cells = rows.map((row, i) => h('tr', {}, h('th', {}, labels[i]), cols.map(([c]) => {
    const out = h('small', { class: 'muted' }, pct(row[c], row));
    return h('td', {}, h('input', { type: 'number', min: 0, max: 10000, step: 'any', value: row[c] ?? 0, oninput: e => { row[c] = parseFloat(e.target.value || '0'); onchange(); for (const s of e.target.closest('tr').querySelectorAll('small')) s.dataset.r = 1; e.target.closest('tr').querySelectorAll('td').forEach((td, j) => td.querySelector('small').textContent = pct(row[cols[j][0]], row)); } }), out);
  })));
  return h('table', { class: 'weights' }, h('thead', {}, h('tr', {}, h('th', {}), cols.map(([, l]) => h('th', {}, l)))), h('tbody', {}, cells));
}
const DEFAULT_SLOTS = () => [...Array(5)].map(() => ({ Common: 100 })).concat([{ Common: 80, Rare: 20 }, { Common: 80, Rare: 20 }, { Rare: 87, 'Super Rare': 10, 'Ultra Rare': 3 }, { Rare: 70, 'Super Rare': 20, 'Ultra Rare': 10 }]);
const DEFAULT_SLOT_FOILS = () => [...Array(5)].map(() => ({ common: 90, rare: 7, super: 2, ultra: 0.8, secret: 0.15, ultimate: 0.05 }))
  .concat([...Array(2)].map(() => ({ common: 80, rare: 13, super: 4.5, ultra: 1.8, secret: 0.5, ultimate: 0.2 })))
  .concat([{ common: 60, rare: 25, super: 10, ultra: 4, secret: 0.8, ultimate: 0.2 }, { common: 40, rare: 30, super: 18, ultra: 8, secret: 2.5, ultimate: 1, ghost: 0.5 }]);
W.slot_weights = (f, rec, ctx) => {
  const wrap = h('div', {});
  const draw = () => {
    const on = Array.isArray(rec[f.key]);
    wrap.replaceChildren(h('label', { class: 'check' }, h('input', { type: 'checkbox', checked: on, onchange: e => { if (e.target.checked) rec[f.key] = DEFAULT_SLOTS(); else delete rec[f.key]; ctx.changed(); draw(); } }), 'Slot booster (each of the 9 cards rolls its own rarity)'),
      on ? weightTable(rec[f.key], state.schema.rarities.map(r => [r, r]), [...Array(9)].map((_, i) => 'Slot ' + (i + 1)), ctx.changed) : h('p', { class: 'muted' }, 'Off: the game\'s classic pack (1 rare slot, the rest commons).'),
      on ? h('button', { type: 'button', class: 'ghost', onclick: () => { rec[f.key] = DEFAULT_SLOTS(); ctx.changed(); draw(); } }, 'Reset to the Studio defaults') : null);
  };
  draw();
  return wrap;
};
W.slot_foils = (f, rec, ctx) => {
  const wrap = h('div', {});
  const draw = () => {
    if (!Array.isArray(rec[f.key])) rec[f.key] = DEFAULT_SLOT_FOILS();
    delete rec.foil_weights; // the old per-card-rarity foils are no longer used (Studio 0.7.3)
    wrap.replaceChildren(weightTable(rec[f.key], state.schema.finishes.filter(([c]) => c !== 'divine'), [...Array(9)].map((_, i) => 'Slot ' + (i + 1)), ctx.changed),
      h('button', { type: 'button', class: 'ghost', onclick: () => { rec[f.key] = DEFAULT_SLOT_FOILS(); ctx.changed(); draw(); } }, 'Reset to the Studio defaults'));
  };
  draw();
  return wrap;
};

W.pack_cards = (f, rec, ctx) => {
  const wrap = h('div', {});
  const list = rec[f.key] = rec[f.key] || [];
  const draw = () => {
    const counts = Object.fromEntries(state.schema.rarities.map(r => [r, list.filter(e => e.rarity === r).length]));
    const bulk = h('select', {}, state.schema.rarities.map(r => h('option', { value: r }, r)));
    wrap.replaceChildren(
      h('div', { class: 'row' },
        h('button', { type: 'button', onclick: async () => {
          const got = await pickCards({ title: 'Cards in this booster', initial: list.map(e => e.id) });
          if (!got) return;
          const old = new Map(list.map(e => [e.id, e]));
          list.splice(0, list.length, ...got.map(id => old.get(id) || { id, rarity: 'Common', weight: 1 }));
          ctx.changed(); draw();
        } }, '+ Add or remove cards'),
        h('span', { class: 'muted' }, `${list.length} cards: ` + state.schema.rarities.map(r => `${counts[r]} ${r}`).join(', ')),
        list.length ? h('span', { class: 'row' }, 'Set all to', bulk, h('button', { type: 'button', class: 'ghost', onclick: () => { list.forEach(e => e.rarity = bulk.value); ctx.changed(); draw(); } }, 'Apply')) : null),
      h('div', { class: 'pack-cards' }, list.map((e, i) => h('div', { class: 'pack-card r-' + e.rarity.replace(/ /g, '') },
        cardTile(e.id, { small: true }),
        (() => { const s = h('select', { onchange: ev => { e.rarity = ev.target.value; ctx.changed(); draw(); } }, state.schema.rarities.map(r => h('option', { value: r }, r))); s.value = e.rarity; return s; })(),
        h('label', { class: 'inline', title: 'How likely inside its rarity (1 = normal)' }, 'Weight', h('input', { type: 'number', min: 0, step: 'any', value: e.weight, oninput: ev => { e.weight = parseFloat(ev.target.value || '0'); ctx.changed(); } })),
        h('button', { type: 'button', class: 'icon', title: 'Take out', onclick: () => { list.splice(i, 1); ctx.changed(); draw(); } }, '×')))));
  };
  draw();
  return wrap;
};

// ---- opponents ---------------------------------------------------------------------------------------------------
W.tiers = (f, rec, ctx) => {
  const wrap = h('div', {});
  const draw = () => {
    const on = Array.isArray(rec[f.key]);
    const tiers = on ? rec[f.key] : null;
    wrap.replaceChildren(h('label', { class: 'check' }, h('input', { type: 'checkbox', checked: on, onchange: e => { rec[f.key] = e.target.checked ? [[], [], []] : null; ctx.changed(); draw(); } }), 'This duelist appears as an opponent'),
      on ? h('div', { class: 'tiers' }, tiers.map((g, i) => h('div', { class: 'tier' }, h('h4', {}, ['Tier 1 (early)', 'Tier 2 (middle)', 'Tier 3 (late)'][i]),
        g.map((d, j) => h('span', { class: 'chip' }, refName('decks', d), h('button', { type: 'button', class: 'icon', onclick: () => { g.splice(j, 1); ctx.changed(); draw(); } }, '×'))),
        h('button', { type: 'button', class: 'ghost', onclick: async () => { const ks = await pickRef('decks', { title: `Decks for tier ${i + 1}`, multi: true, initial: g }); if (ks) { tiers[i] = ks; ctx.changed(); draw(); } } }, '+ Decks'),
        g.length ? null : h('p', { class: 'warn' }, 'Needs at least one deck.')))) : null);
  };
  draw();
  return wrap;
};

// ---- lists of small forms (loadouts) -----------------------------------------------------------------------------
W.list = (f, rec, ctx) => {
  const wrap = h('div', { class: 'sublist' });
  const draw = () => {
    const list = rec[f.key] = rec[f.key] || [];
    wrap.replaceChildren(...list.map((item, i) => h('details', { class: 'subitem', open: list.length < 2 },
      h('summary', {}, item.name || `${f.item} ${i + 1}`, h('button', { type: 'button', class: 'icon', title: 'Remove', onclick: e => { e.preventDefault(); list.splice(i, 1); ctx.changed(); draw(); } }, '×')),
      h('div', { class: 'form-grid' }, renderFields(f.fields, item, { ...ctx, key: ctx.key, changed: ctx.changed })))),
      (!f.max || list.length < f.max) ? h('button', { type: 'button', class: 'ghost', onclick: () => { list.push({ name: '', unlock_level: 2 }); ctx.changed(); draw(); } }, `+ ${f.item}`) : h('p', { class: 'muted' }, `At most ${f.max}.`));
  };
  draw();
  return wrap;
};

// ---- relic effects -----------------------------------------------------------------------------------------------
W.studio_effects = (f, rec, ctx) => {
  const wrap = h('div', {});
  const draw = () => {
    const list = rec[f.key] || [];
    wrap.replaceChildren(...list.map((e, i) => {
      const kind = h('select', { onchange: ev => { e.kind = ev.target.value; ctx.changed(); draw(); } }, state.schema.studio_effects.map(([v, l]) => h('option', { value: v }, l)));
      kind.value = e.kind;
      const arche = /^archetype/.test(e.kind);
      const filt = arche ? (() => { const s = h('select', { onchange: ev => { e.filter = ev.target.value; ctx.changed(); } }, h('option', { value: '' }, 'Choose archetype…'), state.catalog.archetypes.map(([c, n]) => h('option', { value: c }, n))); s.value = e.filter || ''; return s; })()
        : h('input', { placeholder: 'Type or Attribute, e.g. Dragon or DARK', value: e.filter || '', oninput: ev => { e.filter = ev.target.value; ctx.changed(); } });
      return h('div', { class: 'row effect-row' }, kind, h('label', { class: 'inline' }, 'Amount', h('input', { type: 'number', min: 0, max: 10000, value: e.amount ?? 0, oninput: ev => { e.amount = parseInt(ev.target.value || '0', 10); ctx.changed(); } })), filt,
        h('button', { type: 'button', class: 'icon', onclick: () => { list.splice(i, 1); if (!list.length) delete rec[f.key]; ctx.changed(); draw(); } }, '×'));
    }), list.length < (f.max || 4) ? h('button', { type: 'button', class: 'ghost', onclick: () => { (rec[f.key] = list).push({ kind: 'archetype_atk', amount: 200, filter: '' }); ctx.changed(); draw(); } }, '+ Archetype effect') : null);
  };
  draw();
  return wrap;
};

function paramInput(name, spec, obj, onchange) {
  const B = state.catalog.blocks, C = B.choices || {};
  const sel = (opts, val) => {
    if (obj[name] !== undefined && !opts.some(o => String(o[0]) === String(obj[name]))) opts = [[obj[name], String(obj[name]).replace(/^set:/, '"') + (String(obj[name]).startsWith('set:') ? '"' : '')], ...opts];
    const s = h('select', { onchange: e => { obj[name] = e.target.value; onchange(); } }, opts.map(([v, l]) => h('option', { value: v }, l)));
    if (obj[name] === undefined) obj[name] = opts[0]?.[0];
    s.value = obj[name]; return s;
  };
  if (Array.isArray(spec) && spec[0] === 'number') {
    if (obj[name] === undefined) obj[name] = Math.max(spec[1], Math.min(spec[2], spec[1] || 1));
    return h('input', { type: 'number', class: 'small', min: spec[1], max: spec[2], value: obj[name], oninput: e => { obj[name] = parseInt(e.target.value || '0', 10); onchange(); } });
  }
  if (spec === 'monster') return sel([['any', 'any'], ...(C.monster_kinds || []), ...(C.races || []).map(r => [r, r]), ...(C.attributes || []).map(a => [a, a]), ...state.archetypeNames.map(n => ['set:' + n, `"${n}"`])]);
  if (spec === 'card' || spec === 'token') {
    const b = h('button', { type: 'button', class: 'ref-pick', onclick: async () => { const id = await pickCards({ title: 'Choose a card', single: true }); if (id) { obj[name] = spec === 'token' ? id : card(id)[1]; b.textContent = card(id)[1]; onchange(); } } },
      obj[name] ? (spec === 'token' ? card(obj[name])?.[1] : obj[name]) || String(obj[name]) : spec === 'token' ? 'Plain Token' : 'Choose card…');
    return b;
  }
  const opts = C[spec] || C[name] || C['token_' + name];
  if (opts) return sel(opts);
  return h('input', { value: obj[name] ?? '', oninput: e => { obj[name] = e.target.value; onchange(); } });
}
function blockRow(group, obj, onchange, onremove) {
  const B = state.catalog.blocks;
  const rows = B[group] || [];
  const s = h('select', { onchange: e => { for (const k of Object.keys(obj)) delete obj[k]; obj.k = e.target.value; onchange(true); } },
    group === 'when' ? h('option', { value: 'always' }, 'Always (while owned)') : null,
    rows.filter(r => !(group === 'when' && r.k === 'always')).map(r => h('option', { value: r.k }, r.text.replace(/\{s\}/g, 's').replace(/\{(\w+)\}/g, (_, p) => '[' + p + ']'))));
  s.value = obj.k || (group === 'when' ? 'always' : rows[0]?.k);
  if (!obj.k) obj.k = s.value;
  const row = rows.find(r => r.k === obj.k);
  const params = obj.k === 'token' ? B.token_params : row?.params || {};
  return h('div', { class: 'block-row b-' + group }, s, Object.entries(params).map(([p, spec]) => h('label', { class: 'inline' }, p, paramInput(p, spec, obj, () => onchange(false)))),
    onremove ? h('button', { type: 'button', class: 'icon', title: 'Remove', onclick: onremove }, '×') : null);
}
export function blockText(b) {
  const B = state.catalog.blocks;
  const C = B.choices || {};
  const word = (p, v) => { if (v === undefined) return '…'; const list = C[p] || C['token_' + p]; const hit = list && list.find(x => String(x[0]) === String(v)); if (hit) return hit[1]; if (p === 'monster') return v === 'any' ? '' : String(v).startsWith('set:') ? `"${String(v).slice(4)}"` : (C.monster_kinds || []).find(x => x[0] === v)?.[1] ?? v; return v; };
  const t = (g, o) => { const r = (B[g] || []).find(x => x.k === o.k); return r ? r.text.replace(/\{s\}/g, (o.n ?? 1) == 1 ? '' : 's').replace(/\{(\w+)\}/g, (_, p) => word(p, o[p])).replace(/\s+/g, ' ') : o.k; };
  return [b.when && b.when.k !== 'always' ? t('when', b.when) : 'Always', (b.if || []).length ? 'if ' + b.if.map(x => t('if', x)).join(' and ') : '', (b.do || []).map(x => t('do', x)).join(', then ')].filter(Boolean).join(': ');
}
W.blocks = (f, rec, ctx) => {
  const wrap = h('div', { class: 'blocks' });
  const draw = () => {
    const list = rec[f.key] || [];
    wrap.replaceChildren(...list.map((b, i) => {
      const preview = h('p', { class: 'block-text' }, blockText(b));
      const changed = redraw => { ctx.changed(); if (redraw) draw(); else preview.textContent = blockText(b); };
      b.when = b.when || { k: 'always' }; b.if = b.if || []; b.do = b.do || [];
      return h('div', { class: 'effect' },
        h('div', { class: 'effect-head' }, h('b', {}, `Effect ${i + 1}`), h('button', { type: 'button', class: 'icon', title: 'Remove effect', onclick: () => { list.splice(i, 1); if (!list.length) delete rec[f.key]; ctx.changed(); draw(); } }, '×')),
        h('div', { class: 'lane' }, h('span', { class: 'lane-label' }, 'When'), blockRow('when', b.when, changed)),
        h('div', { class: 'lane' }, h('span', { class: 'lane-label' }, 'If'), h('div', { class: 'col' }, b.if.map((c, j) => blockRow('if', c, changed, () => { b.if.splice(j, 1); changed(true); })),
          h('button', { type: 'button', class: 'ghost small', onclick: () => { b.if.push({}); changed(true); } }, '+ Condition'))),
        h('div', { class: 'lane' }, h('span', { class: 'lane-label' }, 'Do'), h('div', { class: 'col' }, b.do.map((c, j) => blockRow('do', c, changed, () => { b.do.splice(j, 1); changed(true); })),
          h('button', { type: 'button', class: 'ghost small', onclick: () => { b.do.push({}); changed(true); } }, '+ Action'))),
        preview);
    }), h('button', { type: 'button', class: 'ghost', onclick: () => { (rec[f.key] = list).push({ when: { k: 'always' }, if: [], do: [{}] }); ctx.changed(); draw(); } }, '+ Effect'));
  };
  draw();
  return wrap;
};

// ---- advanced: the record as JSON (read and write) ---------------------------------------------------------------
export function advanced(rec, ctx, known) {
  const area = h('textarea', { class: 'code', rows: 14, spellcheck: false });
  const fill = () => area.value = JSON.stringify(rec, null, 2);
  fill();
  return h('details', { class: 'advanced' }, h('summary', {}, 'Advanced: edit this entry as JSON'),
    h('p', { class: 'help' }, 'For experts. Fields the forms do not show yet can be added here. Wrong values can break the mod; the check before export tells you.'),
    area, h('div', { class: 'row' },
      h('button', { type: 'button', class: 'ghost', onclick: fill }, 'Reload from the form'),
      h('button', { type: 'button', onclick: () => {
        try { const v = JSON.parse(area.value); for (const k of Object.keys(rec)) delete rec[k]; Object.assign(rec, v); ctx.changed(); ctx.redraw?.(); toast('Taken over. Save to keep it.'); }
        catch (e) { toast('Not valid JSON: ' + e.message, 'error'); }
      } }, 'Use this JSON')));
}
export { eraName, deckBuilder, modal };

// Sleeves keep their own rule shape: {"kind": "default"}, {"metric", "target"} or {"metric": "achievement:<id>"}.
function sleeveRule(f, rec, ctx) {
  const shadow = { u: null };
  const r = rec[f.key];
  if (r && r.kind !== 'default') shadow.u = String(r.metric || '').startsWith('achievement:') ? { achievement: r.metric.slice(12) } : { metric: r.metric, target: r.target ?? 1 };
  const proxy = { key: 'u', label: f.label };
  const inner = { changed: () => {
    const u = shadow.u;
    if (!u) delete rec[f.key];
    else if (u.achievement !== undefined) rec[f.key] = { metric: 'achievement:' + u.achievement };
    else rec[f.key] = { metric: u.metric, target: u.target ?? 1 };
    ctx.changed();
  } };
  return W.unlock({ ...proxy, sleeve: false }, shadow, inner);
}

// A list of cards with copies (starter decks): the deck builder's Main Deck.
W.deck_cards = (f, rec, ctx) => {
  const wrap = h('div', {});
  const draw = () => {
    const list = rec[f.key] = rec[f.key] || [];
    wrap.replaceChildren(h('div', { class: 'row' }, h('button', { type: 'button', class: 'primary', onclick: async () => {
      const got = await deckBuilder({ main: list.filter(id => !card(id)?.[10]), extra: list.filter(id => card(id)?.[10]), side: [] }, f.label);
      if (got) { rec[f.key] = [...got.main, ...got.extra]; ctx.changed(); draw(); }
    } }, 'Open deck builder'), h('span', { class: 'muted' }, `${list.length} cards`)),
    h('div', { class: 'grid tight' }, list.map(id => cardTile(id, { small: true }))));
  };
  draw();
  return wrap;
};

// Opponent lines: one line per row. A line with a voice keeps its voice while its text stays the same.
W.lines = (f, rec, ctx) => {
  const raw = rec[f.key] === undefined ? [] : Array.isArray(rec[f.key]) ? rec[f.key] : [rec[f.key]];
  const byText = new Map(raw.filter(x => x && typeof x === 'object').map(x => [x.text || '', x]));
  const voices = raw.filter(x => x && typeof x === 'object' && x.voice).length;
  return h('div', {}, h('textarea', { rows: 3, oninput: e => {
    const rows = e.target.value.split('\n').map(x => x.trim()).filter(Boolean).map(t => t.slice(0, 80));
    if (rows.length) rec[f.key] = rows.map(t => byText.get(t) || t); else delete rec[f.key];
    ctx.changed();
  } }, raw.map(x => typeof x === 'string' ? x : x?.text || '').join('\n')), voices ? h('p', { class: 'help' }, `${voices} line(s) have a voice file (kept).`) : null);
};

// What a shop special gives.
const GIVES = [
  { key: 'lp', label: 'Gain LP', type: 'int', min: 0, max: 100000 }, { key: 'lose_lp', label: 'Lose LP', type: 'int', min: 0, max: 100000 },
  { key: 'coins', label: 'Coins', type: 'int', min: -9999, max: 9999 }, { key: 'relic', label: 'A relic', type: 'ref', kind: 'relics' },
  { key: 'cards', label: 'Cards', type: 'cards' }, { key: 'reset_rerolls', label: 'Rerolls cost the starting price again', type: 'bool' },
];
W.gives = (f, rec, ctx) => {
  const g = rec[f.key] = rec[f.key] || {};
  const inner = { ...ctx, changed: () => { for (const k of Object.keys(g)) if (g[k] === null || g[k] === '' || (Array.isArray(g[k]) && !g[k].length) || g[k] === false) delete g[k]; if (!Object.keys(g).length) delete rec[f.key]; else rec[f.key] = g; ctx.changed(); } };
  return h('div', { class: 'form-grid inner' }, renderFields(GIVES, g, inner));
};
