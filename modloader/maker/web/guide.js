// The guide page: guide.md (English) or guide.de.md (German), drawn from their Markdown (headings, lists, paragraphs,
// **bold**, *italic*, `code`). Safe: the text becomes DOM text, never HTML.
import { h } from './ui.js';

function inline(text) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const t = m[0];
    out.push(t.startsWith('**') ? h('b', {}, t.slice(2, -2)) : t.startsWith('`') ? h('code', {}, t.slice(1, -1)) : h('i', {}, t.slice(1, -1)));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function markdown(src) {
  const blocks = [], lines = src.replace(/\r/g, '').split('\n');
  let para = [], list = null;
  const flush = () => {
    if (para.length) { blocks.push(h('p', {}, inline(para.join(' ')))); para = []; }
    if (list) { blocks.push(h(list.tag, {}, list.items.map(i => h('li', {}, inline(i))))); list = null; }
  };
  for (const line of lines) {
    const head = /^(#{1,3}) (.*)/.exec(line), item = /^(\d+\.|-) (.*)/.exec(line);
    if (!line.trim()) { flush(); continue; }
    if (head) { flush(); blocks.push(h('h' + head[1].length, { id: head[2].toLowerCase().replace(/[^a-z0-9äöü]+/g, '-') }, inline(head[2]))); continue; }
    if (item) {
      const tag = item[1] === '-' ? 'ul' : 'ol';
      if (para.length || (list && list.tag !== tag)) flush();
      list = list || { tag, items: [] };
      list.items.push(item[2]);
      continue;
    }
    if (list && /^\s+\S/.test(line)) { list.items[list.items.length - 1] += ' ' + line.trim(); continue; }
    if (list) flush();
    para.push(line.trim());
  }
  flush();
  return blocks;
}

export async function guidePage(main) {
  let lang = localStorage.getItem('maker-guide-lang') || (/^de\b/i.test(navigator.language) ? 'de' : 'en');
  const body = h('div', { class: 'guide' });
  const toc = h('nav', { class: 'guide-toc' });
  const switcher = h('div', { class: 'row' });
  const draw = async () => {
    const res = await fetch(lang === 'de' ? 'guide.de.md' : 'guide.md');
    const text = res.ok ? await res.text() : '# Guide\n\nThe guide file is missing.';
    const blocks = markdown(text);
    body.replaceChildren(...blocks);
    toc.replaceChildren(...blocks.filter(b => b.tagName === 'H2').map(b => h('a', { href: '#/guide', onclick: e => { e.preventDefault(); b.scrollIntoView({ behavior: 'smooth' }); } }, b.textContent)));
    switcher.replaceChildren(...[['en', 'English'], ['de', 'Deutsch']].map(([k, label]) => h('button', { class: k === lang ? 'primary small' : 'ghost small',
      onclick: () => { lang = k; localStorage.setItem('maker-guide-lang', k); draw(); } }, label)));
  };
  await draw();
  main.replaceChildren(switcher, h('div', { class: 'guide-wrap' }, toc, body));
}
