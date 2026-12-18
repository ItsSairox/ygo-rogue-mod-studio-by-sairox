// Foil name lettering: only the letters of the name band are inked, on light and dark frames, up to the last
// letter of a long name, without the attribute disc or the box border. Run: node modloader/test_foil_lettering.mjs
import assert from 'node:assert/strict';
import {letteringMask} from './studio-foils.js';

function band(w,h,bg,ink,paint){
 const d=new Uint8ClampedArray(w*h*4);
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){const c=paint(x,y)??bg,i=(y*w+x)*4;d.set([...c,255],i)}
 return d;
}
const W=300,H=40;
// letters: 3px wide strokes, 18px tall, every 8px from x=10 to x=lastX
const letters=lastX=>(x,y)=>y>=11&&y<29&&x>=10&&x<=lastX&&x%8<3;
const covered=(m,x0,x1,y0,y1)=>{let n=0,t=0;for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){t++;if(m[y*W+x]>128)n++}return n/t};

for(const [name,bg,ink] of [['dark letters on orange',[196,105,59],[15,10,8]],['white letters on Xyz black',[30,30,34],[245,245,245]],['black letters on Synchro white',[238,238,238],[10,10,10]],['white letters on Spell green',[40,140,120],[250,250,250]]]){
 const m=letteringMask(band(W,H,bg,ink,(x,y)=>letters(250)(x,y)?ink:null),W,H);
 assert.ok(covered(m,10,253,11,29)>.3,name+': letters inked');
 assert.equal(covered(m,0,W,0,10),0,name+': background above the letters stays clear');
 // a stroke near the right end of a long name is inked too
 assert.ok(covered(m,248,251,11,29)>.9,name+': last letter inked');
}
// Attribute disc (dark, solid, nearly band-tall) and a box border line are left out; letters before it stay.
const disc=(x,y)=>(x-280)**2+(y-20)**2<15**2;
const m=letteringMask(band(W,H,[196,105,59],null,(x,y)=>y<2?[20,15,10]:disc(x,y)?[30,25,20]:letters(250)(x,y)?[15,10,8]:null),W,H);
assert.equal(covered(m,265,W,0,H),0,'attribute disc not inked');
assert.equal(covered(m,0,W,0,2),0,'box border not inked');
assert.ok(covered(m,248,251,11,29)>.9,'letter before the attribute inked');
// "Exploder Dragon": the first letters sit right next to the box border, joined to it by the box's faint shading.
// The border goes, the first letters stay.
{
 const shade=[130,72,45];
 const m=letteringMask(band(W,H,[196,105,59],null,(x,y)=>x<3?[20,15,10]:x<10&&y>=11&&y<29?shade:letters(250)(x,y)||(x>=10&&x<13&&y>=11&&y<29)?[15,10,8]:null),W,H);
 assert.ok(covered(m,10,13,11,29)>.9,'first letter next to the border inked');
 assert.equal(covered(m,0,3,0,H),0,'box border not inked');
}
// A large name whose capitals touch the band's top edge is still inked.
{
 const m=letteringMask(band(W,H,[196,105,59],null,(x,y)=>y<30&&x>=10&&x<=250&&x%8<3?[15,10,8]:null),W,H);
 assert.ok(covered(m,10,253,0,30)>.3,'letters touching the top inked');
}
// Trap frame: white letters on magenta with lots of darker mottling. The letters are inked, the mottling is not
// (the mottling outnumbers the letters, which used to gild the mottling instead).
{
 const mott=(x,y)=>((x*7+y*13)%11<5)&&!(y>=11&&y<29&&x>=10&&x<=250&&x%8<3);
 const m=letteringMask(band(W,H,[184,65,125],null,(x,y)=>letters(250)(x,y)?[250,250,250]:mott(x,y)?[80,20,50]:null),W,H);
 assert.ok(covered(m,10,253,11,29)>.3,'trap: white letters inked');
 let bad=0;for(let y=0;y<H;y++)for(let x=0;x<W;x++)if(mott(x,y)&&m[y*W+x]>40)bad++;
 assert.equal(bad,0,'trap: mottling not inked');
}
console.log('PASS foil lettering');
