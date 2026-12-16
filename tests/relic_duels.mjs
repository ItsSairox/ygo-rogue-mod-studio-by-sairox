// Plays the GX mod's relics in the real duel engine, headless (tools/relic_card_blocks.mjs does the same for the game's
// relic blocks). Run by check_mod_campaign.py --relic-duels from a folder with the game's web modules (Studio patches
// applied): node relic_duels.mjs <merged content.json> <engine-data.json> <scripts.json> <relic lua json>
//   Ojama Clan: Normal Summon Ojama Yellow; Ojama Clan Special Summons an Ojama from the Deck, and Ojama Gang's part
//               gives each 1,000 ATK per face-up Ojama (2 Ojamas: 2,000 ATK each).
//   Gemstone Gleam: Ruby Carbuncle (300 ATK) with 2 Crystal Beasts placed in the Spell & Trap Zone: 700 ATK.
import fs from 'node:fs';
import {MobileDuel,M,R,I,L} from './duel.js';
import {testDuelSetup} from './mod-test-duel.js';
const [contentPath,enginePath,scriptsPath,luaPath]=process.argv.slice(2);
const read=f=>JSON.parse(fs.readFileSync(f,'utf8'));
const content=read(contentPath),cards=[...content.cards,...(content.tokenCards||[])];
const resources=[read(enginePath),read(scriptsPath)],relicLua=read(luaPath);
const OJAMA_YELLOW=42941100,OJAMA_GREEN=12482652,OJAMA_BLACK=79335209,RUBY=32710364,TOPAZ=95600067,AMETHYST=32933942;
const place=`do local done=false local e=Effect.GlobalEffect() e:SetType(EFFECT_TYPE_FIELD+EFFECT_TYPE_CONTINUOUS) e:SetCode(EVENT_ADJUST)
e:SetCondition(function() return not done and Duel.GetTurnCount()>=3 and Duel.GetCurrentPhase()==PHASE_MAIN1 end)
e:SetOperation(function() done=true local g=Duel.GetMatchingGroup(function(c) return c:IsSetCard(0x1034) and c:IsMonster() end,0,LOCATION_DECK,0,nil)
local tc=g:GetFirst() while tc do if Duel.MoveToField(tc,0,0,LOCATION_SZONE,POS_FACEUP,true) then local e1=Effect.CreateEffect(tc) e1:SetCode(EFFECT_CHANGE_TYPE)
e1:SetType(EFFECT_TYPE_SINGLE) e1:SetProperty(EFFECT_FLAG_CANNOT_DISABLE) e1:SetReset(RESET_EVENT+RESETS_STANDARD-RESET_TURN_SET) e1:SetValue(TYPE_SPELL+TYPE_CONTINUOUS) tc:RegisterEffect(e1) end tc=g:GetNext() end end)
Duel.RegisterEffect(e,0) end`;
async function duel(scenario,lua,act){
 const s=testDuelSetup(scenario,cards,7),e=await new MobileDuel(cards).init(resources);
 try{
  let st=e.start(s.you.deck.main,s.opponent.deck.main,8000,8000,0,7,s.you.deck.extra,s.opponent.deck.extra,lua+'\n'+s.lua,0);e.replayRecord=null;
  const idle=()=>{for(let i=0;i<300&&!st.finished&&e.pending&&!(e.pending.type===M.SELECT_IDLECMD&&e.pending.player===0);i++)st=e.respond(e.auto())};
  idle();
  if(act)st=act(e)||st;
  idle();
  const errors=e.errors.map(String).filter(x=>!/^\d+$/.test(x));
  const mz=(e.query(0,L.MZONE)||[]).filter(Boolean).map(c=>({code:c.code,atk:c.attack}));
  return {errors,mz,idle:e.pending?.type===M.SELECT_IDLECMD};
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
console.log(JSON.stringify({failures:fail}));
