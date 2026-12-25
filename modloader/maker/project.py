"""The Mod Maker's model: one open project in mod-projects/, the cards, packs, duelists, relics and decks it can name
(game + required mods + its own), and every read and write the browser asks for. Built on the Studio's Workspace, so
projects of the old Mod Editor open unchanged and exports are byte-for-byte the same format."""
from pathlib import Path
from io import BytesIO
from collections import OrderedDict
import base64, copy, json, re, sys, threading, uuid, traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import native as n  # noqa: E402
import game_paths  # noqa: E402
from workspace import Workspace, FILES  # noqa: E402
import studio_rules as rules  # noqa: E402
import studio_features as sf  # noqa: E402
from maker import schema  # noqa: E402

KIND_WS = {'packs': 'Booster', 'characters': 'Characters', 'relics': 'Relics', 'decks': 'Decks', 'cards': 'Cards'}
IMAGE_TYPES = {b'\x89PNG': 'png', b'\xff\xd8\xff': 'jpg', b'RIFF': 'webp', b'GIF8': 'gif'}
TEXT_FILE = re.compile(r'^(?!reports/)[A-Za-z0-9_./ -]+\.(json|js|mjs|py|lua|css|md|txt|ydk)$')
MAX_UPLOAD = 20 * 1024 * 1024


class Problem(ValueError):
    """A message for the person, shown as it is."""


def _int(v, default=None):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


# ---- custom cards (cards/cards.json "add" with the mod's own IDs) ------------------------------------------------------
CUSTOM_LO, CUSTOM_HI = 201_000_000, 299_999_999
# Engine type bits as the game's mod-merge.js typeBits gives them.
MONSTER_TYPES = {'Token': 0x4011, 'Normal Monster': 0x11, 'Effect Monster': 0x21, 'Flip Effect Monster': 0x200021,
                 'Fusion Monster': 0x41, 'Ritual Monster': 0x81, 'Ritual Effect Monster': 0xA1, 'Spirit Monster': 0x221,
                 'Toon Monster': 0x400021, 'Union Effect Monster': 0x421, 'Gemini Monster': 0x821,
                 'Synchro Monster': 0x2001, 'XYZ Monster': 0x800001}
SPELL_KINDS = {'Normal': 0, 'Quick-Play': 0x10000, 'Continuous': 0x20000, 'Equip': 0x40000, 'Field': 0x80000, 'Ritual': 0x80}
TRAP_KINDS = {'Normal': 0, 'Continuous': 0x20000, 'Counter': 0x100000}
RACE_BITS = {'Warrior': 0x1, 'Spellcaster': 0x2, 'Fairy': 0x4, 'Fiend': 0x8, 'Zombie': 0x10, 'Machine': 0x20, 'Aqua': 0x40,
             'Pyro': 0x80, 'Rock': 0x100, 'Winged Beast': 0x200, 'Plant': 0x400, 'Insect': 0x800, 'Thunder': 0x1000,
             'Dragon': 0x2000, 'Beast': 0x4000, 'Beast-Warrior': 0x8000, 'Dinosaur': 0x10000, 'Fish': 0x20000,
             'Sea Serpent': 0x40000, 'Reptile': 0x80000, 'Psychic': 0x100000, 'Divine-Beast': 0x200000, 'Creator God': 0x400000,
             'Wyrm': 0x800000, 'Cyberse': 0x1000000}
ATTR_BITS = {'EARTH': 0x1, 'WATER': 0x2, 'FIRE': 0x4, 'WIND': 0x8, 'LIGHT': 0x10, 'DARK': 0x20, 'DIVINE': 0x40}
CHAIN_ASK = ['any', 'summon', 'attack', 'damage_step', 'chain', 'before_battle', 'battle_start', 'draw_phase', 'standby',
             'end_phase', 'set', 'destroyed', 'to_grave', 'damage', 'recover', 'draw', 'position']


def is_custom(cid):
    return str(cid).isdigit() and CUSTOM_LO <= int(cid) <= CUSTOM_HI


def type_bits(card):
    kind = card.get('type')
    if kind == 'Spell Card':
        return 0x2 | SPELL_KINDS.get(card.get('race'), 0)
    if kind == 'Trap Card':
        return 0x4 | TRAP_KINDS.get(card.get('race'), 0)
    base = MONSTER_TYPES.get(kind, 0x21)
    if kind in ('Fusion Monster', 'Synchro Monster', 'XYZ Monster') and card.get('effects'):
        base |= 0x20
    if card.get('tuner') and kind not in ('XYZ Monster', 'Token'):
        base |= 0x1000
    return base


def custom_card(rec):
    """A custom card as the game reads it: fields that do not fit its kind dropped, the engine data filled in."""
    rec = {k: v for k, v in rec.items() if v is not None and not k.startswith('_')}
    kind = rec.get('type') or 'Effect Monster'
    monster = kind not in ('Spell Card', 'Trap Card')
    if not monster:
        rec.update(attribute='', level=0, atk=0, defense=0)
        rec.pop('materials', None)
        if not (kind == 'Spell Card' and rec.get('race') == 'Ritual'):
            rec.pop('ritual_for', None)
    else:
        rec.pop('ritual_for', None)
        if kind != 'Fusion Monster':
            rec.pop('materials', None)
    if kind != 'Synchro Monster':
        rec.pop('synchro', None)
    if kind != 'XYZ Monster':
        rec.pop('xyz', None)
    if not monster or kind in ('XYZ Monster', 'Token') or not rec.get('tuner'):
        rec.pop('tuner', None)
    if kind == 'Normal Monster':
        rec['effects'] = []
    for k in ('effects', 'archetypes', 'materials', 'chain_ask'):
        if not rec.get(k):
            rec.pop(k, None)
    rec.pop('image', None)
    rec['desc'] = str(rec.get('desc') or '')
    old = rec.get('data') or {}
    rec['data'] = dict(code=int(rec['id']), alias=0, setcodes=old.get('setcodes', []), type=type_bits(rec),
                       level=int(rec.get('level') or 0), attribute=ATTR_BITS.get(rec.get('attribute'), 0),
                       race=RACE_BITS.get(rec.get('race'), 0) if monster else 0, attack=int(rec.get('atk') or 0),
                       defense=int(rec.get('defense') or 0), lscale=0, rscale=0, link_marker=0)
    return rec


class Maker:
    def __init__(self, game):
        self.ws = Workspace(game)
        self.game = self.ws.game
        self.lock = threading.RLock()
        self.jobs = {}
        self.thumbs = OrderedDict()

    # ---- projects -------------------------------------------------------------------------------------------------
    def projects(self):
        out = []
        for p, m in self.ws.projects():
            out.append(dict(folder=p.name, id=m['id'], name=m['name'], version=m.get('version', ''),
                            era=m.get('defaultEra', 0), open=bool(self.ws.project and p == self.ws.project)))
        return out

    def _need(self):
        if not self.ws.project:
            raise Problem('Open or create a mod first.')

    def open(self, folder):
        with self.lock:
            p = self.ws.root / folder
            if not folder or '/' in folder or '\\' in folder or not (p / 'mod.json').is_file():
                raise Problem('This mod project does not exist.')
            self.ws.open(p)
            return self.summary()

    def new(self, name, era=0):
        with self.lock:
            if not str(name or '').strip():
                raise Problem('Give the mod a name.')
            self.ws.new(str(name), _int(era, 0))
            return self.summary()

    def import_mod(self, filename, data):
        """data: the file's bytes, or the path of a temporary file the server streamed it to."""
        with self.lock:
            if isinstance(data, Path):
                self.ws.import_mod(data)
                return self.summary()
            tmp = self.ws.root / ('.import-' + uuid.uuid4().hex + '.ygomod')
            tmp.write_bytes(data)
            try:
                self.ws.import_mod(tmp)
            finally:
                tmp.unlink(missing_ok=True)
            return self.summary()

    def summary(self):
        self._need()
        m = self.ws.manifest
        counts = {k: len(self._own_rows(k)) for k in schema.KINDS}
        try:
            from maker import wiki
            counts['wiki'] = len(wiki.listing(self.ws.project)['pages'])
        except Exception:
            pass
        return dict(manifest=m, folder=self.ws.project.name, counts=counts, problem=self.ws.problem)

    def save_manifest(self, form):
        with self.lock:
            self._need()
            name = str(form.get('name', '')).strip()
            if not name:
                raise Problem('The mod needs a name.')
            era = _int(form.get('defaultEra'), 0)
            if era not in dict(schema.ERAS):
                raise Problem('Pick an era.')
            requires = [str(x) for x in form.get('requires', []) if n.ID.fullmatch(str(x))]
            values = dict(name=name[:60], version=str(form.get('version') or '1.0.0')[:20],
                          author=str(form.get('author', ''))[:60], description=str(form.get('description', ''))[:600],
                          defaultEra=era, separateSave=bool(form.get('separateSave', True)), requires=requires,
                          loadAfter=sorted(set(requires) | {x for x in form.get('loadAfter', []) if n.ID.fullmatch(str(x))}))
            if isinstance(form.get('changelog'), list):
                values['changelog'] = [dict(version=str(e.get('version', ''))[:20], date=str(e.get('date', ''))[:20],
                                            notes=[str(x)[:300] for x in (e.get('notes') or []) if str(x).strip()][:40])
                                       for e in form['changelog'] if isinstance(e, dict) and str(e.get('version', '')).strip()][:50]
            self.ws.set_manifest(**values)
            return self.summary()

    def installed_mods(self):
        """The mods in <game>/mods a project can need: what each brings, and which are needed through another one."""
        mine = self.ws.manifest['id'] if self.ws.project else None
        direct = set(self.ws.manifest.get('requires') or []) if self.ws.project else set()
        loaded = {m['id'] for m in self.ws.dependencies}
        out = []
        for k, (m, p) in sorted(self.ws.installed().items(), key=lambda x: str(x[1][0].get('name', x[0])).casefold()):
            if k == mine:
                continue
            c = self._mod_contents(p)
            out.append(dict(id=k, name=m.get('name', k), version=m.get('version', ''), author=m.get('author', ''),
                            description=m.get('description', ''), requires=list(m.get('requires') or []), file=p.name,
                            counts={x: len(v) for x, v in c.items() if x != 'card_names'},
                            needed=k in direct, through=k in loaded and k not in direct))
        return out

    def _mod_contents(self, path):
        """Ids and keys a mod file adds, cached by file time (for the list of mods and for "this is in mod X" hints)."""
        cache = self.__dict__.setdefault('_contents', {})
        stamp = (str(path), path.stat().st_mtime_ns)
        if stamp not in cache:
            c = dict(cards=set(), card_names=set(), packs=set(), characters=set(), relics=set(), decks=set())
            try:
                rows = n.zip_entries(path)
                get = lambda f: json.loads(rows.get(f, b'{}')).get('add', [])
                for card in get('cards/cards.json'):
                    c['cards'].add(int(card['id'])); c['card_names'].add(card.get('name'))
                for f, key, kind in (('packs.json', 'id', 'packs'), ('characters.json', 'key', 'characters'), ('relics.json', 'key', 'relics')):
                    c[kind] = {str(r.get(key)) for r in get(f)}
                c['decks'] = {Path(x).stem for x in rows if re.fullmatch(r'(?:data/)?decks/[^/]+\.ydk', x)}
            except (ValueError, KeyError, OSError, AttributeError, TypeError):
                pass
            cache[stamp] = c
        return cache[stamp]

    def elsewhere(self, kind, values):
        """' They are in the mod X: ...' when entries the project names are in an installed mod it does not need yet."""
        if not self.ws.project:
            return ''
        loaded = {m['id'] for m in self.ws.dependencies} | {self.ws.manifest['id']}
        names = [m.get('name', k) for k, (m, p) in sorted(self.ws.installed().items())
                 if k not in loaded and any(v in self._mod_contents(p)[kind] for v in values)]
        if not names:
            return ''
        return f' They are in the mod {" / ".join(names)}: tick it under Mod, "Needs these mods".'

    def install_mod(self, filename, data):
        """Put a .ygomod file into <game>/mods, so a project can need it (an older file of the same mod is replaced)."""
        with self.lock:
            tmp = self.ws.game / 'mods' / ('.install-' + uuid.uuid4().hex + '.part')  # not *.ygomod: the game would try to load it
            if isinstance(data, Path):
                data.replace(tmp)
            else:
                tmp.write_bytes(data)
            try:
                try:
                    rows = n.zip_entries(tmp)
                    m = json.loads(rows['mod.json'])
                    mid = str(m['id'])
                except (ValueError, KeyError, OSError, __import__('zipfile').BadZipFile):
                    raise Problem('This is not a mod file (.ygomod).')
                if not n.ID.fullmatch(mid):
                    raise Problem('This mod file has an invalid id.')
                if self.ws.project and mid == self.ws.manifest['id']:
                    raise Problem('This is the mod you are making. Export it instead.')
                for k, (old, p) in self.ws.installed().items():
                    if k == mid:
                        p.unlink()
                dest = self.ws.game / 'mods' / f'{mid}.ygomod'
                tmp.replace(dest)
            finally:
                tmp.unlink(missing_ok=True)
            self.ws.refresh() if self.ws.project else None
            return dict(id=mid, name=m.get('name', mid), version=m.get('version', ''), mods=self.installed_mods())

    # ---- what can be named --------------------------------------------------------------------------------------
    def catalog(self):
        self._need()
        ws = self.ws
        own = {k: {str(r[schema.KINDS[k]['id']]) for r in self._own_rows(k)} for k in ('packs', 'characters', 'relics')}
        cards = []
        for i, c in ws.cards.items():
            t = int(c.get('data', {}).get('type', 0) or 0)
            cards.append([i, c['name'], c.get('type', ''), c.get('race', ''), c.get('attribute', ''), c.get('level', 0),
                          c.get('atk', 0), c.get('defense', 0), c.get('era', 0), ws.archetypes(i),
                          1 if t & (0x40 | 0x2000 | 0x800000) else 0, ws.source.get(i, '')])
        src = lambda kind, k: ws.origin.get((kind, str(k)), '')
        packs = [dict(key=str(k), name=p.get('name', k), era=p.get('era', 0), own=str(k) in own['packs'],
                      draft_only=bool(p.get('draft_only')), source=src('packs', k)) for k, p in ws.packs.items()]
        chars = [dict(key=str(k), name=c.get('name', k), era=c.get('era', 0), own=str(k) in own['characters'],
                      playable=c.get('playable', True), mod_key=c.get('key') if not str(k).isdigit() else None, source=src('characters', k))
                 for k, c in ws.characters.items()]
        relics = [dict(key=k, name=r.get('name', k), own=k in own['relics'], source=src('relics', k)) for k, r in ws.relics.items() if k not in ('random', 'none')]
        decks = [dict(key=k, name=ws.deck_name(k) if self._own_deck(k) else k, own=self._own_deck(k), source=src('decks', k)) for k in sorted(ws.decks)]
        archetypes = sorted({(code, name) for code, name in ws.set_names.items()}, key=lambda x: x[1].casefold())
        return dict(cards=cards, card_columns=['id', 'name', 'type', 'race', 'attribute', 'level', 'atk', 'def', 'era',
                                               'archetypes', 'extra', 'source'],
                    packs=packs, characters=chars, relics=relics, decks=decks,
                    archetypes=[['0x%x' % code, name] for code, name in archetypes],
                    ai_profiles=[[k, v['name']] for k, v in sf.profiles(ws).items()], mods=self.installed_mods(),
                    blocks=self.block_catalog(),
                    shop_categories=[dict(key=k, name=v, own=False) for k, v in self.shop_category_names().items()])

    def shop_category_names(self):
        """The game's own shop categories (shop_rewards.LABELS): a mod can extend them."""
        if getattr(self, '_shop_labels', None) is None:
            import subprocess
            code = game_paths.CAMPAIGN_IMPORT + 'import json,shop_rewards;print(json.dumps(shop_rewards.LABELS))'
            try:
                out = subprocess.check_output([sys.executable, '-c', code], cwd=self.game, text=True, encoding='utf8', timeout=60,
                                              stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                self._shop_labels = json.loads(out.strip().splitlines()[-1])
            except (subprocess.SubprocessError, ValueError, OSError, IndexError):
                self._shop_labels = {}
        return self._shop_labels

    def block_catalog(self):
        """The game's relic effect blocks (mod_relic_blocks.CATALOGUE): what the block editor offers."""
        if getattr(self, '_blocks', None) is None:
            try:
                import importlib.util
                game_paths.use_campaign(self.game)
                spec = importlib.util.spec_from_file_location('game_relic_blocks', game_paths.campaign_file(self.game, 'mod_relic_blocks.py'))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                out = {}
                for group, rows in mod.CATALOGUE.items():
                    out[group] = [dict(k=k, text=v.get('text', k), params={p: (list(t) if isinstance(t, tuple) else t) for p, t in v.get('params', {}).items()},
                                       choices={p: list(c) for p, c in (v.get('choices') or {}).items()})
                                  for k, v in rows.items()]
                pairs = lambda d: [[k, v[0] if isinstance(v, (tuple, list)) else v] for k, v in d.items()]
                choices = dict(whose=pairs(mod.WHOSE_TEXT), side=[['you', 'your'], ['opponent', "your opponent's"]],
                               attributes=list(mod.ATTRIBUTES), races=list(mod.RACE_CONST),
                               monster_kinds=pairs(mod.MONSTER_KINDS), to=pairs(mod.TO_LABELS),
                               **{'from': pairs(mod.FROM), 'from_field': pairs(mod.FROM_FIELD)})
                for k, v in mod.PARAM_CHOICES.items():
                    choices[k] = [list(x) for x in v]
                for k, v in mod.TOKEN_CHOICES.items():
                    choices['token_' + k] = [list(x) if isinstance(x, (tuple, list)) else [x, x] for x in (v.items() if isinstance(v, dict) else v)]
                out['choices'] = choices
                out['token_params'] = {p: (list(t) if isinstance(t, tuple) else t) for p, t in mod.TOKEN_PARAMS.items()}
                self._blocks = out
            except Exception:
                traceback.print_exc()
                self._blocks = dict(when=[], **{'if': []}, do=[], choices={})
        return self._blocks

    def _own_rows(self, kind):
        if kind in KIND_WS:
            return self.ws.records(KIND_WS[kind])
        k = schema.KINDS[kind]
        data = n.read(self.ws.project / k['file'], {}) or {}
        for part in k.get('path', ['add']):
            data = data.get(part, []) if isinstance(data, dict) else []
        return data if isinstance(data, list) else []

    def new_key(self, kind):
        if kind == 'cards':
            return str(self.free_card_id())
        if kind in KIND_WS:
            return self.ws.new_id(KIND_WS[kind])
        base = re.sub(r'[^a-z0-9]', '', self.ws.manifest['id'].split('_')[0])[:12] or 'mod'
        key = f'{base}_{uuid.uuid4().hex[:10]}'
        return key.replace('_', '-') if kind == 'sleeves' else key

    def _own_deck(self, key):
        return bool(self.ws.project) and (self.ws.project / 'decks' / f'{key}.ydk').is_file()

    # ---- records ---------------------------------------------------------------------------------------------------
    def list(self, kind):
        self._need()
        if kind not in schema.KINDS:
            raise Problem('Unknown kind ' + kind)
        rows = []
        if kind == 'decks':
            prof = n.read(self.ws.project / 'weights.json', {}).get('studio_deck_ai', {})
            for r in self._own_rows('decks'):
                s = self.ws.read_deck(r['id'])
                rows.append(dict(key=r['id'], name=r['name'], main=len(s['main']), extra=len(s['extra']), ai_profile=prof.get(r['id'], 'native')))
            return rows
        idf = schema.KINDS[kind]['id']
        for r in self._own_rows(kind):
            row = dict(key=str(r.get(idf)), name=r.get('name', ''), era=r.get('era', self.ws.manifest.get('defaultEra', 0)))
            if kind == 'packs':
                row.update(draft_only=bool(r.get('draft_only')), cards=len(set(r.get('common', []) + r.get('rare', []))), image=r.get('image', ''))
            elif kind == 'characters':
                row.update(playable=r.get('playable', True), opponent=bool(r.get('opponent')), unlock=bool(r.get('unlock')), image=r.get('sprite', ''))
            elif kind == 'relics':
                row.update(price=r.get('price', ''), fused_from=len(r.get('fused_from') or []), image=r.get('art', ''))
            elif kind == 'cards':
                row.update(type=r.get('type', ''), archetypes=len(r.get('data', {}).get('setcodes', []) or []))
            else:
                k = schema.KINDS[kind]
                for c, _ in k['columns']:
                    v = r.get(c)
                    row[c] = len(v) if isinstance(v, list) else v
                if k.get('image_field'):
                    row['image'] = r.get(k['image_field'], '')
            rows.append(row)
        return rows

    def get(self, kind, key):
        self._need()
        if kind == 'decks':
            if not self._own_deck(key):
                raise Problem('This deck is not part of the mod.')
            return dict(key=key, name=self.ws.deck_name(key), sections=self.ws.read_deck(key),
                        ai_profile=sf.deck_profile(self.ws, key))
        idf = schema.KINDS[kind]['id']
        rec = next((r for r in self._own_rows(kind) if str(r.get(idf)) == str(key)), None)
        if rec is None:
            raise Problem('Not found: ' + str(key))
        return self.to_form(kind, copy.deepcopy(rec))

    def blank(self, kind):
        self._need()
        era = self.ws.manifest.get('defaultEra', 0)
        if kind == 'decks':
            return dict(key=self.ws.new_id('Decks'), name='', sections=dict(main=[], extra=[], side=[]), ai_profile='native', new=True)
        key = self.new_key(kind)
        idf = schema.KINDS[kind]['id']
        rec = {idf: key, 'name': ''}
        if kind in ('packs', 'characters', 'relics'):
            rec['era'] = era
        if kind == 'packs':
            rec.update(size=9, draft_only=False, common=[], rare=[], slot_weights=copy.deepcopy(rules.DEFAULT_SLOTS),
                       slot_foils=copy.deepcopy(rules.DEFAULT_SLOT_FOILS), rarity_draw_weights=dict(rules.DEFAULT_WEIGHTS))
        elif kind == 'characters':
            rec.update(playable=True, boss_allowed=True, starting_relic='random', loadouts=[])
        elif kind == 'relics':
            rec.update(price=80, tag='other')
        elif kind == 'achievements':
            rec.update(metric='victories', target=1)
        elif kind == 'starter_decks':
            rec.update(cards=[])
        elif kind == 'shop_items':
            rec.update(price=30, chance=1)
        elif kind == 'cards':
            rec.update(id=int(key), type='Effect Monster', race='Warrior', attribute='DARK', level=4, atk=1000, defense=1000,
                       desc='', era=era, effects=[], archetypes=[])
        form = self.to_form(kind, rec)
        form['_new'] = True
        return form

    def to_form(self, kind, rec):
        if kind == 'cards':
            rec['_custom'] = is_custom(rec.get('id'))
            if rec['_custom']:
                rec['archetypes'] = [a.get('name', a.get('code')) if isinstance(a, dict) else a for a in rec.get('archetypes') or []]
                rec['_art'] = (self.ws.project / 'reports/maker-art' / f"{rec['id']}.png").is_file()
            # The card's own Lua script (cards/scripts/c<id>.lua), or None while its effect is made of blocks.
            rec['_lua'] = self.card_script(rec.get('id'))
        elif kind == 'packs':
            ids = list(dict.fromkeys(rec.get('common', []) + rec.get('rare', [])))
            w = rec.get('rarity_weights', {})
            rec['cards'] = [dict(id=i, rarity=rules.card_rarity(rec, i), weight=float(w.get(str(i), 1))) for i in ids]
            for k in ('common', 'rare', 'rarities', 'rarity_weights'):
                rec.pop(k, None)
        elif kind == 'characters':
            opp = rec.get('opponent')
            if opp:
                try:
                    rec['opponent'] = rules.tier_groups(opp)
                except ValueError:
                    rec['opponent'] = [list(g) for g in (opp.get('deck_alternatives') or [[d] for d in opp.get('decks', [])])]
                    rec['opponent'] = (rec['opponent'] + [[], [], []])[:3]
            else:
                rec['opponent'] = None
        return rec

    def from_form(self, kind, form, old):
        rec = {k: v for k, v in form.items() if not k.startswith('_')}
        idf = schema.KINDS[kind]['id']
        if kind == 'packs':
            entries = rec.pop('cards', None) or []
            seen = set()
            for e in entries:
                if _int(e.get('id')) is None or e.get('rarity') not in schema.RARITIES:
                    raise Problem('Every card of the booster needs a rarity.')
                if int(e['id']) in seen:
                    raise Problem('A card is in the booster twice.')
                seen.add(int(e['id']))
            rec['common'] = [int(e['id']) for e in entries if e['rarity'] == 'Common']
            rec['rare'] = [int(e['id']) for e in entries if e['rarity'] != 'Common']
            rec['rarities'] = {str(int(e['id'])): [e['rarity']] for e in entries}
            # Only weights other than 1 are written, as the Studio always did.
            rec['rarity_weights'] = {str(int(e['id'])): float(e.get('weight', 1) or 0) for e in entries if float(e.get('weight', 1) or 0) != 1}
            rec.setdefault('size', 9)
            rec.setdefault('rarity_draw_weights', dict(rules.DEFAULT_WEIGHTS))
            rec.pop('character_booster', None)
        elif kind == 'characters':
            tiers = rec.pop('opponent', None)
            oldopp = dict((old or {}).get('opponent') or {})
            if tiers and any(tiers):
                groups = [[str(d) for d in g if str(d).strip()] for g in tiers]
                rules.tier_groups(dict(deck_alternatives=groups))
                oldopp.update(decks=[g[0] for g in groups], deck_alternatives=groups)
                rec['opponent'] = oldopp
            if not rec.get('unlock'):
                rec.pop('unlock', None)
            loadouts = rec.get('loadouts') or []
            if len(loadouts) > 3:
                raise Problem('A duelist has 4 loadouts at most: the main one and 3 more.')
            for lo in loadouts:
                if not str(lo.get('name', '')).strip():
                    raise Problem('Every loadout needs a name.')
                if not lo.get('unlock'):
                    lo.pop('unlock', None)
                for k in [k for k, v in lo.items() if v in (None, '', [])]:
                    lo.pop(k)
        elif kind == 'relics':
            if not rec.get('fused_from'):
                rec.pop('fused_from', None)
                rec.pop('needed', None)
            if not rec.get('unlock'):
                rec.pop('unlock', None)
        for k in [k for k, v in rec.items() if v is None or v == '' or (v == [] and k not in ('common', 'rare', 'cards', 'loadouts'))]:
            if k != idf:
                rec.pop(k)
        return rec

    def save(self, kind, form):
        with self.lock:
            self._need()
            if kind == 'decks':
                key = str(form.get('key') or self.ws.new_id('Decks'))
                n.safe_name(key + '.ydk')
                secs = form.get('sections') or {}
                sections = {s: [int(x) for x in secs.get(s, [])] for s in ('main', 'extra', 'side')}
                try:
                    self.ws.save_deck(key, str(form.get('name', '')), sections)
                except ValueError as e:
                    raise Problem(str(e))
                sf.set_deck_profile(self.ws, key, form.get('ai_profile') or 'native')
                return key
            idf = schema.KINDS[kind]['id']
            key = str(form.get(idf) or '')
            if not key or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', key):
                raise Problem('This entry has no valid key.')
            if not str(form.get('name', '')).strip():
                raise Problem('Give it a name.')
            old = next((r for r in self._own_rows(kind) if str(r.get(idf)) == key), None)
            # A card's own Lua comes with the card ("_lua": the script, or None for blocks; left out: unchanged).
            lua = form.get('_lua', ...) if kind == 'cards' else ...
            if lua is not ...:
                lua = self.clean_script(lua)
            self._lua_pending = {int(key): lua} if lua is not ... and key.isdigit() else {}
            if kind == 'cards' and old is None:
                if not is_custom(key):
                    raise Problem('New cards come from the card import.')
                if int(key) in self.ws.cards:
                    raise Problem(f'The card ID {key} is taken. Make the card again.')
                old = {}
            try:
                rec = self.from_form(kind, form, old)
            except ValueError as e:
                raise Problem(str(e))
            if kind == 'cards':
                rec['id'] = int(key)
                merged = dict(old)
                merged.update(rec)
                # A field the form emptied (all blocks removed, no materials left) is gone, not kept from before.
                for k, v in form.items():
                    if not k.startswith('_') and k not in rec and (v is None or v in ('', [], {})):
                        merged.pop(k, None)
                rec = merged
                if is_custom(key):
                    rec = custom_card(rec)
                    names = {v.casefold(): c for c, v in self.ws.set_names.items()}
                    rec['data']['setcodes'] = [names[str(a).casefold()] for a in rec.get('archetypes', []) if str(a).casefold() in names]
            try:
                errors = self.check_record(kind, rec)
            finally:
                pending, self._lua_pending = self._lua_pending, {}
            if errors:
                raise Problem('\n'.join(errors))
            if kind == 'cards':
                data = n.read(self.ws.project / 'cards/cards.json', {'add': []})
                if any(int(r['id']) == int(key) for r in data.setdefault('add', [])):
                    data['add'] = [rec if int(r['id']) == int(key) else r for r in data['add']]
                else:
                    data['add'].append(rec)
                n.save(self.ws.project / 'cards/cards.json', data)
                if lua is not ...:
                    self.save_card_script(key, lua)
                self.ws.refresh()
                if is_custom(key):
                    self.render_card_art(rec)
            else:
                rec[idf] = key
                self._write(kind, rec)
            return key

    def _write(self, kind, rec):
        """Replaces the entry where it stands (new ones go last), so a save never reorders the mod's file."""
        k = schema.KINDS[kind]
        idf = k['id']
        path = self.ws.project / k['file']
        data = n.read(path, {}) or {}
        cur = data
        parts = k.get('path', ['add'])
        for part in parts[:-1]:
            cur = cur.setdefault(part, {})
        rows = cur.setdefault(parts[-1], [])
        for i, r in enumerate(rows):
            if str(r.get(idf)) == str(rec[idf]):
                rows[i] = rec
                break
        else:
            rows.append(rec)
        n.save(path, data)
        self.ws.refresh()

    def delete(self, kind, key):
        with self.lock:
            self._need()
            if kind == 'cards' and str(key).isdigit():
                self.save_card_script(key, None)
            if kind in KIND_WS:
                return self.ws.delete(KIND_WS[kind], key)
            k = schema.KINDS[kind]
            path = self.ws.project / k['file']
            data = n.read(path, {}) or {}
            cur = data
            parts = k.get('path', ['add'])
            for part in parts[:-1]:
                cur = cur.get(part, {})
            cur[parts[-1]] = [r for r in cur.get(parts[-1], []) if str(r.get(k['id'])) != str(key)]
            n.save(path, data)
            self.ws.refresh()

    def duplicate(self, kind, key):
        with self.lock:
            form = self.get(kind, key)
            new = self.new_key(kind)
            if kind == 'decks':
                form['key'] = new
                form['name'] = form['name'] + ' (copy)'
                return self.save(kind, form)
            form[schema.KINDS[kind]['id']] = new
            form['name'] = form['name'] + ' (copy)'
            return self.save(kind, form)

    # ---- checks ----------------------------------------------------------------------------------------------------
    def check_record(self, kind, r):
        """Problems with one entry, each a sentence for the person."""
        ws, out = self.ws, []
        name = r.get('name') or r.get('key') or r.get('id')
        if 'era' in r and r['era'] not in dict(schema.ERAS):
            out.append(f'{name}: pick an era.')
        if kind == 'cards' and is_custom(r.get('id')):
            out += self.card_problems(r)
        if kind == 'packs':
            ids = r.get('common', []) + r.get('rare', [])
            if len({ws.cards[i]['name'].casefold() for i in ids if i in ws.cards}) < 9:
                out.append(f'{name}: a booster needs at least nine different cards.')
            missing = [i for i in ids if i not in ws.cards]
            if missing:
                out.append(f'{name}: {len(missing)} cards are not available (import them or add the mod that has them).' + self.elsewhere('cards', missing))
            for field, fn in (('slot_weights', rules.slot_weights), ('slot_foils', rules.slot_foils), ('foil_weights', rules.foil_weights),
                              ('rarity_draw_weights', rules.rarity_weights)):
                if field in r:
                    try:
                        fn(r[field])
                    except ValueError as e:
                        out.append(f'{name}: {e}')
            if 'slot_weights' in r and ids:
                have = {rules.card_rarity(r, i) for i in ids}
                for i, row in enumerate(r['slot_weights'], 1):
                    if not any(v > 0 and k in have for k, v in row.items()):
                        out.append(f'{name}: slot {i} only rolls rarities the booster has no cards of.')
                        break
            for c in r.get('characters', []) or []:
                if str(c) not in ws.characters:
                    out.append(f'{name}: unknown duelist {c}.' + self.elsewhere('characters', [str(c)]))
        elif kind == 'characters':
            if r.get('pack') not in ws.packs and r.get('pack') != r.get('_pending_pack'):
                out.append(f'{name}: pick a character pack.')
            names = {c['name'] for c in ws.cards.values()}
            for lo in [r, *(r.get('loadouts') or [])]:
                miss = [c for c in (lo.get('cards') or []) + (lo.get('starter_core') or []) if c not in names]
                if miss:
                    out.append(f'{name}: unknown cards {", ".join(miss[:5])}.' + self.elsewhere('card_names', miss))
                for p in lo.get('starting_packs') or []:
                    if p != 'character' and str(p) not in ws.packs:
                        out.append(f'{name}: unknown starting pack {p}.' + self.elsewhere('packs', [str(p)]))
                for rel in [lo.get('starting_relic')] + list(lo.get('more_starting_relics') or []):
                    if rel and rel not in ws.relics and rel != 'random_archetype':
                        out.append(f'{name}: unknown relic {rel}.' + self.elsewhere('relics', [rel]))
            if r.get('opponent'):
                groups = r['opponent'].get('deck_alternatives') or [[d] for d in r['opponent'].get('decks', [])]
                for g in groups:
                    for d in g:
                        if d not in ws.decks:
                            out.append(f'{name}: the opponent deck {d} does not exist.' + self.elsewhere('decks', [d]))
            out += self.check_unlock(name, r.get('unlock'))
            for lo in r.get('loadouts') or []:
                out += self.check_unlock(name + ' / ' + str(lo.get('name')), lo.get('unlock'))
        elif kind == 'relics':
            fused = r.get('fused_from') or []
            # The game writes a relic's text from its blocks or its game effect; without either it refuses the relic.
            if not str(r.get('description') or '').strip() and not r.get('blocks') and not r.get('effect'):
                out.append(f'{name}: write a description (what the relic does), the game shows it on the relic.')
            if fused:
                if len(fused) < 2:
                    out.append(f'{name}: a fusion needs at least two relics.')
                for k in fused:
                    if k not in ws.relics:
                        out.append(f'{name}: unknown relic {k} in the fusion.' + self.elsewhere('relics', [k]))
                if str(r.get('key', '')).startswith('cursed_'):
                    out.append(f'{name}: a relic cannot be both a shadow relic and a fusion.')
            if r.get('studio_effects'):
                for e in r['studio_effects']:
                    if e.get('kind') in ('archetype_atk', 'archetype_szone_atk') and not str(e.get('filter', '')).startswith('0x'):
                        out.append(f'{name}: pick an archetype for "{e.get("kind")}".')
                    if not 0 <= (_int(e.get('amount'), -1)) <= 10000:
                        out.append(f'{name}: an archetype effect needs an amount from 0 to 10000.')
            for b in r.get('blocks') or []:
                if not isinstance(b, dict) or not b.get('do'):
                    out.append(f'{name}: every effect needs at least one action.')
                    break
            out += self.check_unlock(name, r.get('unlock'))
        elif kind == 'curses':
            if not re.fullmatch(r'[a-z0-9_]{2,40}', str(r.get('key', ''))):
                out.append(f'{name}: the key must be 2-40 lowercase letters, digits or _.')
        elif kind == 'sleeves':
            if not re.fullmatch(r'(?=.*[a-z])[a-z0-9-]{1,64}', str(r.get('id', ''))):
                out.append(f'{name}: the id must be lowercase letters, digits and -.')
        elif kind == 'starter_decks':
            cards = r.get('cards') or []
            if not 40 <= len(cards) <= 60:
                out.append(f'{name}: a starter deck needs 40 to 60 cards (now {len(cards)}).')
            from collections import Counter
            many = [i for i, c in Counter(cards).items() if c > 3]
            if many:
                out.append(f'{name}: 3 copies at most ({", ".join(ws.cards.get(i, {}).get("name", str(i)) for i in many[:3])}).')
            if any(i not in ws.cards for i in cards):
                out.append(f'{name}: some cards are not available.')
        elif kind == 'achievements':
            m = str(r.get('metric', ''))
            if not (m in dict(schema.METRICS) or m.startswith(('mod:', 'won_as:'))):
                out.append(f'{name}: pick what the achievement counts.')
        elif kind == 'shop_items':
            out += self.check_unlock(name, r.get('unlock'))
        return out

    def check_unlock(self, name, u):
        if not u:
            return []
        if not isinstance(u, dict):
            return [f'{name}: the unlock condition is not valid.']
        if u.get('achievement'):
            return []
        m = str(u.get('metric', ''))
        if m.startswith('won_as:'):
            who = m[7:]
            if who not in self.ws.characters and not any(c.get('key') == who for c in self.ws.characters.values()):
                return [f'{name}: the duelist {who} in the unlock condition does not exist.']
            return []
        if m not in dict(schema.METRICS) and not m.startswith('mod:'):
            return [f'{name}: pick an unlock condition.']
        if _int(u.get('target'), 0) < 1:
            return [f'{name}: the unlock target must be at least 1.']
        return []

    def validate(self):
        self._need()
        out = []
        for kind in ('packs', 'characters', 'relics', 'achievements', 'curses', 'starter_decks', 'sleeves', 'shop_items'):
            for r in self._own_rows(kind):
                out += [dict(kind=kind, key=str(r.get(schema.KINDS[kind]['id'])), text=t) for t in self.check_record(kind, r)]
        seen = {(x['kind'], x['text']) for x in out}
        for t in self.ws.validate():
            if not any(t.split(':')[0] in x['text'] for x in out):
                out.append(dict(kind='', key='', text=t))
        for file in self.raw_files():
            if file['path'].endswith('.json'):
                try:
                    n.read(self.ws.project / file['path'])
                except ValueError as e:
                    out.append(dict(kind='file', key=file['path'], text=f'{file["path"]} is not valid JSON: {e}'))
        del seen
        return out

    def export(self):
        with self.lock:
            problems = self.validate()
            if problems:
                raise Problem('Fix these first:\n' + '\n'.join(p['text'] for p in problems[:30]))
            target = self.ws.export()
            return dict(path=str(target), size=target.stat().st_size, name=target.name)

    def import_deck(self, filename, data):
        """Makes a deck from a .ydk file (EDOPro, YGOPro, Dueling Nexus, ...). Cards the game does not know are left out."""
        if len(data) > 1024 * 1024:
            raise Problem('This is not a .ydk deck file.')
        text = data.decode('utf-8-sig', errors='replace')
        sections, part, missing = {'main': [], 'extra': [], 'side': []}, 'main', []
        known = {int(i) for i in self.ws.cards}
        for line in text.splitlines():
            line = line.strip()
            if line.lower() in ('#main', '#extra', '!side'):
                part = line.lower().strip('#!')
            elif re.fullmatch(r'\d{1,10}', line):
                cid = int(line)
                if cid not in known:
                    missing.append(cid)
                    continue
                t = int(self.ws.cards[cid].get('data', {}).get('type', 0) or 0) if cid in self.ws.cards else 0
                extra = bool(t & (0x40 | 0x2000 | 0x800000))  # Fusion, Synchro, Xyz
                sections['extra' if part == 'main' and extra else 'main' if part == 'extra' and not extra else part].append(cid)
        if not any(sections.values()):
            raise Problem('No known cards in this file. Is it a .ydk deck? Import missing cards under Cards first.')
        name = re.sub(r'[_]+', ' ', Path(filename).stem).strip()[:60] or 'Imported deck'
        key = self.save('decks', dict(name=name, sections=sections, ai_profile='native'))
        return dict(key=key, name=name, main=len(sections['main']), extra=len(sections['extra']), side=len(sections['side']),
                    missing=sorted(set(missing)))

    # ---- custom cards ----------------------------------------------------------------------------------------------
    def free_card_id(self):
        import zlib
        own = {int(r['id']) for r in self.ws.records('Cards')}
        start = CUSTOM_LO + (zlib.crc32(self.ws.manifest['id'].encode()) % 9800) * 10_000
        cid = start
        while cid in self.ws.cards or cid in own:
            cid += 1
            if cid > CUSTOM_HI:
                cid = CUSTOM_LO
            if cid == start:
                raise Problem('No free card ID left.')
        return cid

    def _card_engine(self, request, timeout=120):
        import subprocess
        script = Path(__file__).with_name('card_blocks.py')
        try:
            out = subprocess.run([sys.executable, str(script), str(self.game)], input=json.dumps(request, default=list).encode('utf-8'),
                                 capture_output=True, timeout=timeout, cwd=str(self.game),
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            data = json.loads(out.stdout.decode('utf-8') or '{}')
        except (subprocess.SubprocessError, OSError, ValueError) as e:
            raise Problem(f'The game\'s card blocks could not be read ({e.__class__.__name__}).')
        if data.get('error'):
            raise Problem('The game\'s card blocks could not be read:\n' + str(data['error'])[-600:])
        return data

    LIMIT_TEXT = {'opt': 'Once per turn', 'hopt': 'Once per turn for each card with this name', 'once_duel': 'Once per Duel',
                  'coin': 'Toss a coin: on Heads do the actions', 'call': 'Call a coin toss: if right, do the actions',
                  'dice_mult': 'Roll a die and multiply the amounts by it', 'dice_branch': 'Roll a die: different actions per result',
                  'upkeep': 'Pay {n} LP during each of your Standby Phases or destroy this card',
                  'curse_damage': 'Its controller takes {n} damage during each of their Standby Phases'}

    def card_blocks(self):
        if getattr(self, '_card_blocks', None) is None:
            data = self._card_engine({'cmd': 'catalog'})
            for b in data['blocks']:
                if not b['text'] and b['k'] in self.LIMIT_TEXT:
                    b['text'] = self.LIMIT_TEXT[b['k']]
                elif not b['text']:
                    b['text'] = b['label'] or b['k'].replace('_', ' ')
            data['chain_ask'] = CHAIN_ASK
            self._card_blocks = data
        return self._card_blocks

    def card_preview(self, form):
        """The card text the game writes from the blocks, and what would stop the card from working."""
        self._need()
        rec = custom_card({**form, 'id': int(form.get('id') or 0) or CUSTOM_LO})
        cards = [dict(id=i, name=c['name'], type=c.get('type', ''), level=c.get('level', 0)) for i, c in self.ws.cards.items() if i != rec['id']]
        return self._card_engine({'cmd': 'preview', 'card': rec, 'cards': cards})

    # ---- a card's own Lua script (cards/scripts/c<id>.lua) ---------------------------------------------------------
    MAX_SCRIPT = 256 * 1024
    LUA_EXAMPLE = """-- {name}
-- An EDOPro card script: the whole effect of this card is this one file.
-- Example: when this card is Normal Summoned, you can draw 1 card.
local s,id=GetID()
function s.initial_effect(c)
	local e1=Effect.CreateEffect(c)
	-- Its name on the Activate button: the first Effect name below the script.
	e1:SetDescription(aux.Stringid(id,0))
	e1:SetCategory(CATEGORY_DRAW)
	e1:SetType(EFFECT_TYPE_SINGLE+EFFECT_TYPE_TRIGGER_O)
	e1:SetCode(EVENT_SUMMON_SUCCESS)
	e1:SetTarget(s.target)
	e1:SetOperation(s.operation)
	c:RegisterEffect(e1)
end
function s.target(e,tp,eg,ep,ev,re,r,rp,chk)
	if chk==0 then return Duel.IsPlayerCanDraw(tp,1) end
	Duel.SetOperationInfo(0,CATEGORY_DRAW,nil,0,tp,1)
end
function s.operation(e,tp,eg,ep,ev,re,r,rp)
	Duel.Draw(tp,1,REASON_EFFECT)
end
"""

    def _script_path(self, cid):
        if not self.ws.project or not str(cid or '').isdigit():
            return None
        return self.ws.project / 'cards/scripts' / f'c{int(cid)}.lua'

    def card_script(self, cid):
        """The card's own Lua script, or None."""
        p = self._script_path(cid)
        if p and p.is_file():
            text = p.read_text(encoding='utf-8-sig', errors='replace')
            return text if text.strip() else None
        return None

    def clean_script(self, text):
        if text is None:
            return None
        if not isinstance(text, str):
            raise Problem('The Lua script must be text.')
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        if len(text.encode('utf-8')) > self.MAX_SCRIPT:
            raise Problem(f'The Lua script is too long (at most {self.MAX_SCRIPT // 1024} KB).')
        return text if text.strip() else None

    def save_card_script(self, cid, text):
        p = self._script_path(cid)
        if not p:
            return
        if text:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text if text.endswith('\n') else text + '\n', encoding='utf-8', newline='\n')
        else:
            p.unlink(missing_ok=True)

    def card_lua(self, form):
        """The start of a card's own Lua: the script the game makes from its blocks (it does exactly what they did),
        or an example when it has none. Also the card text the blocks wrote, which the card keeps."""
        name = str(form.get('name') or 'My card').replace('\n', ' ')
        has_blocks = any(isinstance(b, dict) and b.get('k') for e in form.get('effects') or [] if isinstance(e, dict)
                         for lane in e.values() if isinstance(lane, list) for b in lane)
        if not has_blocks and not form.get('synchro') and not form.get('xyz'):
            return dict(script=self.LUA_EXAMPLE.format(name=name), text='', problem=None, from_blocks=False)
        self._need()
        rec = custom_card({**form, 'id': int(form.get('id') or 0) or CUSTOM_LO})
        cards = [dict(id=i, name=c['name'], type=c.get('type', ''), level=c.get('level', 0)) for i, c in self.ws.cards.items() if i != rec['id']]
        res = self._card_engine({'cmd': 'script', 'card': rec, 'cards': cards})
        if res.get('problem') or not res.get('script'):
            return dict(script=None, text='', problem=res.get('problem') or 'the blocks make no script', from_blocks=True)
        body = res['script']
        lines = body.split('\n')
        if lines and lines[0].startswith('--'):
            lines = lines[1:]
        body = '\n'.join(lines)
        body = body.replace('function s.initial_effect(c) Randomizer.BuildReal(c,s,id) end',
                            'function s.initial_effect(c)\n\tRandomizer.BuildReal(c,s,id)\n\t-- Your own effects go here.\nend')
        head = (f'-- {name}\n'
                '-- Made from the Mod Maker blocks: this script does what the blocks did, and you can change it.\n'
                '-- s.rand lists the effects the way the game\'s block helper (randomizer.lua) reads them: each effect has\n'
                '-- conds (timings and conditions), costs, acts (actions), limits and others; each block is\n'
                '-- {k="<block key>", <its settings>}. Add effects of your own in s.initial_effect.\n')
        return dict(script=head + body.lstrip('\n'), text=res.get('text') or '', problem=None, from_blocks=True)

    SCRIPT_FOLDERS = ('official', 'pre-errata', 'unofficial', 'pre-release', 'goat', 'custom')

    def official_script(self, cid):
        """A real card's EDOPro script from the game folder (to start a card's own Lua from), or None."""
        if not str(cid).isdigit():
            raise Problem('Choose a card.')
        cid = int(cid)
        name = f'c{cid}.lua'
        found = n.script_path(self.game, cid)
        roots = [self.game / 'third_party/CardScripts', self.game / 'card-scripts']
        for root in ([] if found else roots):
            for folder in self.SCRIPT_FOLDERS + ('',):
                p = root / folder / name
                if p.is_file():
                    found = p
                    break
            if found:
                break
        if not found:
            return None
        return found.read_text(encoding='utf-8-sig', errors='replace')

    def card_test(self, form):
        """What the Maker's test duel needs: the card as the game reads it and its script (its own Lua, or the one the
        game makes from its blocks)."""
        self._need()
        rec = custom_card({**form, 'id': int(form.get('id') or 0) or CUSTOM_LO})
        lua = self.clean_script(form.get('_lua'))
        problem = None
        script = lua
        if not lua:
            if rec.get('effects') or rec.get('synchro') or rec.get('xyz'):
                cards = [dict(id=i, name=c['name'], type=c.get('type', ''), level=c.get('level', 0)) for i, c in self.ws.cards.items() if i != rec['id']]
                res = self._card_engine({'cmd': 'script', 'card': rec, 'cards': cards})
                problem, script = res.get('problem'), res.get('script')
                if not rec.get('desc'):
                    rec['desc'] = res.get('text') or ''
            elif rec.get('type') not in ('Normal Monster', 'Token'):
                problem = 'it has no effect yet'
        strings = [str(x)[:256] for x in (form.get('strings') or [])][:16]
        card = {k: rec.get(k) for k in ('id', 'name', 'desc', 'type', 'race', 'attribute', 'level', 'atk', 'defense', 'data')}
        card['strings'] = strings + [''] * (16 - len(strings))
        web = self.game / 'android/web'
        ready = all(game_paths.web_file(f, web).is_file() for f in ('duel.js', 'mod-test-duel.js', 'content.json', 'engine-data.json', 'scripts.json'))
        return dict(card=card, script=script, problem=problem, engine=ready)

    def render_card_art(self, rec, text=None):
        """The whole card picture from the uploaded artwork (reports/maker-art/<id>.png), with the current name and text."""
        src = self.ws.project / 'reports/maker-art' / f"{rec['id']}.png"
        if not src.is_file():
            return False
        from PIL import Image
        from maker.card_render import render
        if text is None:
            text = rec.get('desc') or ''
            if not text and (rec.get('effects') or rec.get('materials') or rec.get('ritual_for')):
                try:
                    text = self.card_preview(rec).get('text') or ''
                except Problem:
                    text = ''
        with Image.open(src) as art:
            im = render(rec, art, text)
        dest = self.ws.project / 'cards/art' / f"{rec['id']}.png"
        dest.parent.mkdir(parents=True, exist_ok=True)
        im.save(dest, 'PNG')
        for ext in ('jpg', 'jpeg', 'webp'):
            dest.with_suffix('.' + ext).unlink(missing_ok=True)
        self.ws.art_paths.pop(int(rec['id']), None)
        self.thumbs.clear()
        return True

    def upload_card_art(self, key, data):
        """A whole card picture is used as it is; any other picture is an artwork the Maker draws the card around."""
        if not is_custom(key):
            raise Problem('Only the mod\'s own new cards take a picture here.')
        from PIL import Image, ImageOps
        with Image.open(BytesIO(data)) as im:
            im = ImageOps.exif_transpose(im).convert('RGB')
            w, h = im.size
            whole = .60 <= w / h <= .82 and w >= 300
            im.thumbnail((1400, 1400))
            if whole:
                dest = self.ws.project / 'cards/art' / f'{key}.png'
                dest.parent.mkdir(parents=True, exist_ok=True)
                im.save(dest, 'PNG')
                for ext in ('jpg', 'jpeg', 'webp'):
                    dest.with_suffix('.' + ext).unlink(missing_ok=True)
                (self.ws.project / 'reports/maker-art' / f'{key}.png').unlink(missing_ok=True)
            else:
                src = self.ws.project / 'reports/maker-art' / f'{key}.png'
                src.parent.mkdir(parents=True, exist_ok=True)
                im.save(src, 'PNG')
        self.ws.art_paths.pop(int(key), None)
        self.thumbs.clear()
        if not whole:
            rec = next((r for r in self.ws.records('Cards') if int(r['id']) == int(key)), None)
            if rec:
                self.render_card_art(rec)
        return 'whole' if whole else 'artwork'

    def card_problems(self, r):
        name = r.get('name') or r.get('id')
        out = []
        kind = r.get('type')
        monster = kind not in ('Spell Card', 'Trap Card')
        if kind not in MONSTER_TYPES and monster:
            out.append(f'{name}: pick a card type.')
        if monster and kind != 'Token' and r.get('race') not in RACE_BITS:
            out.append(f'{name}: pick a Type (Dragon, Warrior, ...).')
        if monster and r.get('attribute') not in ATTR_BITS:
            out.append(f'{name}: pick an Attribute.')
        if monster and not 1 <= int(r.get('level') or 0) <= 12:
            out.append(f'{name}: the Level must be 1 to 12.')
        if monster and not all(0 <= int(r.get(k) or 0) <= 99999 for k in ('atk', 'defense')):
            out.append(f'{name}: ATK and DEF must be 0 or more.')
        if kind == 'Spell Card' and r.get('race') not in SPELL_KINDS or kind == 'Trap Card' and r.get('race') not in TRAP_KINDS:
            out.append(f'{name}: pick what kind of {"Spell" if kind == "Spell Card" else "Trap"} it is.')
        if kind == 'Fusion Monster' and len(r.get('materials') or []) < 2:
            out.append(f'{name}: a Fusion Monster needs at least 2 Fusion Materials.')
        blocks = any(isinstance(b, dict) and b.get('k') for e in r.get('effects') or [] if isinstance(e, dict)
                     for lane in e.values() if isinstance(lane, list) for b in lane)
        pending = getattr(self, '_lua_pending', {})
        own_lua = bool(pending[int(r['id'])]) if r.get('id') and int(r['id']) in pending else bool(self.card_script(r.get('id')))
        # Without blocks or its own Lua the card has no script, and the duel engine stops on it.
        if kind in ('Effect Monster', 'Spell Card', 'Trap Card') and not blocks and not own_lua and not r.get('ritual_for'):
            out.append(f'{name}: it has no effect yet. Add one under Effects'
                       + (', or make it a Normal Monster.' if kind == 'Effect Monster' else '.'))
        import studio_cards
        extra = studio_cards.problem(r)
        if extra:
            out.append(f'{name}: {extra}.')
        if out:
            return out
        if own_lua and not str(r.get('desc') or '').strip():
            out.append(f'{name}: a card with its own Lua script needs its card text (tab Card): the game writes text only for blocks.')
        if r.get('effects') or r.get('materials') or r.get('ritual_for') or r.get('synchro') or r.get('xyz'):
            res = self.card_preview(r)
            if res.get('problem'):
                out.append(f'{name}: {res["problem"]}.')
        return out

    # ---- wiki pages (maker/wiki.py: wiki/<page>.md, wiki/media/, wiki/wiki.json) -----------------------------------
    def _wiki(self, fn, *args):
        from maker import wiki
        with self.lock:
            self._need()
            try:
                out = fn(self.ws.project, *args)
            except wiki.WikiProblem as e:
                raise Problem(str(e))
            return out

    def wiki_list(self):
        from maker import wiki
        return self._wiki(wiki.listing)

    def wiki_read(self, slug, lang):
        from maker import wiki
        return {'text': self._wiki(wiki.read, slug, lang)}

    def wiki_save(self, slug, lang, text):
        from maker import wiki
        self._wiki(wiki.save, slug, lang, text)
        return self.wiki_list()

    def wiki_delete(self, slug):
        from maker import wiki
        self._wiki(wiki.delete, slug)
        return self.wiki_list()

    def wiki_meta(self, value):
        from maker import wiki
        self._wiki(wiki.save_meta, value if isinstance(value, dict) else {})
        return self.wiki_list()

    def wiki_add_media(self, name, path):
        from maker import wiki
        if path.stat().st_size > wiki.MAX_MEDIA:
            raise Problem('This file is larger than 40 MB. Shorten the video or make it smaller (WebM is best).')
        return {'path': self._wiki(wiki.add_media, name, path.read_bytes())}

    def wiki_media(self, rel):
        from maker import wiki
        p, ctype = self._wiki(wiki.media_file, rel)
        return p.read_bytes(), ctype

    def wiki_delete_media(self, rel):
        from maker import wiki
        self._wiki(wiki.delete_media, rel)
        return self.wiki_list()

    # ---- documents (parts of a bigger file) ------------------------------------------------------------------------
    def document(self, name):
        self._need()
        d = schema.DOCUMENTS[name]
        data = n.read(self.ws.project / d['file'], {})
        for k in d['path']:
            data = data.get(k, {}) if isinstance(data, dict) else {}
        return data

    def save_document(self, name, value):
        with self.lock:
            self._need()
            d = schema.DOCUMENTS[name]
            if not isinstance(value, dict):
                raise Problem('Nothing to save.')
            for k, row in value.items():
                known = name == 'shop_categories' and k in self.shop_category_names()
                if not known and not re.fullmatch(r'[a-z0-9_:.-]{1,60}', k):
                    raise Problem(f'"{k}" is not a valid key (lowercase letters, digits and _).')
                if name == 'shop_categories' and not str(row.get('name', '')).strip() and k not in self.shop_category_names():
                    raise Problem('A new shop category needs a name.')
                if name == 'era_decks':
                    who = self.ws.characters.get(k, {}).get('name', k) if isinstance(self.ws.characters, dict) else k
                    try:
                        era = int(row.get('era'))
                        groups = rules.tier_groups(dict(deck_alternatives=row.get('deck_alternatives')))
                    except (TypeError, ValueError):
                        raise Problem(f'{who}: pick an era and at least one deck for each of the three tiers.')
                    missing = [d for g in groups for d in g if d not in self.ws.decks]
                    if missing:
                        raise Problem(f'{who}: these decks do not exist: {", ".join(missing)}')
                    row.update(era=era, deck_alternatives=groups)
            path = self.ws.project / d['file']
            data = n.read(path, {})
            cur = data
            for k in d['path'][:-1]:
                cur = cur.setdefault(k, {})
            if value:
                cur[d['path'][-1]] = value
            else:
                cur.pop(d['path'][-1], None)
            n.save(path, data)
            self.ws.refresh()

    # ---- pictures --------------------------------------------------------------------------------------------------
    def upload_image(self, kind, field, key, data):
        """Stores a picture where the game looks for it and returns the value the field keeps."""
        with self.lock:
            self._need()
            if len(data) > MAX_UPLOAD:
                raise Problem('The picture is larger than 20 MB.')
            if not any(data.startswith(sig) for sig in IMAGE_TYPES):
                raise Problem('Use a PNG, JPEG, WebP or GIF picture.')
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,60}', str(key)):
                raise Problem('Save the entry first.')
            if kind == 'cards':
                return self.upload_card_art(key, data)
            from PIL import Image, ImageOps
            mid = self.ws.manifest['id']
            spec = self.field_spec(kind, field)
            if spec and spec.get('dir'):
                folder = spec['dir'].replace('{mod}', mid)
                name = f'{key}_{uuid.uuid4().hex[:8]}' if spec.get('unique') else str(key)
                rel = f'{folder}/{name}.png'
                style = spec.get('value', 'path')
                value = rel if style == 'path' else rel.removeprefix('assets/') if style == 'assets' else f'{name}.png'
            elif kind == 'packs':
                rel, value = f'assets/packs/{key}.png', f'assets/packs/{key}.png'
            elif kind == 'relics':
                rel, value = f'assets/relics/{key}.png', f'{key}.png'
            elif kind == 'manifest':
                rel, value = 'icon.png', 'icon.png'
            else:
                sub = {'background': 'character-backgrounds', 'duel_background': 'backgrounds'}.get(field, 'characters')
                suffix = '' if field in ('sprite', 'background', 'duel_background') else '_' + uuid.uuid4().hex[:8]
                value = f'mods/{mid}/{sub}/{key}{suffix}.png'
                rel = 'assets/' + value
            dest = self.ws.project / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with Image.open(BytesIO(data)) as im:
                im = ImageOps.exif_transpose(im)
                im.thumbnail((2048, 2048))
                im.convert('RGBA').save(dest, 'PNG')
            if kind == 'packs':
                dest.with_suffix('.jpg').unlink(missing_ok=True)
            self.thumbs.clear()
            return value

    def field_spec(self, kind, key):
        k = schema.KINDS.get(kind) or schema.DOCUMENTS.get(kind)
        if not k:
            return None
        fields = [f for sec in k.get('sections', []) for f in sec['fields']] + k.get('fields', [])
        for f in fields:
            if f['key'] == key and f['type'] == 'image':
                return f
        for f in fields:
            for sub in f.get('fields', []):
                if sub['key'] == key and sub['type'] == 'image':
                    return sub
        return None

    def asset_path(self, rel):
        self._need()
        n.safe_name(rel)
        p = (self.ws.project / rel).resolve()
        if not p.is_relative_to(self.ws.project.resolve()) or not p.is_file():
            alt = game_paths.art_dir(self.game) / rel.removeprefix('assets/')
            if rel.startswith('assets/') and alt.is_file():
                return alt
            raise Problem('Picture not found.')
        return p

    def thumbnail(self, source, size):
        key = (str(source), size)
        if key in self.thumbs:
            self.thumbs.move_to_end(key)
            return self.thumbs[key]
        from PIL import Image, ImageOps
        with Image.open(source) as im:
            im = ImageOps.exif_transpose(im)
            im.thumbnail((size, size))
            buf = BytesIO()
            if im.mode in ('RGBA', 'LA', 'P'):
                im.convert('RGBA').save(buf, 'PNG')
                out = (buf.getvalue(), 'image/png')
            else:
                im.convert('RGB').save(buf, 'JPEG', quality=85)
                out = (buf.getvalue(), 'image/jpeg')
        self.thumbs[key] = out
        while len(self.thumbs) > 600:
            self.thumbs.popitem(last=False)
        return out

    def card_image(self, cid, size=200):
        self._need()
        cid = int(cid)
        if cid not in self.ws.cards:
            raise Problem('Unknown card.')
        src = self.ws.card_art(cid)
        if isinstance(src, Path) and not src.is_file():
            raise Problem('No picture for this card.')
        return self.thumbnail(src, size)

    # ---- cards -----------------------------------------------------------------------------------------------------
    def import_cards(self, lines, era=None, images=True):
        self._need()
        lines = [str(x).strip() for x in lines if str(x).strip()]
        if not lines:
            raise Problem('Enter card names or IDs, one per line.')
        if len(lines) > 5000:
            raise Problem('Import at most 5000 cards at once.')
        job = uuid.uuid4().hex[:10]
        self.jobs[job] = dict(state='running', text='Starting…', report=None)
        src = self.ws.project / 'reports' / f'import-{job}.txt'
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text('\n'.join(lines), encoding='utf8')

        def run():
            try:
                with self.lock:
                    rep = n.import_cards(self.game, self.ws.project, src, images=images, cropped=images,
                                         era=_int(era, self.ws.manifest.get('defaultEra', 0)),
                                         progress=lambda s: self.jobs[job].update(text=str(s)))
                    self.ws.refresh()
                self.jobs[job].update(state='done', text='Done', report={k: (len(v) if isinstance(v, list) else v) for k, v in rep.items()},
                                      unresolved=rep.get('unresolved', [])[:50], unsupported=rep.get('unsupported', [])[:50])
            except Exception as e:
                traceback.print_exc()
                self.jobs[job].update(state='failed', text=str(e))
            finally:
                src.unlink(missing_ok=True)
        threading.Thread(target=run, daemon=True).start()
        return job

    # ---- advanced: the mod's files as text -------------------------------------------------------------------------
    def raw_files(self):
        self._need()
        root = self.ws.project
        out = []
        for p in sorted(root.rglob('*')):
            if p.is_file() and not p.name.endswith('.tmp'):
                rel = p.relative_to(root).as_posix()
                if TEXT_FILE.fullmatch(rel) and not rel.startswith(('decks/', 'cards/scripts/')) or rel.startswith(('code/', 'relics/')):
                    out.append(dict(path=rel, size=p.stat().st_size))
        return out

    def read_raw(self, rel):
        self._need()
        if not TEXT_FILE.fullmatch(rel):
            raise Problem('Only text files can be opened here.')
        n.safe_name(rel)
        p = self.ws.project / rel
        return p.read_text(encoding='utf-8-sig') if p.is_file() else ''

    def write_raw(self, rel, text):
        with self.lock:
            self._need()
            if not TEXT_FILE.fullmatch(rel) or rel.startswith('reports/'):
                raise Problem('Only text files can be saved here.')
            try:
                n.safe_name(rel)
            except ValueError:
                raise Problem('Only text files inside the mod can be saved here.')
            if rel.endswith('.json'):
                try:
                    json.loads(text) if text.strip() else None
                except ValueError as e:
                    raise Problem(f'This is not valid JSON: {e}')
                if rel == 'mod.json':
                    m = json.loads(text)
                    if m.get('id') != self.ws.manifest['id']:
                        raise Problem('The mod id cannot be changed.')
            p = self.ws.project / rel
            if not text.strip():
                p.unlink(missing_ok=True)
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                tmp = p.with_name(p.name + '.' + uuid.uuid4().hex + '.tmp')
                tmp.write_text(text, encoding='utf8')
                tmp.replace(p)
            self.ws.refresh()
