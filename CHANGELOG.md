# Changelog

## Unreleased

- Era Mode 0.3.0: the Vagabund is a duelist of their own on the duelist select (as planned on Dec 15). Pick the Vagabund and START RUN: a window lists the Duel Monsters duelists (locked ones greyed out, special ones left out), the Vagabund follows the one you pick, takes their packs and cards and picks 1 of 3 relics. The Era Journey button in the New run window is gone; other duelists start normal, Easy or other mods' runs.
- Studio: decks per era. A mod can give a duelist of an earlier era new decks from its era on (characters.json "era_decks", Mod Maker page "Decks per era"), e.g. Zane with a Cyber Dragon Infinity deck in ZEXAL, so older duelists stay a match for the newer cards. The duelist plays them once that era is open in the run (Era Journey: once the journey reaches it), their own decks before.
- Studio: the standard mods the launcher installs and checks against compat.json (Core, GX, Era Relics, Era Mode, and every later standard mod such as 5D's and Zexal) are trusted without asking, also when they were installed untrusted before. Any other mod with code is still asked about in the Mods window.
- Era Mode 0.3.0: a new era brings its Monster, Spell and Trap packs (GX: Slifer Red, Ra Yellow and Obelisk Blue Duel Academy Boosters). Each of the three new duelists brings one of them besides its starting cards (with its signature cards) and a character pack; staying gives the duelist's signature cards again, one character pack and all three. Mods mark such packs with packs.json "era_color" ("monster", "spell", "trap") or an id ending in "_color_m", "_color_s" or "_color_t".

## Unreleased

- GX Expansion 1.2.0: booster rarities follow a card's strength, not its printed rarity. Staples were Common in many packs (Monster Reborn, Brain Control, Sakuretsu Armor, Gold Sarcophagus: 13 to 41 % per pack), while weak fusions such as Elemental HERO Flame Wingman, Tempest or Bladedge were Ultra Rare (0.6 %). Now: strength = Master Duel rarity (Normal Monsters at most Rare), the more NPC duelists play a card the rarer it is (Mystical Space Typhoon, Mirror Force, Monster Reborn: Ultra Rare and drawn least), and every booster has at least 30 % Commons and at most 12 % Ultra Rares. `tools/booster_rarity.py` applies the rule to any packs.json, also the 5D's and Zexal drafts.
- GX Expansion 1.2.0: GX has no Synchros and Tuners in its boosters any more (Andi: Synchros start in 5D's). The Synchro Dawn booster moves to the 5D's boosters, the Synchros and Tuners of the other boosters (Bastion: 22) leave them, and the 8 opponents that dropped Synchro Dawn drop the GX booster closest to their decks.
- GX Expansion 1.2.0: 19 more boosters, so a GX card is in three boosters instead of one (in the shop next to the 53 Duel Monsters boosters, a booster with a given GX card turns up about 2.3 times as often). 16 mix boosters hold half of two themes each, paired by which archetypes NPC decks play together (`tools/extra_packs.py`). The Slifer Red, Ra Yellow and Obelisk Blue Duel Academy boosters (shop only) hold every GX Monster, Spell and Trap.
- GX Expansion 1.2.0: every theme and mix booster has 5 staples of the era (Super or Ultra Rare), and a character booster keeps at most 10, the ones its duelist's cards are played with; the others make room for the duelist's archetype cards (`tools/staple_spread.py`).

## Mod Studio 0.7.2 (YGO-Rogue 0.2.64)

- The Mod Studio for game version 0.2.64 (Turkish, menu and deck editor fixes, Damage Step relic blocks). Everything of 0.7.1 works the same; all Studio patches apply unchanged to the new game files.
- Game 0.2.63 keeps Mod Studio 0.7.1 (launcher version choice).

## Mod Studio 0.7.1 (YGO-Rogue 0.2.63) and Launcher 1.3.1

- Era relics (Era Relics 1.1.0): Era Rift and Time Machine became one relic per era. Era Gate GX, 5D's and ZEXAL (90 coins, offered as before: one era at a time and in order) open the era's opponents and its packs, single cards and guaranteed packs at once. A run's gates fuse into Era Gate, and Era Gate + Duelist's Catalogue fuse into Time Traveler. Runs from 0.7.0: an owned Era Rift, Time Machine or one of their parts counts as the Era Gate.
- Era Mode 0.2.0: the Era Journey follows the installed mods. The Studio builds it in the game: 9 duels for every era with opponents from Duel Monsters on, without a gap, so a 5D's mod or a modder's own era extends it without a new Era Mode. A duelist's "era_name" (Mod Maker: "Name of the era") names a new era; the Maker lists the eras up to GO RUSH!!.
- Fix: the campaign could stop loading with "invalid literal for int()" when a duelist's unlock named a mod duelist by key ("won_as:gx_expansion_by_sairox_..."). Every reader of unlock rules now gets the duelist's number, and a duelist that is not installed simply counts as not won.
- Fix: official cards that a mod adds and that the base game lacks (GX starting cards such as Flamvell Guard) showed a drawn stand-in instead of the picture the launcher downloaded.
- Fix: the Millennium Puzzle packs (every card of their kind) also held the cards of later eras' mod packs, so a Yami Yugi run pulled GX cards from the Purple Millennium Puzzle. They now hold only Duel Monsters era cards.
- Fix: an opponent's SHOP BOOST could name a category whose cards all come from a locked era (Cloudian in a Yami Yugi run). Such a category becomes one with cards of the run's open eras.
- Launcher 1.3.1: after updating itself the launcher restarts on its own, and the new one deletes the old exe (also leftovers from earlier updates such as `YGO-Rogue-Launcher.old.exe`) instead of leaving it renamed next to it.
- Launcher 1.3.1: on the first start after a fresh install it says that the game is built once (a few minutes) instead of standing at 85% without a word.
- Launcher 1.3.1: it updates the Studio with its own updater. An older installed Studio's updater could refuse a newer release (0.6.0 to 0.7.0 stopped at "Release writes outside the Mod Studio files: Start-Mod-Maker.bat").
- Release workflow: a commit already tested green on Windows is built and attached without a second full test.
- Tested on Windows before release: a third test era built from GX duelists (27 duels, its own name), the Era Gates' order, fusions and old runs, and everything of 0.7.0.

## Mod Studio 0.7.0 (YGO-Rogue 0.2.63) and Launcher 1.3.0

One release with everything since 0.6.0 (0.6.1 was never published on its own).

- New: eras. A run plays its duelist's era and every earlier one: the past always exists, the future only once you live it. Opponents, shop packs, single cards, the opponents' guaranteed packs and Duelist's Catalogue's character packs of later eras stay locked (a Jaden run meets Duel Monsters and GX duelists, a Yami Yugi run only Duel Monsters).
- New: era relics for standard runs, one era at a time and in order. Era Rift GX opens the GX opponents, Time Machine GX the GX packs and cards; the 5D's and ZEXAL parts come with their mods, each offered only after the one of the era before. A run's parts fuse into Era Rift and Time Machine (the recipe is every installed era after the run's), and Era Rift + Time Machine + Duelist's Catalogue fuse into Time Traveler, which also sells character packs of later eras. A run of the last installed era has none of them.
- New: Era Mode (`tools/build_era_mode.py` builds `era_mode.ygomod` from the era mods). Pick a Duel Monsters duelist and "Era Journey": the Vagabund takes over their packs and cards and picks 1 of 3 relics. After every 9 duels, follow one of 3 duelists of the next era (their starting cards and a character pack; their pack becomes the shop's character pack) or stay (two free character packs). The journey opens the eras itself: opponents, packs and cards of the current era and every earlier one, never the era relics. Relics are sold only after boss duels, and the run ends after the last era installed (Duel Monsters and GX: 18 duels).
- New: the card preview in duels is a 3D card. Move the pointer over the preview and the card tilts towards it; the foil shine follows the angle, like in the 3D viewer. Performance Mode keeps the flat picture, and foils stand still there.
- New: Mod Maker, a new editor for mods in the browser, no code needed (launcher button "Mod Maker"; the old editor stays as "Old editor"). Forms for boosters, duelists, relics, decks (with .ydk import), achievements, curses, starter decks, card sleeves, shop specials and categories, relic weights and opponent lines; custom cards with the game's own effect blocks, including Fusion, Ritual, Synchro and Xyz Monsters, with a card picture or an artwork the Maker draws the card around; mods that build on other mods (needed mods); a guide in English and German. Exported mods leave out pictures of official cards, and mods up to 2 GB can be imported.
- New: an in-game wiki (main menu > Wiki), made offline from the installed mods: a booster finder (every card with all its boosters, rarity, chance per pack and era, also from "Where to get it" in each card view), pages on duelists and their unlocks, boosters, relics (fusions behind a spoiler), opponents, game modes, eras and foils, and the mods' own pages with pictures and videos (GX, Era Mode and Era Relics in English and German). The Mod Maker has a new page "Wiki pages" to write them.
- New standard mod Sairox Core: the shared base the other Sairox mods need. It adds nothing to a normal run.
- New: online play on the Studio's own servers instead of the game's. It stays off until the server addresses are set in `mods/.launcher/online.json`; Thronior's servers are never used. Rooms, Quick Match and Tag only pair players with the same mods. A player name, asked once when you first go online (rename it in the options). An optional, anonymous duel log to improve the CPU, asked once at the first start and switched in the options: it sends the duel replay with decks and moves, result, mode, mods and versions and the day, never your name, IP or device, and never a duel with custom cards. Announcements in online rooms.
- Launcher 1.3.0: new look with the patch notes of each release (pictures and animations recorded from the game) and one progress bar for everything it does. It installs and updates the standard mods (Sairox Core, GX Expansion, Era Relics, Era Mode; switch them on and off in the game; a deleted one stays deleted) and downloads the pictures of official cards the mods use, so mods only carry their own cards' pictures. A version choice plays an older game version with its Mod Studio in its own folder, with its own saves and mods (versions from this release on).
- GX Expansion 1.1.0, balance: Bastion Misawa's Character Booster gives three of its strongest cards to weaker character boosters, keeping their rarity (Brionac, Dragon of the Ice Barrier to Adrian Gecko, Cyber Dragon to Vellian Crowler, Elemental HERO Stratos to Axel Brodie; Water Dragon stays). Gemstone Gleam costs 90 instead of 70 and is Jesse Andersen's starting relic. Nine GX opponent decks that won 75% or more against tier-3 players no longer appear in tier 3 (Fonda Fontaine and Loggy stay in the early tiers).
- GX Expansion 1.1.0 is 43 MB instead of 500 MB: no pictures of official cards, no editor artworks, pack pictures at 600 px.
- Era relics moved into their own mod, Era Relics. Relics of an era no installed mod adds (relics.json "era") are left out.
- Shop: alternate artworks no longer make a card more common. Each card name counts once, and the shop shows one print of a name at a time.
- Mods: relics.json `studio_effects` adds effects of the game's own kinds to a mod relic, also beside blocks, and the Studio's own `archetype_szone_atk` (ATK for each monster card of an archetype in your Spell & Trap Zone). The GX mod uses it for Gemstone Gleam (Crystal Beasts) and the fused relic Ojama Clan (Ojama Gang + Tenacity of the Weak).
- Mods: a duelist can unlock with a run won by a mod duelist named by key (`"won_as:<key>"`); the game read only numbers there. The GX mod 1.1.0 uses it for its two unlock lines.
- Launcher: the exe alone is enough. On a first start without a game it downloads the newest game and installs it (next to the exe in `YGO-Rogue-Duelist/`, or a folder you choose), then the Mod Studio.
- Launcher: a game downloaded as a ZIP works. The launcher fills in the EDOPro card databases and scripts the ZIP leaves out, and says plainly when the game folder is incomplete (for example while it is still being extracted).
- Launcher: a file that Windows holds for a moment (WinError 32, often a virus scanner) no longer stops the game build; the copy is retried.
- Launcher: the exe icon is stored in the classic format, so Explorer shows it too.
- Mods installed by Studio 0.4.x (every file stored as a Blob in the browser) load again instead of failing with "cards/cards.json is not valid JSON".
- Opponent decks are not bound to the Ultimate Collector limited list; 3 copies of a card stay the maximum.
- Tested on Windows before release: a first start with only the exe (game, Studio, standard mods and card pictures; a restart downloads nothing again), the Era Journey against the real campaign (every duel's opponents and every shop from an open era, the era choice, relics only after bosses), the eras of standard runs with and without each era relic, their order and fusions, and in the browser (start, era choice, reload); the GX relics in the duel engine (Ojama Clan: two Ojamas with 2,000 ATK; Gemstone Gleam: Ruby Carbuncle 300 to 700 ATK with two Crystal Beasts in the Spell & Trap Zone).

## Mod Studio 0.6.0 (YGO-Rogue 0.2.63) and Launcher 1.1.0

- Ported to game version 0.2.63. The game now treats Synchro and Xyz Monsters as Extra Deck cards itself, so the Studio's own Extra Deck patches were removed.
- Launcher: updates the game too. A new game version with a matching Mod Studio is installed automatically, together with the Studio. A new game version without a Studio is only installed after you confirm it, and the game then runs in base game mode (no mods) until the Studio catches up. Base game mode stays offline like the modded game.
- Launcher: own icon (Explorer, taskbar and title bar).
- Tested: all Studio tests, a game update from 0.2.62 to 0.2.63 with the base game started to the title screen, and a real browser run with the GX mod (Jaden run, starter packs with foils, foil collection, first duel; 550 Synchro cards in the engine).

## Mod Studio 0.5.0 (YGO-Rogue 0.2.62)

- Alpha: all online features are off. The launcher only lets the game talk to itself (rooms, Tag/Draft, cloud saves, stats, replays and mod downloads are blocked by the browser). Online play comes back once the server question is settled.
- Ported to game version 0.2.62. Patches that 0.2.62 now does itself were removed: mod ZIP and store limits, pack rarities (the game reads `rarities` itself), mod load order.
- Mods folder: large mods are now streamed (up to 2 GB). Before, the bridge broke with 0.2.62 and mods from the folder were not installed.
- Size limit raised to 2 GB, as in the game.
- Foil, boss filter, deck alternatives and pack odds patches moved to the new 0.2.62 code.
- Tested: all Studio tests, the HTTP self-test, and a real browser run with the GX mod (Jaden run, starter packs with foils, first duel; 550 Synchro cards in the engine).

- New: foil collection. Every foil you pull in a run (boosters, shop, rewards, Tag runs) is unlocked for that card permanently (`saves/studio-foil-collection.json`). Runs saved before the update are collected on first start.
- New: Collection › Cards has a "Foils" filter (any foil, one finish, no foil yet), a foil counter, and each card shows its best unlocked foil plus small dots for every unlocked finish.
- New: 3D card viewer. "3D view" in every card inspection outside duels: drag to turn the card (the shine follows the angle), scroll or pinch to zoom, flip to the sleeve, showcase spin, switch between unlocked finishes.
- New: Free Duels show your unlocked foils on your cards (best foil by default; per card choice and an on/off switch in the 3D viewer). Mod Maker test duels stay plain.
- New: slot boosters. A booster with `slot_weights` draws each of its 9 slots from its own rarity weights (default: slots 1–5 Common, 6–7 Common/Rare, 8–9 Rare to Ultra Rare, the last slot most generous). Card rarity (C/R/SR/UR) and foil are separate: each copy rolls its foil from `foil_weights` per card rarity. Defaults: Rare cards get the Rare foil; Super Rares 75 % Rare / 20 % Super / 5 % Ultra; Ultra Rares 55 % Super / 30 % Ultra / 10 % Secret / 4 % Ultimate / 1 % Ghost, with Ghost only in the last slot.
- New: seven foil finishes (N, R, SR, UR, ScR, UtR, GR) with reworked looks. Foil lettering recolours only the letters of the card name. Ultimate Rare: polished gold frame, gold-toned artwork with looping gold sparkles. Ghost Rare: ice-white artwork with ice-crystal lines revealed by the shine. Secret Rare's rainbow now loops seamlessly.
- New: the solo deck editor can sort by foil ("Foil").
- Fix: booster images are saved as PNG and keep transparency. The archive still stores them under the `.jpg` name the game loads; Chromium decodes the PNG bytes.
- Old boosters without `slot_weights` keep the previous behaviour.

## Launcher 1.0.0
- New: `YGO-Rogue-Launcher.exe`, one program for everything: checks the game version, installs/updates the matching Mod Studio, updates itself (via `compat.json` → `launcher`), starts the modded game and the Mod Studio, opens the mods folder. Python, Tkinter and Pillow are built in.
- Built by GitHub Actions on Windows for every `v*` tag (`.github/workflows/release.yml`).

## 0.4.22
- New: `Update-Mod-Studio.bat` / `modloader/update_studio.py` installs the Mod Studio release that matches the game's `VERSION`, verifies its SHA-256, backs up the old Studio files to `studio-backups/` and never touches `mod-projects/`, `mods/` or saves.
- New: `tools/build_release.py` builds the release ZIP (without tests, caches and logs) and updates `compat.json`.
- Release package no longer ships the YGOPRODeck translation caches (~19 MB); they are downloaded on first use.
