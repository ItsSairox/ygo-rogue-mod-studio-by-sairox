// Every Tuner and Synchro Monster the mods add, in the real duel engine, headless (Andi 2026-12-16: "Synchros
// funktionieren nicht oder zumindest sind nicht alle Tuner wirklich Tuner"). Run by check_mod_campaign.py --tuner-duels:
//   node tuner_duels.mjs <merged content.json> <engine-data.json> <scripts.json>
// 1. Every mod monster whose duel data has the Tuner bit, with a Normal Monster beside it, Synchro Summons a Synchro Monster of the matching Level that takes
//    "1 Tuner + 1+ non-Tuner monsters" (Stardust Dragon, Junk Warrior's kin...): the Extra Deck offers it, and after
//    the summon it is on the field and both materials are gone.
// 2. Every mod Synchro Monster has a script with a Synchro procedure.
// A Tuner whose own script limits what it may be Synchro Material for (Debris Dragon: Dragons only, Mono Synchron:
// Warrior/Machine, Majestic Dragon: Majestic only, ...) is not offered for the plain Synchro; that is the card's text,
// so it is listed under "restricted", not as a failure (Andi 2026-12-19: 26 such 5D's/ZEXAL Tuners failed the check).
// Prints the result as JSON on the last line: {tuners, synchros, summoned, restricted, failures}.
import fs from 'node:fs';
import {MobileDuel,M,R,I,L} from './duel.js';
import {testDuelSetup} from './mod-test-duel.js';
const [contentPath,enginePath,scriptsPath]=process.argv.slice(2);
const read=f=>JSON.parse(fs.readFileSync(f,'utf8'));
const content=read(contentPath),engine=read(enginePath),scripts=read(scriptsPath);
const cards=[...content.cards,...(content.tokenCards||[])],byId=new Map(cards.map(c=>[Number(c.id),c]));
const type=id=>Number(engine[id]?.type)||0,level=id=>(Number(engine[id]?.level)||0)&0xff;
const mod=cards.filter(c=>c.mod_card).map(c=>Number(c.id));
const tuners=mod.filter(id=>type(id)&1&&type(id)&0x1000&&!(type(id)&0x2000));
const synchros=mod.filter(id=>type(id)&0x2000);
const failures=[],restricted=[],name=id=>byId.get(id)?.name||id;
const GENERIC=/Synchro\.AddProcedure\(c,nil,1,1,Synchro\.NonTuner\(nil\),1,99\)/;
for(const id of synchros){const s=scripts[`c${id}.lua`];if(!s)failures.push(`${name(id)} (${id}) has no script`);else if(!/Synchro\.Add(Majestic)?Procedure/.test(s))failures.push(`${name(id)} (${id}) has no Synchro procedure in its script`)}
// A plain Synchro Monster per Level, and a Normal Monster per Level for the non-Tuner.
const generic={};for(const id of synchros)if(GENERIC.test(scripts[`c${id}.lua`]||''))(generic[level(id)]??=[]).push(id);
for(const c of cards){const id=Number(c.id);if(!(type(id)&0x2000)||generic[level(id)]?.length)continue;if(GENERIC.test(scripts[`c${id}.lua`]||''))(generic[level(id)]??=[]).push(id)}
const normals={};for(const c of cards){const id=Number(c.id);if(type(id)===0x11&&!normals[level(id)])normals[level(id)]=id}

async function duel(monsters,syn){
 const s=testDuelSetup({you:{monsters,hand:syn?[syn]:[]},opponent:{}},cards,7),e=await new MobileDuel(cards).init([engine,scripts]);
 try{
  let st=e.start(s.you.deck.main,s.opponent.deck.main,8000,8000,0,7,s.you.deck.extra,s.opponent.deck.extra,s.lua,0);e.replayRecord=null;
  const idle=()=>{for(let i=0;i<300&&!st.finished&&e.pending&&!(e.pending.type===M.SELECT_IDLECMD&&e.pending.player===0);i++)st=e.respond(e.auto())};
  idle();
  const zone=l=>(e.query(0,l)||[]).filter(Boolean).map(c=>c.code);
  const offered=(e.pending?.special_summons||[]).map(c=>c.code);
  let summoned=false;
  if(syn&&e.pending?.type===M.SELECT_IDLECMD){const i=(e.pending.special_summons||[]).findIndex(c=>c.code===syn);
   if(i>=0){st=e.respond({type:R.SELECT_IDLECMD,action:I.SELECT_SPECIAL_SUMMON,index:i});idle();const mz=zone(L.MZONE);summoned=mz.includes(syn)&&!monsters.some(m=>mz.includes(m))}}
  return {offered,summoned,errors:e.errors.map(String).filter(x=>!/^\d+$/.test(x))};
 }finally{try{e.destroy()}catch{}}
}
const RESTRICTS=/EFFECT_CANNOT_BE_SYNCHRO_MATERIAL|EFFECT_SYNCHRO_MAT_RESTRICTION|EFFECT_SYNCHRO_MATERIAL_CUSTOM|EFFECT_SYNCHRO_LEVEL|EFFECT_HAND_SYNCHRO/;
let summoned=0;
for(const t of tuners){
 const lv=level(t);let plan=null;
 for(let n=1;n<=12-lv&&!plan;n++)if(normals[n]&&generic[lv+n]?.length)plan=[normals[n],generic[lv+n][0]];
 if(!plan){failures.push(`${name(t)} (${t}): no plain Synchro Monster of a fitting Level to test with`);continue}
 const [other,syn]=plan;
 const r=await duel([t,other],syn);
 if(r.errors.length)failures.push(`${name(t)} (${t}): script errors ${r.errors.slice(0,3).join(' | ')}`);
 if(!r.offered.includes(syn)&&RESTRICTS.test(scripts[`c${t}.lua`]||''))restricted.push(`${name(t)} (${t})`);
 else if(!r.offered.includes(syn))failures.push(`${name(t)} (${t}, Level ${lv}) + ${name(other)}: ${name(syn)} is not offered for a Synchro Summon`);
 else if(!r.summoned)failures.push(`${name(t)} (${t}) + ${name(other)}: the Synchro Summon of ${name(syn)} did not happen`);
 else summoned++;
}
console.log(JSON.stringify({tuners:tuners.length,synchros:synchros.length,summoned,restricted,failures}));
