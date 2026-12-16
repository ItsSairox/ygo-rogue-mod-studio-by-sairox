// replaceChildren and append skip null/false and flatten lists, like h() does, so `cond ? el : null` is safe anywhere.
for (const name of ['replaceChildren', 'append']) {
  const orig = Element.prototype[name];
  Element.prototype[name] = function (...kids) { return orig.apply(this, kids.flat(Infinity).filter(k => k !== null && k !== undefined && k !== false)); };
}
// Small DOM helpers: h() builds elements, modal() opens a dialog, toast() shows a short note.
export function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(el.style, v);
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (k === 'value') el.value = v;
    else if (k === 'checked') el.checked = !!v;
    else if (v === true) el.setAttribute(k, '');
    else el.setAttribute(k, v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === undefined || kid === null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

let toastTimer;
export function toast(text, kind = 'ok') {
  const t = document.getElementById('toast');
  t.textContent = text; t.className = 'show ' + kind;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.className = '', kind === 'error' ? 7000 : 3000);
}

export function modal(title, body, { wide = false, actions = [] } = {}) {
  const close = () => { back.remove(); document.removeEventListener('keydown', esc); };
  const esc = e => { if (e.key === 'Escape') close(); };
  const foot = h('div', { class: 'modal-actions' });
  const box = h('div', { class: 'modal' + (wide ? ' wide' : ''), role: 'dialog', 'aria-label': title },
    h('div', { class: 'modal-head' }, h('h2', {}, title), h('button', { class: 'icon', title: 'Close', onclick: close }, '×')),
    h('div', { class: 'modal-body' }, body), foot);
  for (const [label, fn, cls] of actions) foot.append(h('button', { class: cls || '', onclick: async () => { if (await fn() !== false) close(); } }, label));
  const back = h('div', { class: 'modal-back', onmousedown: e => { if (e.target === back) close(); } }, box);
  document.body.append(back); document.addEventListener('keydown', esc);
  setTimeout(() => box.querySelector('input,select,textarea')?.focus(), 30);
  return { close, box };
}

export function ask(title, text, yes = 'Yes', no = 'Cancel') {
  return new Promise(resolve => {
    const m = modal(title, h('p', {}, text), { actions: [[no, () => resolve(false)], [yes, () => resolve(true), 'primary']] });
    m.box.querySelector('.modal-head button').addEventListener('click', () => resolve(false));
  });
}

export function prompt(title, label, value = '') {
  return new Promise(resolve => {
    const input = h('input', { value, onkeydown: e => { if (e.key === 'Enter') { resolve(input.value); m.close(); } } });
    const m = modal(title, h('label', { class: 'field' }, h('span', {}, label), input),
      { actions: [['Cancel', () => resolve(null)], ['OK', () => resolve(input.value), 'primary']] });
  });
}

export const help = text => text ? h('p', { class: 'help' }, text) : null;
export const debounce = (fn, ms = 150) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
export const fold = s => String(s ?? '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();
