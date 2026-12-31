"""Studio 0.7.6: special bosses (studio_boss.py): the Emperor's Seal curse and solo bosses that fight a Tag team 2 v 1
(Andi, 2026-12-18, the Sairox boss), and the live boss: the admin plays the boss from their own game (the servers'
boss-hub.mjs). Runs after studio_menu_patch on the same files.

Live boss, in the game:
- the host (tag-session.js) hears the room hub's {hub:'boss'} frames (tag-peer.js): while the admin's game is connected
  and the duel is marked studio_live_boss, the CPU does not answer the boss side; an answer {i,response} from the admin
  is taken only when it is for the boss side's open prompt at the log's current end, and is logged like a CPU answer, so
  the partner and spectators replay it unchanged.
- the admin's game opens the room as a spectator holding the boss key (?studio-boss=<room>.<key>, the admin panel's
  "Im Spiel als Boss beitreten"): it sees the duel from the boss side (pvpSnapshot(1)) with its prompts, and sends its
  answers to the hub instead of the room.
"""
from pathlib import Path
HERE=Path(__file__).parent
STATIC={}
FILES=('feedback-ui.js','tag-ui.js','tag-duel.js','tag-session.js','tag-peer.js','spectate-ui.js')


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
    src=r(src,"    if \"relic_seal\" not in run.get(\"curses\", []) or run.get(\"relics_sealed\"):\n        return run","    if 'emperor_seal' in run.get('curses',[]):\n        return dict(run,artifacts=[],mirror_copy=None,duel_modifications=[],relics_suppressed=True)\n    if \"relic_seal\" not in run.get(\"curses\", []) or run.get(\"relics_sealed\"):\n        return run")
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
        # Live boss: ?studio-boss=<room>.<key> (the admin panel) opens the room as the boss once the title screen is up.
        s=r(s,"async function openSpectator(spec){","""globalThis.studioOpenSpectator=spec=>openSpectator(spec);
{const studioBoss=new URLSearchParams(globalThis.location?.search||'').get('studio-boss');if(/^[A-Z2-9]{5}\\.[0-9a-f]{32}$/.test(studioBoss||'')){const [code,key]=studioBoss.split('.');let tries=0;const go=()=>{if(content&&screen==='title'&&!tagUI){try{history.replaceState(null,'',location.pathname)}catch{}openSpectator({kind:'tag',code,studioBoss:key})}else if(++tries<240)setTimeout(go,500)};setTimeout(go,500)}}
async function openSpectator(spec){""")
        s=r(s,"tagUI=owner;render();void owner.init().catch(()=>{});","if(spec.studioBoss)owner.studioBossInit(spec.studioBoss);tagUI=owner;render();void owner.init().catch(()=>{});")
        # The boss hears their own theme (music.json "bosses"), not the PvP track.
        s=r(s,"    if ((state.run?.encore_active && !snapshot?.tag) || snapshot?.tag?.pvp)\n","    if(snapshot?.tag?.studioBoss){const me=activeTagCharacters(content,tagUI?.view||{},snapshot.tag)[0];return modDuelMusic(content,null,null,true,me)||'boss'}\n    if ((state.run?.encore_active && !snapshot?.tag) || snapshot?.tag?.pvp)\n")
        s=r(s,"const usable=run.challenge_level===-1?[]:run.curses?.includes('relic_seal')?unsealedArtifacts(run)","const usable=run.challenge_level===-1?[]:run.curses?.includes('relic_seal')||run.curses?.includes('emperor_seal')?unsealedArtifacts(run)")
        return r(s,"function relicNegated(id){if(screen!=='duel'||!state.run?.curses?.includes('relic_seal'))return false;","function relicNegated(id){if(screen!=='duel'||!state.run?.curses?.includes('relic_seal')&&!state.run?.curses?.includes('emperor_seal'))return false;")
    if name=='tag-ui.js':
        # Both seats lock in on a solo boss; nobody rerolls it.
        s=r(s,"taken=theirs===i,picked=mine===i","taken=theirs===i&&!this.content.characters[i]?.studio_solo_boss,picked=mine===i")
        return r(s,'${waiting || this.working || picked || taken || run.gold < bossCost ? "disabled" : ""}','${waiting || this.working || picked || taken || this.content.characters[i]?.studio_solo_boss || run.gold < bossCost ? "disabled" : ""}')
    if name=='tag-peer.js':
        return r(s,"if(packet.hub==='admin'){this.onAdmin?.(packet.action);return}","if(packet.hub==='boss'){this.onBoss?.(packet);return}if(packet.hub==='admin'){this.onAdmin?.(packet.action);return}")
    if name=='tag-session.js':
        s=r(s,"this.peer.onAdmin=action=>this.enqueue(()=>this.admin(action));","this.peer.onAdmin=action=>this.enqueue(()=>this.admin(action));this.peer.onBoss=m=>this.studioBoss(m);")
        s=r(s,"this.engine.startTag(config);this.noteDuelists();this.duelSeed=config.seed;","this.engine.startTag(config);this.noteDuelists();this.studioLiveBoss=!!config.studio_live_boss;this.duelSeed=config.seed;")
        s=r(s,"clearTimeout(this.aiTimer);if(this.seat!==0||","clearTimeout(this.aiTimer);if(this.studioBossHolds()){this.aiTicket=(this.aiTicket||0)+1;return}if(this.seat!==0||")
        return r(s," schedule(){\n",""" // Live boss (studio_boss_patch.py): the admin's game answers for the boss side while it is connected.
 studioBossHolds(){return this.seat===0&&!!this.studioLiveBoss&&!!this.studioBossOnline&&!!this.engine&&!this.engine.pvp&&!this.engine.finished}
 studioBoss(m){
  if(this.seat!==0||!m||typeof m!=='object')return;
  if(typeof m.online==='boolean'){this.studioBossOnline=m.online;this.enqueue(()=>this.schedule());return}
  const step=m.step;if(!step||typeof step!=='object'||!Number.isInteger(step.i))return;
  this.enqueue(async()=>{
   const e=this.engine;if(!e||!this.studioLiveBoss||e.pvp||e.finished||e.pending?.player!==1||step.i!==this.log.length)return;
   const before={turn:e.turn,phase:e.phase};let response;
   try{response=decode(structuredClone(step.response));e.respond(response)}catch(error){console.warn('Boss answer refused:',error.message);return}
   await this.commit({seat:null,response:encode(response)},before);
  });
 }
 schedule(){
""")
    if name=='spectate-ui.js':
        s=r(s,"import {TagDuel} from './tag-duel.js';","import {TagDuel,flipPerspective as studioFlip} from './tag-duel.js';")
        s=r(s,"this.hub=new HubSocket(this.endpoint.replace(/^http/,'ws')+path,['shadowrun','room.'+this.code,'watch.'+this.key],{","this.hub=new HubSocket(this.endpoint.replace(/^http/,'ws')+path,['shadowrun','room.'+this.code,'watch.'+this.key,...(this.studioBoss?['boss.'+this.studioBoss]:[])],{")
        # Game 0.2.74: present() builds the snapshot in one line from its own hands flag.
        s=r(s,'this.onDuel(engine.spectatorSnapshot({ hands }), cues),','this.onDuel(this.studioBoss ? this.studioBossSnapshot(engine) : engine.spectatorSnapshot({ hands }), this.studioBoss ? studioFlip(cues) : cues),')
        return r(s," connect(){\n",""" // Live boss (studio_boss_patch.py): this spectator holds the room's boss key, sees the duel from the boss side and
 // answers the boss side's prompts; the host takes an answer only for the open prompt at the end of its log.
 studioBossInit(key){
  this.studioBoss=key;const ui=this;
  this.session={connected:false,code:this.code,seat:-1,async request(action,value){if(action!=='duel-response')throw Error('You play the boss in this duel.');return ui.studioBossAnswer(value)},get duelReady(){return !!ui.engine&&ui.session.connected}};
 }
 studioBossSnapshot(e){const s=e.pvpSnapshot(1,e.pending?.player===1&&!e.finished);s.tag.studioBoss=true;return s}
 studioBossAnswer(value){
  const e=this.engine;if(!e||e.finished||e.pending?.player!==1||!value||typeof value!=='object')return {ok:true,stale:true};
  const response=JSON.parse(JSON.stringify(studioFlip(value.response),(_,v)=>typeof v==='bigint'?{__bigint:String(v)}:v));
  this.hub?.send(JSON.stringify({boss:{i:this.log.length,response}}));return {ok:true};
 }
 connect(){
""")
    if name=='tag-duel.js':
        # 2 v 1: a Tag duel's CPU team may have one duelist (EDOPro swaps only teams with a partner).
        return r(s,"(teamDecks) =>\n          teamDecks.length !== (this.pvp && !this.team ? 1 : 2) ||","(teamDecks, i) =>\n          teamDecks.length !== (this.pvp && !this.team ? 1 : i === 1 && mode === 'tag' && teamDecks.length === 1 ? 1 : 2) ||")
    return s
