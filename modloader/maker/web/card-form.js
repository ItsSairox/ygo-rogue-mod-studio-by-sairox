// The form for the mod's own new cards: card kind and stats, archetypes, effects from the game's own blocks (with the
// card text the game writes from them), Fusion Materials, Ritual Spells and the card picture. No code needed.
import { h, help, toast, modal, debounce, fold } from './ui.js';
import { get, post, upload, cardImage } from './api.js';
import { state } from './state.js';
import { pickCards, card } from './pickers.js';
import { W, WIDE } from './form.js';
import { usesLua, switchToLua, switchToBlocks, luaEditor, blockTests } from './card-lua.js';

for (const t of ['card_basics', 'card_effects', 'materials', 'checks', 'archetypes', 'card_art', 'synchro', 'xyz']) WIDE.add(t);

let blocksPromise = null;
export const cardBlocks = () => blocksPromise || (blocksPromise = get('card-blocks').then(b => {
  b.byKey = new Map(b.blocks.map(x => [x.cat + ':' + x.k, x]));
  return b;
}).catch(e => { blocksPromise = null; throw e; }));

const isSpell = rec => rec.type === 'Spell Card', isTrap = rec => rec.type === 'Trap Card';
const isMonster = rec => !isSpell(rec) && !isTrap(rec);
export function slotOf(rec, B) {
  if (isSpell(rec)) return B.spell_slots[rec.race] || 's_normal';
  if (isTrap(rec)) return B.trap_slots[rec.race] || 't_normal';
  return /Fusion|Synchro|XYZ/.test(rec.type) ? 'm_fusion' : /Ritual/.test(rec.type) ? 'm_ritual' : 'm_main';
}
const selectOf = (options, value, onchange, empty) => {
  const s = h('select', { onchange: e => onchange(e.target.value) }, empty ? h('option', { value: '' }, empty) : null, options.map(o => Array.isArray(o) ? h('option', { value: o[0] }, o[1]) : h('option', { value: o }, o)));
  s.value = value ?? '';
  return s;
};
const labelled = (label, el) => h('label', { class: 'inline stack' }, h('span', { class: 'label' }, label), el);

// ---- kind and stats ----------------------------------------------------------------------------------------------
W.card_basics = (f, rec, ctx) => {
  const S = state.schema;
  const wrap = h('div', { class: 'row wrap' });
  const draw = () => {
    const changed = (k, v, redraw) => { rec[k] = v; ctx.changed(); if (redraw) draw(); };
    const racesFor = isSpell(rec) ? S.spell_races : isTrap(rec) ? S.trap_races : S.monster_races;
    if (!racesFor.includes(rec.race)) rec.race = racesFor[0];
    const num = (k, label, min, max) => labelled(label, h('input', { type: 'number', class: 'small', min, max, value: rec[k] ?? 0, oninput: e => changed(k, parseInt(e.target.value || '0', 10)) }));
    wrap.replaceChildren(
      labelled('Card kind', selectOf(S.card_types, rec.type, v => {
        // Synchro and Xyz Monsters start with the plainest materials (tab Summoning), so their text shows at once.
        if (v === 'Synchro Monster' && !rec.synchro) rec.synchro = { tuner: { k: 'any' }, nontuner: { k: 'any' }, min: 1, max: 99 };
        if (v === 'XYZ Monster' && !rec.xyz) rec.xyz = { count: 2, filter: { k: 'any' } };
        changed('type', v, true);
      })),
      labelled(isMonster(rec) ? 'Type' : isSpell(rec) ? 'Spell kind' : 'Trap kind', selectOf(racesFor, rec.race, v => changed('race', v))),
      isMonster(rec) ? [
        labelled('Attribute', selectOf(S.attributes, rec.attribute || 'DARK', v => changed('attribute', v))),
        num('level', rec.type === 'XYZ Monster' ? 'Rank' : 'Level', 1, 12), num('atk', 'ATK', 0, 99999), num('defense', 'DEF', 0, 99999),
        !['XYZ Monster', 'Token'].includes(rec.type) ? h('label', { class: 'check' }, h('input', { type: 'checkbox', checked: !!rec.tuner, onchange: e => changed('tuner', e.target.checked || undefined) }), 'Tuner') : null] : null);
    if (isMonster(rec) && !rec.attribute) rec.attribute = 'DARK';
  };
  draw();
  return wrap;
};

// ---- archetypes --------------------------------------------------------------------------------------------------
W.archetypes = (f, rec, ctx) => {
  const wrap = h('div', { class: 'refs' });
  const names = [...new Set([...state.catalog.archetypes.map(a => a[1]), ...state.archetypeNames])].sort((a, b) => a.localeCompare(b));
  const draw = () => {
    const list = rec[f.key] = rec[f.key] || [];
    const input = h('input', { list: 'arch-names', placeholder: 'Archetype name, e.g. Red-Eyes or a new one' });
    const add = () => { const v = input.value.trim(); if (v && !list.includes(v)) { list.push(v); ctx.changed(); draw(); } };
    input.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); add(); } });
    wrap.replaceChildren(list.map((a, i) => h('span', { class: 'chip' }, a, h('button', { type: 'button', class: 'icon', onclick: () => { list.splice(i, 1); ctx.changed(); draw(); } }, '×'))),
      h('datalist', { id: 'arch-names' }, names.map(n => h('option', { value: n }))), input, h('button', { type: 'button', class: 'ghost', onclick: add }, '+ Add'));
  };
  draw();
  return wrap;
};

// ---- checkboxes --------------------------------------------------------------------------------------------------
W.checks = (f, rec, ctx) => h('div', { class: 'checks' }, f.options.map(([v, label]) => h('label', { class: 'check' },
  h('input', { type: 'checkbox', checked: (rec[f.key] || []).includes(v), onchange: e => {
    const list = (rec[f.key] || []).filter(x => x !== v); if (e.target.checked) list.push(v);
    if (list.length) rec[f.key] = list; else delete rec[f.key]; ctx.changed();
  } }), label)));

// ---- Fusion Materials --------------------------------------------------------------------------------------------
const MATERIALS = [['code', 'a specific card'], ['race', 'any monster of a Type'], ['attr', 'any monster of an Attribute'], ['normal', 'any Normal Monster'],
  ['effect', 'any Effect Monster'], ['low', 'any Level 4 or lower monster'], ['high', 'any Level 5 or higher monster'], ['mentions', 'a card, or a Fusion Monster that mentions it']];
W.materials = (f, rec, ctx) => {
  const wrap = h('div', {});
  const draw = () => {
    if (rec.type !== 'Fusion Monster') { wrap.replaceChildren(h('p', { class: 'muted' }, 'Only Fusion Monsters have Fusion Materials. Pick "Fusion Monster" as the card kind.')); return; }
    const list = rec[f.key] = rec[f.key] || [];
    while (list.length < 2) list.push({ k: 'race', v: 'Dragon' });
    wrap.replaceChildren(list.map((m, i) => {
      const value = m.k === 'race' ? selectOf(state.schema.monster_races, m.v, v => { m.v = v; ctx.changed(); })
        : m.k === 'attr' ? selectOf(state.schema.attributes, m.v, v => { m.v = v; ctx.changed(); })
        : m.k === 'code' || m.k === 'mentions' ? h('button', { type: 'button', class: 'ref-pick', onclick: async () => { const id = await pickCards({ title: 'Choose the material', single: true }); if (id) { m.v = id; ctx.changed(); draw(); } } }, m.v ? card(m.v)?.[1] || String(m.v) : 'Choose card…')
        : null;
      return h('div', { class: 'row' }, h('b', {}, `${i + 1}.`), selectOf(MATERIALS, m.k, v => { list[i] = v === 'race' ? { k: v, v: 'Dragon' } : v === 'attr' ? { k: v, v: 'DARK' } : { k: v }; ctx.changed(); draw(); }), value,
        list.length > 2 ? h('button', { type: 'button', class: 'icon', title: 'Remove', onclick: () => { list.splice(i, 1); ctx.changed(); draw(); } }, '×') : null);
    }), list.length < 6 ? h('button', { type: 'button', class: 'ghost', onclick: () => { list.push({ k: 'race', v: 'Dragon' }); ctx.changed(); draw(); } }, '+ Material') : null);
  };
  draw();
  return wrap;
};

// ---- Synchro and Xyz Materials (the Studio builds their Summon, studio_cards.py) ------------------------------------
const RULES = [['any', 'any monster'], ['race', 'of a Type'], ['attr', 'of an Attribute']];
function materialRule(rule, onchange) {
  const wrap = h('span', { class: 'row' });
  const draw = () => wrap.replaceChildren(selectOf(RULES, rule.k || 'any', v => { rule.k = v; rule.v = v === 'race' ? 'Dragon' : v === 'attr' ? 'DARK' : undefined; if (v === 'any') delete rule.v; onchange(); draw(); }),
    rule.k === 'race' ? selectOf(state.schema.monster_races, rule.v, v => { rule.v = v; onchange(); }) : rule.k === 'attr' ? selectOf(state.schema.attributes, rule.v, v => { rule.v = v; onchange(); }) : null);
  draw();
  return wrap;
}
W.synchro = (f, rec, ctx) => {
  if (rec.type !== 'Synchro Monster') return h('p', { class: 'muted' }, 'Only Synchro Monsters have Synchro Materials. Pick "Synchro Monster" as the card kind.');
  const s = rec[f.key] = rec[f.key] || { tuner: { k: 'any' }, nontuner: { k: 'any' }, min: 1, max: 99 };
  s.tuner = s.tuner || { k: 'any' }; s.nontuner = s.nontuner || { k: 'any' };
  const changed = () => ctx.changed();
  const count = h('select', { onchange: e => { const [lo, hi] = e.target.value.split('-').map(Number); s.min = lo; s.max = hi; changed(); } },
    [['1-99', '1 or more'], ['1-1', 'exactly 1'], ['2-2', 'exactly 2'], ['2-99', '2 or more'], ['3-3', 'exactly 3']].map(([v, l]) => h('option', { value: v }, l)));
  count.value = `${s.min || 1}-${s.max || 99}`;
  return h('div', { class: 'col' },
    h('div', { class: 'row' }, h('b', {}, '1 Tuner:'), materialRule(s.tuner, changed)),
    h('div', { class: 'row' }, h('b', {}, 'Non-Tuner monsters:'), count, materialRule(s.nontuner, changed)));
};
W.xyz = (f, rec, ctx) => {
  if (rec.type !== 'XYZ Monster') return h('p', { class: 'muted' }, 'Only Xyz Monsters have Xyz Materials. Pick "Xyz Monster" as the card kind.');
  const x = rec[f.key] = rec[f.key] || { count: 2, filter: { k: 'any' } };
  x.filter = x.filter || { k: 'any' };
  const n = selectOf([2, 3, 4, 5].map(v => [v, String(v)]), x.count || 2, v => { x.count = Number(v); ctx.changed(); });
  return h('div', { class: 'row' }, n, h('span', {}, `Level ${rec.level || 4} monsters,`), materialRule(x.filter, () => ctx.changed()),
    help('The Level of the materials is this card\'s Rank (tab Card).'));
};

W.card_ritual = (f, rec, ctx) => {
  if (!(isSpell(rec) && rec.race === 'Ritual')) return h('p', { class: 'muted' }, 'Only a Ritual Spell (Spell Card, kind Ritual) summons a Ritual Monster.');
  const b = h('button', { type: 'button', class: 'ref-pick', onclick: async () => {
    const id = await pickCards({ title: 'The Ritual Monster this Spell summons', single: true, filter: c => /Ritual/.test(c[2]) && /Monster/.test(c[2]) });
    if (id) { rec[f.key] = id; ctx.changed(); b.textContent = card(id)?.[1] || String(id); }
  } }, rec[f.key] ? card(rec[f.key])?.[1] || String(rec[f.key]) : 'Choose Ritual Monster…');
  return b;
};

// ---- picture -----------------------------------------------------------------------------------------------------
W.card_art = (f, rec, ctx) => {
  const wrap = h('div', { class: 'image-field' });
  const draw = bust => wrap.replaceChildren(
    rec._new ? h('div', { class: 'noart' }, 'Save the card to see its picture') : h('img', { class: 'card-pic', src: cardImage(rec.id, 300) + (bust ? '&v=' + bust : ''), alt: '', onerror: e => e.target.replaceWith(h('div', { class: 'noart' }, 'No picture yet: the game draws a plain one')) }),
    h('div', { class: 'col' },
      h('button', { type: 'button', onclick: async () => {
        const file = await new Promise(res => { const i = h('input', { type: 'file', accept: 'image/*', onchange: () => res(i.files[0] || null) }); i.click(); });
        if (!file) return;
        try {
          const r = await upload(`upload?kind=cards&field=art&key=${encodeURIComponent(rec.id)}`, file);
          rec._art = r.value === 'artwork';
          toast(r.value === 'artwork' ? 'Artwork added. The Maker draws the card around it and updates it when you save.' : 'Card picture added.');
          draw(Date.now());
        } catch (e) { toast(e.message, 'error'); }
      } }, 'Upload picture…'),
      help('A whole card picture (portrait, like a real card) is used as it is. Any other picture, for example a square artwork, becomes the artwork: the Maker draws the frame, name, stars, text and ATK/DEF around it, and redraws them each time you save.')));
  draw();
  return wrap;
};

// ---- effects -----------------------------------------------------------------------------------------------------
const LANES = [['conds', 'When / if', 'Timing or condition'], ['costs', 'Cost', 'Cost'], ['acts', 'Do', 'Action'], ['limits', 'Limit', 'Limit'], ['others', 'Extra', 'Coin, die, upkeep']];
const KINDS = [['activated', 'Activated (the player uses it)'], ['continuous', 'Always on'], ['rule', 'Summon rule or card property']];
const WORDS = {
  side: { opp: "your opponent's", you: 'your', both: "either player's", any: "either player's" },
};
const ZONE_WHERE = {
  field: { you: 'you control', opp: 'your opponent controls', both: 'on the field', any: 'on the field' },
  gy: { you: 'in your GY', opp: "in your opponent's GY", both: 'in either GY', any: 'in either GY' },
  hand: { you: 'in your hand', opp: "in your opponent's hand", both: 'in either hand', any: 'in either hand' },
  deck: { you: 'in your Deck', opp: "in your opponent's Deck", both: 'in either Deck', any: 'in either Deck' },
  banished: { you: 'that you have banished', opp: 'that your opponent has banished', both: 'that are banished', any: 'that are banished' },
  extra: { you: 'in your Extra Deck', opp: "in your opponent's Extra Deck", both: 'in either Extra Deck', any: 'in either Extra Deck' },
  field_gy: { you: 'on your field or in your GY', opp: "on your opponent's field or in their GY", both: 'on the field or in either GY', any: 'on the field or in either GY' },
};
export function autoFilter(p) {
  const many = (p.n ?? 1) != 1 || p.up_to;
  const nouns = { monster: ['monster', 'monsters'], spell: ['Spell Card', 'Spell Cards'], trap: ['Trap Card', 'Trap Cards'], st: ['Spell/Trap Card', 'Spell/Trap Cards'], card: ['card', 'cards'], all: ['card', 'cards'] };
  const noun = (nouns[p.kind] || nouns.card)[many ? 1 : 0];
  const adj = [p.faceup ? 'face-up' : '', p.pos === 'attack' ? 'Attack Position' : p.pos === 'defense' ? 'Defense Position' : '',
    p.level_max ? `Level ${p.level_max} or lower` : p.level_min ? `Level ${p.level_min} or higher` : '', p.attr || '', p.race || ''].filter(Boolean).join(' ');
  const zone = ['mzone', 'st', 'field'].includes(p.zone) || !p.zone ? 'field' : p.zone;
  const where = (ZONE_WHERE[zone] || ZONE_WHERE.field)[p.side || 'opp'] || '';
  const atk = p.atk_max ? ` with ${p.atk_max} or less ATK` : p.atk_min ? ` with ${p.atk_min} or more ATK` : '';
  return `${adj ? adj + ' ' : ''}${noun} ${where}${atk}`.trim();
}
const SELECTOR = ['side', 'zone', 'kind', 'faceup', 'race', 'attr', 'level_max', 'level_min', 'atk_max', 'atk_min', 'pos', 'n', 'up_to'];
const custom = new WeakSet();

export function blockSentence(def, p, B) {
  if (!def) return p.k;
  const opt = (key, v) => { const spec = B.params[key]; const o = spec?.options?.find(x => String(x[0]) === String(v)); return o ? o[1] : v; };
  const n = p.n ?? (def.n ? def.n[0] : 1);
  const toWord = { destroy: 'destroy', hand: 'return to the hand', banish: 'banish', grave: 'send to the GY', deck: 'shuffle into the Deck', decktop: 'place on top of the Deck', facedown: 'change to face-down', toggle: 'change the position of' };
  const verbAt = { hand: 'return', grave: 'send', deck: 'shuffle', decktop: 'place', facedown: 'change', toggle: 'change' };
  const text = def.text.replace(/\{(\w+)\}/g, (_, k) => {
    if (k === 'n') return n;
    if (k === 's') return n == 1 ? '' : 's';
    if (k === 'filter') return p.filter || autoFilter(p);
    if (k === 'verb') return /\{verb\} it\b/.test(def.text) ? (verbAt[p.to] || toWord[p.to] || 'destroy') : (toWord[p.to] || 'destroy');
    if (k === 'names' || k === 'names_or') return (p.names || []).map(x => `"${x}"`).join(k === 'names' ? ' and ' : ' or ') || '…';
    if (k === 'what') return 'card';
    if (k === 'nth') return n;
    const v = p[k] ?? p[{ mon_race: 'race', mon_attr: 'attr' }[k]];
    return v === undefined || v === '' ? '…' : Array.isArray(v) ? v.join(', ') : opt(k, v);
  });
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function defaultsFor(def, slot) {
  const ex = def.examples.find(e => e.slot === slot) || def.examples[0];
  const p = { k: def.k, ...(ex ? structuredClone(ex.params) : {}) };
  if (def.n && p.n === undefined) p.n = def.n[0];
  if (def.uses.includes('race') && p.race === undefined && /\{(race|mon_race)\}/.test(def.text)) p.race = 'Dragon';
  if (def.uses.includes('attr') && p.attr === undefined && /\{(attr|mon_attr)\}/.test(def.text)) p.attr = 'DARK';
  // A real card's words for the cards it picks fit that card; a new one gets words made from its settings.
  if (def.uses.includes('filter') && (p.side || p.zone || p.kind)) p.filter = autoFilter(p);
  return p;
}

function paramField(key, p, B, onchange) {
  const spec = B.params[key] || { label: key, type: 'text' };
  const set = v => { if (v === '' || v === null || v === undefined || (Array.isArray(v) && !v.length)) delete p[key]; else p[key] = v; onchange(); };
  let el;
  if (key === 'filter') {
    el = h('input', { class: 'wide-input', value: p.filter ?? autoFilter(p), oninput: e => { custom.add(p); p.filter = e.target.value; onchange(true); } });
    return labelled('Which cards (card text)', el);
  }
  if (spec.type === 'int') el = h('input', { type: 'number', class: 'small', value: p[key] ?? '', oninput: e => set(e.target.value === '' ? undefined : parseInt(e.target.value, 10)) });
  else if (spec.type === 'bool') return h('label', { class: 'check' }, h('input', { type: 'checkbox', checked: !!p[key], onchange: e => set(e.target.checked || undefined) }), spec.label);
  else if (spec.type === 'select') el = selectOf(spec.options, p[key], v => set(v));
  else if (spec.type === 'multi') el = h('span', { class: 'checks' }, spec.options.map(([v, l]) => h('label', { class: 'check' }, h('input', { type: 'checkbox', checked: (p[key] || []).includes(v), onchange: e => {
    const list = (p[key] || []).filter(x => x !== v); if (e.target.checked) list.push(v); set(list);
  } }), l)));
  else if (spec.type === 'cardnames' || spec.type === 'cardname') el = h('button', { type: 'button', class: 'ref-pick', onclick: async () => {
    const got = await pickCards({ title: spec.label, single: spec.type === 'cardname', initial: [] });
    if (!got) return;
    set(spec.type === 'cardname' ? card(got)?.[1] : got.map(id => card(id)?.[1]).filter(Boolean)); onchange(true);
  } }, (spec.type === 'cardname' ? p[key] : (p[key] || []).join(', ')) || 'Choose…');
  else el = h('input', { value: p[key] ?? '', oninput: e => set(e.target.value) });
  return labelled(spec.label, el);
}

function blockEditor(p, B, slot, onchange, onremove, type) {
  const def = B.byKey.get(p._cat + ':' + p.k);
  const title = h('div', { class: 'cblock-text' });
  const params = h('div', { class: 'cblock-params' });
  const sync = () => {
    if (def?.uses.includes('filter') && !custom.has(p)) {
      if (p.filter !== undefined && p.filter !== autoFilter(p)) custom.add(p);
    }
    title.textContent = blockSentence(def, p, B);
  };
  const drawParams = () => {
    const shown = [...new Set([...(def?.uses || []).filter(k => p[k] !== undefined || ['n', 'side', 'zone', 'kind', 'to', 'race', 'attr', 'filter'].includes(k)), ...Object.keys(p).filter(k => k !== 'k' && k !== '_cat' && !['tails_acts', 'bands'].includes(k))])];
    const rest = (def?.uses || []).filter(k => !shown.includes(k));
    params.replaceChildren(shown.map(k => paramField(k, p, B, redraw => {
      if (!custom.has(p) && SELECTOR.includes(k) && def?.uses.includes('filter')) { p.filter = autoFilter(p); const f = params.querySelector('input.wide-input'); if (f) f.value = p.filter; }
      sync(); onchange(); if (redraw) drawParams();
    })), rest.length ? h('details', { class: 'more' }, h('summary', {}, 'More settings'), h('div', { class: 'row wrap' }, rest.map(k => h('button', { type: 'button', class: 'ghost small', onclick: () => { p[k] = B.params[k]?.type === 'bool' ? true : B.params[k]?.type === 'int' ? 1 : B.params[k]?.options?.[0]?.[0] ?? ''; sync(); onchange(); drawParams(); } }, '+ ' + (B.params[k]?.label || k))))) : null,
    p.tails_acts || p.bands ? h('p', { class: 'help' }, 'This block has its own actions (Tails or die results). Edit them under Advanced.') : null);
  };
  sync();
  drawParams();
  const fits = !def || forCard(def, slot, type);
  return h('div', { class: 'cblock' + (fits ? '' : ' warn') }, h('div', { class: 'cblock-head' }, title,
    !fits ? h('span', { class: 'pill warn' }, 'not for this card kind') : null,
    h('button', { type: 'button', class: 'icon', title: 'Remove', onclick: onremove }, '×')), params);
}

// A block fits the card's slot, and the Studio's own blocks (Synchro/Xyz timing, detach) only the card type they are for.
const forCard = (b, slot, type) => b.fits.includes(slot) && (!b.only || b.only === type) && !(b.skip || []).includes(type);

function pickBlock(B, cat, slot, type) {
  return new Promise(resolve => {
    const q = h('input', { type: 'search', placeholder: 'Search, e.g. draw, destroy, Special Summon…', oninput: debounce(() => draw(), 120) });
    const all = h('label', { class: 'check' }, h('input', { type: 'checkbox', onchange: () => draw() }), 'Also show blocks made for other card kinds');
    const list = h('div', { class: 'ref-list' });
    const rows = B.blocks.filter(b => b.cat === cat);
    const draw = () => {
      const s = fold(q.value);
      const hits = rows.filter(b => (all.firstChild.checked || forCard(b, slot, type)) && (!s || fold(b.text + ' ' + b.label + ' ' + b.k).includes(s)));
      const group = b => cat === 'conds' ? (b.event ? 'When (timing)' : 'If (condition)') : '';
      let last = null;
      list.replaceChildren(hits.slice(0, 400).flatMap(b => {
        const out = [];
        const g = group(b);
        if (g && g !== last) { out.push(h('div', { class: 'nav-group' }, g)); last = g; }
        const p = defaultsFor(b, slot);
        out.push(h('button', { type: 'button', class: 'ref-row', onclick: () => { resolve(b); m.close(); } }, h('b', {}, blockSentence(b, p, B)),
          h('span', { class: 'muted' }, [b.label, b.examples.length ? `${b.examples.length} real card${b.examples.length > 1 ? 's' : ''}` : ''].filter(Boolean).join(' · '))));
        return out;
      }), hits.length > 400 ? h('p', { class: 'muted' }, `${hits.length - 400} more: search to narrow it down.`) : null, !hits.length ? h('p', { class: 'muted' }, 'Nothing found.') : null);
    };
    const m = modal('Add a block', h('div', {}, h('div', { class: 'filters' }, q, all), list), { wide: true, actions: [['Cancel', () => resolve(null)]] });
    m.box.querySelector('.modal-head button').addEventListener('click', () => resolve(null));
    draw();
    q.focus();
  });
}

// The effect: blocks (no code) or the card's own Lua script, never both (the game runs the script when there is one).
W.card_effects = (f, rec, ctx) => {
  const wrap = h('div', { class: 'card-effect-mode' });
  const draw = () => {
    if (rec.type === 'Normal Monster' && !usesLua(rec)) { wrap.replaceChildren(blockEffects(f, rec, ctx)); return; }
    const lua = usesLua(rec);
    const choose = async next => { if (next === lua) return; if (await (next ? switchToLua(rec, ctx) : switchToBlocks(rec, ctx))) ctx.redraw ? ctx.redraw() : draw(); };
    wrap.replaceChildren(
      h('div', { class: 'segmented', role: 'radiogroup', 'aria-label': 'How the effect is made' },
        h('button', { type: 'button', role: 'radio', 'aria-checked': String(!lua), class: lua ? '' : 'on', onclick: () => choose(false) }, 'Blocks (no code)'),
        h('button', { type: 'button', role: 'radio', 'aria-checked': String(lua), class: lua ? 'on' : '', onclick: () => choose(true) }, 'Own Lua script')),
      lua ? luaEditor(rec, ctx) : [blockEffects(f, rec, ctx), blockTests(rec)]);
  };
  draw();
  return wrap;
};

function blockEffects(f, rec, ctx) {
  const wrap = h('div', { class: 'card-effects' });
  const preview = h('div', { class: 'card-preview' }, h('p', { class: 'muted' }, 'The card text appears here.'));
  const refresh = debounce(async () => {
    try {
      const clean = JSON.parse(JSON.stringify(rec, (k, v) => k === '_cat' ? undefined : v));
      const r = await post('card-preview', clean);
      preview.replaceChildren(h('h3', {}, 'Card text (written by the game)'), r.problem ? h('p', { class: 'error-text' }, 'This does not work yet: ' + r.problem) : h('p', { class: 'card-text' }, r.text || (rec.desc ? rec.desc : 'No effect.')));
    } catch (e) { preview.replaceChildren(h('p', { class: 'error-text' }, e.message)); }
  }, 500);
  cardBlocks().then(B => {
    const draw = () => {
      if (rec.type === 'Normal Monster') { wrap.replaceChildren(h('p', { class: 'muted' }, 'Normal Monsters have no effect. Their card text is flavor text (tab Card).')); return; }
      const slot = slotOf(rec, B);
      const list = rec[f.key] = rec[f.key] || [];
      for (const e of list) for (const [cat] of LANES) for (const p of e[cat] || []) Object.defineProperty(p, '_cat', { value: cat, enumerable: false, configurable: true });
      const changed = redraw => { ctx.changed(); refresh(); if (redraw) draw(); };
      wrap.replaceChildren(list.map((e, i) => h('div', { class: 'effect' },
        h('div', { class: 'effect-head' }, h('b', {}, `Effect ${i + 1}`), selectOf(KINDS, e.kind || 'activated', v => { e.kind = v; changed(); }),
          h('button', { type: 'button', class: 'icon', title: 'Remove effect', onclick: () => { list.splice(i, 1); changed(true); } }, '×')),
        LANES.map(([cat, label, one]) => h('div', { class: 'lane lane-' + cat }, h('span', { class: 'lane-label' }, label), h('div', { class: 'col' },
          (e[cat] = e[cat] || []).map((p, j) => blockEditor(p, B, slot, () => changed(), () => { e[cat].splice(j, 1); changed(true); }, rec.type)),
          h('button', { type: 'button', class: 'ghost small', onclick: async () => {
            const def = await pickBlock(B, cat, slot, rec.type); if (!def) return;
            const p = defaultsFor(def, slot); Object.defineProperty(p, '_cat', { value: cat, enumerable: false, configurable: true });
            e[cat].push(p); changed(true);
          } }, '+ ' + one)))))),
      h('button', { type: 'button', class: 'ghost', onclick: () => { list.push({ kind: 'activated', conds: [], costs: [], acts: [], limits: [], others: [] }); changed(true); } }, '+ Effect'),
      help('Build each effect from the game\'s own blocks: a timing or condition, a cost, what it does and how often. The game writes the card text from them and plays them in the duel. Blocks come from the game\'s real cards; the number after a block says on how many it is used.'),
      preview);
    };
    draw();
    refresh();
  }).catch(e => wrap.replaceChildren(h('p', { class: 'error-text' }, e.message)));
  return wrap;
}
