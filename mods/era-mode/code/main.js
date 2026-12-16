// Era Journey (Era Mode): the duelist choice when a new era begins, and the check at the run's start.
export default function (api) {
  const cmd = (name, value) => api.command(`mod:${api.mod.id}:${name}`, value);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const modal = () => document.querySelector('#modal');
  let busy = false, warned = '';

  const run = () => api.state()?.run || null;
  const pending = r => {
    const e = r?.era_mode;
    return !!(e && !e.invalid && ['shop', 'draft'].includes(r.stage) && Math.floor((Number(r.round) || 0) / 9) > (Number(e.era) || 0));
  };
  // A game command that saves the run and answers with the whole state, so the screen draws the run Python changed.
  // (Free packs are shown with the duel's rewards, before the shop, so none wait here.)
  const refresh = async () => { try { await api.command('free-packs-seen'); } catch (e) { console.warn('Era Mode refresh', e); } api.render(); };

  const portrait = d => d.sprite ? `<img src="${esc(api.asset('assets/' + d.sprite) || 'assets/' + d.sprite)}" alt="" style="width:96px;height:160px;object-fit:cover;border-radius:8px">` : '';
  const cardName = id => api.content()?.cards?.find?.(c => c.id === id)?.name || `#${id}`;

  function ask(offer) {
    return new Promise(resolve => {
      let done = false;
      const pick = value => { if (done) return; done = true; resolve(value); };
      const option = (d, value, label) => `<button type="button" class="era-pick" data-era-pick="${esc(value)}" style="display:flex;flex-direction:column;align-items:center;gap:6px;padding:10px;min-width:130px">${portrait(d)}<b>${esc(d.name)}</b><small>${esc(label)}</small></button>`;
      const body = `<p>A new era begins: <b>${esc(offer.era_name)}</b>. The Vagabund can follow a new duelist (their starting cards and one of their character packs; their pack becomes your character pack in the shop) or stay with ${esc(offer.host.name)} (one free character pack).</p>
        <div style="display:flex;flex-wrap:wrap;gap:10px;justify-content:center">${offer.options.map(d => option(d, d.id, 'Follow')).join('')}${option(offer.host, 'keep', 'Stay (free pack)')}</div>`;
      api.dialog(`Era ${offer.era + 1}: ${offer.era_name}`, body, false);
      const m = modal();
      m.querySelectorAll('[data-era-pick]').forEach(b => b.addEventListener('click', e => {
        e.stopPropagation();
        const v = b.dataset.eraPick;
        pick(v === 'keep' ? 'keep' : Number(v));
      }));
      // Closed without a choice (Esc): the Vagabund stays with the duelist they have.
      m.addEventListener('close', () => pick('keep'), {once: true});
    });
  }

  async function eraChoice() {
    if (busy || !pending(run())) return;
    busy = true;
    try {
      const offer = await cmd('offer');
      const choice = await ask(offer);
      const got = await cmd('choose', {pick: choice});
      if (modal()?.open) modal().close();
      await refresh();
      const names = (got.cards || []).map(cardName);
      api.dialog(`${got.era_name}: ${got.host.name}`, `<div style="display:flex;gap:14px;align-items:flex-start">${portrait(got.host)}<div><p>${choice === 'keep' ? 'The Vagabund stays.' : `The Vagabund now follows ${esc(got.host.name)}.`} These cards joined your card pool:</p><ul>${names.map(n => `<li>${esc(n)}</li>`).join('')}</ul></div></div>`);
    } catch (error) {
      api.toast(String(error?.message || error).split('\n').filter(Boolean).at(-1)?.replace(/^ValueError: /, '') || 'The era choice failed.');
    } finally {
      busy = false;
    }
  }

  function startCheck() {
    const r = run(), e = r?.era_mode;
    if (!e?.invalid || warned === r.started_at) return;
    warned = r.started_at;
    api.dialog('Era Journey', `<p>The Era Journey starts in the Duel Monsters era, so the Vagabund can only follow a Duel Monsters duelist (not Copycat, Ryou Bakura's random packs or the Dueling Engine). <b>${esc(e.invalid)}</b> cannot start it.</p><p>Start a new run with another duelist and pick Era Journey again.</p>`);
  }

  api.on('stop', s => {
    if (s.mod !== api.mod.id && s.timeline !== 'era-journey') return;
    if (s.code === 'era-start') startCheck();
    if (s.code === 'era-change') setTimeout(eraChoice, 50);
  });
  // A reloaded game, or a choice closed by accident: the shop asks again while the new era's choice is open.
  api.on('shop', () => setTimeout(eraChoice, 300));
}
