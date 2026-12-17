// Era Journey (Era Mode): the Vagabund on the duelist select starts it (Andi, 2026-12-17: "es gibt den Vagabunden als
// Charakter"), the duelist choice when a new era begins, and the check at the run's start.
export default function (api) {
  const cmd = (name, value) => api.command(`mod:${api.mod.id}:${name}`, value);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const modal = () => document.querySelector('#modal');
  let busy = false, warned = '';

  const run = () => api.state()?.run || null;
  const pending = r => {
    const e = r?.era_mode;
    return !!(e && !e.invalid && !e.rolled && ['shop', 'draft'].includes(r.stage) && Math.floor((Number(r.round) || 0) / 9) > (Number(e.era) || 0));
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
      const option = (d, value, label) => `<button type="button" class="era-pick" data-era-pick="${esc(value)}" style="display:flex;flex-direction:column;align-items:center;gap:6px;padding:10px;min-width:130px;max-width:190px">${portrait(d)}<b>${esc(d.name)}</b><small>${esc(label)}</small></button>`;
      const kind = {monster: 'Monster', spell: 'Spell', trap: 'Trap'};
      const packName = p => `${p.name}${p.color ? ` (${kind[p.color]} pack)` : ''}`;
      const follow = d => `${d.starting_cards ? `${d.starting_cards} starting cards + ` : ''}1 character pack${d.color_pack ? ` + ${packName(d.color_pack)}` : ''}; their pack becomes your shop pack`;
      const stayPacks = offer.stay_packs || [];
      const own = stayPacks.filter(p => !p.color).length, colors = stayPacks.filter(p => p.color);
      const sig = offer.host.signature_cards ? `${offer.host.signature_cards} signature cards + ` : '';
      const stay = `Stay: ${sig}${own} character pack${own === 1 ? '' : 's'} of ${offer.host.name}${colors.length ? ` + ${colors.map(packName).join(', ')}` : ''}`;
      const body = `<p>A new era begins: <b>${esc(offer.era_name)}</b>. Follow a new duelist or stay with ${esc(offer.host.name)}:</p>
        <ul><li><b>Follow</b>: the duelist's starting cards, one of their character packs${offer.options.some(d => d.color_pack) ? ' and the era pack they bring' : ''}. Their pack becomes the character pack in your shop.</li><li><b>Stay</b>: ${esc(stay.replace(/^Stay: /, ''))}. Your shop keeps their pack.</li></ul>
        <div style="display:flex;flex-wrap:wrap;gap:10px;justify-content:center">${offer.options.map(d => option(d, d.id, 'Follow: ' + follow(d))).join('')}${option(offer.host, 'keep', stay)}</div>`;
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
      api.dialog(`${got.era_name}: ${got.host.name}`, `<div style="display:flex;gap:14px;align-items:flex-start">${portrait(got.host)}<div><p>${choice === 'keep' ? 'The Vagabund stays.' : `The Vagabund now follows ${esc(got.host.name)}.`} ${(got.packs || []).length ? ` Opened: ${esc(got.packs.map(p => p.name).join(', '))}.` : ''} These cards joined your card pool:</p><ul>${names.map(n => `<li>${esc(n)}</li>`).join('')}</ul></div></div>`);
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
    api.dialog('Era Journey', `<p>The Era Journey starts in the Duel Monsters era, so the Vagabund can only follow a Duel Monsters duelist (not Copycat, Ryou Bakura's random packs or the Dueling Engine). <b>${esc(e.invalid)}</b> cannot start it.</p><p>Start a new run with the Vagabund and pick another duelist.</p>`);
  }

  // The Vagabund's START RUN: pick the Duel Monsters duelist the Vagabund follows, then a save slot; the run is an Era Journey
  // (modes/era_start.py makes the Vagabund take over that duelist and gives the Relic Picker: 1 of 3 relics).
  // Other duelists start normal, Easy or other mods' runs: the Era Journey is not offered there.
  let vagabund = null;
  async function hostList() {
    const got = await cmd('hosts');
    vagabund = got.vagabund;
    return got;
  }
  function pickHost(start) {
    return hostList().then(({hosts}) => {
      const tile = d => `<button type="button" class="era-host" data-era-host="${esc(d.id)}" ${d.unlocked ? '' : 'disabled title="Locked"'} style="display:flex;flex-direction:column;align-items:center;gap:4px;padding:8px;width:118px;${d.unlocked ? '' : 'opacity:.4;filter:grayscale(1)'}">${portrait(d)}<b style="font-size:13px">${esc(d.name)}</b>${d.unlocked ? '' : '<small>Locked</small>'}</button>`;
      api.dialog('The Vagabund', `<p>The Vagabund travels through the eras. Pick the Duel Monsters duelist the Vagabund follows first: the Vagabund takes their starting packs, cards and character pack, and picks 1 of 3 relics.</p>
        <div style="display:flex;flex-wrap:wrap;gap:8px;justify-content:center;max-height:60vh;overflow:auto">${hosts.map(tile).join('')}</div>`);
      modal()?.querySelectorAll('[data-era-host]').forEach(b => b.addEventListener('click', e => {
        e.stopPropagation();
        if (b.disabled) return;
        start(Number(b.dataset.eraHost));
      }));
    });
  }
  const isVagabund = (studioRun) => studioRun.character?.mod_key === 'era_vagabund' || (vagabund != null && studioRun.index === vagabund);
  // The Vagabund's loadouts (Andi, 2026-12-17): 0 Daily Run, 2 Era Journey (follow a duelist), 3 Random Run. Studio 0.7.4
  // hands over the picked loadout; older Studios: the loadout button that is active on the duelist select.
  const DAILY = 0, ERA = 2, RANDOM = 3;
  const loadoutOf = studioRun => Number(studioRun.variant ?? document.querySelector('[data-do="choose-variant"].active')?.dataset.variant ?? 0) || 0;
  // Daily Run and Random Run: the switch between a normal run and an Era Journey (Andi: "nen switch ... zwischen era und
  // normal"). Both roll their start (code/python/vagabund.py); the Era Journey rolls from the Duel Monsters era only.
  function pickKind(variant, start) {
    const daily = variant === DAILY;
    const day = new Date().toISOString().slice(0, 10);
    const what = daily
      ? `<p><b>Daily Run, ${esc(day)} (UTC)</b>: everyone gets the same start today: 1 random relic, 3 random signature cards and 4 random boosters. The normal Daily and the Era Daily each have their own start.</p>`
      : `<p><b>Random Run</b>: 1 random relic (never a fused one), 3 random signature cards and 4 boosters, each rolled on its own.</p>`;
    const button = (mode, title, text) => `<button type="button" class="era-kind" data-era-kind="${mode}" style="display:flex;flex-direction:column;gap:6px;padding:12px;width:240px;text-align:left"><b>${title}</b><small>${text}</small></button>`;
    api.dialog(daily ? 'Daily Run' : 'Random Run', `${what}<p>No character pack: its shop slot holds a random pack like the others.</p>
      <div style="display:flex;flex-wrap:wrap;gap:10px;justify-content:center">
      ${button('normal', 'Normal run', daily ? 'Rolled from the Vagabund\'s era (Duel Monsters), like any Duel Monsters run; Era Gates open later eras.' : 'Counts as the newest era: rolled from the whole game, every era open, no Era Gates.')}
      ${button('era', 'Era Journey', 'Rolled from the Duel Monsters era only, no era relics. Every 9 duels the next era opens: no bonus and no other duelist, you are the Vagabund.')}
      </div>`);
    modal()?.querySelectorAll('[data-era-kind]').forEach(b => b.addEventListener('click', e => {
      e.stopPropagation();
      start(b.dataset.eraKind === 'era' ? 'era-journey' : '');
    }));
  }
  (globalThis.studioNewRunHooks ||= []).push(async studioRun => {
    if (vagabund == null) { try { await hostList(); } catch (e) { console.warn('Era Mode hosts', e); } }
    if (!isVagabund(studioRun)) { studioRun.hide.add('era-journey'); return false; }
    const variant = loadoutOf(studioRun);
    if (variant === DAILY || variant === RANDOM) { pickKind(variant, mode => studioRun.start(mode)); return true; }
    await pickHost(host => { studioRun.select(host); studioRun.start('era-journey'); });
    return true;
  });

  api.on('stop', s => {
    if (s.mod !== api.mod.id && s.timeline !== 'era-journey') return;
    if (s.code === 'era-start') startCheck();
    if (s.code === 'era-change') setTimeout(eraChoice, 50);
  });
  // A reloaded game, or a choice closed by accident: the shop asks again while the new era's choice is open.
  api.on('shop', () => setTimeout(eraChoice, 300));
}
