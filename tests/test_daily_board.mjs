// Studio 0.7.4: the Daily leaderboard's client side (studio-online.js) and the main menu's info panel (studio-stats.js).
//   node tests/test_daily_board.mjs
import assert from 'node:assert/strict';
const mem=new Map();
globalThis.localStorage={getItem:k=>mem.has(k)?mem.get(k):null,setItem:(k,v)=>mem.set(k,String(v))};
const O=await import('../modloader/studio-online.js');
const S=await import('../modloader/studio-stats.js');
const today='2026-12-18',v=(x={})=>({kind:'daily',date:today,journey:false,...x});
// Which board a run belongs to.
assert.equal(O.dailyBoard({vagabund:v()}),'daily');
assert.equal(O.dailyBoard({vagabund:v({journey:true})}),'era');
assert.equal(O.dailyBoard({vagabund:v({tag:true,team:true,seat:0})}),'tag');
assert.equal(O.dailyBoard({vagabund:v({tag:true,team:true,seat:1})}),null,'only the host sends the Tag Daily');
assert.equal(O.dailyBoard({vagabund:v({tag:true,team:false,seat:0})}),null,'one Vagabund seat alone is no Tag Daily');
assert.equal(O.dailyBoard({vagabund:{kind:'random'}}),null);
assert.equal(O.dailyBoard({}),null);
// Duels won: every loop counts; done once completed.
assert.deepEqual(O.dailyResult({round:4,loop:0,stage:'shop'},()=>9),{wins:4,done:false});
assert.deepEqual(O.dailyResult({round:9,loop:0,stage:'complete'},()=>9),{wins:9,done:true});
assert.deepEqual(O.dailyResult({round:2,loop:1,stage:'shop'},()=>18),{wins:20,done:true});
// Sent once per better result; nothing without a username; the Tag Daily needs the room code.
const me={id:'a'.repeat(32),token:'b'.repeat(64),name:'Tester'},sent=[];
const send=async(path,body)=>{sent.push(body);return {status:200,data:{}}};
assert.equal(O.submitDaily({vagabund:v(),round:3},()=>9,{send,me:null}),null);
await O.submitDaily({vagabund:v(),round:3,stage:'shop'},()=>9,{send,me});
assert.equal(O.submitDaily({vagabund:v(),round:3,stage:'shop'},()=>9,{send,me}),null,'the same result twice');
assert.equal(O.submitDaily({vagabund:v(),round:1,stage:'gameover'},()=>9,{send,me}),null,'a worse result');
await O.submitDaily({vagabund:v(),round:5,stage:'gameover'},()=>9,{send,me});
assert.equal(O.submitDaily({vagabund:v({tag:true,team:true,seat:0}),round:2},()=>9,{send,me,code:null}),null);
await O.submitDaily({vagabund:v({tag:true,team:true,seat:0}),round:2},()=>9,{send,me,code:'ABCDE'});
assert.deepEqual(sent.map(b=>[b.board,b.wins,b.code]),[['daily',3,undefined],['daily',5,undefined],['tag',2,'ABCDE']]);
assert.deepEqual(sent[0].user,{id:me.id,token:me.token});
// The panel: lists, the own line, the streaks and the server status (also unreachable and maintenance).
const d={date:today,boards:{daily:[{names:['Sairox'],wins:9,done:true},{names:['<b>x</b>'],wins:1,done:false}],era:[],tag:[{names:['A','B'],wins:2,done:false}]},
 streaks:{solo:[{name:'Sairox',best:5,current:3}],tag:[]},status:{maintenance:{on:false},online:1,rooms:1},me:{name:'Sairox',visible:true,boards:{daily:{rank:1,wins:9,done:true}},streaks:{solo:{current:3,best:5}}}};
let html=S.panelMarkup(d,{tab:'daily'});
assert.match(html,/Sairox/);assert.match(html,/9 wins 👑/);assert.match(html,/You: #1/);assert.match(html,/class="me"/);assert.match(html,/Server: online · 1 player in rooms/);
assert.ok(!html.includes('<b>x</b>')&&html.includes('&lt;b&gt;x&lt;/b&gt;'),'names are shown as text');
assert.match(S.panelMarkup(d,{tab:'tag'}),/A &amp; B/);
assert.match(S.panelMarkup(d,{tab:'era'}),/No results yet today/);
html=S.panelMarkup(d,{tab:'streaks',view:'alltime'});assert.match(html,/5 days/);assert.match(html,/now 3/);assert.match(html,/Solo 3 \(best 5\)/);
html=S.panelMarkup({...d,ongoing:{solo:[{name:'Sairox',best:5,current:3}],tag:[]}},{tab:'streaks'});assert.match(html,/3 days/);assert.ok(!html.includes('5 days'),'ongoing shows the running streak');assert.match(html,/No streak yet/);
assert.match(html,/won Daily/);
assert.match(S.panelMarkup(null,{error:Error('x')}),/not reachable/);
assert.match(S.panelMarkup({...d,status:{maintenance:{on:true,message:'Update'}}}),/maintenance – Update/);
assert.match(S.panelMarkup(d,{now:Date.parse('2026-12-18T21:30:00Z')}),/new in 2h 30m/);
console.log('PASS: Daily leaderboard client and info panel');
