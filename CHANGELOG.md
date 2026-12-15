# Changelog

## Launcher 1.0.0
- New: `YGO-Rogue-Launcher.exe`, one program for everything: checks the game version, installs/updates the matching Mod Studio, updates itself (via `compat.json` → `launcher`), starts the modded game and the Mod Studio, opens the mods folder. Python, Tkinter and Pillow are built in.
- Built by GitHub Actions on Windows for every `v*` tag (`.github/workflows/release.yml`).

## 0.4.22
- New: `Update-Mod-Studio.bat` / `modloader/update_studio.py` installs the Mod Studio release that matches the game's `VERSION`, verifies its SHA-256, backs up the old Studio files to `studio-backups/` and never touches `mod-projects/`, `mods/` or saves.
- New: `tools/build_release.py` builds the release ZIP (without tests, caches and logs) and updates `compat.json`.
- Release package no longer ships the YGOPRODeck translation caches (~19 MB); they are downloaded on first use.
