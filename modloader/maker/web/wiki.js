// The Wiki page: the mod's own pages in the game's wiki (maker/wiki.py). Text in Markdown with pictures, GIFs and
// short videos, one file per language; the game shows the page in the player's language, else in English.
import { get, post, del, upload, cardImage, token } from './api.js';
import { h, toast, ask, prompt, help } from './ui.js';
import { state } from './state.js';
import { pickCards, pickRef, refName, card } from './pickers.js';

const LANGS = [['en', 'English'], ['de', 'Deutsch'], ['fr', 'Français'], ['it', 'Italiano'], ['pt', 'Português'], ['es', 'Español']];
const mediaURL = path => `/api/wiki-media?p=${encodeURIComponent(path)}&t=${encodeURIComponent(token)}`;
let dirty = false;
export const wikiDirty = () => dirty;

// ---- Preview (the same Markdown subset the game draws, as DOM, never HTML) -------------------------------------------
function inline(text) {
  const out = [], re = /(!\[[^\]]*\]\([^)\s]+\)|\[[^\]]+\]\([^)\s]+\)|\{\{\w+:[^}]+\}\}|\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const t = m[0];
    let x;
    if ((x = /^!\[([^\]]*)\]\(([^)\s]+)\)$/.exec(t))) out.push(media(x[2], x[1]));
    else if ((x = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(t))) out.push(h('a', { class: 'wiki-prev-link', title: x[2] }, x[1]));
    else if ((x = /^\{\{(\w+):([^}]+)\}\}$/.exec(t))) out.push(block(x[1], x[2]));
    else out.push(t.startsWith('**') ? h('b', {}, t.slice(2, -2)) : t.startsWith('`') ? h('code', {}, t.slice(1, -1)) : h('i', {}, t.slice(1, -1)));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}
function media(src, alt) {
  const path = src.replace(/^\.\//, '').replace(/^wiki\//, '');
  const el = /\.(webm|mp4)$/i.test(path) ? h('video', { src: mediaURL(path), autoplay: true, loop: true, muted: true, playsinline: true, controls: true }) : h('img', { src: mediaURL(path), alt });
  return h('figure', { class: 'wiki-prev-media' }, el, alt ? h('figcaption', {}, alt) : null);
}
function block(kind, value) {
  const v = value.trim();
  if (kind === 'card' || kind === 'cards') return h('span', { class: 'wiki-prev-cards' }, v.split(',').map(x => {
    const c = card(x.trim()) || state.cardByName.get(x.trim()); return c ? h('img', { src: cardImage(c[0], 120), title: c[1] }) : h('span', { class: 'pill warn' }, 'Unknown card: ' + x.trim());
  }));
  const label = { pack: 'Booster', duelist: 'Duelist', relic: 'Relic' }[kind];
  const ref = { pack: 'packs', duelist: 'characters', relic: 'relics' }[kind];
  if (!label) return h('span', { class: 'pill warn' }, `Unknown block "${kind}"`);
  const name = kind === 'duelist' ? v : refName(ref, v);
  return h('span', { class: 'pill' }, `${label}: ${name}`);
}
export function preview(src) {
  const out = [], lines = String(src || '').replace(/\r/g, '').split('\n');
  let para = [], list = null, quote = [], table = [];
  const flush = () => {
    if (para.length) { out.push(h('p', {}, inline(para.join(' ')))); para = []; }
    if (list) { out.push(h(list.tag, {}, list.items.map(i => h('li', {}, inline(i))))); list = null; }
    if (quote.length) { out.push(h('blockquote', {}, inline(quote.join(' ')))); quote = []; }
    if (table.length) {
      const rows = table.filter(r => !/^\|?\s*:?-{2,}/.test(r)).map(r => r.replace(/^\||\|$/g, '').split('|').map(c => c.trim()));
      out.push(h('table', { class: 'wiki-prev-table' }, h('thead', {}, h('tr', {}, rows[0].map(c => h('th', {}, inline(c))))), h('tbody', {}, rows.slice(1).map(r => h('tr', {}, r.map(c => h('td', {}, inline(c))))))));
      table = [];
    }
  };
  for (const raw of lines) {
    const line = raw.trimEnd(); let m;
    if (!line.trim()) { flush(); continue; }
    if ((m = /^(#{1,4})\s+(.*)$/.exec(line))) { flush(); out.push(h('h' + Math.min(4, m[1].length + 1), {}, inline(m[2]))); continue; }
    if (/^(-{3,}|\*{3,})$/.test(line.trim())) { flush(); out.push(h('hr')); continue; }
    if (line.trim().startsWith('|')) { if (para.length || list || quote.length) { const t = table; table = []; flush(); table = t; } table.push(line.trim()); continue; }
    if ((m = /^\s*>\s?(.*)$/.exec(line))) { if (para.length || list) flush(); quote.push(m[1]); continue; }
    if ((m = /^\s*[-*]\s+(.*)$/.exec(line))) { if (para.length || quote.length || list?.tag !== 'ul') flush(); list = list || { tag: 'ul', items: [] }; list.items.push(m[1]); continue; }
    if ((m = /^\s*\d+[.)]\s+(.*)$/.exec(line))) { if (para.length || quote.length || list?.tag !== 'ol') flush(); list = list || { tag: 'ol', items: [] }; list.items.push(m[1]); continue; }
    if (list || quote.length || table.length) flush();
    para.push(line.trim());
  }
  flush();
  return out;
}

// ---- Page --------------------------------------------------------------------------------------------------------
export async function wikiPage(main, slug, lang = 'en', go) {
  const info = await get('wiki');
  dirty = false;
  const page = info.pages.find(p => p.slug === slug) || null;
  const list = h('div', { class: 'list wiki-pages' }, info.pages.length ? info.pages.map((p, i) => h('div', { class: 'list-row' + (p.slug === slug ? ' on' : '') },
    h('button', { class: 'link', onclick: () => go(`wiki/${p.slug}`) }, h('b', {}, p.title)),
    h('span', { class: 'muted' }, p.langs.map(l => l.toUpperCase()).join(' · ')),
    h('span', { class: 'row-actions' },
      h('button', { class: 'icon', title: 'Up', disabled: i === 0, onclick: () => move(i, -1) }, '↑'),
      h('button', { class: 'icon', title: 'Down', disabled: i === info.pages.length - 1, onclick: () => move(i, 1) }, '↓')))) : h('p', { class: 'muted' }, 'No pages yet.'));
  async function move(i, step) {
    const order = info.pages.map(p => p.slug); const [x] = order.splice(i, 1); order.splice(i + step, 0, x);
    try { await post('wiki-meta', { value: { ...info.meta, pages: order } }); go(`wiki/${slug || ''}`, true); } catch (e) { toast(e.message, 'error'); }
  }
  const newPage = async () => {
    const name = await prompt('New page', 'Page name (lowercase letters, digits and -, e.g. "overview")', info.pages.length ? '' : 'overview');
    if (!name) return;
    const s = name.trim().toLowerCase().replace(/[^a-z0-9-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40);
    if (!s) return toast('Use letters or digits in the name.', 'error');
    try { await post(`wiki-page/${s}/en`, { text: `# ${name.trim()}\n\nWrite about your mod here.\n` }); go(`wiki/${s}`); } catch (e) { toast(e.message, 'error'); }
  };

  // Media: upload, insert, cover, delete.
  const file = h('input', { type: 'file', accept: 'image/png,image/jpeg,image/webp,image/gif,video/webm,video/mp4', multiple: true, hidden: true, onchange: async () => {
    for (const f of file.files) {
      toast('Uploading ' + f.name + '…');
      try { await upload('wiki-media?name=' + encodeURIComponent(f.name), f); } catch (e) { toast(e.message, 'error'); return; }
    }
    toast('Uploaded.'); go(`wiki/${slug || ''}`, true);
  } });
  const mediaGrid = h('div', { class: 'wiki-media-grid' }, info.media.map(m => h('div', { class: 'wiki-media-item' + (info.meta.cover === m.path ? ' cover' : '') },
    m.video ? h('video', { src: mediaURL(m.path), muted: true, loop: true, autoplay: true, playsinline: true }) : h('img', { src: mediaURL(m.path), alt: '' }),
    h('small', {}, m.path.replace('media/', ''), ` · ${(m.size / 1048576).toFixed(1)} MB`),
    h('div', { class: 'row' },
      page ? h('button', { onclick: () => insert(`\n![${m.video ? 'Video' : 'Picture'}](${m.path})\n`) }, 'Insert') : null,
      m.video ? null : h('button', { title: 'Shown on the mod\'s tile and at the top of its page', onclick: async () => { try { await post('wiki-meta', { value: { ...info.meta, pages: info.pages.map(p => p.slug), cover: m.path } }); go(`wiki/${slug || ''}`, true); } catch (e) { toast(e.message, 'error'); } } }, info.meta.cover === m.path ? 'Cover ✓' : 'Use as cover'),
      h('button', { class: 'danger', onclick: async () => { if (!await ask('Delete file', `Delete ${m.path}? Pages that show it lose it.`, 'Delete')) return; try { await del('wiki-media?p=' + encodeURIComponent(m.path)); go(`wiki/${slug || ''}`, true); } catch (e) { toast(e.message, 'error'); } } }, 'Delete')))));

  // Summary (shown on the mod's tile in the wiki), per language.
  const summary = h('textarea', { rows: 2, maxlength: 300, placeholder: 'One or two sentences about your mod' }, '');
  summary.value = (info.meta.summary || {})[lang] || '';
  const saveSummary = async () => {
    try { await post('wiki-meta', { value: { ...info.meta, pages: info.pages.map(p => p.slug), summary: { ...(info.meta.summary || {}), [lang]: summary.value } } }); toast('Saved.'); } catch (e) { toast(e.message, 'error'); }
  };

  // Editor
  let text = '';
  if (page) text = (await get(`wiki-page/${slug}/${lang}`)).text;
  const area = h('textarea', { class: 'code wiki-editor', rows: 22, spellcheck: true });
  area.value = text;
  const prev = h('div', { class: 'wiki-preview' });
  const draw = () => prev.replaceChildren(area.value.trim() ? preview(area.value) : h('p', { class: 'muted' }, lang === 'en' ? 'Empty page.' : 'No text in this language yet: the game shows the English page.'));
  area.addEventListener('input', () => { dirty = true; draw(); });
  draw();
  function insert(snippet) {
    const a = area.selectionStart ?? area.value.length, b = area.selectionEnd ?? a;
    area.value = area.value.slice(0, a) + snippet + area.value.slice(b); area.focus(); area.selectionStart = area.selectionEnd = a + snippet.length; dirty = true; draw();
  }
  const wrap = (before, after = before) => { const a = area.selectionStart, b = area.selectionEnd, sel = area.value.slice(a, b) || 'text'; insert(before + sel + after); };
  const langSelect = h('select', { onchange: () => go(`wiki/${slug}/${langSelect.value}`) }, LANGS.map(([v, n]) => h('option', { value: v, selected: v === lang }, n + (page?.langs.includes(v) ? ' ✓' : ''))));
  const tools = h('div', { class: 'row wiki-tools' },
    h('button', { onclick: () => insert('\n## Heading\n') }, 'Heading'),
    h('button', { onclick: () => wrap('**') }, h('b', {}, 'B')),
    h('button', { onclick: () => wrap('*') }, h('i', {}, 'I')),
    h('button', { onclick: () => insert('\n- \n') }, 'List'),
    h('button', { onclick: () => insert('\n> ') }, 'Note'),
    h('button', { onclick: () => insert('\n| Column | Column |\n|---|---|\n| | |\n') }, 'Table'),
    h('button', { onclick: () => file.click() }, 'Picture or video…'),
    h('button', { onclick: async () => { const ids = await pickCards({ title: 'Show cards' }); if (ids?.length) insert(`{{cards:${ids.join(',')}}}`); } }, 'Cards'),
    h('button', { onclick: async () => { const k = await pickRef('packs', { title: 'Show a booster' }); if (k) insert(`{{pack:${k}}}`); } }, 'Booster'),
    h('button', { onclick: async () => { const k = await pickRef('characters', { title: 'Show a duelist' }); if (k) insert(`{{duelist:${refName('characters', k)}}}`); } }, 'Duelist'),
    h('button', { onclick: async () => { const k = await pickRef('relics', { title: 'Show a relic' }); if (k) insert(`{{relic:${k}}}`); } }, 'Relic'));
  const save = async () => {
    try { await post(`wiki-page/${slug}/${lang}`, { text: area.value }); dirty = false; toast(area.value.trim() ? 'Saved.' : 'Page removed in this language.'); go(`wiki/${area.value.trim() || lang !== 'en' ? slug + '/' + lang : ''}`, true); }
    catch (e) { toast(e.message, 'error'); }
  };
  const remove = async () => {
    if (!await ask('Delete page', `Delete "${page.title}" in every language?`, 'Delete')) return;
    try { await del(`wiki-page/${slug}`); dirty = false; go('wiki'); } catch (e) { toast(e.message, 'error'); }
  };

  main.replaceChildren(
    h('h1', {}, 'Wiki pages'),
    h('p', { class: 'lead' }, 'Your own pages in the game\'s wiki, next to the pages the wiki makes from your mod by itself (duelists, boosters, relics, the booster finder). Write in Markdown and show pictures, GIFs and short videos. The game shows each page in the player\'s language, else in English.'),
    h('div', { class: 'wiki-maker' },
      h('div', { class: 'panel' }, h('h2', {}, 'Pages'), list, h('div', { class: 'row' }, h('button', { class: 'primary', onclick: newPage }, 'New page')),
        h('h3', {}, 'Summary'), help('Shown on your mod\'s tile in the wiki.'), summary, h('div', { class: 'row' }, h('button', { onclick: saveSummary }, 'Save summary'))),
      page ? h('div', { class: 'panel wiki-edit' },
        h('div', { class: 'row' }, h('h2', { style: { margin: 0, flex: 1 } }, page.title), langSelect, h('button', { class: 'primary', onclick: save }, 'Save'), h('button', { class: 'danger', onclick: remove }, 'Delete page')),
        tools,
        h('div', { class: 'wiki-split' }, area, prev),
        help('Links: [text](wiki:finder), [text](wiki:packs), [text](wiki:duelists), [text](wiki:relics), [text](wiki:modpage:<mod id>/<page>) or https:// addresses. Videos play muted in a loop, like GIFs; WebM keeps them small.'))
        : h('div', { class: 'panel' }, h('p', { class: 'muted' }, info.pages.length ? 'Pick a page to edit it.' : 'Make your first page, for example an overview with a picture of your mod.'))),
    h('div', { class: 'panel' }, h('h2', {}, 'Pictures and videos'), help('PNG, JPEG, WebP or GIF pictures, WebM or MP4 videos up to 40 MB. They go into the mod, so the wiki works offline. Keep videos short.'),
      file, h('div', { class: 'row' }, h('button', { onclick: () => file.click() }, 'Upload…')), info.media.length ? mediaGrid : h('p', { class: 'muted' }, 'No files yet.')));
}
