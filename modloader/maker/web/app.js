// The Mod Maker's pages. One page per kind of content, each a list plus a form; Check & export; Advanced.
import { get, post, del, upload, assetImage, cardImage, token } from './api.js';
import { h, toast, modal, ask, help, debounce, fold, prompt } from './ui.js';
import { state, loadCatalog } from './state.js';
import { renderFields, advanced, unlockText, blockText } from './form.js';
import { pickRef, refName, eraName, deckBuilder, cardTile, card } from './pickers.js';
import './card-form.js';
import { guidePage } from './guide.js';
import { wikiPage, wikiDirty } from './wiki.js';

const main = document.getElementById('main'), nav = document.getElementById('nav');
let dirty = false;
const NAV = [['mod', 'Mod'], ['packs', 'Boosters'], ['characters', 'Duelists'], ['relics', 'Relics'], ['decks', 'Decks'], ['cards', 'Cards'],
  ['#', 'Shop & rewards'], ['shop_categories', 'Shop categories'], ['relic_weights', 'Relic weights'], ['shop_items', 'Shop specials'], ['starter_decks', 'Starter decks'],
  ['#', 'Progress & duels'], ['achievements', 'Achievements'], ['curses', 'Curses'], ['era_decks', 'Decks per era'],
  ['#', 'Looks & sound'], ['sleeves', 'Card sleeves'], ['lines', 'Opponent lines'],
  ['#', 'Wiki'], ['wiki', 'Wiki pages'],
  ['#', ''], ['check', 'Check & export'], ['advanced', 'Advanced']];

window.addEventListener('beforeunload', e => { if (dirty || wikiDirty()) { e.preventDefault(); e.returnValue = ''; } });
window.addEventListener('hashchange', () => route());
document.getElementById('btn-check').onclick = () => go('check');
document.getElementById('btn-export').onclick = () => exportMod();

export const go = path => { location.hash = '#/' + path; };
async function leave() { if (!dirty) return true; if (await ask('Unsaved changes', 'You have changes that are not saved. Leave without saving?', 'Leave', 'Stay')) { dirty = false; return true; } return false; }

function drawNav(current) {
  const open = !!state.summary;
  nav.replaceChildren(h('button', { class: 'nav-item' + (current === 'projects' ? ' on' : ''), onclick: () => go('projects') }, 'My mods'),
    h('button', { class: 'nav-item' + (current === 'guide' ? ' on' : ''), onclick: () => go('guide') }, 'Guide'),
    ...(open ? NAV : []).map(([k, label]) => k === '#' ? h('div', { class: 'nav-group' }, label) : h('button', { class: 'nav-item' + (current === k ? ' on' : ''), onclick: () => go(k) }, label,
      state.summary.counts[k] !== undefined ? h('small', {}, state.summary.counts[k]) : null)));
  document.getElementById('project-name').textContent = open ? `${state.summary.manifest.name} · v${state.summary.manifest.version}` : 'No mod open';
  document.getElementById('btn-check').hidden = document.getElementById('btn-export').hidden = !open;
}

async function route() {
  const [page, key, extra] = location.hash.replace(/^#\/?/, '').split('/').map(decodeURIComponent);
  if (!state.summary && page && page !== 'projects' && page !== 'guide') return go('projects');
  drawNav(page || 'projects');
  main.replaceChildren(h('p', { class: 'muted' }, 'Loading…'));
  try {
    if (!page || page === 'projects') return await projectsPage();
    if (page === 'guide') return await guidePage(main);
    if (page === 'mod') return await modPage();
    if (page === 'check') return await checkPage();
    if (page === 'wiki') return await wikiPage(main, key, extra || 'en', p => { if (location.hash === '#/' + p) route(); else go(p); });
    if (page === 'advanced') return await advancedPage(key ? [key, extra].filter(Boolean).join('/') : null);
    if (state.schema.documents[page]) return await documentPage(page);
    if (page === 'cards' && !key) return await cardsPage();
    if (state.schema.kinds[page]) return key ? await editPage(page, key) : await listPage(page);
    main.replaceChildren(h('p', {}, 'Page not found.'));
  } catch (e) {
    main.replaceChildren(h('div', { class: 'error-box' }, h('h2', {}, 'Something went wrong'), h('p', {}, e.message)));
  }
}

// ---- projects ----------------------------------------------------------------------------------------------------
async function projectsPage() {
  const { projects } = await get('projects');
  const name = h('input', { placeholder: 'Name of the new mod' });
  const era = h('select', {}, state.schema.eras.map(([v, n]) => h('option', { value: v }, n)));
  const file = h('input', { type: 'file', accept: '.ygomod,.zip', hidden: true, onchange: async () => {
    const f = file.files[0]; if (!f) return;
    toast('Importing ' + f.name + '…');
    try { state.summary = await upload('import-mod?name=' + encodeURIComponent(f.name), f); await opened(); }
    catch (e) { toast(e.message, 'error'); }
  } });
  main.replaceChildren(h('h1', {}, 'My mods'),
    h('p', { class: 'lead' }, 'Make mods for YGO-Rogue Duelist without code: boosters, duelists, relics, decks and more. Your mods are saved in mod-projects next to the game.'),
    h('div', { class: 'card-row' },
      h('div', { class: 'panel' }, h('h2', {}, 'New mod'), h('div', { class: 'row' }, name, era,
        h('button', { class: 'primary', onclick: async () => { try { state.summary = await post('new', { name: name.value, era: +era.value }); await opened(); } catch (e) { toast(e.message, 'error'); } } }, 'Create'))),
      h('div', { class: 'panel' }, h('h2', {}, 'Import a mod'), h('p', { class: 'muted' }, 'Open a .ygomod file to edit it.'), file, h('button', { onclick: () => file.click() }, 'Choose .ygomod file…'))),
    h('h2', {}, 'Open a mod'),
    projects.length ? h('div', { class: 'list' }, projects.map(p => h('button', { class: 'list-row', onclick: async () => {
      try { state.summary = await post('open', { folder: p.folder }); await opened(); } catch (e) { toast(e.message, 'error'); }
    } }, h('b', {}, p.name), h('span', { class: 'muted' }, `v${p.version} · ${eraName(p.era)}`), p.open ? h('span', { class: 'pill' }, 'open') : null))) : h('p', { class: 'muted' }, 'No mods yet.'));
}
async function opened() {
  toast('Loading cards…');
  await loadCatalog();
  toast(`${state.summary.manifest.name} is open.`);
  go('mod');
}
async function refresh() {
  state.summary = await get('summary');
  await loadCatalog();
  drawNav(location.hash.replace(/^#\/?/, '').split('/')[0]);
}

// ---- mod settings ------------------------------------------------------------------------------------------------
async function modPage() {
  const m = structuredClone(state.summary.manifest);
  const mods = await get('mods');
  const ctx = { kind: 'manifest', key: 'icon', changed: () => { dirty = true; } };
  m.separateSave = m.separateSave !== false;
  const fields = [
    { key: 'name', label: 'Name', required: true }, { key: 'version', label: 'Version', placeholder: '1.0.0' },
    { key: 'author', label: 'Author' }, { key: 'description', label: 'Description', type: 'textarea' },
    { key: 'defaultEra', label: 'Era of new content', type: 'era', help: 'New boosters, duelists, relics and imported cards start in this era.' },
    { key: 'separateSave', label: 'Own save file (recommended when the mod adds duelists)', type: 'bool' },
  ];
  // Needed mods: their cards, duelists, decks, boosters and relics show up in every picker of this mod (nothing is
  // copied); the game loads them first and says so when one is missing.
  const deps = h('div', { class: 'dep-list' });
  const KINDS_TEXT = { cards: 'cards', characters: 'duelists', relics: 'relics', packs: 'boosters', decks: 'decks' };
  const drawDeps = list => deps.replaceChildren(list.length ? list.map(x => {
    const brings = Object.entries(x.counts || {}).filter(([, v]) => v).map(([k, v]) => `${v} ${KINDS_TEXT[k] || k}`).join(', ');
    const missing = (x.requires || []).filter(id => !list.some(y => y.id === id));
    return h('label', { class: 'dep' + ((m.requires || []).includes(x.id) ? ' on' : '') },
      h('input', { type: 'checkbox', checked: (m.requires || []).includes(x.id), onchange: e => {
        m.requires = (m.requires || []).filter(y => y !== x.id).concat(e.target.checked ? [x.id] : []); dirty = true;
        e.target.closest('.dep').classList.toggle('on', e.target.checked);
      } }),
      h('div', {}, h('b', {}, x.name), h('span', { class: 'muted' }, ` v${x.version}` + (x.author ? ` · ${x.author}` : '')),
        x.through ? h('span', { class: 'pill' }, 'loaded through another needed mod') : null,
        h('div', { class: 'muted small' }, brings ? 'Brings ' + brings + '.' : 'Changes the game, adds no entries of its own.'),
        (x.requires || []).length ? h('div', { class: 'muted small' }, 'Needs: ' + x.requires.map(id => list.find(y => y.id === id)?.name || id + ' (not installed)').join(', ')) : null,
        missing.length ? h('div', { class: 'error-text small' }, 'Install the mods it needs too.') : null));
  }) : h('p', { class: 'muted' }, 'No other mods installed yet. Add one with the button below.'));
  drawDeps(mods);
  const modFile = h('input', { type: 'file', accept: '.ygomod,.zip', multiple: true, hidden: true, onchange: async () => {
    for (const f of modFile.files) {
      try {
        const r = await upload('install-mod?name=' + encodeURIComponent(f.name), f);
        if (!(m.requires || []).includes(r.id)) { m.requires = (m.requires || []).concat([r.id]); dirty = true; }
        drawDeps(r.mods);
        toast(`${r.name} v${r.version} is installed and ticked. Save to keep it as a needed mod.`);
      } catch (e) { toast(f.name + ': ' + e.message, 'error'); }
    }
    modFile.value = '';
  } });
  const depProblem = state.summary.problem ? h('p', { class: 'error-text' }, state.summary.problem) : null;
  const log = { changelog: structuredClone(m.changelog || []) };
  for (const e of log.changelog) e.notes_text = (e.notes || []).join('\n');
  const changelog = renderFields([{ key: 'changelog', label: 'Patch notes', type: 'list', item: 'Version', fields: [
    { key: 'version', label: 'Version' }, { key: 'date', label: 'Date', placeholder: '2026-12-16' }, { key: 'notes_text', label: 'What changed (one point per line)', type: 'textarea' }] }],
  log, ctx);
  main.replaceChildren(h('h1', {}, 'Mod'), h('div', { class: 'form-grid' }, renderFields(fields, m, ctx)),
    h('h2', {}, 'Needs these mods'),
    help('Tick a mod to build on it: its cards, duelists, decks, boosters and relics appear in all lists here, without copying them. The game loads it before your mod and tells players when it is missing. Mods it needs come along on their own.'),
    depProblem, deps, h('div', { class: 'row' }, modFile, h('button', { onclick: () => modFile.click() }, 'Add a mod file…'),
      h('span', { class: 'muted small' }, 'Copies a .ygomod into the game\'s mods folder, so you can build on it.')),
    h('h2', {}, 'Patch notes'), ...changelog,
    h('p', { class: 'muted' }, 'Technical id: ', h('code', {}, m.id)),
    h('div', { class: 'sticky-actions' }, h('button', { class: 'primary', onclick: async () => {
      try {
        m.changelog = log.changelog.map(e => ({ version: e.version, date: e.date, notes: String(e.notes_text || '').split('\n').map(s => s.trim()).filter(Boolean) }));
        state.summary = await post('manifest', m); dirty = false; toast('Saved.'); await refresh();
      } catch (e) { toast(e.message, 'error'); }
    } }, 'Save')));
}

// ---- lists -------------------------------------------------------------------------------------------------------
function cell(kind, col, r) {
  const v = r[col];
  if (col === 'era') return eraName(v ?? 0);
  if (typeof v === 'boolean') return v ? 'Yes' : '–';
  if (col === 'unlock') return v ? 'Locked' : 'Open';
  return v ?? '';
}
function thumb(kind, r) {
  if (!r.image) return h('div', { class: 'thumb noart' });
  const p = kind === 'packs' ? r.image : kind === 'relics' ? (/\.(png|jpe?g|webp|gif)$/i.test(r.image) ? 'assets/relics/' + r.image : null) : 'assets/' + r.image;
  if (!p) { const c = state.cardByName.get(r.image); return c ? h('img', { class: 'thumb', src: cardImage(c[0], 120), loading: 'lazy', alt: '' }) : h('div', { class: 'thumb noart' }); }
  return h('img', { class: 'thumb', src: assetImage(p, 120), loading: 'lazy', alt: '', onerror: e => e.target.replaceWith(h('div', { class: 'thumb noart' })) });
}
async function listPage(kind) {
  const k = state.schema.kinds[kind];
  const rows = await get('list/' + kind);
  const q = h('input', { type: 'search', placeholder: `Search ${k.label.toLowerCase()}…`, oninput: debounce(() => draw()) });
  const era = h('select', { onchange: () => draw() }, h('option', { value: '' }, 'All eras'), state.schema.eras.map(([v, n]) => h('option', { value: v }, n)));
  const body = h('tbody');
  const draw = () => {
    const s = fold(q.value);
    body.replaceChildren(...rows.filter(r => (!s || fold(r.name + ' ' + r.key).includes(s)) && (era.value === '' || String(r.era ?? 0) === era.value)).map(r => h('tr', { onclick: () => go(`${kind}/${encodeURIComponent(r.key)}`) },
      kind !== 'decks' ? h('td', { class: 'thumb-cell' }, thumb(kind, r)) : null,
      k.columns.map(([c]) => h('td', {}, cell(kind, c, r))),
      h('td', { class: 'actions' },
        kind !== 'cards' ? h('button', { class: 'ghost small', onclick: async e => { e.stopPropagation(); try { const res = await post(`duplicate/${kind}/${encodeURIComponent(r.key)}`); await refresh(); go(`${kind}/${encodeURIComponent(res.key)}`); } catch (er) { toast(er.message, 'error'); } } }, 'Duplicate') : null,
        h('button', { class: 'ghost small danger', onclick: async e => {
          e.stopPropagation();
          if (!await ask('Delete', `Delete "${r.name}"? This cannot be undone.`, 'Delete')) return;
          try { await del(`record/${kind}/${encodeURIComponent(r.key)}`); toast('Deleted.'); await refresh(); if (location.hash.replace(/^#\/?/, '') === kind) listPage(kind); } catch (er) { toast(er.message, 'error'); }
        } }, 'Delete')))));
  };
  const actions = h('div', { class: 'row' }, q, era,
    kind !== 'cards' ? h('button', { class: 'primary', onclick: () => go(`${kind}/new`) }, `+ New ${k.one.toLowerCase()}`) : null,
    kind === 'decks' ? ydkButton() : null);
  main.replaceChildren(h('h1', {}, k.label), help(k.help), actions,
    h('table', { class: 'table' }, h('thead', {}, h('tr', {}, kind !== 'decks' ? h('th', {}) : null, k.columns.map(([, l]) => h('th', {}, l)), h('th', {}))), body));
  draw();
  if (!rows.length) main.append(h('p', { class: 'muted' }, `No ${k.label.toLowerCase()} yet.`));
}

function ydkButton() {
  const file = h('input', { type: 'file', accept: '.ydk,.txt', multiple: true, hidden: true, onchange: async () => {
    let last = null;
    for (const f of file.files) {
      try {
        const r = await upload('import-deck?name=' + encodeURIComponent(f.name), f);
        last = r;
        toast(`${r.name}: ${r.main} main, ${r.extra} extra, ${r.side} side cards.` + (r.missing.length ? ` Not in the game or this mod (left out): ${r.missing.join(', ')}` : ''), r.missing.length ? 'error' : undefined);
      } catch (e) { toast(f.name + ': ' + e.message, 'error'); }
    }
    file.value = '';
    await refresh();
    if (last) go('decks/' + encodeURIComponent(last.key)); else if (location.hash === '#/decks') listPage('decks');
  } });
  return h('span', {}, file, h('button', { onclick: () => file.click(), title: 'Deck files from EDOPro, YGOPro or Dueling Nexus' }, 'Import .ydk…'));
}

// ---- one entry ---------------------------------------------------------------------------------------------------
async function editPage(kind, key) {
  if (kind === 'decks') return deckPage(key);
  const k = state.schema.kinds[kind];
  const rec = key === 'new' ? await get('blank/' + kind) : await get(`record/${kind}/${encodeURIComponent(key)}`);
  const isNew = !!rec._new;
  const id = rec[k.id];
  dirty = isNew;
  const ctx = { kind, key: String(id), changed: () => { dirty = true; }, redraw: () => draw() };
  const tabs = h('div', { class: 'tabs' }), body = h('div', {});
  const sections = rec._custom && k.custom_sections ? k.custom_sections : k.sections;
  let tab = 0;
  const draw = () => {
    tabs.replaceChildren(...sections.map((s, i) => h('button', { class: 'tab' + (i === tab ? ' on' : ''), onclick: () => { tab = i; draw(); } }, s.title)));
    body.replaceChildren(h('div', { class: 'form-grid' }, renderFields(sections[tab].fields, rec, ctx)), advanced(rec, ctx));
  };
  const save = async () => {
    try {
      const res = await post('record/' + kind, rec);
      dirty = false; toast('Saved.');
      await refresh();
      if (isNew) go(`${kind}/${encodeURIComponent(res.key)}`);
      else if (kind === 'cards' && rec._custom) editPage(kind, key);   // the Maker may have redrawn the card picture
    } catch (e) { toast(e.message, 'error'); }
  };
  main.replaceChildren(h('div', { class: 'crumbs' }, h('a', { href: '#/' + kind }, k.label), ' › ', rec.name || `New ${k.one.toLowerCase()}`),
    h('h1', {}, rec.name || `New ${k.one.toLowerCase()}`), tabs, body,
    h('div', { class: 'sticky-actions' }, h('button', { class: 'ghost', onclick: async () => { if (await leave()) go(kind); } }, 'Back'), h('button', { class: 'primary', onclick: save }, 'Save')));
  draw();
}

async function deckPage(key) {
  const d = key === 'new' ? await get('blank/decks') : await get(`record/decks/${encodeURIComponent(key)}`);
  dirty = key === 'new';
  const name = h('input', { value: d.name, placeholder: 'Deck name', oninput: e => { d.name = e.target.value; dirty = true; } });
  const ai = h('select', { onchange: e => { d.ai_profile = e.target.value; dirty = true; } }, state.catalog.ai_profiles.map(([k, n]) => h('option', { value: k }, n)));
  ai.value = d.ai_profile || 'native';
  const view = h('div', {});
  const draw = () => view.replaceChildren(...['main', 'extra', 'side'].map(s => h('div', { class: 'zone' }, h('h3', {}, `${{ main: 'Main Deck', extra: 'Extra Deck', side: 'Side Deck' }[s]} (${d.sections[s].length})`),
    h('div', { class: 'grid tight' }, d.sections[s].map(id => cardTile(id, { small: true }))))));
  main.replaceChildren(h('div', { class: 'crumbs' }, h('a', { href: '#/decks' }, 'Decks'), ' › ', d.name || 'New deck'), h('h1', {}, d.name || 'New deck'),
    h('div', { class: 'form-grid' }, h('div', { class: 'field' }, h('span', { class: 'label' }, 'Name'), name), h('div', { class: 'field' }, h('span', { class: 'label' }, 'CPU play style'), ai)),
    h('button', { class: 'primary', onclick: async () => { const got = await deckBuilder(d.sections, d.name || 'Deck builder'); if (got) { d.sections = got; dirty = true; draw(); } } }, 'Open deck builder'),
    view, h('div', { class: 'sticky-actions' }, h('button', { class: 'ghost', onclick: async () => { if (await leave()) go('decks'); } }, 'Back'),
      h('button', { class: 'primary', onclick: async () => { try { const r = await post('record/decks', d); dirty = false; toast('Saved.'); await refresh(); if (key === 'new') go('decks/' + encodeURIComponent(r.key)); } catch (e) { toast(e.message, 'error'); } } }, 'Save')));
  draw();
}

// ---- cards -------------------------------------------------------------------------------------------------------
async function cardsPage() {
  const rows = await get('list/cards');
  const lines = h('textarea', { rows: 6, placeholder: 'One card per line: a name (Elemental HERO Neos) or an ID (89943723)' });
  const era = h('select', {}, state.schema.eras.map(([v, n]) => h('option', { value: v }, n))); era.value = state.summary.manifest.defaultEra || 0;
  const imgs = h('input', { type: 'checkbox', checked: true });
  const status = h('p', { class: 'muted' });
  const q = h('input', { type: 'search', placeholder: 'Search this mod\'s cards…', oninput: debounce(() => draw()) });
  const grid = h('div', { class: 'grid' });
  const draw = () => { const s = fold(q.value); grid.replaceChildren(...rows.filter(r => !s || fold(r.name).includes(s)).slice(0, 300).map(r => cardTile(+r.key, { onclick: () => go('cards/' + r.key) }))); };
  main.replaceChildren(h('h1', {}, 'Cards'), help(state.schema.kinds.cards.help),
    h('div', { class: 'panel' }, h('h2', {}, 'Make your own card'), h('p', { class: 'muted' }, 'A new card with your picture, stats and effects built from the game\'s blocks. No code needed.'),
      h('button', { class: 'primary', onclick: () => go('cards/new') }, '+ New card')),
    h('div', { class: 'panel' }, h('h2', {}, 'Import cards'), lines, h('div', { class: 'row' }, h('label', { class: 'inline' }, 'Era', era), h('label', { class: 'check' }, imgs, 'Download artworks'),
      h('button', { class: 'primary', onclick: async () => {
        try {
          const { job } = await post('import-cards', { lines: lines.value.split('\n'), era: +era.value, images: imgs.checked });
          const poll = async () => {
            const j = await get('job/' + job);
            status.textContent = j.text;
            if (j.state === 'running') return setTimeout(poll, 800);
            if (j.state === 'failed') return toast(j.text, 'error');
            const r = j.report || {};
            status.textContent = `Added ${r.added ?? 0}, already there ${r.duplicates ?? 0}, not found ${r.unresolved ?? 0}, not supported ${r.unsupported ?? 0}.` + (j.unresolved?.length ? ' Not found: ' + j.unresolved.map(x => x.entry || x).join(', ') : '');
            await refresh(); if (location.hash === '#/cards') cardsPage();
          };
          poll();
        } catch (e) { toast(e.message, 'error'); }
      } }, 'Import')), status),
    h('h2', {}, `This mod's cards (${rows.length})`), q, grid);
  draw();
}

// ---- documents: parts of weights.json ----------------------------------------------------------------------------
async function documentPage(name) {
  const d = state.schema.documents[name];
  const value = await get('document/' + name);
  const ctx = { kind: name, key: name, changed: () => { dirty = true; } };
  const list = h('div', {});
  const draw = () => list.replaceChildren(...Object.entries(value).map(([key, row]) => h('details', { class: 'subitem', open: Object.keys(value).length < 4 },
    h('summary', {}, d.keyed_by ? refName(d.keyed_by, key) : (row.name || (d.extend ? refName(d.extend, key) + ' (game category)' : key)), h('code', { class: 'muted' }, ' ' + key),
      h('button', { class: 'icon', title: 'Remove', onclick: e => { e.preventDefault(); delete value[key]; dirty = true; draw(); } }, '×')),
    h('div', { class: 'form-grid' }, renderFields(d.fields, row, ctx)))));
  const add = async () => {
    let key;
    if (d.keyed_by) { key = await pickRef(d.keyed_by, { title: 'Which ' + d.item.toLowerCase() + '?' }); if (!key) return; }
    let first = {};
    if (d.extend) {
      const which = await new Promise(res => { const m = modal('Add a ' + d.item.toLowerCase(), h('p', {}, 'Make a new category, or add cards and relics to one of the game\'s categories?'),
        { actions: [['Extend a game category', () => res('game')], ['New category', () => res('new'), 'primary']] }); m.box.querySelector('.modal-head button').addEventListener('click', () => res(null)); });
      if (!which) return;
      if (which === 'game') { key = await pickRef(d.extend, { title: 'Which game category?' }); if (!key) return; }
    }
    if (!d.keyed_by && !key) {
      const label = await prompt('New ' + d.item.toLowerCase(), 'Name'); if (!label || !label.trim()) return;
      key = label.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 40) || 'category';
      first = { name: label.trim() };
    }
    if (value[key]) return toast('Already in the list.');
    value[key] = { ...Object.fromEntries(d.fields.filter(f => f.default !== undefined).map(f => [f.key, f.default])), ...first };
    dirty = true; draw();
  };
  main.replaceChildren(h('h1', {}, d.label), help(d.help), h('button', { class: 'primary', onclick: add }, '+ ' + d.item), list,
    h('div', { class: 'sticky-actions' }, h('button', { class: 'primary', onclick: async () => {
      try { await post('document/' + name, { value }); dirty = false; toast('Saved.'); await refresh(); } catch (e) { toast(e.message, 'error'); }
    } }, 'Save')));
  draw();
}

// ---- check & export ----------------------------------------------------------------------------------------------
async function checkPage() {
  const problems = await get('validate');
  const label = { packs: 'Booster', characters: 'Duelist', relics: 'Relic', file: 'File' };
  main.replaceChildren(h('h1', {}, 'Check & export'),
    problems.length ? h('div', { class: 'warn-box' }, h('h2', {}, `${problems.length} things to fix before export`),
      h('ul', {}, problems.map(p => h('li', {}, p.kind && p.key && p.kind !== 'file' ? h('a', { href: `#/${p.kind}/${encodeURIComponent(p.key)}` }, label[p.kind] + ': ') : null, p.text))))
      : h('div', { class: 'ok-box' }, h('h2', {}, 'Everything looks good'), h('p', {}, 'The mod can be exported.')),
    h('button', { class: 'primary', disabled: problems.length > 0, onclick: exportMod }, 'Export mod'),
    h('p', { class: 'muted' }, 'Export writes the .ygomod file into the game\'s mods folder. Start the game from the launcher to play it.'));
}
async function exportMod() {
  if (dirty && !await ask('Unsaved changes', 'Some changes are not saved and will not be in the export. Export anyway?', 'Export')) return;
  try { const r = await post('export'); toast(`Exported ${r.name} (${(r.size / 1048576).toFixed(1)} MB) to the mods folder.`); }
  catch (e) { toast(e.message, 'error'); go('check'); }
}

// ---- advanced ----------------------------------------------------------------------------------------------------
const TEMPLATES = {
  'code/python/hooks.py': '# Runs inside the game (players are asked to trust the mod).\n# See the game\'s docs/modding/MODDING.md, "Code".\n\ndef on_shop_stocked(run, items, rng):\n    pass\n',
  'code/main.js': '// Runs in the game\'s page (players are asked to trust the mod).\nexport default function (api) {\n}\n',
  'achievements.json': '{\n  "add": []\n}\n', 'run.json': '{\n  "rules": []\n}\n', 'shop.json': '{\n  "items": []\n}\n',
};
async function advancedPage(path) {
  const files = await get('files');
  const editor = h('textarea', { class: 'code', rows: 28, spellcheck: false });
  const title = h('h2', {}, path || 'Choose a file');
  if (path) editor.value = (await get('file/' + path.split('/').map(encodeURIComponent).join('/'))).text;
  const newName = h('input', { placeholder: 'New file, e.g. code/python/hooks.py', list: 'tpl' });
  main.replaceChildren(h('h1', {}, 'Advanced'),
    h('div', { class: 'warn-box' }, h('p', {}, 'For experts: the mod\'s files as text, and your own code. Everything else in the Maker works without this page. Code files make players confirm "Trust this mod" before it runs.')),
    h('div', { class: 'split' },
      h('div', { class: 'files' }, files.map(f => h('a', { class: 'file' + (f.path === path ? ' on' : ''), href: '#/advanced/' + f.path.split('/').map(encodeURIComponent).join('/') }, f.path)),
        h('datalist', { id: 'tpl' }, Object.keys(TEMPLATES).map(k => h('option', { value: k }))),
        h('div', { class: 'row' }, newName, h('button', { class: 'ghost', onclick: async () => {
          const p = newName.value.trim(); if (!p) return;
          try { await post('file/' + p, { text: TEMPLATES[p] || (p.endsWith('.json') ? '{}\n' : '\n') }); go('advanced/' + p); } catch (e) { toast(e.message, 'error'); }
        } }, 'Create'))),
      h('div', { class: 'editor' }, title, path ? editor : h('p', { class: 'muted' }, 'Pick a file on the left.'),
        path ? h('div', { class: 'row' }, h('button', { class: 'primary', onclick: async () => {
          try { await post('file/' + path, { text: editor.value }); toast('Saved.'); await refresh(); } catch (e) { toast(e.message, 'error'); }
        } }, 'Save file')) : null)));
}

// ---- start -------------------------------------------------------------------------------------------------------
(async () => {
  if (!token) { main.replaceChildren(h('div', { class: 'error-box' }, h('h2', {}, 'Start the Mod Maker from the launcher'), h('p', {}, 'This page only works when the launcher opens it.'))); return; }
  try {
    state.schema = await get('schema');
    const p = await get('projects');
    if (p.open) { state.summary = p.open; await loadCatalog(); }
    route();
  } catch (e) { main.replaceChildren(h('div', { class: 'error-box' }, h('h2', {}, 'The Mod Maker could not start'), h('p', {}, e.message))); }
})();
