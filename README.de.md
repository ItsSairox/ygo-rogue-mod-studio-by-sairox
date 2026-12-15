# YGO-Rogue Mod Studio

Mod-Editor und lokaler Launcher für **Yu-Gi-Oh! Rogue Duelist** (Fangame). Karten importieren, Booster, Decks, Charaktere und Relics bauen, ohne JSON anzufassen, `.ygomod`-Dateien exportieren und im lokal gepatchten Spiel spielen. Das Studio ist ein Overlay: Keine Originaldatei des Spiels wird auf der Festplatte verändert.

## Voraussetzungen
- Windows und der Quellordner des Spiels (der Ordner mit `VERSION`, `android/`, `data/`)
- Python 3.11+ mit Tkinter, dazu Pillow (`py -3 -m pip install Pillow`)

## Installation (empfohlen: Launcher)
`YGO-Rogue-Launcher.exe` aus dem neuesten GitHub-Release in den Spielordner legen und starten. Er installiert und aktualisiert das Mod Studio selbst und hat Knöpfe für **Play**, **Mod Studio** und **Mods folder**. Python ist eingebaut, sonst muss nichts installiert werden.

## Installation ohne Launcher
1. `Update-Mod-Studio.bat` und `modloader/update_studio.py` (oder das neueste Release-ZIP) in den Spielordner legen.
2. `Update-Mod-Studio.bat` starten. Es liest die Spielversion, lädt das passende Studio-Release von GitHub, prüft es und installiert es.
3. `Start-Mod-Editor.bat` zum Bearbeiten, `Start-Modded-YGO.bat` zum Spielen. Das Launcher-Fenster beim Spielen offen lassen.

## Aktualisieren
Nach einem Spiel- oder Studio-Update einfach `Update-Mod-Studio.bat` erneut starten. Wird die Spielversion noch nicht unterstützt, sagt der Updater das und lässt das Studio unverändert. Alte Studio-Dateien landen in `studio-backups/`. `mod-projects/`, `mods/` und Spielstände werden nie angefasst.

Optionen: `--check` prüft nur, `--force` installiert neu, `--source <Ordner>` installiert aus einem lokalen Ordner mit `compat.json` und den ZIPs.

## Größenlimits
Das unveränderte Spiel nimmt Mods bis 256 MB an (über den Mod-Ordner 64 MB). Der Studio-Launcher hebt das auf 1024 MiB an. Mods für Spieler ohne Studio sollten unter 256 MB bleiben.

## Rechtliches
Inoffizielles Fanprojekt. Namen, Karten und Artworks von Yu-Gi-Oh! gehören Konami und den jeweiligen Rechteinhabern. Das Spiel selbst steht unter CC0, siehe dessen LICENSE.
