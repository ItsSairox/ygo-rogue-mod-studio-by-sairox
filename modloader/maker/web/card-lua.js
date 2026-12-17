// A card's own Lua script (cards/scripts/c<id>.lua) instead of blocks: the box for it, a start from the blocks, from a
// real card's EDOPro script or from an example, the effect names (aux.Stringid), and tests in the game's duel engine.
// Andi, 2026-12-17: "bei der Kartenerstellung ... keine option das eigene LUA einzubauen und ggf zu testen".
// The script travels with the card as rec._lua (a string, or null for blocks) and is saved with it.
import { h, help, toast, ask } from './ui.js';
import { get, post } from './api.js';
import { pickCards, card as catalogCard } from './pickers.js';
import { checkCard, testDuel } from './duel-test.js';

export const usesLua = rec => typeof rec._lua === 'string';
const clean = rec => JSON.parse(JSON.stringify(rec, (k, v) => k === '_cat' ? undefined : v));
const hasBlocks = rec => (rec.effects || []).some(e => Object.values(e || {}).some(l => Array.isArray(l) && l.some(b => b && b.k)));

// Blocks -> Lua: the game's own script for the blocks (it does what they did), the card keeps the text they wrote.
export async function switchToLua(rec, ctx) {
  if (!rec.id) { toast('Save the card first.', 'error'); return false; }
  const blocks = hasBlocks(rec);
  if (blocks && !await ask('Edit the effect as Lua?', 'The blocks become a Lua script that does exactly the same, which you can then change or add to. The card keeps the text the blocks wrote. The blocks are removed when you save.', 'Turn the blocks into Lua')) return false;
  let r;
  try { r = await post('card-lua', clean(rec)); } catch (e) { toast(e.message, 'error'); return false; }
  if (r.problem) { toast('The blocks cannot become Lua yet: ' + r.problem, 'error'); return false; }
  if (blocks && !String(rec.desc || '').trim() && r.text) rec.desc = r.text;
  rec._blocks_before = rec.effects;   // kept until the page closes, so "Blocks" brings them back unsaved
  rec.effects = [];
  rec._lua = r.script;
  ctx.changed();
  return true;
}

export async function switchToBlocks(rec, ctx) {
  if (String(rec._lua || '').trim() && !await ask('Use blocks instead?', `The Lua script of this card (cards/scripts/c${rec.id}.lua) is deleted when you save.`, 'Use blocks')) return false;
  rec._lua = null;
  if (rec._blocks_before?.length && !hasBlocks(rec)) rec.effects = rec._blocks_before;
  ctx.changed();
  return true;
}

// The Lua box: a plain text area that keeps tabs, with the line and column of the cursor (errors name lines).
function codeBox(rec, ctx, onchange) {
  const pos = h('span', { class: 'muted small-text' }, 'Line 1, column 1');
  const area = h('textarea', { class: 'code lua-code', rows: 24, spellcheck: false, wrap: 'off',
    oninput: () => { rec._lua = area.value; ctx.changed(); onchange(); where(); } }, rec._lua || '');
  const where = () => { const before = area.value.slice(0, area.selectionStart).split('\n'); pos.textContent = `Line ${before.length}, column ${before.at(-1).length + 1}`; };
  area.addEventListener('keydown', e => {
    if (e.key !== 'Tab' || e.ctrlKey || e.altKey || e.metaKey) return;
    e.preventDefault();
    const s = area.selectionStart, end = area.selectionEnd, v = area.value;
    if (s === end && !e.shiftKey) { area.setRangeText('\t', s, end, 'end'); }
    else {   // indent / outdent the selected lines
      const from = v.lastIndexOf('\n', s - 1) + 1, block = v.slice(from, end);
      const next = e.shiftKey ? block.replace(/^(\t| {1,4})/gm, '') : block.replace(/^/gm, '\t');
      area.setRangeText(next, from, end, 'select');
    }
    area.dispatchEvent(new Event('input'));
  });
  for (const ev of ['keyup', 'click']) area.addEventListener(ev, where);
  const goTo = line => { const lines = area.value.split('\n'); const at = lines.slice(0, line - 1).join('\n').length + (line > 1 ? 1 : 0); area.focus(); area.setSelectionRange(at, at + (lines[line - 1] || '').length); where(); };
  return { area, pos, goTo, set: text => { area.value = text; rec._lua = text; ctx.changed(); onchange(); } };
}

// Effect names: aux.Stringid(id,n) in the script is the card's n-th string (its "strings" in cards.json).
function effectNames(rec, ctx) {
  const box = h('div', { class: 'effect-names' });
  const draw = () => {
    const used = [...new Set([...(rec._lua || '').matchAll(/aux\.Stringid\(\s*id\s*,\s*(\d+)\s*\)/g)].map(m => Number(m[1])).filter(n => n < 16))].sort((a, b) => a - b);
    const names = rec.strings || [];
    const rows = Math.min(16, Math.max(1, names.length, (used.at(-1) ?? -1) + 1));
    const unnamed = used.filter(n => !String(names[n] || '').trim());
    box.replaceChildren(h('h4', {}, 'Effect names'),
      help('The game shows them on the Activate buttons and when it asks which effect to use. In the script, aux.Stringid(id,0) is the first name, aux.Stringid(id,1) the second… Without one the game can only say "Activate effect".'),
      Array.from({ length: rows }, (_, n) => h('label', { class: 'row' }, h('code', {}, `aux.Stringid(id,${n})`),
        h('input', { value: names[n] || '', maxlength: 256, placeholder: n === 0 ? 'Draw 1 card' : '', onchange: e => {
          const list = [...(rec.strings || [])]; while (list.length <= n) list.push(''); list[n] = e.target.value;
          while (list.length && !String(list.at(-1)).trim()) list.pop();
          if (list.length) rec.strings = list; else delete rec.strings;
          ctx.changed(); draw();
        } }))),
      rows < 16 ? h('button', { type: 'button', class: 'ghost small', onclick: () => { const list = [...(rec.strings || [])]; while (list.length <= rows) list.push(''); list[rows] = '…'; rec.strings = list; ctx.changed(); draw(); } }, '+ Effect name') : null,
      unnamed.length ? h('p', { class: 'warn' }, `The script uses ${unnamed.map(n => `aux.Stringid(id,${n})`).join(', ')} with no name here.`) : null);
  };
  draw();
  return { el: box, redraw: draw };
}

export function luaEditor(rec, ctx) {
  const result = h('div', { class: 'lua-test-out' });
  let names;
  const code = codeBox(rec, ctx, () => names?.redraw());
  names = effectNames(rec, ctx);
  const replaceWith = async (text, what) => {
    if (String(rec._lua || '').trim() && !await ask('Replace the script?', `The script in the box is replaced by ${what}.`, 'Replace it')) return;
    const old = rec._lua; code.set(text); toast(`Started from ${what}.`);
    undo.hidden = false; undo.onclick = () => { code.set(old || ''); undo.hidden = true; };
  };
  const undo = h('button', { type: 'button', class: 'ghost small', hidden: true }, 'Undo');
  const fromCard = async () => {
    const cid = await pickCards({ title: 'A card with a similar effect: start from its script', single: true });
    if (!cid) return;
    try {
      const r = await get('card-lua-official/' + cid);
      const name = catalogCard(cid)?.[1] || String(cid);
      if (!r.text) { toast(`The game folder has no script for ${name}.`, 'error'); return; }
      await replaceWith(`-- ${rec.name || 'My card'}: started from ${name} (${cid}), EDOPro CardScripts.\n` + r.text, `${name}'s script`);
    } catch (e) { toast(e.message, 'error'); }
  };
  const example = async () => {
    try { const r = await post('card-lua', { ...clean(rec), effects: [], synchro: undefined, xyz: undefined }); await replaceWith(r.script, 'the example'); }
    catch (e) { toast(e.message, 'error'); }
  };
  const open = async () => {
    const file = await new Promise(res => { const i = h('input', { type: 'file', accept: '.lua,text/plain', onchange: () => res(i.files[0] || null) }); i.click(); });
    if (file) await replaceWith(await file.text(), file.name);
  };
  const download = () => {
    const a = h('a', { href: URL.createObjectURL(new Blob([rec._lua || ''], { type: 'text/plain' })), download: `c${rec.id}.lua` });
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  // Clicking a "Line N:" in the test result selects that line in the box.
  result.addEventListener('click', e => { const m = /Line (\d+):/.exec(e.target.closest('code')?.textContent || ''); if (m) code.goTo(Number(m[1])); });
  return h('div', { class: 'lua-editor' },
    help(`An EDOPro card script, exactly like EDOPro's own: the whole effect of this card is this one file (saved as cards/scripts/c${rec.id}.lua with the card). The easiest start is a real card with a similar effect: copy its script, then change it. Players are asked to trust a mod with scripts before it runs.`),
    h('div', { class: 'row wrap' },
      h('button', { type: 'button', class: 'ghost small', onclick: fromCard }, 'Start from a real card\'s script…'),
      h('button', { type: 'button', class: 'ghost small', onclick: example }, 'Example script'),
      h('button', { type: 'button', class: 'ghost small', onclick: open }, 'Open a .lua file…'),
      h('button', { type: 'button', class: 'ghost small', onclick: download }, 'Download .lua'),
      undo, h('a', { href: 'https://github.com/ProjectIgnis/CardScripts', target: '_blank', rel: 'noopener' }, 'All EDOPro card scripts')),
    code.area, h('div', { class: 'row' }, code.pos),
    !String(rec.desc || '').trim() ? h('p', { class: 'warn' }, 'Write the card text yourself (tab Card): the game writes text only for cards made of blocks.') : null,
    h('div', { class: 'row wrap lua-test' },
      h('button', { type: 'button', class: 'primary', onclick: () => checkCard(rec, result) }, 'Check the script'),
      h('button', { type: 'button', onclick: () => testDuel(rec) }, 'Test duel…'),
      h('span', { class: 'muted' }, 'Both run the game\'s own duel engine with the script in the box, saved or not.')),
    result, names.el);
}

// The same tests for a card made of blocks (its script is the one the game makes from them).
export function blockTests(rec) {
  const result = h('div', { class: 'lua-test-out' });
  return h('div', { class: 'lua-test-block' }, h('div', { class: 'row wrap lua-test' },
    h('button', { type: 'button', class: 'ghost', onclick: () => checkCard(rec, result) }, 'Check in the duel engine'),
    h('button', { type: 'button', class: 'ghost', onclick: () => testDuel(rec) }, 'Test duel…')), result);
}
