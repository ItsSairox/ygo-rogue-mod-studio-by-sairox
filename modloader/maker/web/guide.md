# Mod Maker guide

The Mod Maker builds mods for YGO-Rogue Duelist without any code. You fill in forms, pick cards and relics from lists and
build effects from the game's own blocks. The game writes the card and relic texts for you and the Maker checks
everything before it exports the mod.

You only need code for things the forms cannot do. That lives under **Advanced** and is never required.

## Start the Mod Maker

1. Open the **YGO-Rogue Launcher**.
2. Click **Mod Maker**. Your browser opens the Maker. Keep the launcher open while you work.
3. Your work is saved in the folder `mod-projects` next to the game. Nothing is lost when you close the browser.

Without the launcher you can also double-click `Start-Mod-Maker.bat` in the Studio folder.

## Your first mod in 10 minutes

1. On **My mods**, type a name under *New mod* and click **Create**.
2. Open **Mod** and fill in version, author and description. Pick the **Era of new content**: new boosters, duelists
   and relics start in that era (Duel Monsters, GX, 5D's, ...).
3. Open **Cards**. Under **Import cards** type card names or IDs, one per line, and click **Import**. The Maker fetches
   text, data and picture. These are the cards your boosters and decks can use besides the game's own cards.
4. Open **Boosters**, click **+ New**, give it a name and add at least nine different cards. Pick a rarity for each
   card. The default odds are fine for a start.
5. Click **Check** (top right). Fix whatever it lists: every message says what is wrong and where.
6. Click **Export mod**. The mod is written to the game's `mods` folder and is active the next time you start the
   game from the launcher.

## How the pages work

- **Lists:** every page starts with a list of your entries. Search and filter at the top, click a row to edit it.
  **Duplicate** next to an entry makes a copy you can change.
- **Forms:** fields with a red star are required. Most fields explain themselves in the small grey text below them.
- **Pickers:** fields that name a card, booster, duelist, relic or deck open a picker. Search by name; the grey
  text says where an entry comes from (*This mod*, *Game*, or *From* another mod).
- **Save:** the blue **Save** button at the bottom right. Leaving a page with unsaved changes asks first.
- **Advanced: edit this entry as JSON** under each form shows the raw data. You never need it.

## Boosters

- **Cards and rarities:** add cards with the card picker. Rarity (Common, Rare, Super Rare, Ultra Rare, ...) decides
  how often a card is pulled. A booster needs at least nine different cards.
- **Odds:** *Rarity per slot* sets what each of the 9 slots can roll. *Foil per slot* sets the foil chances of each slot, whatever card lands there.
- **Character pack:** a booster that only appears through its duelist, never in the random shop slots.
- **Booster picture:** any picture; PNG with transparency is kept. The export makes it small enough for the game.
- **Unlock:** keep it locked until an achievement or a duelist is done.

## Duelists

- **Basics:** name, portrait (PNG with transparent background works best), background, *Playable*.
- **Starting gear:** character pack, signature cards, guaranteed starting cards, starting relics and starting packs
  in the order the player opens them.
- **More loadouts:** up to 3 alternative starts, each with its own cards and relics and an optional unlock.
- **As an opponent:** the decks this duelist plays in each tier of a run (early, middle, late), whether it can be a
  boss and its duel background. Decks come from the **Decks** page.
- **Duplicate** in the list copies one of your duelists, so a similar one does not start from zero.

## Decks

- **+ New** opens the deck builder: click cards to add them, the counter shows Main, Extra and Side Deck. Fusion,
  Synchro and Xyz Monsters go to the Extra Deck by themselves; at most 3 copies of a card.
- **Import .ydk...** reads deck files from EDOPro, YGOPro or Dueling Nexus. Cards the game does not know are listed and
  left out; Extra Deck monsters in the Main Deck are moved.
- **AI** picks how the computer plays the deck.
- **Decks per era** gives a duelist of an earlier era new decks from your era on, e.g. Zane with Cyber Dragon
  Nova in ZEXAL. Pick the duelist (the game's, another mod's or your own), the era and three tiers of decks. Once
  that era is open in a run (in the Era Journey: once the journey reaches it), the duelist plays these decks.

## Relics

A relic is built from **effect blocks**, like a sentence: *when* something happens, *if* a condition holds, *do*
something.

1. Open **Relics**, **+ New**, give it a name and a picture (a card name works as the picture too).
2. Under **Effects** click **+ Effect** and choose a *When* (for example *At the start of the duel*).
3. Add *Ifs* when the effect should only happen sometimes.
4. Add one or more *Do* blocks (gain LP, draw, Special Summon, ...). The text above the blocks shows how the game will
   describe the relic.
5. Leave **Text** empty and the game writes it from the blocks. If the relic has no blocks (for example a fusion of two
   relics), write the text yourself: the game shows it on the relic.

**Archetype effects** give archetype monsters bonuses (ATK, protection, ...) without blocks. **Fusion** makes a relic
that appears once the player owns all of its pieces.

## Cards of your own

On **Cards** click **+ New card**. A card has four tabs:

- **Card:** name, card kind (Effect, Fusion, Ritual, Synchro, Xyz Monster, Spell, Trap, ...), Type, Attribute,
  Level or Rank, ATK and DEF, *Tuner*, archetypes, flavor text.
- **Effects:** like relics, built from blocks the game uses for its own random cards: *When / if*, *Cost*, *Do*,
  *Limit* (once per turn, ...), *Extra*. The picker only offers blocks that work for this card kind. The box
  **Card text (written by the game)** shows the finished text, or says what does not work yet.
- **Summoning:** Fusion Materials, the Ritual Monster of a Ritual Spell, Synchro Materials (1 Tuner + non-Tuners, each
  can be limited to a Type or Attribute), Xyz Materials (how many monsters of the card's Rank).
- **Picture:** upload an artwork (square or landscape) and the Maker draws the whole card around it, or upload a
  finished card picture.

Good to know:

- A Synchro Monster uses the block *If this card is Synchro Summoned*, an Xyz Monster *If this card is Xyz Summoned*.
  *Detach material* is a cost only Xyz Monsters have.
- An Effect Monster, Spell or Trap needs at least one effect. A monster without effect is a *Normal Monster* (it can
  still be a Tuner).
- Your cards get IDs of their own (201,000,000 and up), so they never clash with real cards.
- Every Synchro and Xyz Monster made with the Maker is summoned in the real duel engine in our automatic tests.

### Your own Lua script for a card

For effects no block can make, switch **Effects** from *Blocks (no code)* to **Own Lua script**. The whole effect of
the card is then one EDOPro card script, saved with the card as `cards/scripts/c<id>.lua`.

- A card that has blocks turns them into the Lua script the game makes from them (it does exactly the same), so you
  can change or add to it. The card keeps the text the blocks wrote.
- **Start from a real card's script…** copies the EDOPro script of a card with a similar effect from the game folder:
  the easiest start. **Example script** puts in a small example; **Open a .lua file…** loads one.
- **Effect names** are the names on the Activate buttons: `aux.Stringid(id,0)` in the script is the first one.
- The game writes card text only for blocks: write the text of a Lua card yourself (tab **Card**).
- **Check the script** loads it in the game's own duel engine (right in the page) and lists its errors with their line
  numbers (click one to jump there) and what the card can do from the hand, the field and the GY.
- **Test duel…** plays a short duel with the card where you put it (hand, field, GY, banished, Deck), optionally more
  cards in your hand and monsters or Set cards on the opponent's side. You choose your moves; the CPU, or you, plays
  the opponent. Script errors show the moment they happen. Cards made of blocks have the same two tests.
- Players must trust a mod with scripts before they run (see Advanced below).

## Shop, rewards, progress and looks

- **Shop categories:** groups of relics or cards the shop can offer.
- **Relic weights:** how often relics are offered, also for the game's own relics.
- **Shop specials:** things to buy next to the relics: LP, coins, a relic or cards, with price and a limit per run.
- **Starter decks:** decks the shop sometimes offers; taking one replaces the player's cards.
- **Achievements:** goals in Collection > Achievements. Boosters, duelists, loadouts and relics can stay locked until
  one is done (field *Locked until*).
- **Curses:** effects that come with boss duels, built from blocks like relics.
- **Card sleeves:** card backs players unlock.
- **Opponent lines:** what duelists say during a duel.

## Building on other mods

Your mod can use the cards, duelists, decks, boosters and relics of other mods without copying them.

1. Open **Mod**. Under **Needs these mods** you see every mod in the game's `mods` folder and what it brings.
2. A mod you got as a file: click **Add a mod file...** and choose the `.ygomod`. It is copied into the `mods` folder.
3. Tick the mods you want to build on and click **Save**. Their entries appear in every picker, marked
   *From <mod name>*. In the card picker the filter *Only needed mods* shows just those cards.
4. Mods that a needed mod needs itself come along on their own.

When your mod is played, the game loads the needed mods first and tells the player if one is missing. **Check** also
tells you when an entry you use is in an installed mod you did not tick yet.

## Wiki pages

The game has a wiki (F1, or the book button on the title screen and on every page). It makes pages for your mod by itself: duelists with their unlock, boosters with their cards and odds, relics with their fusions, and the booster finder. Under **Wiki pages** you add your own pages on top: an overview, a guide to your duelists, anything players should know.

- Write in Markdown: `## Heading`, `**bold**`, `*italic*`, lists, `> note` and tables.
- **Picture or video…** uploads PNG, JPEG, WebP, GIF, WebM or MP4 files into the mod (up to 40 MB each), so the wiki works offline. Videos play muted in a loop, like GIFs. WebM keeps them small.
- **Cards**, **Booster**, **Duelist** and **Relic** put clickable tiles into the page.
- Pick a language to write the same page in German, French and more. Players see their language, else English.
- **Use as cover** puts a picture on your mod's tile in the wiki. The **summary** is the line under it.

## Check and export

- **Check** (top right) or the page **Check & export** lists every problem with a sentence that says how to fix it.
  Export only works when the list is empty.
- **Export mod** writes `mods/<mod id>.ygomod` into the game folder. Start the game from the launcher to play it.
- The export leaves out pictures of official cards (the launcher downloads those) and makes booster pictures smaller,
  so mods stay small enough to share.
- To share the mod, send the `.ygomod` file. Others put it into the `mods` folder of their game.
- **Patch notes** on the **Mod** page: one entry per version, shown to players.

## Advanced: your own code

Only for things no form can do. **Advanced** shows the mod's files as text:

- JSON files of the mod (the forms write them; mistakes in them are refused).
- `cards/scripts/c<id>.lua`: a hand-written EDOPro script for one of your cards (easier: **Own Lua script** on the card).
- `code/lua/*.lua`: duel rules for every duel. `code/python/*.py`: hooks into runs.

Players must trust a mod with code (**Trust...** in the game's mod list) before its code runs. Mods made only with
forms never need that.

## Questions and problems

- **The Maker does not open:** close it and start it again from the launcher.
- **"This does not work yet: ..." under a card:** the game cannot build this combination of blocks. The message says
  why; change or remove the block it names.
- **The game shows a message about the mod:** open the mod in the Maker and click **Check**. The Maker uses the same
  checks as the game.
