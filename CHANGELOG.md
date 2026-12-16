# Changelog

## Unreleased
- New: the card preview in duels is a 3D card. Move the pointer over the preview and the card tilts towards it; the foil shine follows the angle, like in the 3D viewer. Performance Mode keeps the flat picture.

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
