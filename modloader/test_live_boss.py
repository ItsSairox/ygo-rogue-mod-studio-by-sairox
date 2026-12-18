"""Live boss (studio_boss_patch.py, Studio 0.7.6): the host lets the admin's game answer for the boss side, and the
admin's game (a spectator with the boss key) sends its answers from the boss side's view.

  python modloader/test_live_boss.py [game root]     (default: the folder above modloader/, as in the game)

The patched modules run in node with a stand-in engine; the real duel engine is not needed.
"""
import shutil, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import launcher


def main():
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    web = root / 'android/web'
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / 'web'
        out.mkdir()
        for f in web.glob('*.js'):
            text = f.read_text(encoding='utf8')
            (out / f.name).write_text(launcher.transform(f.name, text) if f.name in launcher.TRANSFORMED else text, encoding='utf8')
        for f in Path(launcher.__file__).parent.glob('studio-*.js'):
            if not (out / f.name).exists():
                shutil.copy(f, out / f.name)
        for f in web.glob('*.json'):
            shutil.copy(f, out / f.name)
        if (web / 'vendor').is_dir():
            (out / 'vendor').symlink_to(web / 'vendor', target_is_directory=True)
        if not (out / 'system-strings.js').exists():
            (out / 'system-strings.js').write_text('export const systemStrings={};\n', encoding='utf8')
        (out / 'package.json').write_text('{"type":"module"}', encoding='utf8')
        (Path(td) / 'live_boss.mjs').write_text(TEST, encoding='utf8')
        subprocess.run(['node', 'live_boss.mjs'], cwd=td, check=True)


TEST = r"""
import assert from 'node:assert/strict';
const noop=()=>{};
const el=()=>({setAttribute:noop,append:noop,remove:noop,addEventListener:noop,removeEventListener:noop,querySelector:()=>null,querySelectorAll:()=>[],classList:{add:noop,remove:noop,toggle:noop},style:{},dataset:{}});
globalThis.document??={hidden:false,addEventListener:noop,removeEventListener:noop,getElementById:()=>null,createElement:el,querySelector:()=>null,querySelectorAll:()=>[],body:el(),documentElement:el()};
globalThis.location??={href:'http://localhost/',search:''};globalThis.window??={addEventListener:noop,removeEventListener:noop};
globalThis.localStorage??={getItem:()=>null,setItem:noop,removeItem:noop};
const {TagSession}=await import('./web/tag-session.js');
const {TagPeer}=await import('./web/tag-peer.js');
const {SpectateUI}=await import('./web/spectate-ui.js');
const {flipPerspective}=await import('./web/tag-duel.js');

// 1. The room hub's boss frames reach the host's session (and nothing else does).
const peer=Object.create(TagPeer.prototype);const heard=[];peer.onBoss=m=>heard.push(m);peer.onAdmin=()=>heard.push('admin');
peer.hubMessage(JSON.stringify({hub:'boss',online:true}));peer.hubMessage(JSON.stringify({hub:'boss',step:{i:3,response:{type:1}}}));
assert.deepEqual(heard,[{hub:'boss',online:true},{hub:'boss',step:{i:3,response:{type:1}}}]);

// 2. The host: while the admin's game is connected in a live boss duel the CPU waits; an answer counts only for the
// boss side's open prompt at the end of the log, and is logged like a CPU answer.
const answered=[],committed=[];
const engine={pvp:false,finished:null,pending:{player:1,type:16},turn:3,phase:4,respond:r=>answered.push(r),auto:()=>({type:'cpu'})};
const host=Object.assign(Object.create(TagSession.prototype),{seat:0,greeted:true,engine,log:[{},{},{}],queue:Promise.resolve(),presented:Promise.resolve(),onStatus:noop,studioLiveBoss:true});
host.commit=async(step)=>{committed.push(step);host.log.push(step)};
host.studioBoss({hub:'boss',online:true});await host.queue;
assert.equal(host.studioBossHolds(),true);host.schedule();assert.equal(host.aiTimer,undefined,'the CPU does not answer for a connected boss');
host.studioBoss({step:{i:2,response:{type:1,index:0}}});await host.queue;assert.equal(answered.length,0,'an old answer is ignored');
host.studioBoss({step:{i:3,response:{type:1,index:0,big:{__bigint:'5'}}}});await host.queue;
assert.deepEqual(answered,[{type:1,index:0,big:5n}],'the answer is played, BigInts restored');
assert.deepEqual(committed,[{seat:null,response:{type:1,index:0,big:{__bigint:'5'}}}],'and logged as the boss side\'s answer');
engine.pending={player:0,type:16};host.studioBoss({step:{i:4,response:{type:1}}});await host.queue;assert.equal(answered.length,1,'never for the players\' prompts');
const partner=Object.assign(Object.create(TagSession.prototype),{seat:1,engine,log:[],queue:Promise.resolve(),studioLiveBoss:true});
partner.studioBoss({step:{i:0,response:{}}});await partner.queue;assert.equal(answered.length,1,'only the host takes answers');
// Without the admin's game, or in an ordinary boss duel, the CPU plays.
engine.pending={player:1,type:16};host.studioBoss({online:false});await host.queue;
assert.notEqual(host.aiTimer,undefined,'the CPU takes over when the boss leaves');clearTimeout(host.aiTimer);
host.studioBossOnline=true;host.studioLiveBoss=false;assert.equal(host.studioBossHolds(),false);
host.studioBoss({step:{i:host.log.length,response:{type:1}}});await host.queue;assert.equal(answered.length,1,'not a live boss duel: no answers from outside');

// 3. The admin's game: it connects with the boss key, sees the boss side, and sends its answer turned to the engine's side.
const ui=new SpectateUI({root:{innerHTML:'',querySelector:()=>null},content:{cards:[],tokenCards:[],characters:{}},backend:async()=>({}),kind:'tag',code:'ABCDE',endpoint:'https://rooms.example',ticket:{watch:'a'.repeat(64)},onView:noop,onDuel:noop});
const key='b'.repeat(32);ui.studioBossInit(key);
const sent=[];ui.hub={send:t=>sent.push(t),stop:noop};ui.log=[{},{}];
assert.equal(ui.session.duelReady,false);
ui.engine={finished:null,pending:{player:1},pvpSnapshot:(seat,can)=>({tag:{},seat,can})};ui.session.connected=true;assert.equal(ui.session.duelReady,true);
assert.deepEqual(ui.studioBossSnapshot(ui.engine),{tag:{studioBoss:true},seat:1,can:true},'the boss side\'s view, with its prompt');
const mine={type:7,player:0,cards:[{controller:0,location:4,sequence:1}],big:5n};
assert.deepEqual(await ui.session.request('duel-response',{number:9,response:mine}),{ok:true});
const frame=JSON.parse(sent[0]);assert.equal(frame.boss.i,2,'for the end of its log');
assert.deepEqual(frame.boss.response,JSON.parse(JSON.stringify(flipPerspective(mine),(_,v)=>typeof v==='bigint'?{__bigint:String(v)}:v)));
assert.equal(frame.boss.response.player,1,'turned to the engine\'s side');
await assert.rejects(ui.session.request('emote','x'),/boss/);
ui.engine.pending={player:0};assert.deepEqual(await ui.session.request('duel-response',{response:mine}),{ok:true,stale:true});assert.equal(sent.length,1);
console.log('PASS live boss: host takes the admin\'s answers only for the boss side, the CPU covers when they are away, the boss client answers from its side');
"""

if __name__ == '__main__':
    main()
