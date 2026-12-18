"""Studio 0.7.6: special bosses (studio_boss.py): the Emperor's Seal curse and solo bosses that fight a Tag team 2 v 1
(Andi, 2026-12-18, the Sairox boss). Runs after studio_menu_patch on the same files."""
from pathlib import Path
HERE=Path(__file__).parent
STATIC={}
FILES=('feedback-ui.js','tag-ui.js','tag-duel.js')


def bundle(files,r):
    import studio_boss as b
    files['studio_boss.py']=(HERE/'studio_boss.py').read_text(encoding='utf8')
    # The curse joins the game's curses (names, the boss reveal, the run card), before the mods' curses are loaded.
    files['content.py']=r(files['content.py'],"# Mods (mod_hooks.py, 2026-12-01): a trusted mod's Python may change characters, packs and relics here.\n",
        f"CURSES[{b.SEAL!r}]=({b.SEAL_NAME!r},{b.SEAL_TEXT!r})\n# Mods (mod_hooks.py, 2026-12-01): a trusted mod's Python may change characters, packs and relics here.\n")
    # Never drawn at random (only a boss's own curse, bosses.json), and it never stacks.
    src=files['feedback_update.py']
    src=r(src," keys={'relic_seal',"," keys={'emperor_seal','relic_seal',")
    src=r(src," if mod_hooks.REMOVED_CURSES:excluded=set(excluded)|mod_hooks.REMOVED_CURSES"," excluded=set(excluded)|{'emperor_seal'}\n if mod_hooks.REMOVED_CURSES:excluded=set(excluded)|mod_hooks.REMOVED_CURSES")
    files['feedback_update.py']=src
    # Every relic is sealed in the duel (like Relic Seal from Challenge Level 2).
    src=files['approved_relics.py']
    src=r(src," return seal_pick(run) if 'relic_seal' in run.get('curses',[]) else []"," if 'emperor_seal' in run.get('curses',[]):return list(range(len(run.get('artifacts',[]))))\n return seal_pick(run) if 'relic_seal' in run.get('curses',[]) else []")
    src=r(src," if 'relic_seal' not in run.get('curses',[]):return run"," if 'emperor_seal' in run.get('curses',[]):return dict(run,artifacts=[],mirror_copy=None,duel_modifications=[],relics_suppressed=True)\n if 'relic_seal' not in run.get('curses',[]):return run")
    files['approved_relics.py']=src
    # Protection Charm and Royal Guard are relics: sealed, they lift no curse (the same as under Relic Seal).
    src=files['campaign_expansion.py']
    for relic in ('protection_charm','royal_guard'):
        src=r(src,f"  if ar.has(run,'{relic}') and run['curses'] and 'relic_seal' not in run['curses']:",
              f"  if ar.has(run,'{relic}') and run['curses'] and 'relic_seal' not in run['curses'] and 'emperor_seal' not in run['curses']:")
    files['campaign_expansion.py']=src
    if 'tag_campaign.py' in files:
        src=files['tag_campaign.py']
        # A solo boss is the round's only boss; both seats lock in on it; it fights them alone with one deck.
        old="  rewards=shop_rewards.route_rewards(shared['routes'],self.rng,self.profiles[0],self.players)\n"
        src=r(src,old,"  if boss:__import__('studio_boss').solo_routes(self,shared)\n"+old)
        old="   if self.players[1-seat]['opponent']==run['opponent'] and self.ready[1-seat]:raise"
        src=r(src,old,old.replace(" and self.ready[1-seat]:raise"," and self.ready[1-seat] and not __import__('studio_boss').solo(run['opponent']):raise"))
        src=r(src,"merged=list(base.elements())+[c for seat in (0,1) for c in","merged=list(base.elements())+[c for seat in __import__('studio_boss').curse_seats(self) for c in")
        src=r(src,"  self.phase='duel'\n\n def choose_finale_mode","  __import__('studio_boss').trim_duel(self)\n\n  self.phase='duel'\n\n def choose_finale_mode")
        src=r(src,' def reroll_boss(self,old):\n',' def reroll_boss(self,old):\n  __import__(\'studio_boss\').check_reroll(old)\n')
        files['tag_campaign.py']=src
    return files


def transform(name,s,r):
    if name=='feedback-ui.js':
        # The screen marks every relic as negated, and the stat forecast leaves them out, like the duel.
        s=r(s,"if((run?.challenge_level||0)>=2)return all;","if((run?.challenge_level||0)>=2||run?.curses?.includes('emperor_seal'))return all;")
        s=r(s,"export const STAT_CURSES=['frailty','hunger','brittle','mirror_stats','relic_seal'];","export const STAT_CURSES=['frailty','hunger','brittle','mirror_stats','relic_seal','emperor_seal'];")
        return r(s,"const usable=curses('relic_seal')?unsealedArtifacts(run)","const usable=curses('relic_seal')||curses('emperor_seal')?unsealedArtifacts(run)")
    if name=='mobile.js':
        s=r(s,"const usable=r.challenge_level===-1?[]:r.curses?.includes('relic_seal')?unsealedArtifacts(r)","const usable=r.challenge_level===-1?[]:r.curses?.includes('relic_seal')||r.curses?.includes('emperor_seal')?unsealedArtifacts(r)")
        return r(s,"function relicNegated(id){if(screen!=='duel'||!state.run?.curses?.includes('relic_seal'))return false;","function relicNegated(id){if(screen!=='duel'||!state.run?.curses?.includes('relic_seal')&&!state.run?.curses?.includes('emperor_seal'))return false;")
    if name=='tag-ui.js':
        # Both seats lock in on a solo boss; nobody rerolls it.
        s=r(s,"taken=theirs===i,picked=mine===i","taken=theirs===i&&!this.content.characters[i]?.studio_solo_boss,picked=mine===i")
        return r(s,"${waiting||this.working||picked||taken||r.gold<bossCost?'disabled':''}","${waiting||this.working||picked||taken||this.content.characters[i]?.studio_solo_boss||r.gold<bossCost?'disabled':''}")
    if name=='tag-duel.js':
        # 2 v 1: a Tag duel's CPU team may have one duelist (EDOPro swaps only teams with a partner).
        return r(s,"teams.some(t=>t.length!==(this.pvp&&!this.team?1:2)||","teams.some((t,i)=>t.length!==(this.pvp&&!this.team?1:i===1&&mode==='tag'&&t.length===1?1:2)||")
    return s
