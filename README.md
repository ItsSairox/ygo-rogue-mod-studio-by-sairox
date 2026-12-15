# YGO-Rogue Mod Studio

A mod editor and local launcher for **Yu-Gi-Oh! Rogue Duelist** (fan game). Import cards, build boosters, decks, characters and relics without touching JSON, export `.ygomod` files and play them in a locally patched game. The Studio is an overlay: no original game file is changed on disk.

Deutsch: [README.de.md](README.de.md)

## Requirements
- Windows, the game's source folder (the folder with `VERSION`, `android/`, `data/`)
- Python 3.11+ with Tkinter, and Pillow (`py -3 -m pip install Pillow`)

## Install (recommended: launcher)
Put `YGO-Rogue-Launcher.exe` from the newest GitHub release into the game folder and start it. It installs and updates the Mod Studio by itself and has buttons for **Play**, **Mod Studio** and **Mods folder**. Python is built in, nothing else to install.

## Install without the launcher
1. Download `Update-Mod-Studio.bat` and the `modloader/update_studio.py` file (or the newest release ZIP) into the game folder.
2. Run `Update-Mod-Studio.bat`. It reads the game version, downloads the matching Studio release from GitHub, checks it and installs it.
3. Run `Start-Mod-Editor.bat` to edit mods, `Start-Modded-YGO.bat` to play with them. Keep the launcher window open while playing.

## Updating
Run `Update-Mod-Studio.bat` again after a game or Studio update. If your game version is not supported yet, the updater says so and leaves your Studio as it is. Old Studio files are kept in `studio-backups/`. `mod-projects/`, `mods/` and saves are never touched.

Options: `--check` only reports, `--force` reinstalls, `--source <folder>` installs from a local folder with `compat.json` and the ZIPs.

## Compatibility
`compat.json` maps each game version to its Studio release:

| Game | Mod Studio |
|---|---|
| 0.2.55 | 0.4.22 |

## Size limits
The unmodified game accepts mods up to 256 MB (64 MB through the mod folder). The Studio launcher raises this to 1024 MiB. Mods meant for players without the Studio should stay under 256 MB.

## For maintainers: making a release
1. Raise `STUDIO_VERSION` in `modloader/launcher.py`, update `CHANGELOG.md`.
2. `python tools/build_release.py --game <game version>` builds `dist/YGO-Rogue-Mod-Studio-<version>.zip` and updates `compat.json`.
3. Create the GitHub release `v<version>`, upload the ZIP, commit and push `compat.json`.

Tests: `python -B modloader/tests.py` and the other `modloader/test_*.py` from the game root.

## Legal
Unofficial fan project. Yu-Gi-Oh! names, cards and artwork belong to Konami and their respective owners. The game itself is CC0; see its LICENSE.
