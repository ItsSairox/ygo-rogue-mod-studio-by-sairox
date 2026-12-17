// Main menu (Andi, 2026-12-17, option A of the menu proposal): the four ways to play as big cards side by side
// (Continue, New Run, Online, Free Duels), everything else as a row of small tiles under them, all on one screen
// instead of a carousel of up to 12 cards. studio_menu_patch.py wires it into renderTitle, studio-menu.css draws it.
export const STUDIO_PLAY=['continue','characters','online','sandbox'];

// The Online page (Andi, 2026-12-17: "der online modus der noch das alte menü hat"): its ways to play (Tag, Draft,
// Ultimate Collector and any a mod adds) are the big cards, "Main Menu" is a tile.
export function studioMenuSplit(menu,page='main'){
 const play=page==='online'?menu.filter(m=>m[4]!=='main-menu'):STUDIO_PLAY.map(key=>menu.find(m=>m[4]===key)).filter(Boolean);
 return {play,tiles:menu.filter(m=>!play.includes(m))};
}

// The same interface as menu-motion.js (open, select, step, destroy), for cards that do not move. A click on a card
// opens it at once (the carousel's first click only turns it to the middle); arrows and a gamepad move the highlight.
export function studioFlatMenu(root,count,initial,onSelect){
 const cards=[...root.querySelectorAll('[data-menu]')];
 const wrap=n=>(n%count+count)%count;
 let current=wrap(initial||0),opening=false,destroyed=false;
 root.classList.add('studio-flat');
 const paint=()=>{for(const card of cards){const on=Number(card.dataset.menu)===current;card.hidden=false;card.removeAttribute('style');card.dataset.distance=on?'0':'1';card.classList.toggle('studio-current',on)}};
 paint();
 const hover=e=>{const card=e.target.closest?.('[data-menu]');if(!card||opening)return;const i=Number(card.dataset.menu);if(i!==current){current=i;onSelect(i);paint()}};
 root.addEventListener('pointerover',hover);
 return {
  async open(card,onOpen){
   if(opening||destroyed)return;opening=true;
   try{
    if(!matchMedia('(prefers-reduced-motion: reduce)').matches)await card.animate([{transform:'none'},{transform:'scale(1.06)'},{transform:'none'}],{duration:160,easing:'ease-out'}).finished.catch(()=>{});
    if(!destroyed&&root.isConnected)await onOpen();
   }finally{opening=false}
  },
  select(index){current=wrap(index);onSelect(current);paint();cards.find(c=>Number(c.dataset.menu)===current)?.click()},
  step(direction){current=wrap(current+direction);onSelect(current);paint();cards.find(c=>Number(c.dataset.menu)===current)?.focus({preventScroll:true})},
  destroy(){destroyed=true;root.removeEventListener('pointerover',hover)}
 };
}
