// Tests a card's script in the game's own duel engine, here in the page: the Maker serves the game's web build
// (android/web) under /game/, and the page runs a duel with it, headless (no game window, nothing installed).
//   checkCard(rec): loads the script in a duel and lists its Lua errors (with line numbers) and what the card can do.
//   testDuel(rec): a short duel on turn 3, Main Phase 1, with the card where you put it; you choose for yourself, the
//   game's CPU (or you) for the opponent. Its errors, log and board are shown after every choice.
// The duel is set up like the game's own "Test in a duel" (mod-test-duel.js): both Decks are random Level 4 Normal
// Monsters plus the placed cards.
import { h, toast, modal } from './ui.js';
import { post } from './api.js';
import { pickCards, card as catalogCard } from './pickers.js';

let gamePromise = null;
function loadGame() {
  return gamePromise || (gamePromise = (async () => {
    const json = f => fetch('/game/' + f).then(r => { if (!r.ok) throw new Error(`The game file ${f} is missing.`); return r.json(); });
    const [duel, setup, content, data, scripts] = await Promise.all([import('/game/duel.js'), import('/game/mod-test-duel.js'),
      json('content.json'), json('engine-data.json'), json('scripts.json')]);
    return { ...duel, testDuelSetup: setup.testDuelSetup, content, data, scripts };
  })().catch(e => { gamePromise = null; throw e; }));
}

// The card as the game reads it and its script, from the Maker (its own Lua, or the one the game makes from its blocks).
async function cardForTest(rec) {
  const clean = JSON.parse(JSON.stringify(rec, (k, v) => k === '_cat' || (k.startsWith('_') && k !== '_lua') ? undefined : v));
  const t = await post('card-test', clean);
  if (!t.engine) throw new Error('The game\'s duel files are not built yet. Start the game once from the launcher, then test again.');
  if (t.problem) throw new Error('This card does not work yet: ' + t.problem + '.');
  if (!t.script) throw new Error('This card has no script to test.');
  return t;
}

const PHASES = { 1: 'Draw Phase', 2: 'Standby Phase', 4: 'Main Phase 1', 8: 'Battle Phase', 16: 'Battle Phase', 32: 'Battle Phase', 64: 'Battle Phase', 128: 'Battle Phase', 256: 'Main Phase 2', 512: 'End Phase' };
// Engine errors read for people: "[string "c123.lua"]:4: ..." becomes "Line 4: ...".
export const readable = (text, id) => String(text).replace(new RegExp(`\\[string "c${id}\\.lua"\\]:(\\d+):`, 'g'), 'Line $1:');

class TestDuel {
  constructor(G, t, scenario) {
    this.G = G; this.id = Number(t.card.id); this.card = t.card;
    this.cards = [...G.content.cards.filter(c => Number(c.id) !== this.id), t.card];
    this.resources = [{ ...G.data, [this.id]: t.card.data }, { ...G.scripts, [`c${this.id}.lua`]: t.script }];
    this.scenario = scenario;
  }
  async start(seed = 7) {
    const { MobileDuel, M } = this.G;
    this.e?.destroy?.();
    const e = this.e = await new MobileDuel(this.cards).init(this.resources);
    const s = this.G.testDuelSetup(this.scenario, this.cards, seed);
    this.st = e.start(s.you.deck.main, s.opponent.deck.main, s.you.lp, s.opponent.lp, 0, seed, s.you.deck.extra, s.opponent.deck.extra, s.lua, 0);
    e.replayRecord = null;
    this.M = M;
    // Setting up (placing the cards, turns 1 and 2) needs no choices of yours: the CPU answers until your Main Phase 1.
    for (let i = 0; i < 400 && !this.st?.finished && e.pending && !(e.pending.type === M.SELECT_IDLECMD && e.pending.player === 0); i++) this.st = e.respond(e.auto());
    return this;
  }
  // The opponent's prompts (and any that would take too long) go to the CPU until it is your turn to choose.
  run(cpuOpponent = true) {
    const e = this.e;
    for (let i = 0; i < 400 && !this.st?.finished && e.pending && cpuOpponent && e.pending.player === 1; i++) this.st = e.respond(e.auto());
  }
  choose(response, cpuOpponent) { this.st = this.e.respond(response); this.run(cpuOpponent); }
  auto(cpuOpponent) { this.choose(this.e.auto(), cpuOpponent); }
  get errors() { return this.e.errors.map(String).filter(x => !/^\d+$/.test(x) && !/^stack traceback/.test(x)); }
  get finished() { return this.st?.finished || null; }
  zones(p) {
    const { L } = this.G, e = this.e;
    const q = l => (e.query(p, l) || []).filter(Boolean);
    return { hand: q(L.HAND), mzone: q(L.MZONE), szone: q(L.SZONE), grave: q(L.GRAVE), removed: q(L.REMOVED), deck: q(L.DECK).length, extra: q(L.EXTRA) };
  }
  name(code) { return this.e.name(code); }
  destroy() { try { this.e?.destroy?.(); } catch { /* already gone */ } }
}

function scenarioFor(rec, where, opts = {}) {
  const id = Number(rec.id);
  const spell = /Spell|Trap/.test(rec.type || '');
  const you = { hand: [...(opts.hand || [])], monsters: [], spells: [], gy: [], banished: [], deck: [...(opts.deck || [])] };
  if (where === 'field') (spell ? you.spells : you.monsters).push(id);
  else if (where === 'gy') you.gy.push(id);
  else if (where === 'banished') you.banished.push(id);
  else if (where === 'deck') you.deck.push(id);
  else you.hand.push(id);   // the hand; Extra Deck monsters "in the hand" start in the Extra Deck (mod-test-duel.js)
  return { you, opponent: { monsters: [...(opts.foes || [])], spells: [...(opts.foeSpells || [])] }, fill: true };
}

// ---- "Check the script" ------------------------------------------------------------------------------------------
export async function checkCard(rec, out) {
  out.replaceChildren(h('p', { class: 'muted' }, 'Loading the game\'s duel engine and the script…'));
  try {
    const [G, t] = await Promise.all([loadGame(), cardForTest(rec)]);
    const id = Number(t.card.id);
    const spell = /Spell|Trap/.test(rec.type || '');
    const places = [['hand', 'in your hand'], ['field', spell ? 'Set on your field' : 'on your field'], ['gy', 'in your GY']];
    const rows = [], errors = new Set();
    for (const [where, label] of places) {
      const d = await new TestDuel(G, t, scenarioFor(rec, where)).start();
      try {
        for (const x of d.errors) errors.add(readable(x, id));
        const can = d.e.pending && d.e.pending.player === 0 ? d.e.choices().filter(c => c.code === id).map(c => c.label.replace(/ · .*?( — |$)/, '$1')) : [];
        rows.push(h('li', {}, h('b', {}, label + ': '), can.length ? can.join(', ') : h('span', { class: 'muted' }, 'nothing to do on turn 3, Main Phase 1')));
      } finally { d.destroy(); }
    }
    out.replaceChildren(
      errors.size ? h('div', { class: 'lua-result bad' }, h('b', {}, 'The script has errors. A card whose script fails has no effect in the game.'),
        h('ul', {}, [...errors].map(x => h('li', {}, h('code', {}, x)))))
        : h('div', { class: 'lua-result good' }, h('b', {}, 'The script loads without errors in the game\'s duel engine.')),
      h('p', { class: 'help' }, 'What the card can do at the start of a test duel (your turn 3, Main Phase 1, both hands filled with random monsters):'),
      h('ul', { class: 'lua-can' }, rows),
      h('p', { class: 'help' }, 'Effects that wait for something (a Summon, an attack, the End Phase) only show in a test duel.'));
  } catch (e) {
    out.replaceChildren(h('div', { class: 'lua-result bad' }, h('b', {}, e.message)));
  }
}

// ---- "Test duel" -------------------------------------------------------------------------------------------------
const POS = p => p & 1 ? 'ATK' : p & 4 ? 'DEF' : p & 8 ? 'Set' : p & 2 ? 'face-down ATK' : '';
export async function testDuel(rec) {
  const id = Number(rec.id);
  const opts = { hand: [], foes: [], foeSpells: [] };
  let where = 'hand', cpu = true, d = null, G = null, t = null;
  const body = h('div', { class: 'duel-test' });
  const m = modal(`Test duel: ${rec.name || 'your card'}`, body, { wide: true });
  m.box.querySelector('.modal-head button').addEventListener('click', () => d?.destroy());

  const pickList = (label, key, filter) => {
    const names = () => opts[key].map(x => catalogCard(x)?.[1] || x).join(', ') || 'none';
    const span = h('span', { class: 'muted' }, names());
    return h('div', { class: 'row' }, h('b', {}, label), span, h('button', { type: 'button', class: 'ghost small', onclick: async () => {
      const got = await pickCards({ title: label, initial: opts[key], filter });
      if (got) { opts[key] = got.slice(0, 5); span.textContent = names(); }
    } }, 'Choose…'));
  };
  const setup = () => {
    const whereSel = h('select', { onchange: e => { where = e.target.value; } },
      [['hand', 'in your hand (Extra Deck monsters: in the Extra Deck)'], ['field', 'on your field'], ['gy', 'in your GY'], ['banished', 'banished'], ['deck', 'in your Deck']].map(([v, l]) => h('option', { value: v }, l)));
    whereSel.value = where;
    const cpuBox = h('input', { type: 'checkbox', checked: cpu, onchange: e => { cpu = e.target.checked; } });
    body.replaceChildren(
      h('p', { class: 'help' }, 'A short duel in the game\'s own duel engine. It starts on your turn 3 in Main Phase 1. Both Decks are random Level 4 Normal Monsters, and both hands get random monsters up to 5 cards. Your card\'s Lua errors show the moment they happen.'),
      h('div', { class: 'row' }, h('b', {}, 'Your card starts'), whereSel),
      pickList('More cards in your hand:', 'hand'),
      pickList('Opponent\'s monsters:', 'foes', c => /Monster/.test(c[2]) && !c[10]),
      pickList('Opponent\'s Set Spells/Traps:', 'foeSpells', c => /Spell|Trap/.test(c[2])),
      h('label', { class: 'check' }, cpuBox, 'The CPU plays the opponent (off: you choose for both players)'),
      h('div', { class: 'row' }, h('button', { type: 'button', class: 'primary', onclick: start }, 'Start the duel')));
  };
  const start = async () => {
    body.replaceChildren(h('p', { class: 'muted' }, 'Loading the game\'s duel engine…'));
    try {
      [G, t] = await Promise.all([loadGame(), cardForTest(rec)]);
      const known = new Set(G.content.cards.map(c => Number(c.id)));
      const keep = list => list.filter(x => known.has(Number(x)));
      const dropped = [...opts.hand, ...opts.foes, ...opts.foeSpells].filter(x => !known.has(Number(x)));
      if (dropped.length) toast('Cards of mods are not in the test duel yet: only your tested card and the game\'s cards.', 'error');
      d?.destroy();
      d = await new TestDuel(G, t, scenarioFor(rec, where, { hand: keep(opts.hand), foes: keep(opts.foes), foeSpells: keep(opts.foeSpells) })).start(Math.floor(Math.random() * 1e9));
      draw();
    } catch (e) { body.replaceChildren(h('div', { class: 'lua-result bad' }, h('b', {}, e.message)), h('button', { type: 'button', onclick: setup }, 'Back')); }
  };
  const cardLine = (c, p) => {
    const own = Number(c.code) === id;
    const hidden = p === 1 && !(c.position & 5) && c.location !== G.L.GRAVE && c.location !== G.L.REMOVED;
    const monster = (Number(G.data[c.code]?.type) & 1) && c.location === G.L.MZONE;
    return h('span', { class: 'duel-card' + (own ? ' own' : '') }, hidden ? 'Set card' : d.name(c.code), monster && !hidden ? h('small', {}, ` ${c.attack}/${c.defense} ${POS(c.position)}`) : null);
  };
  const side = (p, z) => h('div', { class: 'duel-side' },
    h('h3', {}, (p ? 'Opponent' : 'You') + ` · ${d.e.lp?.[p] ?? '?'} LP`),
    ['mzone', 'szone', 'hand', 'grave', 'removed'].map(k => {
      const label = { mzone: 'Monsters', szone: 'Spells/Traps', hand: 'Hand', grave: 'GY', removed: 'Banished' }[k];
      if (k === 'hand' && p === 1) return h('div', { class: 'duel-zone' }, h('b', {}, label), h('span', { class: 'muted' }, `${z.hand.length} cards`));
      return h('div', { class: 'duel-zone' }, h('b', {}, label), z[k].length ? z[k].map(c => cardLine(c, p)) : h('span', { class: 'muted' }, '—'));
    }),
    h('div', { class: 'duel-zone' }, h('b', {}, 'Deck'), h('span', { class: 'muted' }, `${z.deck} cards`)));
  const draw = () => {
    const e = d.e, errors = d.errors.map(x => readable(x, id));
    const mine = e.pending && (e.pending.player === 0 || !cpu);
    const choices = mine ? e.choices() : [];
    const whose = e.pending?.player === 1 ? 'Opponent chooses' : 'You choose';
    body.replaceChildren(
      errors.length ? h('div', { class: 'lua-result bad' }, h('b', {}, 'Script errors'), h('ul', {}, errors.map(x => h('li', {}, h('code', {}, x))))) : null,
      d.finished ? h('div', { class: 'lua-result good' }, h('b', {}, 'The duel is over.')) : null,
      h('p', {}, h('b', {}, `Turn ${e.turn} · ${PHASES[e.phase] || 'Phase ' + e.phase} · ${e.player === 0 ? 'your turn' : 'opponent\'s turn'}`)),
      h('div', { class: 'duel-board' }, side(1, d.zones(1)), side(0, d.zones(0))),
      choices.length ? h('div', { class: 'duel-choices' }, h('h3', {}, whose),
        h('div', { class: 'row wrap' }, choices.map(c => h('button', { type: 'button', class: 'small' + (c.code === id ? ' primary' : ' ghost'),
          onclick: () => { try { d.choose(c.response, cpu); } catch (err) { toast(err.message, 'error'); } draw(); } }, c.label)))) : null,
      h('div', { class: 'row' },
        e.pending && !d.finished ? h('button', { type: 'button', class: 'ghost small', onclick: () => { d.auto(cpu); draw(); } }, 'Let the CPU choose this') : null,
        h('button', { type: 'button', class: 'ghost small', onclick: start }, 'Restart'),
        h('button', { type: 'button', class: 'ghost small', onclick: () => { d.destroy(); d = null; setup(); } }, 'Change the setup')),
      h('details', { class: 'duel-log', open: true }, h('summary', {}, 'Duel log (newest first)'), h('ol', {}, e.logs.slice(0, 60).map(x => h('li', {}, String(x))))));
  };
  setup();
}
