"""Mockup of the recognised card on the info page: one HTML file with all states, in the real styles. Values and scores are examples.

    uv run lab/training/mockup.py        # -> out/mockups/info-card.html and pictures of it

Shows private photos, so the result stays in out/ and is never published.
"""

import base64
import json
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "mockups"
MIROR = ROOT / "out" / "training" / "miror"
N, L, P = [.13, .935, .32, .972], [.055, .065, .6, .112], [.08, .13, .92, .51]  # number, name, picture
SMALL = ROOT / "data" / "collection" / "cache" / "images"
KNOWN = {  # name, set, number, language of the picture, picture
    "me01": ["Acerola's Mischief", "Mega Evolution", "113/132", "English", "en/me/me01/113"], "asc": ["Acerola's Mischief", "Ascended Heroes", "180/217", "English", "en/me/me02.5/180"],
    "xy8": ["Haunter", "BREAKthrough", "59/162", "English", "en/xy/xy8/59"], "g1": ["Haunter", "Generations", "34/83", "English", "en/xy/g1/34"],
    "s9": ["アルセウスVSTAR", "Star Birth", "120/100", "Japanese", "ja/S/S9/120"], "swsh9": ["Arceus VSTAR", "Brilliant Stars", "176/172", "English", "en/swsh/swsh9/176"],
    "jtg": ["Mimikyu ex", "Journey Together", "69/159", "English", "en/sv/sv09/069"], "paf": ["Mimikyu", "Paldean Fates", "37/91", "English", "en/sv/sv04.5/037"],
    "mew": ["Mew ex", "Paldean Fates", "232/91", "English", "en/sv/sv04.5/232"],
}
STATES = [
    {"id": "sure", "tab": "Recognised", "image": MIROR / "me2.5-180.png", "file": "acerola.png", "head": "clear", "name": "Acerola's Mischief", "set": "Mega Evolution", "number": "113/132", "lang": "English",
     "say": "Recognised", "best": "me01", "signs": [["Picture", "Acerola's Mischief", "clear", P], ["Number", "113/132", "clear", N], ["Language", "English", "clear", L]],
     "others": ["asc"], "langs": "Also printed in German, French, Italian, Spanish and Portuguese",
     "data": [["Kind", "Trainer, Supporter"], ["Rarity", "Uncommon"], ["Illustrator", "Yuu Nishida"], ["Set", "Mega Evolution, 26 September 2025"], ["Effect", "You can use this card only if your opponent has 2 or fewer Prize cards remaining. …"]],
     "values": [["Era", "Scarlet & Violet, Mega Evolution", ""], ["Category", "Trainer", ""], ["Rarity", "Uncommon", "clear"]]},
    {"id": "set", "tab": "Set uncertain", "image": MIROR / "g1-34.png", "file": "haunter.png", "head": "weak", "name": "Haunter", "set": "BREAKthrough or Generations", "number": "", "lang": "English",
     "say": "Card recognised, set uncertain: the number cannot be read", "signs": [["Picture", "Haunter", "clear", [.09, .095, .91, .5]], ["Number", "not readable", "none", [.6, .87, .98, .985]], ["Language", "English", "clear", [.18, .025, .5, .085]]],
     "choose": ["xy8", "g1"], "values": [["Era", "Black & White, XY", ""], ["Category", "Pokémon", ""], ["Energy type", "Psychic", "clear"], ["Stage", "Stage 1", "clear"]]},
    {"id": "asia", "tab": "Asian card", "image": MIROR / "swsh9-176.png", "file": "arceus.png", "head": "weak", "name": "Arceus VSTAR", "set": "Set not known", "number": "164/127", "lang": "Simplified Chinese",
     "say": "Art recognised, but this Chinese set is not in the list", "signs": [["Picture", "Arceus VSTAR", "clear", [.05, .12, .95, .55]], ["Number", "164/127", "weak", [.05, .935, .34, .972]], ["Language", "Simplified Chinese", "clear", [.18, .04, .58, .1]]],
     "others": ["s9", "swsh9"], "values": [["Era", "Sword & Shield", ""], ["Category", "Pokémon", ""], ["Energy type", "Colorless", "clear"], ["Rule mark", "VSTAR", "weak"]]},
    {"id": "custom", "tab": "Possibly custom", "image": OUT / "image24.png", "file": "mimikyu.png", "head": "none", "name": "No known card, possibly custom", "set": "", "number": "", "lang": "", "say": "",
     "why": ["No known card has a similar picture.", "It prints PAF 232/091, but that is Mew ex."],
     "signs": [["Picture", "no close match", "none", [.05, .1, .95, .55]], ["Number", "232/091", "clear", [.1, .925, .4, .975]], ["Language", "English", "clear", [.18, .03, .55, .1]]],
     "near": ["mew", "jtg", "paf"], "values": [["Era", "Scarlet & Violet, Mega Evolution", ""], ["Category", "Pokémon", ""], ["Energy type", "Psychic", "clear"], ["Stage", "Basic", "clear"]]},
    {"id": "load", "tab": "Models missing", "image": MIROR / "me2.5-180.png", "file": "acerola.png", "load": True,
     "values": [["Era", "Scarlet & Violet, Mega Evolution", ""], ["Category", "Trainer", ""], ["Rarity", "Uncommon", "clear"]]},
]

CSS = """
body.mock{display:flex;flex-direction:column;overflow:hidden}
.mockbar{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:center;padding:8px 12px;background:#3a2f55;font-size:13px}
.mockbar button{padding:4px 10px;border:1px solid #7a6aa8;border-radius:6px;background:none;cursor:pointer}.mockbar button[aria-pressed=true]{background:#7a6aa8}
.frame{flex:1;min-height:0;display:flex;flex-direction:column;width:100%;margin:0 auto;background:var(--color-bg);position:relative}
.pic{flex:1;min-width:0;min-height:0;position:relative;overflow:hidden}.pic canvas{position:absolute;inset:3%;width:94%;height:94%;object-fit:contain}
.compare{position:absolute;inset:3%;display:flex;gap:14px;justify-content:center;align-items:center;pointer-events:none}.compare figure{margin:0;width:46%;display:flex;flex-direction:column;align-items:center;gap:6px}
.compare img{width:100%;aspect-ratio:63/88;max-height:78vh;object-fit:contain}.compare figcaption{color:var(--color-muted);font-size:var(--text-s);text-align:center}
.pic.comparing canvas{visibility:hidden}.peek{position:absolute;z-index:5;right:10px;top:10px;width:250px;padding:6px;border:1px solid var(--color-border);border-radius:var(--radius);background:var(--color-surface);box-shadow:0 8px 24px #000a;pointer-events:none}.peek img{display:block;width:100%}.peek p{margin:6px 0 0;color:var(--color-muted);font-size:var(--text-s);text-align:center}.toolbar__button[aria-pressed=true]{border-color:var(--color-accent);background:color-mix(in srgb,var(--color-accent) 30%,transparent)}.rc{margin-bottom:var(--space-3)}
.rc__head{display:flex;gap:12px;padding:10px;border:1px solid var(--color-border);border-left:3px solid var(--tone);border-radius:var(--radius);background:var(--color-surface-2)}
.rc__name{font-size:16px;font-weight:600}.rc__say{display:flex;gap:6px;align-items:baseline;margin-top:4px;color:var(--color-muted);font-size:var(--text-s)}.rc__say .info-dot{flex:none}
.rc__pic{flex:none;width:62px;height:87px;border-radius:4px;object-fit:cover;background:var(--color-bg);cursor:zoom-in}.rc__pic--none{display:grid;place-items:center;border:1px dashed var(--color-border);color:var(--color-off);font-size:11px;cursor:default;text-align:center}
.rc__why{margin:6px 0 0;padding-left:18px;font-size:var(--text-m)}.rc__sub{margin:var(--space-3) 0 var(--space-1);padding-top:var(--space-3);border-top:1px solid var(--color-border);color:var(--color-muted);font-size:var(--text-xs);letter-spacing:.05em;text-transform:uppercase}
.rc__hint{margin:4px 0 6px;color:var(--color-muted);font-size:var(--text-s)}.rc__opt{display:grid;grid-template-columns:44px minmax(0,1fr) auto;gap:10px;align-items:center;margin-top:6px;padding:6px;border:1px solid var(--color-border);border-radius:var(--radius)}
.rc__opt:hover{background:var(--color-surface-2)}.rc__opt--on{border-color:var(--color-accent);background:color-mix(in srgb,var(--color-accent) 25%,transparent)}.rc__opt .rc__pic{width:44px;height:62px}.rc__opt small{display:block;color:var(--color-muted)}
.rc__fold{display:block;width:100%;margin-top:var(--space-3);padding:var(--space-3) 0 4px;border:0;border-top:1px solid var(--color-border);background:none;text-align:left;cursor:pointer}
.rc__answer{display:grid;gap:6px;margin-top:8px}.rc__kinds{display:grid;grid-template-columns:repeat(3,1fr);gap:4px}.rc__kinds button{padding:5px 2px;border:1px solid var(--color-border);border-radius:var(--radius);background:var(--color-surface-2);cursor:pointer;font-size:var(--text-m)}
.rc__kinds button[aria-pressed=true]{border-color:var(--color-accent);background:color-mix(in srgb,var(--color-accent) 30%,transparent)}
.rc dl{display:grid;grid-template-columns:84px minmax(0,1fr);gap:5px 8px;margin:4px 0;font-size:var(--text-m)}.rc dt{color:var(--color-muted)}.rc dd{margin:0}.rc a{color:var(--color-accent)}
.rc__done{color:var(--color-ok)}.rc .info-row,.vals .info-row{grid-template-columns:minmax(0,1fr) 12px}
.mockmenu{position:absolute;z-index:9;top:50px;left:230px;width:300px;padding:4px;border:1px solid var(--color-border);border-radius:var(--radius);background:var(--color-surface-2);box-shadow:0 8px 24px #000a}.mockmenu div{padding:7px 10px;border-radius:4px}.mockmenu small{display:block;color:var(--color-muted)}.mockmenu .on{outline:1px solid var(--color-accent);background:color-mix(in srgb,var(--color-accent) 25%,transparent)}
.phone .app__main{flex-direction:column}.phone .side-panel{width:100%;height:52%;border-left:0}.phone .info-row__piece{display:none}.phone .info-row__main{min-height:36px}
.phone .info-row__text{flex-direction:row;align-items:baseline}.phone .info-row__label{flex:none;width:100px}.phone .toolbar{overflow:hidden}.phone .mockmenu{left:60px}
"""

JS = """
const q=new URLSearchParams(location.search), s={state:q.get('state')||'sure',width:q.get('width')||'wide',tab:q.get('tab')||'card',online:q.get('online')||'on',open:new Set((q.get('open')||'').split(',')),menu:q.get('menu')==='1',hover:null,zoom:q.get('zoom'),side:q.get('side')==='1',answer:{}};
const $=(x)=>document.querySelector(x), esc=(t)=>t.replace(/&/g,'&amp;').replace(/</g,'&lt;'), imgs={}, now=()=>STATES.find((x)=>x.id===s.state), ans=()=>s.answer[s.state]||={kind:now().near?'custom':'official',card:now().best||'',saved:false};
const dot=(k)=>k?`<span class="info-dot info-dot--${k}"></span>`:'', tone={clear:'var(--color-ok)',weak:'var(--color-warn)',none:'var(--color-off)'};
const btn=(role,text,on)=>`<button class="toolbar__button${on?' toolbar__button--primary':''}" data-do="${role}">${text}</button>`;
function pick(name,items,key){return `<span><b>${name}</b> `+items.map(([v,l])=>`<button data-k="${key}" data-v="${v}" aria-pressed="${s[key]===v}">${l}</button>`).join(' ')+'</span>'}
const pic=(k)=>s.online==='on'?`<img class="rc__pic" data-zoom="${k}" src="${KNOWN[k][4]}" alt="">`:'<span class="rc__pic rc__pic--none">no picture</span>';
function option(k){const [n,set,no,l]=KNOWN[k],on=ans().card===k;return `<div class="rc__opt${on?' rc__opt--on':''}" data-card="${k}">${pic(k)}<span>${esc(n)}<small>${esc(set)} · ${no}</small><small>${l}</small></span>${on?'<span class="rc__done">✓</span>':btn('use:'+k,'Choose')}</div>`}
function answer(d){const a=ans(),b=d.best;
  if(a.saved)return `<p class="rc__sub">Your answer</p><p style="margin:4px 0"><span class="rc__done">✓</span> ${a.kind==='official'?`Official: ${esc(KNOWN[a.card][0])}, ${esc(KNOWN[a.card][1])} ${KNOWN[a.card][2]}`:a.kind==='custom'?'Custom card':'Artwork, not a card'}</p><p class="rc__hint">Goes along with <i>Save: JSON</i> and into the library.</p>${btn('undo','Change')}`;
  return `<p class="rc__sub">Your answer</p><p class="rc__hint">${b||d.near?'Suggested by the recognition. It counts once you confirm it.':'What is it?'}</p><div class="rc__answer"><div class="rc__kinds">${[['official','Official'],['custom','Custom'],['art','Artwork']].map(([v,l])=>`<button data-do="kind:${v}" aria-pressed="${a.kind===v}">${l}</button>`).join('')}</div>${a.kind==='official'&&!a.card?'<p class="rc__hint">Which one? Choose it in the list below.</p>':btn('confirm','✓ Confirm: '+(a.kind==='official'?'this card':a.kind==='custom'?'custom card':'artwork, not a card'),true)}</div>`}
function card(d){
  if(d.load)return `<div class="rc"><p class="hint hint--warn">⚠ To recognise the card, models are missing.</p><p>With them, this tab shows which card it is: set, number and language, similar cards, and whether it may be a custom card.</p>
   <p class="rc__hint">They are in the menu <b>▾</b> beside the connection dot, under <i>Optional models…</i> (about 25 MB, once). Your pictures stay on this device. Regions and values work without them.</p><p>${btn('menu','Show me where')}</p></div>`;
  const place=[d.set,d.number,d.lang].filter(Boolean).join(' · '), list=d.choose||d.others||d.near||[], f=(k)=>s.open.has(k);
  const title=d.choose?'Which of these is it?':d.near?`Closest known cards (${list.length})`:`Same art in other sets (${list.length})`;
  const text=d.choose?'Both have this picture. Compare the set symbol and the number, then choose.':d.near?'For comparison. If the card is one of them after all, choose it.':d.best?'If the set above is wrong, choose the right one here.':'The same drawing. If one of them is your card, choose it.';
  return `<div class="rc"><div class="rc__head" style="--tone:${tone[d.head]}">${d.best?pic(d.best):''}<div><div class="rc__name">${esc(d.name)}</div>${place?`<div>${esc(place)}</div>`:''}${d.say?`<div class="rc__say">${dot(d.head)}<span>${d.say}</span></div>`:''}
   ${d.why?`<ul class="rc__why">${d.why.map((w)=>`<li>${esc(w)}</li>`).join('')}</ul><p class="rc__hint">A hint, not proof: the list does not have every official card.</p>`:''}</div></div>
   ${answer(d)}<p class="rc__sub">${title}</p><p class="rc__hint">${text}</p>${list.map(option).join('')}
   <p class="rc__sub">Why</p><ul class="info-group__list">${d.signs.map(([l,v,k,b],i)=>`<li class="info-row" data-sign="${i}"><button class="info-row__main"><span class="info-row__piece"><canvas data-piece="${i}"></canvas></span><span class="info-row__text"><span class="info-row__label">${l}</span><span class="info-row__value">${esc(v)}</span></span></button><span class="info-row__mark">${dot(k)}</span></li>`).join('')}</ul>
   ${d.langs?`<p class="rc__hint">${d.langs}.</p>`:''}
   ${d.data?`<button class="rc__fold" data-do="fold:data">${f('data')?'▾':'▸'} Card data from TCGdex</button>${f('data')?(s.online==='on'?`<dl>${d.data.map(([a,b])=>`<dt>${a}</dt><dd>${esc(b)}</dd>`).join('')}</dl>`:'<p class="rc__hint">Needs pictures and data from TCGdex, see below.</p>'):''}<button class="rc__fold" data-do="fold:links">${f('links')?'▾':'▸'} More about this card</button>${f('links')?'<p><a href="#">TCGdex ↗</a> &nbsp; <span class="rc__hint">later: Serebii, Cardmarket, …</span></p>':''}`:''}
   <p class="rc__sub">Pictures and data</p><label style="display:flex;gap:8px;align-items:center"><input type="checkbox" data-online ${s.online==='on'?'checked':''}> Load from TCGdex</label><p class="rc__hint">Card pictures and data come from tcgdex.net, in the card's language if there is one. TCGdex then sees which cards are shown, never your photo.</p></div>`}
function values(d){return `<section class="vals info-group" style="--group:var(--info-card)"><h3 class="info-group__title"><span class="info-group__key"></span>Card</h3><ul class="info-group__list">${d.values.map(([l,v,k])=>`<li class="info-row info-row--short"><button class="info-row__main"><span class="info-row__text"><span class="info-row__label">${l}</span><span class="info-row__value">${esc(v)}</span></span></button><span class="info-row__mark">${dot(k)}</span></li>`).join('')}</ul></section><p class="hint">… and everything else that is there today: icons, texts, corrections, drawing</p>`}
function draw(){
  const d=now(), phone=s.width==='phone';
  $('.mockbar').innerHTML='<span>MOCKUP 2, example values</span>'+pick('Case',STATES.map((x)=>[x.id,x.tab]),'state')+pick('TCGdex',[['on','allowed'],['off','not allowed']],'online')+pick('Width',[['wide','Laptop'],['phone','Phone']],'width');
  const f=$('.frame');f.className='frame'+(phone?' phone':'');f.style.maxWidth=phone?'390px':'';
  $('.tabs').innerHTML=[['card','Card'],['values','Regions and Values']].map(([v,l])=>`<button class="side-panel__tab${s.tab===v?' side-panel__tab--active':''}" data-k="tab" data-v="${v}">${l}</button>`).join('');
  $('.body').innerHTML=s.tab==='card'?card(d):values(d);$('.file').textContent=d.file;$('.mockmenu').hidden=!s.menu;
  const im=imgs[d.id];document.querySelectorAll('[data-piece]').forEach((c)=>{const b=d.signs[c.dataset.piece][3],w=(b[2]-b[0])*im.width,h=(b[3]-b[1])*im.height,k=Math.min(124/w,40/h);c.width=w*k*2;c.height=h*k*2;c.style.width=w*k+'px';const x=c.getContext('2d');x.imageSmoothingQuality='high';x.drawImage(im,b[0]*im.width,b[1]*im.height,w,h,0,0,c.width,c.height)});
  paint();compare()}
function paint(){const d=now(),im=imgs[d.id],c=$('.pic canvas');c.width=im.width;c.height=im.height;const x=c.getContext('2d');x.drawImage(im,0,0);if(s.hover===null||!d.signs)return;const b=d.signs[s.hover][3],r=[b[0]*im.width,b[1]*im.height,(b[2]-b[0])*im.width,(b[3]-b[1])*im.height];x.lineWidth=8;x.strokeStyle='#000a';x.strokeRect(...r);x.lineWidth=4;x.strokeStyle='#7aa2ff';x.strokeRect(...r)}
function compare(){const d=now(),on=s.online==='on',k=on&&s.side&&(s.zoom||ans().card||d.best||(d.choose||d.others||d.near||[])[0]),o=$('.compare'),p=$('.peek'),b=$('[data-do=side]');b.setAttribute('aria-pressed',s.side);b.disabled=!on||!!d.load;o.hidden=!k;$('.pic').classList.toggle('comparing',!!k);p.hidden=!(on&&!s.side&&s.zoom);if(!p.hidden){const [n,set,no,l,src]=KNOWN[s.zoom];p.innerHTML=`<img src="${src}"><p>${esc(set)} ${no} · ${l}</p>`}if(k){const [n,set,no,l,src]=KNOWN[k];o.innerHTML=`<figure><img src="${now().src}"><figcaption>Your card</figcaption></figure><figure><img src="${src}"><figcaption>${esc(n)} · ${esc(set)} ${no} · ${l}</figcaption></figure>`}}
document.addEventListener('click',(e)=>{const b=e.target.closest('button');if(!b){if(s.menu){s.menu=false;draw()}return}const a=ans();
  if(b.dataset.k){s[b.dataset.k]=b.dataset.v;s.zoom=null}else if(b.dataset.do){const [r,v]=b.dataset.do.split(':');if(r==='fold')s.open.has(v)?s.open.delete(v):s.open.add(v);if(r==='menu')s.menu=!s.menu;if(r==='side')s.side=!s.side;if(r==='confirm')a.saved=true;if(r==='use'){Object.assign(a,{kind:'official',card:v,saved:true});s.zoom=null}if(r==='kind')a.kind=v;if(r==='undo')delete s.answer[s.state]}else return;draw()});
document.addEventListener('change',(e)=>{if('online' in e.target.dataset){s.online=e.target.checked?'on':'off';draw()}});
document.addEventListener('pointerover',(e)=>{const r=e.target.closest('[data-sign]'),i=r?Number(r.dataset.sign):null;if(i!==s.hover){s.hover=i;paint()}const z=e.target.closest('[data-zoom],[data-card]'),k=z?z.dataset.zoom||z.dataset.card:null;if(k!==s.zoom&&(k||e.pointerType==='mouse')){s.zoom=k;compare()}});
Promise.all(STATES.map(async(d)=>{const i=new Image();i.src=d.src;await i.decode();imgs[d.id]=i})).then(()=>{draw();document.body.dataset.ready='1'});
"""


def inline(file: Path) -> str:
    ok, data = cv2.imencode(".jpg", cv2.imread(str(file)), [cv2.IMWRITE_JPEG_QUALITY, 88])
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()


def build() -> Path:
    states = [{k: v for k, v in d.items() if k != "image"} | {"src": inline(d["image"])} for d in STATES]
    known = {k: [*v[:4], inline(SMALL / f"{v[4]}.low.webp")] for k, v in KNOWN.items()}
    web = ROOT / "src" / "web"
    css = "".join((web / f).read_text() for f in ("ui/base.css", "ui/components.css", "info/info.css")) + CSS
    button = '<button class="toolbar__button">{}</button>'
    html = f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Mockup: the recognised card in Card info</title><style>{css}</style>
<body class="mock"><div class="mockbar"></div><div class="frame"><header class="toolbar"><div class="toolbar__group"><button class="toolbar__button toolbar__button--primary">Open…</button><span class="toolbar__file file"></span></div>
<div class="toolbar__group">{button.format("Labels: Auto")}{button.format("Edit")}<button class="toolbar__button" data-do="side" aria-pressed="false" title="The official card beside yours">Side by side</button></div><div class="toolbar__group backend-group backend-group--offline"><button class="backend-group__status"><span class="backend-group__dot"></span></button><button class="backend-group__menu" data-do="menu">▾</button></div><div class="toolbar__group">{button.format("Continue in ▾")}{button.format("Save: JSON ▾")}</div></header>
<div class="mockmenu" hidden><div>Check the backend<small>Ask the Python backend again</small></div><div>Use this browser<small>The same code, also without the backend</small></div><div class="on">Optional models…<small>Download or remove what recognises the card (25 MB)</small></div></div><main class="app__main"><div class="pic"><canvas></canvas><div class="compare" hidden></div><div class="peek" hidden></div></div><aside class="side-panel"><div class="side-panel__tabs"><button class="side-panel__collapse" aria-expanded="true"></button><div class="side-panel__tab-list tabs"></div></div>
<section class="side-panel__section body"></section></aside></main></div><script>const KNOWN={json.dumps(known, ensure_ascii=False)},STATES={json.dumps(states, ensure_ascii=False)};{JS}</script></body></html>"""
    file = OUT / "info-card.html"
    file.write_text(html, encoding="utf8")
    return file


def shots(file: Path) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        errors = []
        wide, views = (1280, 860), {"1-sure": "state=sure&open=data,links", "2-compare": "state=sure&side=1", "3-set": "state=set", "4-asia": "state=asia", "5-custom": "state=custom",
                                     "6-models": "state=load&menu=1", "7-values": "state=sure&tab=values", "8-phone": "state=set&width=phone", "9-preview": "state=custom&zoom=jtg"}
        for name, query in views.items():
            size = (390, 860) if "phone" in name else wide
            page = browser.new_page(viewport={"width": size[0], "height": size[1]})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"file://{file}?{query}")
            page.wait_for_selector("body[data-ready]")
            page.screenshot(path=str(OUT / f"{name}.png"))
            page.close()
        browser.close()
        print("errors:", errors)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    made = build()
    print(made, f"{made.stat().st_size / 1e6:.1f} MB")
    if "--no-shots" not in sys.argv:
        shots(made)
