"""Recursive YDK import: review, validate and save without changing input files."""
from pathlib import Path
from collections import Counter
import os, re, uuid
import native as n

ZONES = ('main', 'extra', 'side')
# Historical implementations are not artwork aliases. Require explicit user opt-in.
GX_REPLACEMENTS = {
    8445808: 100000139, 33017964: 100000083,
    45700805: 100001008, 70105073: 511000010,
    100001009: 8955148, 100001010: 72566043,
}
GX_NAMES = {
    8445808: 'Maiden in Love', 33017964: 'Illusion Gate',
    45700805: 'Plasma Warrior Eitom', 70105073: 'Ritual of the Matador',
    100001009: 'Litmus Doom Ritual (VG)', 100001010: 'Litmus Doom Swordsman (VG)',
}


def retry_replacements(report):
    """Offer only explicitly known historical replacements for failed numeric IDs."""
    return {i: GX_REPLACEMENTS[i] for i in sorted({r.get('id') for r in report.get('unsupported', []) if r.get('id') in GX_REPLACEMENTS})}


def retry_card_entries(report, replace_gx=False):
    entries = [str(r['entry']) for r in report.get('unresolved', [])]
    for r in report.get('unsupported', []):
        cid = r['id']
        if replace_gx and cid in GX_REPLACEMENTS:
            entries.append(str(GX_REPLACEMENTS[cid]))
        else:
            entries.append(str(r.get('entry', cid)))
    entries.extend(str(r['id']) for r in report.get('image_errors', []))
    return list(dict.fromkeys(entries))


def discover(root, recursive=True):
    root = Path(root)
    if not root.is_dir():
        raise ValueError('Select a folder containing YDK files.')
    if not recursive:
        return sorted((p for p in root.iterdir() if p.is_file() and not p.is_symlink() and p.suffix.lower()=='.ydk'), key=lambda p:p.name.casefold())
    def fail(error):
        raise error
    files = []
    for folder, dirs, names in os.walk(root, followlinks=False, onerror=fail):
        for name in names:
            p = Path(folder)/name
            if p.suffix.lower()=='.ydk' and p.is_file() and not p.is_symlink():
                files.append(p)
    return sorted(files, key=lambda p:(p.relative_to(root).as_posix().casefold(),p.as_posix()))

def parse_ydk(path):
    text = Path(path).read_text(encoding='utf-8-sig')
    sections = {z:[] for z in ZONES}
    part = 'main'
    for line_no, line in enumerate(text.splitlines(),1):
        line=line.strip()
        if line.lower() in ('#main','#extra','!side'):
            part=line[1:].lower()
        elif not line or line.startswith(('#','!','//')):
            continue
        elif re.fullmatch(r'[0-9]{1,10}',line) and 0<int(line)<=4294967295:
            sections[part].append(int(line))
        else:
            raise ValueError(f'Invalid card ID or text on line {line_no}: {line[:80]}')
    return sections

def signature(sections):
    return tuple(tuple(sorted(sections[z])) for z in ZONES)

def render(sections):
    return '#created by Mod Editor\n'+''.join(marker+'\n'+''.join(f'{i}\n' for i in sections[z]) for marker,z in zip(('#main','#extra','!side'),ZONES))

def validate(sections,cards):
    if not sections['main']:raise ValueError('Main Deck is empty.')
    for z,limit in (('main',60),('side',15)):
        if len(sections[z])>limit:raise ValueError(f'{z.title()} Deck has {len(sections[z])} cards; maximum {limit}.')
    counts=Counter(cards[i]['name'].casefold() for z in ZONES for i in sections[z])
    if max(counts.values(),default=0)>3:
        raise ValueError('Maximum three copies per card across all sections: '+', '.join(k for k,v in counts.items() if v>3))
    for z in ('main','extra'):
        bad=[cards[i]['name'] for i in sections[z] if bool(int(cards[i].get('data',{}).get('type',0))&(0x40|0x2000|0x800000))!=(z=='extra')]
        if bad:raise ValueError(f'Wrong deck section ({z}): '+', '.join(dict.fromkeys(bad)))

def existing(ws):
    names=n.read(ws.project/'editor/deck-names.json',{})
    result={}
    for p in sorted((ws.project/'decks').glob('*.ydk')):
        try: result.setdefault(str(names.get(p.stem,p.stem)).casefold(),[]).append((signature(parse_ydk(p)),p.stem))
        except (OSError,ValueError): result.setdefault(str(names.get(p.stem,p.stem)).casefold(),[])
    return result

def inspect(ws,paths,root=None,resolve_aliases=True,replace_gx=False):
    if not ws.project:raise ValueError('Open a mod project first.')
    if ws.problem:raise ValueError(ws.problem)
    root=Path(root) if root is not None else None
    known=existing(ws)
    catalog=n.local_catalog(ws.game) if resolve_aliases or replace_gx else {}
    resolver=n.Resolver(ws.game,ws.project,ws.cards,catalog) if resolve_aliases else None
    # An explicitly available print is preserved. Only unavailable, verified artwork aliases are mapped.
    available={}
    if resolver:
        for i in sorted(ws.cards):available.setdefault(resolver.canonical(i),i)
    rows=[]
    for path in paths:
        p=Path(path);rel=p.relative_to(root) if root else Path(p.name)
        name=' / '.join(rel.with_suffix('').parts)
        row=dict(source=str(p),relative=rel.as_posix(),name=name,status='Ready',detail='',sections=None,missing=[],aliases={},replacements={})
        try:
            sections=parse_ydk(p)
            if resolver:
                for z in ZONES:
                    for j,i in enumerate(sections[z]):
                        if i in ws.cards:continue
                        canonical=resolver.canonical(i)
                        replacement=canonical if canonical in ws.cards else available.get(canonical)
                        if replacement is not None and replacement!=i:
                            row['aliases'][str(i)]=replacement;sections[z][j]=replacement
            if replace_gx:
                for z in ZONES:
                    for j,i in enumerate(sections[z]):
                        target=GX_REPLACEMENTS.get(i)
                        if i not in ws.cards and target is not None and (target in ws.cards or target in catalog):
                            row['replacements'][str(i)]=target
                            sections[z][j]=target
            row['sections']=sections
            missing=sorted(set(sum(sections.values(),[]))-ws.cards.keys())
            if missing:
                row.update(status='Missing cards',missing=missing,detail='Unavailable card IDs: '+', '.join(map(str,missing)))
            else:
                validate(sections,ws.cards)
                sig=signature(sections)
                # Preserve distinct deck names; don't overwrite edited decks or collapse named variants.
                original=name;counter=2
                while name.casefold() in known:
                    if any(s==sig for s,_ in known[name.casefold()]):
                        row.update(status='Duplicate',name=name,detail='Same deck name and card contents already present or in this batch.');break
                    name=f'{original} ({counter})';counter+=1
                if row['status']=='Ready':
                    row['name']=name;known.setdefault(name.casefold(),[]).append((sig,None))
                    details=[]
                    if row['replacements']:details.append(f"{len(row['replacements'])} historical implementation replacement(s)")
                    if row['aliases']:details.append(f"{len(row['aliases'])} alternate artwork ID(s) mapped")
                    if name!=original:details.append('Name collision: new name assigned')
                    if len(sections['extra'])>15:details.append('Historical Extra Deck >15 preserved; visual editor/player limits still apply')
                    row['detail']='; '.join(details) or 'Ready to import'
        except (OSError,ValueError,UnicodeError) as e:row.update(status='Invalid',detail=str(e))
        rows.append(row)
    return rows

def commit(ws,rows):
    """Import reviewed ready entries, refreshing the registry once. Original source files untouched."""
    if not ws.project:raise ValueError('Open a mod project first.')
    project=ws.project;directory=project/'decks';directory.mkdir(exist_ok=True)
    names_path=project/'editor/deck-names.json';names=n.read(names_path,{})
    created=[];known=existing(ws);report=[]
    try:
        for row in rows:
            r=dict(row);sections=r.pop('sections',None);r['counts']=[len(sections[z]) for z in ZONES] if sections else None
            if row['status']=='Ready':
                try:
                    sections=row['sections'];missing=sorted(set(sum(sections.values(),[]))-ws.cards.keys())
                    if missing:raise ValueError('Card pool changed: '+', '.join(map(str,missing)))
                    validate(sections,ws.cards)
                    name=row['name'];sig=signature(sections);original=name;counter=2
                    while name.casefold() in known:
                        if any(s==sig for s,_ in known[name.casefold()]):break
                        name=f'{original} ({counter})';counter+=1
                    if any(s==sig for s,_ in known.get(name.casefold(),[])):
                        r.update(status='Duplicate',detail='Already present.');report.append(r);continue
                    key=ws.new_id('Decks')
                    while key in ws.decks or (directory/f'{key}.ydk').exists():key=ws.new_id('Decks')
                    p=directory/f'{key}.ydk';tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp')
                    try:
                        tmp.write_text(render(sections),encoding='utf8');tmp.replace(p)
                    finally:tmp.unlink(missing_ok=True)
                    created.append(p);names[key]=name;known.setdefault(name.casefold(),[]).append((sig,key));r.update(status='Imported',name=name,id=key)
                except (OSError,ValueError) as e:r.update(status='Invalid',detail=str(e))
            report.append(r)
        if created:n.save(names_path,names)
    except BaseException:
        for p in created:p.unlink(missing_ok=True)
        raise
    n.save(project/'reports/deck-import.json',report)
    ws.refresh()
    return report
