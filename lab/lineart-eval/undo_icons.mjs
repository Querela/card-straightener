/* Three sets of icons for the undo list, side by side (plan 49, 2026-12-30). B was chosen and is in ui/icons.js; the icons by
 * topic (C, `topic` below) are kept for later, e.g. for the headings of the settings.
 * Run: node lab/lineart-eval/undo_icons.mjs   (writes out/lineart-eval/undo-icons.html)
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
const R=new URL('../../src/web/', import.meta.url).href;
const I=await import(R+'ui/icons.js'); await import(R+'lineart/icons.js');
const {rect,path,disc,svg,menuIcon,INK,DARK,ACCENT,CARD,PHOTO,OK}=I;
const sheet=rect(8,1,14,18,1,'none','#fff');
const now=n=>menuIcon('steps',n);
const kind={
  slider:now('setting'),
  on:now('on'), off:now('off'), choice:now('choice'), copy:now('copy'),
};
kind.unmark=now('unmark');
const fill=(d,c)=>`<path d="${d}" fill="${c}"/>`;
const topic={
  card:now('frame'), text:svg(sheet+path('M10.5 5H19.5M10.5 8.5H19.5M10.5 12H16','#111',1.5)+path('M8 17L22 3','#ff6b6b',1.8)),
  subject:menuIcon('click','subject'), colors:menuIcon('view','colors'), lines:svg(sheet+path('M10 15Q12 4 15 9T20 5','#111',1.6)),
  shading:menuIcon('view','tones'), light:menuIcon('view','light'), result:menuIcon('view','result'), numbers:menuIcon('save','numbers.png'),
  unmark:kind.unmark, layout:svg(sheet+rect(9.5,2.5,11,2,0,'none','#3b74d4')+rect(9.5,5.5,11,5,0,'none','#2a8049')+rect(9.5,11.5,11,4,0,'none','#3b74d4')), all:now('setting'),
};
// label, now, by kind, by topic
const rows=[
 ['colours: 12','setting','slider','colors'],['subject detail: 70 %','setting','slider','lines'],['tones: 6','setting','slider','shading'],['light and shadow: 80 %','setting','slider','light'],['outline: 7 px','setting','slider','result'],
 ['names: off','setting','off','layout'],['names: on','setting','on','layout'],['find the subject: off','setting','off','subject'],['remove known stamps: on','setting','on','text'],['only the subject: on','setting','on','result'],['colour by numbers: on','setting','on','numbers'],['use the tones as colours: on','setting','on','shading'],
 ['greys from: red filter','setting','choice','shading'],['show them as: hints','setting','choice','light'],['enlarge smoothly: always','setting','choice','card'],['use the pens: to paint only with them','setting','choice','numbers'],
 ['tones: used in line art','setting','copy','shading'],
 ['part of the card: by hand','frame'],['frame moved','frame'],['mark (subject)','mark'],['remove a mark','mark','unmark','unmark'],['legend: Test pens','legend'],['preset detailed','preset'],['settings from the library','restore'],
];
const same=n=>now(n);
const cell=(ic,l)=>`<span class="i">${ic}</span><span>${l}</span>`;
const col=(t,d,f)=>`<section><h2>${t}</h2><p>${d}</p><div class="menu">${rows.map(r=>`<div class="${r[2]&&f(r)!==now('setting')?'new':''}">${cell(f(r),r[0])}</div>`).join('')}</div></section>`;
const others=[['Line art, print bleed: other steps',[['frame','frame moved'],['mark','mark (subject)'],['legend','legend: Test pens'],['preset','preset detailed'],['restore','settings from the library']].map(([n,l])=>cell(now(n),l))]];
await import(R+'info/icons.js');
others.push(['Card info',[['move','art moved'],['resize','art: size changed'],['add','HP added'],['remove','stamp removed'],['reset','name: as recognised'],['restore','all corrections back']].map(([n,l])=>cell(now(n),l))]);
const {stepIcon}=await import(R+'picker/icons.js');
others.push(['Corner picker',[[{what:'point',act:'add',edge:'top'},'add point (top)'],[{what:'point',act:'move',edge:'left'},'move point (left)'],[{what:'guide',act:'remove',edge:'right'},'remove guide (right)'],[{what:'guide',act:'promote',edge:'top'},'guide becomes a point'],[{act:'adopt'},'adopt corners'],[{act:'clear'},'clear'],[{act:'border'},'corners of the photo']].map(([n,l])=>cell(stepIcon(n),l))]);
const css=readFileSync(new URL('ui/base.css',R),'utf8')+readFileSync(new URL('ui/components.css',R),'utf8');
const html=`<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Icons of the undo list</title><style>${css}
html,body{height:auto;overflow:auto}body{padding:20px 24px;max-width:1240px;margin:auto}h1{font-size:20px;margin:0 0 6px}h2{font-size:16px;margin:0 0 4px}p{color:var(--color-muted);font-size:13px;margin:0 0 10px;max-width:80ch}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:20px;margin:16px 0 26px}section>p{min-height:4.2em}.menu{border:1px solid var(--color-border);border-radius:8px;background:var(--color-surface);padding:6px}.menu>div{display:flex;align-items:center;gap:10px;padding:4px 8px;border-radius:4px;font-size:14px}.menu>div:hover{background:var(--color-surface-2)}.i{flex:none;width:21px;display:inline-flex}.i svg{width:21px;height:14px}.big{display:flex;flex-wrap:wrap;gap:12px 26px;margin:0 0 26px}.big div{display:flex;flex-direction:column;align-items:center;gap:5px;font-size:12px;color:var(--color-muted)}.big svg{width:60px;height:40px}.other>p{min-height:0}
</style><body><h1>Icons of the undo list</h1><p>The same steps of line art with three sets of icons, in the real size. Below: the icons enlarged, and those of the other apps, which would stay.</p>
<div class="cols">${col('A. As it is','One icon, a slider, for every setting. Switches and lists get it, too, and removing a mark has the plus of adding one.',r=>now(r[1]))}
${col('B. By kind of control (chosen)','Slider, switch on, switch off, choice, copied, mark removed. The icon looks like the control that was used; the text says which one.',r=>r[2]?kind[r[2]]:now(r[1]))}
${col('C. By topic','The step or picture that the setting belongs to. Says what changed, but not how; ten icons, some alike at this size.',r=>r[2]?topic[r[3]]:now(r[1]))}</div>
<h2>New icons, enlarged</h2><p>B</p><div class="big">${Object.entries({slider:kind.slider+'',"switch on":kind.on,"switch off":kind.off,choice:kind.choice,copied:kind.copy,"mark removed":kind.unmark}).map(([n,i])=>`<div>${i}${n}</div>`).join('')}</div>
<p>C</p><div class="big">${Object.entries(topic).filter(([n])=>n!=='all'&&n!=='unmark').map(([n,i])=>`<div>${i}${n}</div>`).join('')}</div>
<h2>Unchanged</h2><div class="cols">${others.map(([t,l])=>`<section class="other"><h2 style="font-size:14px">${t}</h2><div class="menu">${l.map(x=>`<div>${x}</div>`).join('')}</div></section>`).join('')}</div></body></html>`;
const out=new URL('../../out/lineart-eval/',import.meta.url);
mkdirSync(out,{recursive:true});
writeFileSync(new URL('undo-icons.html',out),html);
