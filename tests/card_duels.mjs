// Plays the Mod Maker's own Synchro and Xyz Monsters (modloader/studio_cards.py) in the real duel engine, headless. Run by
// check_mod_campaign.py --card-duels with the mod tests/fixtures + modloader/maker/test_maker.py --export wrote:
//   node card_duels.mjs <merged content.json> <engine-data.json> <scripts.json> <block cards json>
//   Synchro: Test Tuner (Level 3 Tuner) + Test Sprite (Level 4) on the field -> Synchro Summon Test Synchro (Level 7);
//            "If this card is Synchro Summoned: You can draw 1 card." draws.
//   Xyz:     2 Test Sprites (Level 4) -> Xyz Summon Test Xyz (Rank 4); its effect detaches 1 material to destroy the
//            opponent's monster.
import fs from 'node:fs';
import {MobileDuel,M,R,I,L} from './duel.js';
import {testDuelSetup} from './mod-test-duel.js';
const [contentPath,enginePath,scriptsPath,blockPath]=process.argv.slice(2);
const read=f=>JSON.parse(fs.readFileSync(f,'utf8'));
const content=read(contentPath),cards=[...content.cards,...(content.tokenCards||[])];
const scripts=read(scriptsPath),blocks=read(blockPath);
for(const [id,{script}] of Object.entries(blocks))scripts[`c${id}.lua`]=script;
const resources=[read(enginePath),scripts];
const id=name=>Number(cards.find(c=>c.name===name)?.id)||0;
const TUNER=id('Test Tuner'),SPRITE=id('Test Sprite'),SYNCHRO=id('Test Synchro'),XYZ=id('Test Xyz'),FOE=42941100; // Ojama Yellow
const fail=[];
for(const [name,code] of [['Test Tuner',TUNER],['Test Sprite',SPRITE],['Test Synchro',SYNCHRO],['Test Xyz',XYZ]]){
 if(!code)fail.push(`${name} is not in the merged cards`);
 else if(code!==TUNER&&!blocks[String(code)])fail.push(`${name} has no script from its blocks`);
}
async function duel(scenario,act){
 const s=testDuelSetup(scenario,cards,7),e=await new MobileDuel(cards).init(resources);
 try{
  let st=e.start(s.you.deck.main,s.opponent.deck.main,8000,8000,0,7,s.you.deck.extra,s.opponent.deck.extra,s.lua,0);e.replayRecord=null;
  const idle=()=>{for(let i=0;i<300&&!st.finished&&e.pending&&!(e.pending.type===M.SELECT_IDLECMD&&e.pending.player===0);i++)st=e.respond(e.auto())};
  const zone=(p,l)=>(e.query(p,l)||[]).filter(Boolean).map(c=>c.code);
  idle();
  const before={hand:zone(0,L.HAND).length};
  for(const step of act){if(!e.pending||e.pending.type!==M.SELECT_IDLECMD)break;const r=step(e);if(!r)break;st=e.respond(r);idle();}
  const errors=e.errors.map(String).filter(x=>!/^\d+$/.test(x));
  return {errors,before,mz:zone(0,L.MZONE),hand:zone(0,L.HAND).length,foe:zone(1,L.MZONE),foeGy:zone(1,L.GRAVE)};
 }finally{try{e.destroy()}catch{}}
}
const special=code=>e=>{const i=(e.pending.special_summons||[]).findIndex(c=>c.code===code);if(i<0){fail.push(`${code} cannot be Special Summoned from the Extra Deck`);return null}return {type:R.SELECT_IDLECMD,action:I.SELECT_SPECIAL_SUMMON,index:i}};
const activate=code=>e=>{const i=(e.pending.activates||[]).findIndex(c=>c.code===code);if(i<0){fail.push(`the effect of ${code} cannot be activated`);return null}return {type:R.SELECT_IDLECMD,action:I.SELECT_ACTIVATE,index:i}};
if(!fail.length){
 const r=await duel({you:{monsters:[TUNER,SPRITE],hand:[SYNCHRO]},opponent:{}},[special(SYNCHRO)]);
 console.log('Synchro:',JSON.stringify(r));
 if(r.errors.length)fail.push('Synchro: script errors '+r.errors.join(' | '));
 if(!r.mz.includes(SYNCHRO))fail.push('Synchro: Test Synchro is not on the field');
 if(r.mz.includes(TUNER)||r.mz.includes(SPRITE))fail.push('Synchro: the materials are still on the field');
 if(r.hand!==r.before.hand+1)fail.push(`Synchro: hand ${r.before.hand} -> ${r.hand} (its Synchro Summoned effect should draw 1)`);
 const x=await duel({you:{monsters:[SPRITE,SPRITE],hand:[XYZ]},opponent:{monsters:[FOE]}},[special(XYZ),activate(XYZ)]);
 console.log('Xyz:',JSON.stringify(x));
 if(x.errors.length)fail.push('Xyz: script errors '+x.errors.join(' | '));
 if(!x.mz.includes(XYZ))fail.push('Xyz: Test Xyz is not on the field');
 if(x.mz.includes(SPRITE))fail.push('Xyz: the materials are still on the field');
 if(x.foe.includes(FOE)||!x.foeGy.includes(FOE))fail.push('Xyz: detaching did not destroy the opponent monster');
}
console.log(JSON.stringify({failures:fail}));
