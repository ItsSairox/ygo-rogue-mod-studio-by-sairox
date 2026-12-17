# Anleitung zum Mod Maker

Mit dem Mod Maker baust du Mods für YGO-Rogue Duelist ganz ohne Code. Du füllst Formulare aus, wählst Karten und
Relikte aus Listen und setzt Effekte aus den Bausteinen des Spiels zusammen. Die Texte von Karten und Relikten schreibt
das Spiel selbst, und der Maker prüft alles, bevor er die Mod exportiert.

Die Oberfläche des Makers ist auf Englisch. Die Namen von Seiten und Knöpfen stehen hier deshalb so, wie du sie im Maker
siehst (zum Beispiel **Save**).

Code brauchst du nur für Dinge, die kein Formular kann. Das liegt unter **Advanced** und ist nie Pflicht.

## Den Mod Maker starten

1. Öffne den **YGO-Rogue Launcher**.
2. Klicke auf **Mod Maker**. Dein Browser öffnet den Maker. Lass den Launcher offen, solange du arbeitest.
3. Deine Arbeit liegt im Ordner `mod-projects` neben dem Spiel. Wenn du den Browser schließt, geht nichts verloren.

Ohne Launcher geht es auch per Doppelklick auf `Start-Mod-Maker.bat` im Studio-Ordner.

## Deine erste Mod in 10 Minuten

1. Auf **My mods** gibst du unter *New mod* einen Namen ein und klickst **Create**.
2. Öffne **Mod** und trage Version, Autor und Beschreibung ein. Wähle die **Era of new content**: Neue Booster,
   Duellanten und Relikte starten in dieser Ära (Duel Monsters, GX, 5D's, ...).
3. Öffne **Cards**. Unter **Import cards** schreibst du Kartennamen oder IDs, eine pro Zeile, und klickst **Import**.
   Der Maker holt Text, Daten und Bild. Diese Karten können deine Booster und Decks zusätzlich zu den Karten des Spiels
   benutzen.
4. Öffne **Boosters**, klicke **+ New**, gib einen Namen ein und füge mindestens neun verschiedene Karten hinzu. Wähle
   für jede Karte eine Seltenheit. Die voreingestellten Chancen passen für den Anfang.
5. Klicke **Check** (oben rechts). Behebe, was dort steht: Jede Meldung sagt, was falsch ist und wo.
6. Klicke **Export mod**. Die Mod landet im Ordner `mods` des Spiels und ist aktiv, wenn du das Spiel das nächste Mal
   über den Launcher startest.

## So funktionieren die Seiten

- **Listen:** Jede Seite beginnt mit einer Liste deiner Einträge. Oben suchst und filterst du, ein Klick auf eine Zeile
  öffnet den Eintrag. **Duplicate** neben einem Eintrag macht eine Kopie, die du ändern kannst.
- **Formulare:** Felder mit rotem Stern sind Pflicht. Der kleine graue Text unter einem Feld erklärt es.
- **Auswahlfenster:** Felder, die eine Karte, einen Booster, Duellanten, ein Relikt oder Deck nennen, öffnen eine
  Auswahl. Suche nach dem Namen; der graue Text sagt, woher ein Eintrag kommt (*This mod*, *Game* oder *From* einer
  anderen Mod).
- **Speichern:** der blaue Knopf **Save** unten rechts. Wer eine Seite mit ungespeicherten Änderungen verlässt, wird
  vorher gefragt.
- **Advanced: edit this entry as JSON** unter jedem Formular zeigt die Rohdaten. Das brauchst du nie.

## Booster

- **Cards and rarities:** Karten fügst du mit der Kartenauswahl hinzu. Die Seltenheit (Common, Rare, Super Rare, Ultra
  Rare, ...) bestimmt, wie oft eine Karte gezogen wird. Ein Booster braucht mindestens neun verschiedene Karten.
- **Odds:** *Rarity per slot* legt fest, was jeder der 9 Plätze ziehen kann. *Foil per slot* bestimmt die
  Foil-Chancen jedes Platzes, egal welche Karte dort liegt.
- **Character pack:** ein Booster, der nur über seinen Duellanten kommt, nie in den zufälligen Shop-Plätzen.
- **Booster picture:** beliebiges Bild; PNG mit Transparenz bleibt erhalten. Der Export macht es klein genug fürs Spiel.
- **Unlock:** gesperrt lassen, bis ein Erfolg oder ein Duellant geschafft ist.

## Duellanten

- **Basics:** Name, Porträt (PNG mit durchsichtigem Hintergrund sieht am besten aus), Hintergrund, *Playable*.
- **Starting gear:** Charakter-Booster, Signature-Karten, garantierte Startkarten, Start-Relikte und Start-Booster in der
  Reihenfolge, in der man sie öffnet.
- **More loadouts:** bis zu 3 andere Starts, jeder mit eigenen Karten und Relikten und auf Wunsch eigener Freischaltung.
- **As an opponent:** die Decks, die der Duellant in jedem Abschnitt eines Runs spielt (früh, mitte, spät), ob er Boss
  sein kann, und sein Duell-Hintergrund. Die Decks kommen von der Seite **Decks**.
- **Duplicate** in der Liste kopiert einen deiner Duellanten, damit ein ähnlicher nicht bei null anfängt.

## Decks

- **+ New** öffnet den Deckbauer: Karten anklicken, der Zähler zeigt Main, Extra und Side Deck. Fusions-, Synchro- und
  Xyz-Monster kommen von selbst ins Extra Deck; höchstens 3 Kopien einer Karte.
- **Import .ydk...** liest Deck-Dateien aus EDOPro, YGOPro oder Dueling Nexus. Karten, die das Spiel nicht kennt,
  werden genannt und weggelassen; Extra-Deck-Monster im Main Deck werden verschoben.
- **AI** wählt, wie der Computer das Deck spielt.
- **Decks per era** gibt einem Duellanten einer früheren Ära neue Decks ab deiner Ära, zum Beispiel Zane mit Cyber
  Dragon Nova in ZEXAL. Wähle den Duellanten (aus dem Spiel, einer anderen Mod oder deiner eigenen), die Ära und
  drei Stufen Decks. Sobald diese Ära in einem Run offen ist (in der Era Journey: sobald die Reise sie erreicht),
  spielt der Duellant diese Decks.

## Relikte

Ein Relikt baust du aus **Effekt-Bausteinen** wie einen Satz: *wenn* etwas passiert, *falls* eine Bedingung gilt, *tue*
etwas.

1. Öffne **Relics**, **+ New**, gib einen Namen und ein Bild an (auch ein Kartenname geht als Bild).
2. Unter **Effects** klickst du **+ Effect** und wählst ein *When* (zum Beispiel *At the start of the duel*).
3. Füge *Ifs* hinzu, wenn der Effekt nur manchmal passieren soll.
4. Füge einen oder mehrere *Do*-Bausteine hinzu (LP gewinnen, ziehen, Spezialbeschwörung, ...). Der Text über den
   Bausteinen zeigt, wie das Spiel das Relikt beschreiben wird.
5. Lass **Text** leer, dann schreibt das Spiel ihn aus den Bausteinen. Hat das Relikt keine Bausteine (zum Beispiel eine
   Fusion aus zwei Relikten), schreib den Text selbst: Das Spiel zeigt ihn am Relikt.

**Archetype effects** geben Monstern eines Archetyps Boni (ATK, Schutz, ...) ohne Bausteine. **Fusion** macht ein
Relikt, das erscheint, sobald man alle Teile besitzt.

## Eigene Karten

Auf **Cards** klickst du **+ New card**. Eine Karte hat vier Reiter:

- **Card:** Name, Kartenart (Effect, Fusion, Ritual, Synchro, Xyz Monster, Spell, Trap, ...), Typ, Attribut, Stufe oder
  Rang, ATK und DEF, *Tuner*, Archetypen, Flavor-Text.
- **Effects:** wie bei Relikten, aus den Bausteinen, die das Spiel für seine eigenen Zufallskarten benutzt: *When / if*,
  *Cost*, *Do*, *Limit* (einmal pro Spielzug, ...), *Extra*. Die Auswahl zeigt nur Bausteine, die zu dieser Kartenart
  passen. Das Feld **Card text (written by the game)** zeigt den fertigen Text oder sagt, was noch nicht geht.
- **Summoning:** Fusionsmaterial, das Ritualmonster einer Ritualzauberkarte, Synchromaterial (1 Tuner + Nicht-Tuner,
  beide auf einen Typ oder ein Attribut einschränkbar), Xyz-Material (wie viele Monster vom Rang der Karte).
- **Picture:** Lade ein Artwork hoch (quadratisch oder quer), dann zeichnet der Maker die ganze Karte drumherum. Oder
  lade ein fertiges Kartenbild hoch.

Gut zu wissen:

- Ein Synchromonster benutzt den Baustein *If this card is Synchro Summoned*, ein Xyz-Monster *If this card is Xyz
  Summoned*. *Detach material* (Material abhängen) ist ein Kostenbaustein nur für Xyz-Monster.
- Effektmonster, Zauber und Fallen brauchen mindestens einen Effekt. Ein Monster ohne Effekt ist ein *Normal Monster*
  (das kann trotzdem ein Tuner sein).
- Deine Karten bekommen eigene IDs (ab 201.000.000), sie kommen echten Karten also nie in die Quere.
- Jedes Synchro- und Xyz-Monster aus dem Maker wird in unseren automatischen Tests in der echten Duell-Engine
  beschworen.

### Eigenes Lua-Skript für eine Karte

Für Effekte, die kein Baustein kann, stellst du **Effects** von *Blocks (no code)* auf **Own Lua script** um. Der ganze
Effekt der Karte ist dann ein EDOPro-Kartenskript, das mit der Karte als `cards/scripts/c<id>.lua` gespeichert wird.

- Hat die Karte schon Bausteine, werden sie zu dem Lua-Skript, das das Spiel daraus macht (es tut genau dasselbe). Das
  kannst du dann ändern oder erweitern. Die Karte behält den Text, den die Bausteine geschrieben haben.
- **Start from a real card's script…** kopiert das EDOPro-Skript einer Karte mit ähnlichem Effekt aus dem Spielordner:
  der einfachste Anfang. **Example script** setzt ein kleines Beispiel ein, **Open a .lua file…** lädt eine Datei.
- **Effect names** sind die Namen auf den Aktivieren-Knöpfen: `aux.Stringid(id,0)` im Skript ist der erste.
- Das Spiel schreibt Kartentext nur für Bausteine: Den Text einer Lua-Karte schreibst du selbst (Reiter **Card**).
- **Check the script** lädt das Skript in der Duell-Engine des Spiels (direkt in der Seite) und listet Fehler mit
  Zeilennummer (ein Klick springt hin) und was die Karte aus Hand, Feld und Friedhof tun kann.
- **Test duel…** spielt ein kurzes Duell mit der Karte da, wo du sie hinlegst (Hand, Feld, Friedhof, verbannt, Deck),
  wahlweise mit weiteren Karten auf der Hand und Monstern oder gesetzten Karten beim Gegner. Du wählst deine Züge, den
  Gegner spielt die CPU oder du. Skriptfehler erscheinen sofort. Karten aus Bausteinen haben dieselben zwei Tests.
- Spieler müssen einer Mod mit Skripten vertrauen, bevor sie laufen (siehe unten bei Advanced).

## Shop, Belohnungen, Fortschritt und Aussehen

- **Shop categories:** Gruppen von Relikten oder Karten, die der Shop anbieten kann.
- **Relic weights:** wie oft Relikte angeboten werden, auch die des Spiels.
- **Shop specials:** Dinge zum Kaufen neben den Relikten: LP, Münzen, ein Relikt oder Karten, mit Preis und Limit pro
  Run.
- **Starter decks:** Decks, die der Shop manchmal anbietet; wer eins nimmt, tauscht alle seine Karten dagegen.
- **Achievements:** Ziele unter Collection > Achievements. Booster, Duellanten, Loadouts und Relikte können gesperrt
  bleiben, bis eins geschafft ist (Feld *Locked until*).
- **Curses:** Effekte, die mit Boss-Duellen kommen, aus Bausteinen wie Relikte.
- **Card sleeves:** Kartenrückseiten, die man freischaltet.
- **Opponent lines:** was Duellanten im Duell sagen.

## Auf anderen Mods aufbauen

Deine Mod kann Karten, Duellanten, Decks, Booster und Relikte anderer Mods benutzen, ohne sie zu kopieren.

1. Öffne **Mod**. Unter **Needs these mods** siehst du jede Mod im Ordner `mods` des Spiels und was sie mitbringt.
2. Eine Mod, die du als Datei hast: Klicke **Add a mod file...** und wähle die `.ygomod`. Sie wird in den Ordner `mods`
   kopiert.
3. Hake die Mods an, auf denen du aufbauen willst, und klicke **Save**. Ihre Einträge erscheinen in jeder Auswahl,
   markiert mit *From <Modname>*. In der Kartenauswahl zeigt der Filter *Only needed mods* nur diese Karten.
4. Mods, die eine benötigte Mod selbst braucht, kommen von allein mit.

Wenn deine Mod gespielt wird, lädt das Spiel die benötigten Mods zuerst und sagt dem Spieler, wenn eine fehlt. Auch
**Check** sagt dir, wenn ein Eintrag, den du benutzt, in einer installierten Mod steckt, die du noch nicht angehakt hast.

## Wiki-Seiten

Das Spiel hat ein Wiki (F1, oder der Buch-Knopf auf dem Titelbild und auf jeder Seite). Es macht Seiten für deine Mod von selbst: Duellanten mit ihrer Freischaltung, Booster mit Karten und Chancen, Relikte mit ihren Fusionen und den Booster-Finder. Unter **Wiki pages** fügst du eigene Seiten hinzu: eine Übersicht, eine Anleitung zu deinen Duellanten, alles, was Spieler wissen sollten.

- Geschrieben wird in Markdown: `## Überschrift`, `**fett**`, `*kursiv*`, Listen, `> Hinweis` und Tabellen.
- **Picture or video…** lädt PNG, JPEG, WebP, GIF, WebM oder MP4 in die Mod (bis 40 MB je Datei), damit das Wiki offline funktioniert. Videos laufen stumm in Schleife, wie GIFs. WebM hält sie klein.
- **Cards**, **Booster**, **Duelist** und **Relic** setzen anklickbare Kacheln in die Seite.
- Wähle eine Sprache, um dieselbe Seite auf Deutsch, Französisch und mehr zu schreiben. Spieler sehen ihre Sprache, sonst Englisch.
- **Use as cover** setzt ein Bild auf die Kachel deiner Mod im Wiki. Die **Summary** ist die Zeile darunter.

## Prüfen und exportieren

- **Check** (oben rechts) oder die Seite **Check & export** listet jedes Problem mit einem Satz, wie man es behebt.
  Exportieren geht erst, wenn die Liste leer ist.
- **Export mod** schreibt `mods/<Mod-ID>.ygomod` in den Spielordner. Starte das Spiel über den Launcher, um sie zu
  spielen.
- Der Export lässt Bilder offizieller Karten weg (die lädt der Launcher selbst) und verkleinert Booster-Bilder, damit
  Mods klein genug zum Teilen bleiben.
- Zum Teilen schickst du die `.ygomod`-Datei. Andere legen sie in den Ordner `mods` ihres Spiels.
- **Patch notes** auf der Seite **Mod**: ein Eintrag pro Version, den Spieler sehen.

## Advanced: eigener Code

Nur für Dinge, die kein Formular kann. **Advanced** zeigt die Dateien der Mod als Text:

- JSON-Dateien der Mod (die Formulare schreiben sie; Fehler darin werden abgelehnt).
- `cards/scripts/c<id>.lua`: ein selbst geschriebenes EDOPro-Skript für eine deiner Karten (einfacher: **Own Lua script** an der Karte).
- `code/lua/*.lua`: Duellregeln für jedes Duell. `code/python/*.py`: Eingriffe in Runs.

Einer Mod mit Code müssen Spieler erst vertrauen (**Trust...** in der Mod-Liste des Spiels), bevor ihr Code läuft.
Mods nur aus Formularen brauchen das nie.

## Fragen und Probleme

- **Der Maker öffnet sich nicht:** Schließ ihn und starte ihn über den Launcher neu.
- **"This does not work yet: ..." unter einer Karte:** Das Spiel kann diese Kombination von Bausteinen nicht bauen. Die
  Meldung sagt warum; ändere oder entferne den genannten Baustein.
- **Das Spiel zeigt eine Meldung zur Mod:** Öffne die Mod im Maker und klicke **Check**. Der Maker prüft mit denselben
  Regeln wie das Spiel.
