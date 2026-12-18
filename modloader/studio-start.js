/* Standalone guard: runs before the game module or its imports. No save/cache deletion. */
(()=>{
 'use strict';
 const version='0.7.3',entry=document.currentScript?.dataset.entry;
 const startPath='/studio-start.html',gamePath='/studio-game-'+version+'.html';
 const report=document.getElementById('studio-launch-report'),button=document.getElementById('studio-launch');
 const lines=['Studio '+version,'Origin: '+location.origin];
 // The launcher's server stops when the game window closes (launcher.py WindowWatch): an open stream while the page lives.
 // A page frozen to save memory says so first, so its discard does not stop the server.
 try{const page=Array.from(crypto.getRandomValues(new Uint8Array(8)),b=>b.toString(16).padStart(2,'0')).join(''),state=s=>navigator.sendBeacon('/__ygomod/frozen?page='+page+'&state='+s);new EventSource('/__ygomod/alive?page='+page);document.addEventListener('freeze',()=>state(1));document.addEventListener('resume',()=>state(0));}catch{}
 const show=(msg)=>{lines.push(msg);if(report)report.textContent=lines.join('\n');else{const el=document.getElementById('loading-status');if(el)el.textContent=msg;}};
 const fail=(err)=>{show('Launch blocked: '+(err?.message||err));if(!report){const p=document.createElement('p');p.textContent='Return to the verified launcher: ';const a=document.createElement('a');a.href=startPath;a.textContent='Open Mod Studio launch check';p.append(a);document.querySelector('.loading')?.append(p);}};
 async function status(){const r=await fetch('/studio-status.json',{cache:'no-store'});if(!r.ok||r.headers.get('X-YGO-Studio')!==version)throw Error('Wrong server version. Close the old launcher and run Start-Modded-YGO.bat from the updated game folder.');const data=await r.json();if(data.studio!==version||data.foil_protocol!==2)throw Error('Wrong campaign adapter version');return data;}
 // Only unregister workers on the game's own root scope. Do not clear any storage.
 async function detach(){let removed=0;const sw=navigator.serviceWorker;if(!sw)return removed;for(const reg of await sw.getRegistrations()){if(reg.scope===location.origin+'/'){if(await reg.unregister())removed++;}}return removed;}
 async function verify(path,needle){const r=await fetch(path,{cache:'no-store'});if(!r.ok||r.headers.get('X-YGO-Studio')!==version)throw Error('Stale or unavailable resource: '+path);const text=await r.text();if(!text.includes(needle))throw Error('Missing Studio patch: '+path);return text;}
 async function start(){
  if(!entry){
   const data=await status();const expected=new URLSearchParams(location.search).get('launch');if(expected&&expected!==data.launch_id)throw Error('Different launcher process responded. Close old launchers and reopen the printed URL.');show('Server verified: '+data.studio);show('Launch ID: '+(data.launch_id||'unknown'));show('Game folder: '+data.game_root);
   const removed=await detach();show(removed?'Offline worker registration removed: '+removed:'No root offline worker registered.');
   show('Ready. Start the verified game below.');button.disabled=false;button.addEventListener('click',()=>location.replace(gamePath));return;
  }
  await status();
  if(navigator.serviceWorker?.controller){await detach();if(!new URLSearchParams(location.search).has('studio-retry')){location.replace(gamePath+'?studio-retry=1');return;}throw Error('An old offline worker still controls this tab. Close ALL game tabs, reopen the verified launcher, then try again.');}
  show('Verifying modded JavaScript, CSS and campaign…');
  await Promise.all([verify('/'+entry,'Foil check · Studio '+version),verify('/mobile.css?v=studio-'+version,'.studio-foil-layer{'),verify('/studio-foils.js','export function foilLayer'),verify('/reward-slots.js','studio_finishes'),verify('/campaign-files.json','studio_foils.py')]);
  document.documentElement.dataset.studioVerified=version;
  const badge=document.createElement('span');badge.id='studio-verified-badge';badge.textContent='Studio '+version+' · verified';badge.style.cssText='position:fixed;bottom:2px;right:4px;z-index:2147483640;padding:2px 6px;font:11px system-ui;color:#fff;background:#182839;border:1px solid #61778c;border-radius:4px;pointer-events:none';badge.title='Verified modded resources.';document.body.append(badge);
  show('Studio '+version+' verified. Starting game…');
  const script=document.createElement('script');script.type='module';script.src=entry;script.onerror=()=>fail(Error('Game module could not load; see browser console.'));document.body.append(script);
 }
 start().catch(fail);
})();
