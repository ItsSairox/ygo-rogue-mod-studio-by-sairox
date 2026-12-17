// Duelist select: one heading per mod (Andi, 2026-12-17: "Trennüberschriften ... dass jeder seine eigene Kategorie
// bekommt"). The game's own duelists come first under "Duel Monsters", then each mod's duelists under the mod's name,
// in the order the mods load. Inside a group the game's order stays (also a mod's "roster.order").
// mod_hooks marks every duelist a mod adds with "studio_mod" (studio_roster_patch.py); duelists a mod only changes
// stay with the game's.
const BASE = 'Duel Monsters';

export function studioRosterGroups(roster, characters) {
  if (!roster || roster.dataset.studioGrouped) return;
  const buttons = [...roster.querySelectorAll(':scope>.portrait[data-character]')];
  const groups = new Map([[BASE, []]]);
  for (const b of buttons) {
    const name = characters[+b.dataset.character]?.studio_mod || BASE;
    if (!groups.has(name)) groups.set(name, []);
    groups.get(name).push(b);
  }
  const used = [...groups].filter(([, list]) => list.length);
  if (used.length < 2) return;
  roster.dataset.studioGrouped = '1';
  roster.classList.add('studio-roster-grouped');
  const frag = document.createDocumentFragment();
  for (const [name, list] of used) {
    const h = document.createElement('h3');
    h.className = 'studio-roster-heading';
    h.setAttribute('data-no-i18n', '');
    h.textContent = name;
    frag.append(h, ...list);
  }
  roster.append(frag);
  const selected = roster.querySelector('.portrait.selected');
  if (selected) selected.scrollIntoView({block: 'nearest'});
}
