# YGO-Rogue Mod Studio

Mod-Editor und lokaler Launcher für **Yu-Gi-Oh! Rogue Duelist** (Fangame). Karten importieren, Booster, Decks, Charaktere und Relics bauen, ohne JSON anzufassen, `.ygomod`-Dateien exportieren und im lokal gepatchten Spiel spielen. Das Studio ist ein Overlay: Keine Originaldatei des Spiels wird auf der Festplatte verändert.

## Voraussetzungen
- Windows und der Quellordner des Spiels (der Ordner mit `VERSION`, `android/`, `data/`)
- Python 3.11+ mit Tkinter, dazu Pillow (`py -3 -m pip install Pillow`)

## Installation (empfohlen: Launcher)
`YGO-Rogue-Launcher.exe` aus dem neuesten GitHub-Release in den Spielordner legen und starten. Er installiert und aktualisiert das Mod Studio selbst und hat Knöpfe für **Play**, **Mod Studio** und **Mods folder**. Python ist eingebaut, sonst muss nichts installiert werden.

**Smart App Control blockiert die exe?** Die exe ist nicht signiert, deshalb lässt Windows 11 mit Smart App Control sie nicht starten. Stattdessen Python 3.12+ von [python.org](https://www.python.org/downloads/) installieren und `YGO-Rogue-Launcher.pyw` aus demselben Release starten (dorthin legen, wo sonst die exe liegt). Die Datei lädt den Launcher des neuesten Release, installiert Pillow und startet denselben Launcher. Blockiert Windows auch Pillow, hilft nur noch, Smart App Control auszuschalten.

**Spiel-Updates.** Bei jedem Start sucht der Launcher auch nach einer neuen Spielversion (das neueste stabile Release des Originalspiels auf GitHub):
- Gibt es für die neue Version ein Mod Studio, aktualisiert der Launcher Spiel und Studio automatisch.
- Gibt es noch keins, sagt der Launcher das und aktualisiert das Spiel nur, wenn du es bestätigst. Bis ein passendes Studio erscheint, startet das Spiel dann im **Basegame-Modus**: ohne Mods und ohne Mod Studio. Sobald das Studio da ist, wechselt der Launcher von selbst zurück zum Spiel mit Mods.

Ein Spiel-Update fasst `mods/`, `mod-projects/`, `modloader/` und Spielstände nie an.

## Installation ohne Launcher
1. `Update-Mod-Studio.bat` und `modloader/update_studio.py` (oder das neueste Release-ZIP) in den Spielordner legen.
2. `Update-Mod-Studio.bat` starten. Es liest die Spielversion, lädt das passende Studio-Release von GitHub, prüft es und installiert es.

**Banner.** Ab Launcher 1.5.0 zeigt der Launcher über den Patch Notes ein Banner mit Neuigkeiten oder Grüßen. Es kommt aus `news/messages.json` auf `main` und braucht kein Release: Titel, Text, optional Zeitraum (`from`/`until`), Bild aus `news/`, Farbe und Link.

**Alpha-Versionen.** Ab Launcher 1.5.0 gibt es im Launcher den Schalter **Alpha versions**. Wer ihn anmacht, bekommt neue Releases sofort, auch solche, die auf GitHub noch als „Pre-release“ markiert sind und noch getestet werden. Wer ihn auslässt, bekommt nur Vollversionen. Der Spielstand bleibt derselbe; vor dem Umschalten lohnt sich trotzdem **Export save** in den Spieloptionen.
3. `Start-Mod-Editor.bat` zum Bearbeiten, `Start-Modded-YGO.bat` zum Spielen. Das Launcher-Fenster beim Spielen offen lassen; wenn du das Spielfenster schließt, stoppt der Spielserver von selbst.

## Aktualisieren
Nach einem Spiel- oder Studio-Update einfach `Update-Mod-Studio.bat` erneut starten. Wird die Spielversion noch nicht unterstützt, sagt der Updater das und lässt das Studio unverändert. Alte Studio-Dateien landen in `studio-backups/`. `mod-projects/`, `mods/` und Spielstände werden nie angefasst.

Optionen: `--check` prüft nur, `--force` installiert neu, `--source <Ordner>` installiert aus einem lokalen Ordner mit `compat.json` und den ZIPs.

## Größenlimits
Seit 0.2.62 nimmt das Spiel selbst Mods bis 2 GB an, über den Mod-Ordner aber nur 64 MB. Der Studio-Launcher hebt auch das Mod-Ordner-Limit auf 2 GB an.

## Rechtliches
Inoffizielles Fanprojekt. Namen, Karten und Artworks von Yu-Gi-Oh! gehören Konami und den jeweiligen Rechteinhabern. Das Spiel selbst steht unter CC0, siehe dessen LICENSE.

## Lizenz
Der Code von Mod Studio und Launcher steht unter der [MIT-Lizenz](LICENSE). Yu-Gi-Oh!-Namen, Kartentexte und Bilder gehören ihren Eigentümern und fallen nicht darunter.
