# YGO-Rogue Mod Studio

A mod editor and local launcher for **Yu-Gi-Oh! Rogue Duelist** (fan game). Import cards, build boosters, decks, characters and relics without touching JSON, export `.ygomod` files and play them in a locally patched game. The Studio is an overlay: no original game file is changed on disk.

Deutsch: [README.de.md](README.de.md)

## Requirements
- Windows, the game's source folder (the folder with `VERSION`, `android/`, `data/`)
- Python 3.11+ with Tkinter, and Pillow (`py -3 -m pip install Pillow`)

## Install (recommended: launcher)
Put `YGO-Rogue-Launcher.exe` from the newest GitHub release into the game folder and start it. It installs and updates the Mod Studio by itself and has buttons for **Play**, **Mod Studio** and **Mods folder**. Python is built in, nothing else to install.

**Smart App Control blocks the exe?** The exe is not signed, so Windows 11 with Smart App Control refuses it. Install Python 3.12+ from [python.org](https://www.python.org/downloads/) instead and start `YGO-Rogue-Launcher.pyw` from the same release (put it where the exe would go). It downloads the launcher of the newest release, installs Pillow and starts the same launcher. If Windows also blocks Pillow, the only way left is to turn Smart App Control off.

**Game updates.** At every start the launcher also looks for a new game version (the newest stable release of the original game on GitHub):
- If a Mod Studio for the new version exists, the launcher updates the game and the Studio automatically.
- If there is no Mod Studio for it yet, the launcher says so and only updates the game when you confirm it. Until a matching Studio is released, the game then starts in **base game mode**: no mods and no Mod Studio. The launcher switches back to the modded game by itself once the Studio is out.

A game update never touches `mods/`, `mod-projects/`, `modloader/` or your saves.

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
| 0.2.62 | 0.5.0 |
| 0.2.63 | 0.7.0 |

## Size limits
Since 0.2.62 the game itself accepts mods up to 2 GB, but only 64 MB through the mod folder. The Studio launcher raises the mod-folder limit to 2 GB as well.

## For maintainers: making a release
1. Raise `STUDIO_VERSION` in `modloader/launcher.py`, update `CHANGELOG.md`.
2. `python tools/build_release.py --game <game version>` builds `dist/YGO-Rogue-Mod-Studio-<version>.zip` and updates `compat.json`.
3. Create the GitHub release `v<version>`, upload the ZIP, commit and push `compat.json`.

Tests: `python -B modloader/tests.py` and the other `modloader/test_*.py` from the game root.

## Legal
Unofficial fan project. Yu-Gi-Oh! names, cards and artwork belong to Konami and their respective owners. The game itself is CC0; see its LICENSE.

## License
The Mod Studio and launcher code is under the [MIT License](LICENSE). Yu-Gi-Oh! names, card texts and pictures belong to their owners and are not covered by it.
