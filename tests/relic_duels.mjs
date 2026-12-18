// Plays the GX mod's relics in the real duel engine, headless (tools/relic_card_blocks.mjs does the same for the game's
// relic blocks). Run by check_mod_campaign.py --relic-duels from a folder with the game's web modules (Studio patches
// applied): node relic_duels.mjs <merged content.json> <engine-data.json> <scripts.json> <relic lua json>
//   Ojama Clan: Normal Summon Ojama Yellow; Ojama Clan Special Summons an Ojama from the Deck, and Ojama Gang's part
//               gives each 1,000 ATK per face-up Ojama (2 Ojamas: 2,000 ATK each).
//   Gemstone Gleam: Ruby Carbuncle (300 ATK) with 2 Crystal Beasts placed in the Spell & Trap Zone: 700 ATK.
// Era Relics' Synchro and Xyz relics (Andi, 2026-12-18), each in its own duel with the cards it needs (from the engine's
// card data, so the test runs without the 5D's and ZEXAL mods):
//   Level Modulator: a Level 4 monster becomes Level 6.        Tuning Fork: a Level 4 may be the Tuner; Stardust Dragon
//   Synchro Resonance: Stardust Dragon from a Level 5 on the   is Synchro Summoned with it and another Level 4.
//     field and Junk Synchron in the GY, both banished.        Level Resonance: Level 4 and Level 3 end up the same.
//   Overlay Network: both become Level 7.                      Overlay Anchor: in the next own Standby Phase a monster
//                                                              from the GY goes under Utopia (it leaves the GY).
import fs from 'node:fs';
import {MobileDuel,M,R,I,L} from './duel.js';
import {OcgQueryFlags as Q} from './vendor/package/dist/index.js';
import {testDuelSetup} from './mod-test-duel.js';
const [contentPath,enginePath,scriptsPath,luaPath]=process.argv.slice(2);
const read=f=>JSON.parse(fs.readFileSync(f,'utf8'));
const content=read(contentPath),cards=[...content.cards,...(content.tokenCards||[])];
const resources=[read(enginePath),read(scriptsPath)],relicLua=read(luaPath);
// Cards of later eras the game's own pool lacks: the test setup only places cards it knows.
const STARDUST=44508094,JUNK_SYNCHRON=63977008,UTOPIA=84013237;
{const known=new Set(cards.map(c=>Number(c.id)));for(const id of [STARDUST,JUNK_SYNCHRON,UTOPIA]){const d=resources[0][id];if(d&&!known.has(id))cards.push({id,name:String(id),data:{...d,race:Number(d.race)}})}}
const normal=lv=>Number(cards.find(c=>Number(c.data?.type)===0x11&&(Number(c.data?.level)&0xff)===lv)?.id);
const OJAMA_YELLOW=42941100,OJAMA_GREEN=12482652,OJAMA_BLACK=79335209,RUBY=32710364,TOPAZ=95600067,AMETHYST=32933942;
const place=`do local done=false local e=Effect.GlobalEffect() e:SetType(EFFECT_TYPE_FIELD+EFFECT_TYPE_CONTINUOUS) e:SetCode(EVENT_ADJUST)
e:SetCondition(function() return not done and Duel.GetTurnCount()>=3 and Duel.GetCurrentPhase()==PHASE_MAIN1 end)
e:SetOperation(function() done=true local g=Duel.GetMatchingGroup(function(c) return c:IsSetCard(0x1034) and c:IsMonster() end,0,LOCATION_DECK,0,nil)
local tc=g:GetFirst() while tc do if Duel.MoveToField(tc,0,0,LOCATION_SZONE,POS_FACEUP,true) then local e1=Effect.CreateEffect(tc) e1:SetCode(EFFECT_CHANGE_TYPE)
e1:SetType(EFFECT_TYPE_SINGLE) e1:SetProperty(EFFECT_FLAG_CANNOT_DISABLE) e1:SetReset(RESET_EVENT+RESETS_STANDARD-RESET_TURN_SET) e1:SetValue(TYPE_SPELL+TYPE_CONTINUOUS) tc:RegisterEffect(e1) end tc=g:GetNext() end end)
Duel.RegisterEffect(e,0) end`;
async function duel(scenario,lua,act,after){
 const s=testDuelSetup(scenario,cards,7),e=await new MobileDuel(cards).init(resources);
 try{
  let st=e.start(s.you.deck.main,s.opponent.deck.main,8000,8000,0,7,s.you.deck.extra,s.opponent.deck.extra,lua+'\n'+s.lua,0);e.replayRecord=null;
  const idle=()=>{for(let i=0;i<300&&!st.finished&&e.pending&&!(e.pending.type===M.SELECT_IDLECMD&&e.pending.player===0);i++)st=e.respond(e.auto())};
  idle();
  if(act)st=act(e)||st;
  idle();
  const errors=e.errors.map(String).filter(x=>!/^\d+$/.test(x));
  const mz=(e.query(0,L.MZONE)||[]).filter(Boolean).map(c=>({code:c.code,atk:c.attack,level:c.level}));
  const zone=l=>(e.query(0,l)||[]).filter(Boolean).map(c=>c.code);
  return {errors,mz,gy:zone(L.GRAVE),banished:zone(L.REMOVED),idle:e.pending?.type===M.SELECT_IDLECMD,...(after?after(e):{})};
 }finally{try{e.destroy()}catch{}}
}
const fail=[];
// Ojama Clan
{
 const r=await duel({you:{hand:[OJAMA_YELLOW],deck:[OJAMA_GREEN,OJAMA_BLACK]},opponent:{}},relicLua.gx_ojama_clan,e=>{
  const i=(e.pending.summons||[]).findIndex(c=>c.code===OJAMA_YELLOW);
  if(i<0){fail.push('Ojama Clan: Ojama Yellow cannot be Normal Summoned');return}
  return e.respond({type:R.SELECT_IDLECMD,action:I.SELECT_SUMMON,index:i});
 });
 const ojamas=r.mz.filter(c=>[OJAMA_YELLOW,OJAMA_GREEN,OJAMA_BLACK].includes(c.code));
 console.log('Ojama Clan:',JSON.stringify(r));
 if(r.errors.length)fail.push('Ojama Clan: script errors '+r.errors.join(' | '));
 if(ojamas.length!==2)fail.push(`Ojama Clan: ${ojamas.length} Ojamas on the field after the Normal Summon (expected 2)`);
 else if(ojamas.some(c=>c.atk!==2000))fail.push('Ojama Clan: Ojama ATK '+ojamas.map(c=>c.atk)+' (expected 2000 each)');
}
// Gemstone Gleam
{
 const r=await duel({you:{monsters:[RUBY],deck:[TOPAZ,AMETHYST]},opponent:{}},relicLua.gx_gemstone_gleam+'\n'+place,null);
 const ruby=r.mz.find(c=>c.code===RUBY);
 console.log('Gemstone Gleam:',JSON.stringify(r));
 if(r.errors.length)fail.push('Gemstone Gleam: script errors '+r.errors.join(' | '));
 if(!ruby||ruby.atk!==700)fail.push(`Gemstone Gleam: Ruby Carbuncle has ${ruby?.atk} ATK with 2 Crystal Beasts in the Spell & Trap Zone (expected 700)`);
}
// Era Relics: Synchro and Xyz relics. step(e) answers prompts until `stop` holds; activate(e, code) uses the relic's
// action on the monster `code` (its Ignition Effect in the idle menu).
const step=(e,stop)=>{let st=null;for(let i=0;i<400&&e.pending&&!stop(e.pending);i++)st=e.respond(e.auto());return st};
const activate=(e,code)=>{const i=(e.pending?.activates||[]).findIndex(c=>c.code===code&&c.location===L.MZONE);if(i<0)return false;e.respond({type:R.SELECT_IDLECMD,action:I.SELECT_ACTIVATE,index:i});return true};
const announce=(e,value)=>{step(e,p=>p.type===M.ANNOUNCE_NUMBER&&p.player===0||p.type===M.SELECT_IDLECMD&&p.player===0);if(e.pending?.type!==M.ANNOUNCE_NUMBER)return false;e.respond({type:R.ANNOUNCE_NUMBER,value:e.pending.options.map(Number).indexOf(value)});return true};
const special=(e,code)=>{const i=(e.pending?.special_summons||[]).findIndex(c=>c.code===code);if(i<0)return false;e.respond({type:R.SELECT_IDLECMD,action:I.SELECT_SPECIAL_SUMMON,index:i});return true};
const check=(name,r,ok,why)=>{console.log(name+':',JSON.stringify(r));if(r.errors.length)fail.push(`${name}: script errors ${r.errors.join(' | ')}`);if(!ok)fail.push(`${name}: ${why}`)};
const N4=normal(4),N3=normal(3),N5=normal(5);
if(relicLua.fiveds_level_modulator){
 let used=false;
 const r=await duel({you:{monsters:[N4]},opponent:{}},relicLua.fiveds_level_modulator,e=>{if(activate(e,N4))used=announce(e,6)});
 check('Level Modulator',r,used&&r.mz.find(c=>c.code===N4)?.level===6,`the Level 4 monster is Level ${r.mz.find(c=>c.code===N4)?.level} (expected 6; action used: ${used})`);
}
if(relicLua.fiveds_tuning_fork){
 let before=null,summoned=false;
 const r=await duel({you:{monsters:[N4,normal(4)],deck:[STARDUST]},opponent:{}},relicLua.fiveds_tuning_fork,e=>{
  before=(e.pending?.special_summons||[]).some(c=>c.code===STARDUST);
  if(!activate(e,N4))return;step(e,p=>p.type===M.SELECT_IDLECMD&&p.player===0);summoned=special(e,STARDUST)});
 check('Tuning Fork',r,!before&&summoned&&r.mz.some(c=>c.code===STARDUST),`Stardust Dragon offered before: ${before}, Synchro Summoned with the new Tuner: ${summoned&&r.mz.some(c=>c.code===STARDUST)}`);
}
// Optional Tuner: the same monster can also be the non-Tuner, beside a real Tuner (Junk Synchron 3 + Level 5 = 8).
if(relicLua.fiveds_tuning_fork){
 let summoned=false;
 const r=await duel({you:{monsters:[N5,JUNK_SYNCHRON],deck:[STARDUST]},opponent:{}},relicLua.fiveds_tuning_fork,e=>{
  if(!activate(e,N5))return;step(e,p=>p.type===M.SELECT_IDLECMD&&p.player===0);summoned=special(e,STARDUST)});
 check('Tuning Fork (as non-Tuner)',r,summoned&&r.mz.some(c=>c.code===STARDUST),`Stardust Dragon with Junk Synchron and the relic's monster as non-Tuner: ${summoned&&r.mz.some(c=>c.code===STARDUST)}`);
}
if(relicLua.fiveds_synchro_resonance){
 let summoned=false;
 const r=await duel({you:{monsters:[N5],gy:[JUNK_SYNCHRON],deck:[STARDUST]},opponent:{}},relicLua.fiveds_synchro_resonance,e=>{summoned=special(e,STARDUST)});
 check('Synchro Resonance',r,summoned&&r.mz.some(c=>c.code===STARDUST)&&r.banished.includes(JUNK_SYNCHRON)&&r.banished.includes(N5),
  `Stardust Dragon from a Level 5 on the field and Junk Synchron in the GY: offered ${summoned}, on the field ${r.mz.some(c=>c.code===STARDUST)}, banished ${r.banished}`);
}
if(relicLua.zexal_level_resonance){
 let used=false;
 const r=await duel({you:{monsters:[N4,N3]},opponent:{}},relicLua.zexal_level_resonance,e=>{used=activate(e,N4)});
 const lv=r.mz.map(c=>c.level);
 check('Level Resonance',r,used&&lv.length===2&&lv[0]===lv[1],`Levels after the action: ${lv} (expected the same; action used: ${used})`);
}
if(relicLua.zexal_overlay_network){
 let used=false;
 const r=await duel({you:{monsters:[N4,N3]},opponent:{}},relicLua.zexal_overlay_network,e=>{if(activate(e,N4))used=announce(e,7)});
 const lv=r.mz.map(c=>c.level);
 check('Overlay Network',r,used&&lv.length===2&&lv.every(l=>l===7),`Levels after the action: ${lv} (expected 7 and 7; action used: ${used})`);
}
// The test duel opens on turn 3, after its Standby Phase (the GY is filled at start-up): the relic asks there and the
// test answers yes, like any prompt. Utopia then holds the monster as material.
for(const key of ['zexal_overlay_anchor','zexal_overlay_network'])if(relicLua[key]){
 const r=await duel({you:{monsters:[UTOPIA],gy:[N4]},opponent:{}},relicLua[key],null,e=>({materials:(e.core.duelQueryLocation(e.h,{controller:0,location:L.MZONE,flags:Q.CODE|Q.OVERLAY_CARD})||[]).filter(Boolean).map(c=>(c.overlay_cards||c.overlayCards||[]).length)}));
 check(key==='zexal_overlay_anchor'?'Overlay Anchor':'Overlay Network (attach)',r,!r.gy.includes(N4)&&r.materials?.[0]===1,`Utopia's materials: ${r.materials}, GY afterwards: ${r.gy}`);
}
console.log(JSON.stringify({failures:fail}));
