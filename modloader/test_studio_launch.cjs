// Exercise the exact startup guard with controlled browser API fixtures.
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const src=fs.readFileSync(__dirname+'/studio-start.js','utf8');
const version=src.match(/const version='([^']+)'/)[1],origin='http://127.0.0.1:4187',game='/studio-game-'+version+'.html';
async function scenario({entry=false,controller=false,retry=false,stale=false,oldServer=false,wrongLaunch=false}={}){
 const status={textContent:''},report={textContent:''},button={disabled:true,addEventListener:(name,fn)=>button.click=fn},root={dataset:{}},appended=[],nav=[];let unregistered=0,unrelated=0;
 const sw={controller:controller?{}:null,getRegistrations:async()=>[{scope:origin+'/',unregister:async()=>{unregistered++;return true}},{scope:origin+'/other/',unregister:async()=>{unrelated++;return true}}]};
 const document={currentScript:{dataset:entry?{entry:'mobile.js?v=studio-'+version}:{}},getElementById:id=>id==='studio-launch-report'?(entry?null:report):id==='studio-launch'?(entry?null:button):id==='loading-status'?status:null,documentElement:root,createElement:tag=>({tag,style:{},append(){}}),body:{append:el=>appended.push(el)},querySelector:()=>({append(){}})};
 const data={['/mobile.js?v=studio-'+version]:'Foil check · Studio '+version,['/mobile.css?v=studio-'+version]:'.studio-foil-layer{','/studio-foils.js':'export function foilLayer','/reward-slots.js':'studio_finishes','/campaign-files.json':'studio_foils.py'};
 const fetch=async path=>({ok:true,headers:{get:()=>((stale&&path.includes('mobile.css'))||(oldServer&&path.includes('status')))?'old':version},json:async()=>({studio:version,foil_protocol:2,game_root:'fixture',launch_id:'fixture-id'}),text:async()=>data[path]||''});
 vm.runInNewContext(src,{document,navigator:{serviceWorker:sw},location:{origin,search:retry?'?studio-retry=1':wrongLaunch?'?launch=wrong-id':'',replace:u=>nav.push(u)},fetch,URLSearchParams,Error});
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(unrelated,0);
 return {status,report,button,root,appended,nav,unregistered};
}
(async()=>{
 let x=await scenario();assert.equal(x.button.disabled,false);assert.equal(x.unregistered,1);x.button.click();assert.deepEqual(x.nav,[game]);
 x=await scenario({entry:true});assert.equal(x.root.dataset.studioVerified,version);assert.equal(x.appended.filter(e=>e.tag==='script').length,1);assert.equal(x.appended[0].id,'studio-verified-badge');
 x=await scenario({entry:true,stale:true});assert.match(x.status.textContent,/Launch blocked: Stale or unavailable resource/);assert.equal(x.appended.length,0);
 x=await scenario({entry:true,controller:true});assert.deepEqual(x.nav,[game+'?studio-retry=1']);assert.equal(x.appended.length,0);
 x=await scenario({entry:true,controller:true,retry:true});assert.match(x.status.textContent,/old offline worker still controls/);assert.equal(x.appended.length,0);
 x=await scenario({oldServer:true});assert.equal(x.button.disabled,true);assert.match(x.report.textContent,/Wrong server version/);
 x=await scenario({wrongLaunch:true});assert.equal(x.button.disabled,true);assert.match(x.report.textContent,/Different launcher process/);
 console.log('PASS guard logic: verified launch, stale response, old server, worker detach and retry, scope restriction (mock browser API)');
})().catch(err=>{console.error(err);process.exitCode=1});
