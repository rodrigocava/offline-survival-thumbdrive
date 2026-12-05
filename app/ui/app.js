const langs = ['en', 'pt', 'es'];
export const titles = {
  home: {en:'Home',pt:'Início',es:'Inicio'}, map:{en:'Directions',pt:'Rotas',es:'Rutas'},
  services:{en:'Services',pt:'Serviços',es:'Servicios'}, library:{en:'Library',pt:'Biblioteca',es:'Biblioteca'},
  assistant:{en:'Assistant',pt:'Assistente',es:'Asistente'}, cards:{en:'Emergency cards',pt:'Cartões de emergência',es:'Tarjetas de emergencia'},
  vault:{en:'Vault',pt:'Cofre',es:'Bóveda'}, tips:{en:'Tips',pt:'Dicas',es:'Consejos'}, drive:{en:'Drive',pt:'Pendrive',es:'USB'}
};
const icons = ['⌂','🧭','✚','▤','💬','▣','🔒','💡','💾'];
const ids = Object.keys(titles);
export const storage = {
  get(key, fallback=null) { try { return JSON.parse(localStorage.getItem('survival.'+key)) ?? fallback; } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem('survival.'+key,JSON.stringify(value)); return true; } catch { return false; } }
};
const shortLang = value => ({eng:'en',por:'pt',spa:'es'}[String(value).toLowerCase()] || String(value || '').toLowerCase().split(/[-_]/)[0]);
let lang = 'en', statusValue, statusAt=0, statusPending, dataPending;
let activePage, activeId, routeId=0, toastTimer;
export const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const norm = value => String(value ?? '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'')
  .replace(/\bav\.?\s/g,'avenida ').replace(/\br\.\s/g,'rua ').replace(/\bpca\.?\s/g,'praca ')
  .replace(/\bdr\.?\s/g,'doutor ').replace(/\bsta\.?\s/g,'santa ').replace(/\bsto\.?\s/g,'santo ')
  .replace(/\bjd\.?\s/g,'jardim ').replace(/\bvl\.?\s/g,'vila ').replace(/[^a-z0-9 ]+/g,' ').replace(/\s+/g,' ').trim();
export function placeName(config={}) { const p=config.place; return typeof p==='string'?p:p?.display_name || p?.name || t({en:'Offline kit',pt:'Kit offline',es:'Kit sin conexión'}); }
export function language3(value) { return {en:'eng',pt:'por',es:'spa',fr:'fra',de:'deu',it:'ita',ar:'ara',ru:'rus',zh:'zho',ja:'jpn',hi:'hin',nl:'nld'}[shortLang(value)] || (/^[a-z]{3}$/.test(value || '') ? value : ''); }
// services.json labels its categories in the kit's language only; the UI names the fixed keys itself.
export const CATEGORIES = {
 hospital:{en:'Hospitals',pt:'Hospitais',es:'Hospitales'}, urgent:{en:'Urgent care',pt:'Urgência',es:'Urgencias'},
 ubs:{en:'Clinics and health posts',pt:'Clínicas e postos de saúde',es:'Clínicas y centros de salud'},
 pharmacy:{en:'Pharmacies',pt:'Farmácias',es:'Farmacias'}, fire:{en:'Fire stations',pt:'Bombeiros',es:'Bomberos'},
 police:{en:'Police',pt:'Polícia',es:'Policía'}, civil:{en:'Civil protection',pt:'Defesa Civil',es:'Protección Civil'},
 shelter:{en:'Shelters and assembly points',pt:'Abrigos e pontos de encontro',es:'Refugios y puntos de encuentro'},
 water:{en:'Drinking water',pt:'Água potável',es:'Agua potable'},
};
export const categoryLabel = (key, data) => t(CATEGORIES[key] || data?.categories?.[key] || key);
export const t = dict => typeof dict==='string' ? dict : dict?.[lang] ?? dict?.en ?? Object.values(dict || {})[0] ?? '';
export async function api(path, body) {
  const response=await fetch(path,{cache:'no-store',...(body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})});
  const result=await response.json().catch(()=>({}));
  if(!response.ok) throw new Error(result.error || result.message || `${response.status} ${response.statusText}`);
  return result;
}
async function status(force=false) {
  if(!force && statusValue && Date.now()-statusAt<5000) return statusValue;
  if(statusPending) return statusPending;
  statusPending=api('/api/status').then(s=>{statusValue=s;statusAt=Date.now();return s;}).finally(()=>{statusPending=null;});
  return statusPending;
}
async function data() {
  if(!dataPending) dataPending=api('/data/services.json').then(d=>{
    d.svc=(d.services || []).map(x=>Array.isArray(x)?{cat:x[0],name:x[1],lat:+x[2],lon:+x[3],addr:x[4],bairro:x[5],phone:x[6],flags:Array.isArray(x[7])?x[7].join(' · '):x[7],a0:x[8],a1:x[9],city:x[10],kind:'service',n:norm(x[1])}: {...x,n:norm(x.name),kind:'service'});
    d.plc=(d.places || []).map(x=>Array.isArray(x)?{name:x[0],lat:+x[1],lon:+x[2],pkind:x[3],kind:'place',n:norm(x[0])}:{...x,n:norm(x.name),kind:'place'});
    d.str=(d.streets || []).map(x=>Array.isArray(x)?{name:x[0],lat:+x[1],lon:+x[2],bairro:x[3],city:x[4],kind:'street',n:norm(x[0])}:{...x,n:norm(x.name),kind:'street'});
    return d;
  }).catch(e=>{dataPending=null;throw e;});
  return dataPending;
}
export function km(a,b) {
  const rad=Math.PI/180, h=Math.sin((b.lat-a.lat)*rad/2)**2+Math.cos(a.lat*rad)*Math.cos(b.lat*rad)*Math.sin((b.lon-a.lon)*rad/2)**2;
  return 12742*Math.asin(Math.sqrt(Math.min(1,Math.max(0,h))));
}
export function home() { const h=storage.get('home'); return h && Number.isFinite(h.lat) && Number.isFinite(h.lon) && Math.abs(h.lat)<=90 && Math.abs(h.lon)<=180?h:null; }
export function setHome(value) {
  if(!storage.set('home',value)) throw new Error(t({en:'This browser could not save your home location.',pt:'Este navegador não conseguiu salvar sua localização.',es:'Este navegador no pudo guardar tu ubicación.'}));
}
async function resolvePlace(text, near=home()) {
  const q=String(text || '').trim();
  if(!q || /^(home|me|here|casa|mim|aqui|mi ubicación|my location|minha localização)$/i.test(q)) {
    if(home()) return home();
    throw new Error(t({en:'Set your home location first, or enter a place or coordinates.',pt:'Salve sua localização primeiro ou informe um local ou coordenadas.',es:'Guarda tu ubicación primero o escribe un lugar o coordenadas.'}));
  }
  const coords=q.match(/^(-?\d+(?:\.\d+)?)\s*[,;]\s*(-?\d+(?:\.\d+)?)$/);
  if(coords) {
    const lat=+coords[1],lon=+coords[2];
    if(Math.abs(lat)>90 || Math.abs(lon)>180) throw new Error(t({en:'Coordinates are outside the valid range.',pt:'Coordenadas fora do intervalo válido.',es:'Coordenadas fuera del rango válido.'}));
    return {lat,lon,label:`${lat},${lon}`};
  }
  const d=await data(), nq=norm(q).replace(/^(bairro|perto d[aoe]s?|near|na|no|em|in|at)\s+/,''), words=nq.split(' ').filter(w=>w.length>2),pad=x=>' '+x+' ';
  if(!nq) throw new Error(t({en:'Enter a place name.',pt:'Informe um local.',es:'Escribe un lugar.'}));
  let best=[],bestScore=0;
  for(const [pool,bonus] of [[d.plc,3],[d.svc,2],[d.str,0]]) for(const e of pool) {
    let score=0;
    const full=norm(e.name+(e.bairro?' ('+e.bairro+')':'')+(e.city?' · '+e.city:''));
    if(full===nq || e.n===nq) score=100;
    else if(e.n.startsWith(nq+' ')||e.n.endsWith(' '+nq)) score=85;
    else if(pad(e.n).includes(pad(nq))) score=70-Math.min(20,(e.n.length-nq.length)/3);
    else if(e.n.length>3 && pad(nq).includes(pad(e.n))) score=60;
    else if(words.length) {const hit=words.filter(w=>pad(e.n).includes(pad(w))).length/words.length;if(hit>=.67)score=40*hit;}
    if(!score || !Number.isFinite(e.lat) || !Number.isFinite(e.lon)) continue;
    score+=bonus;
    if(score>bestScore+.01) {best=[e];bestScore=score;} else if(Math.abs(score-bestScore)<=.01) best.push(e);
  }
  if(!best.length || bestScore<35) throw new Error(t({en:'Place not found. Try a neighborhood, street or lat,lon: ',pt:'Local não encontrado. Tente bairro, rua ou lat,lon: ',es:'Lugar no encontrado. Prueba un barrio, calle o lat,lon: '})+q);
  if(near) best.sort((a,b)=>km(a,near)-km(b,near));
  const p=best[0],label=p.name+(p.bairro?' ('+p.bairro+')':'')+(p.city?' · '+p.city:'');
  return {lat:p.lat,lon:p.lon,label,kind:p.kind,note:best.length>1?t({en:`${best.length} places share this name; using ${label}. Check this location.`,pt:`${best.length} locais têm esse nome; usando ${label}. Confira o local.`,es:`${best.length} lugares tienen este nombre; se usa ${label}. Comprueba el lugar.`}):''};
}
export async function suggestions(input,list,ctx) {
  const value=input.value, q=norm(value); list.replaceChildren();
  if(q.length<2) return;
  try {
    const d=await ctx.data(); if(input.value!==value || !input.isConnected) return;
    const seen=new Set();
    for(const p of (function*(){yield* d.plc;yield* d.str;})()) {
      if(!p.n.includes(q)) continue;
      const name=p.name+(p.bairro?' ('+p.bairro+')':'')+(p.city?' · '+p.city:'');
      if(seen.has(name)) continue; seen.add(name);
      const option=document.createElement('option'); option.value=name; list.append(option); if(seen.size>=30) break;
    }
  } catch { /* Coordinates still work when directory data is absent. */ }
}
export function kiwixPath(href,base='/kiwix/') {
  try {
    const url=new URL(href,new URL(base,location.origin));
    if(url.origin!==location.origin && !['localhost','127.0.0.1'].includes(url.hostname)) return null;
    const path=url.pathname.replace(/^\/kiwix(?=\/)/,'');
    if(!path.startsWith('/content/')) return null;
    return '/kiwix'+path+url.search+url.hash;
  } catch {return null;}
}
export function toast(message) {
  const el=document.getElementById('toast'); el.textContent=message;el.hidden=false;
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>{el.hidden=true;},5000);
}
export function setLang(value) {
  if(!langs.includes(value))return;
  lang=value; storage.set('lang',lang); shellText(); navigate(true);
}
const go=hash=>{location.hash=hash;};
function shellText() {
  document.documentElement.lang=lang;
  document.getElementById('language-label').textContent=t({en:'Language',pt:'Idioma',es:'Idioma'});
  for(const b of document.querySelectorAll('#app-menu [data-lang]'))b.setAttribute('aria-checked',String(b.dataset.lang===lang));
  document.getElementById('menu-lang').textContent=document.querySelector(`#app-menu [data-lang="${lang}"]`).textContent;
  document.getElementById('app-menu-btn').setAttribute('aria-label',t({en:'Menu: language, restart, stop',pt:'Menu: idioma, reiniciar, parar',es:'Menú: idioma, reiniciar, detener'}));
  const S=stopWords();
  document.getElementById('stop-label').textContent=S.button;
  for(const [id,k] of [['stop-title','title'],['stop-text','text'],['stop-go','go']])document.getElementById(id).textContent=S[k];
  document.getElementById('stop-cancel').textContent=t({en:'Cancel',pt:'Cancelar',es:'Cancelar'});
  document.querySelector('.skip-link').textContent=t({en:'Skip to content',pt:'Pular para o conteúdo',es:'Saltar al contenido'});
  const more=t({en:'More',pt:'Mais',es:'Más'}), navigation=t({en:'Main navigation',pt:'Navegação principal',es:'Navegación principal'});
  const item=id=>`<a href="#/${id}" data-page="${id}"><span class="nav-icon" aria-hidden="true">${icons[ids.indexOf(id)]}</span><span>${esc(t(titles[id]))}</span></a>`;
  for(const [target,entries] of [['menu',ids],['more-menu',ids.slice(5)],['bottom-bar',ids.slice(0,5)]]) {
    const menu=document.getElementById(target); menu.innerHTML=entries.map(item).join('');menu.setAttribute('aria-label',navigation);
  }
  document.getElementById('bottom-bar').insertAdjacentHTML('beforeend',`<button id="more-button" aria-haspopup="dialog"><span class="nav-icon" aria-hidden="true">•••</span><span>${more}</span></button>`);
  document.getElementById('more-button').onclick=()=>document.getElementById('more-dialog').showModal();
  document.getElementById('more-title').textContent=more;
  document.getElementById('close-more').setAttribute('aria-label',t({en:'Close',pt:'Fechar',es:'Cerrar'}));
  const R=restartWords();
  document.getElementById('restart-label').textContent=R.button;
  document.getElementById('restart-title').textContent=R.title;
  document.getElementById('restart-text').textContent=R.text;
  document.getElementById('restart-go').textContent=R.go;
  document.getElementById('restart-cancel').textContent=t({en:'Cancel',pt:'Cancelar',es:'Cancelar'});
  paintStatus(statusValue);
}
// ---- Restart the whole app (header button) and retry one program (startup bar) ----
function restartWords() {
  return t({
    en:{button:'Restart',title:'Restart the app',text:'Stops the AI, the library and the routes, then starts everything again from the drive. It takes about as long as when you first opened it. This page reconnects by itself.',go:'Restart now',wait:'Restarting… this page reconnects by itself.',back:'Back – reloading…',lost:"The app didn't come back. Start it again with the launcher on the drive (Start (Mac) / Start (Windows)).",retry:'Try again',retrying:'Starting again…',failed:'Could not restart'},
    pt:{button:'Reiniciar',title:'Reiniciar o app',text:'Para a IA, a biblioteca e as rotas e inicia tudo de novo a partir do pendrive. Leva mais ou menos o mesmo tempo que ao abrir pela primeira vez. Esta página se reconecta sozinha.',go:'Reiniciar agora',wait:'Reiniciando… esta página se reconecta sozinha.',back:'Voltou – recarregando…',lost:'O app não voltou. Inicie de novo pelo atalho no pendrive (Start (Mac) / Start (Windows)).',retry:'Tentar de novo',retrying:'Iniciando de novo…',failed:'Não foi possível reiniciar'},
    es:{button:'Reiniciar',title:'Reiniciar la app',text:'Detiene la IA, la biblioteca y las rutas y vuelve a iniciar todo desde la unidad. Tarda más o menos lo mismo que la primera vez. Esta página se reconecta sola.',go:'Reiniciar ahora',wait:'Reiniciando… esta página se reconecta sola.',back:'Volvió – recargando…',lost:'La app no volvió. Iníciela de nuevo con el lanzador de la unidad (Start (Mac) / Start (Windows)).',retry:'Reintentar',retrying:'Iniciando de nuevo…',failed:'No se pudo reiniciar'},
  });
}
async function restartApp() {
  const R=restartWords(), overlay=document.getElementById('restart-overlay'), msg=document.getElementById('restart-status');
  try { await api('/api/restart',{}); }
  catch(e) { toast(`${R.failed}: ${e.message}`); return; }
  msg.textContent=R.wait; overlay.hidden=false;
  const start=Date.now(); let wentDown=false;
  const ping=async()=>{ try{const r=await fetch('/api/status',{cache:'no-store'});return r.ok;}catch{return false;} };
  while(Date.now()-start<120000) {
    await new Promise(r=>setTimeout(r,1000));
    const up=await ping();
    if(!up)wentDown=true;
    if(up&&(wentDown||Date.now()-start>8000)){msg.textContent=R.back;location.reload();return;}
  }
  msg.textContent=R.lost;
}
// ---- Header menu (⚙): language, restart, stop ----
const menuBtn=document.getElementById('app-menu-btn'), appMenu=document.getElementById('app-menu');
function setMenu(open,focus) {
  appMenu.hidden=!open; menuBtn.setAttribute('aria-expanded',String(open));
  if(open&&focus)(appMenu.querySelector('[aria-checked=true]')||appMenu.querySelector('button')).focus();
}
menuBtn.addEventListener('click',()=>setMenu(appMenu.hidden,true));
document.addEventListener('click',e=>{if(!appMenu.hidden&&!e.target.closest('.header-tools'))setMenu(false);});
appMenu.addEventListener('keydown',e=>{
  const items=[...appMenu.querySelectorAll('button')], i=items.indexOf(document.activeElement);
  if(e.key==='Escape'){setMenu(false);menuBtn.focus();}
  else if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();items[(i+(e.key==='ArrowDown'?1:-1)+items.length)%items.length].focus();}
  else if(e.key==='Tab')setMenu(false);
});
appMenu.addEventListener('click',e=>{
  const b=e.target.closest('button'); if(!b)return;
  setMenu(false); menuBtn.focus();
  if(b.dataset.lang)setLang(b.dataset.lang);
  else if(b.id==='restart-app')document.getElementById('restart-dialog').showModal();
  else if(b.id==='stop-app')document.getElementById('stop-dialog').showModal();
});
function stopWords() {
  return t({
    en:{button:'Stop',title:'Stop the app',text:'Stops the AI, the library and the routes and closes the app. Then you can close this tab and eject the drive. To use it again, open the start script on the drive.',go:'Stop now',done:'Stopped. You can close this tab and eject the drive. To use it again, open the start script on the drive (Start (Mac) / Start (Windows) / Start (Linux)).',failed:'Could not stop'},
    pt:{button:'Parar',title:'Parar o app',text:'Para a IA, a biblioteca e as rotas e fecha o app. Depois você pode fechar esta aba e ejetar o pendrive. Para usar de novo, abra o atalho de início no pendrive.',go:'Parar agora',done:'Parado. Você pode fechar esta aba e ejetar o pendrive. Para usar de novo, abra o atalho de início no pendrive (Start (Mac) / Start (Windows) / Start (Linux)).',failed:'Não foi possível parar'},
    es:{button:'Detener',title:'Detener la app',text:'Detiene la IA, la biblioteca y las rutas y cierra la app. Después puede cerrar esta pestaña y expulsar la unidad. Para usarla de nuevo, abra el lanzador de la unidad.',go:'Detener ahora',done:'Detenida. Puede cerrar esta pestaña y expulsar la unidad. Para usarla de nuevo, abra el lanzador de la unidad (Start (Mac) / Start (Windows) / Start (Linux)).',failed:'No se pudo detener'},
  });
}
async function stopApp() {
  const S=stopWords(), overlay=document.getElementById('restart-overlay'), msg=document.getElementById('restart-status');
  try { await api('/api/stop',{}); }
  catch(e) { toast(`${S.failed}: ${e.message}`); return; }
  overlay.classList.add('stopped'); msg.textContent=S.done; overlay.hidden=false;
}
document.getElementById('stop-dialog').addEventListener('close',e=>{if(e.target.returnValue==='go')stopApp();});
document.getElementById('restart-dialog').addEventListener('close',e=>{if(e.target.returnValue==='go')restartApp();});
document.getElementById('startup').addEventListener('click',async e=>{
  const b=e.target.closest('[data-retry]'); if(!b)return;
  const R=restartWords(); b.disabled=true; b.textContent=R.retrying;
  try { await api('/api/service/restart',{name:b.dataset.retry}); paintStatus(await status(true)); }
  catch(err) { toast(`${R.failed}: ${err.message}`); b.disabled=false; b.textContent=R.retry; }
});
// A status value, or "starting" while its program is still booting (library/routes report only up/down).
export function serviceOf(s, key) {
  const boot=s?.startup?.[key==='model'?'ai':key]?.state, value=s?.[key];
  return boot==='starting'&&serviceState(value)!=='up'?{state:'starting'}:value;
}
export function serviceState(value) {
  if(value===true) return 'up'; if(value===false || value==null) return 'down';
  const state=typeof value==='object'?value.state:value;
  return ['up','ready','running'].includes(state)?'up':['loading','starting'].includes(state)?'loading':'down';
}
export function stateLabel(value) {
  return t({en:{up:'Ready',down:'Unavailable',loading:'Loading…'},pt:{up:'Pronto',down:'Indisponível',loading:'Carregando…'},es:{up:'Listo',down:'No disponible',loading:'Cargando…'}})[serviceState(value)];
}
// Menu items whose program is still starting: a spinner; Assistant and Library can't be used yet, so they're disabled.
// (Directions keeps working: the map doesn't need the routing service.)
const navNeeds={assistant:['model',true],library:['library',true],map:['routes',false]};
function paintNav(s) {
  for(const [page,[key,block]] of Object.entries(navNeeds)) for(const a of document.querySelectorAll(`[data-page="${page}"]`)) {
    const loading=!!s&&serviceState(serviceOf(s,key))==='loading';
    a.classList.toggle('nav-wait',loading);
    if(loading&&block){a.setAttribute('aria-disabled','true');a.title=t({en:'Starting… one moment',pt:'Iniciando… um momento',es:'Iniciando… un momento'});}
    else {a.removeAttribute('aria-disabled');a.removeAttribute('title');}
  }
}
document.addEventListener('click',e=>{
  const a=e.target.closest?.('a[aria-disabled="true"][data-page]'); if(!a)return;
  e.preventDefault(); toast(t({en:`${t(titles[a.dataset.page])} is still starting. It opens as soon as it's ready.`,pt:`${t(titles[a.dataset.page])} ainda está iniciando. Abre assim que estiver pronto.`,es:`${t(titles[a.dataset.page])} todavía se está iniciando. Se abre en cuanto esté listo.`}));
},true);
function paintStatus(s) {
  paintStartup(s); paintNav(s);
  document.getElementById('kit-place').textContent=placeName(s?.config);
  document.getElementById('status-pills').innerHTML=[['AI',serviceOf(s,'model')],['library',serviceOf(s,'library')],['routes',serviceOf(s,'routes')]].map(([id,value])=>`<span class="pill ${serviceState(value)}"><i aria-hidden="true"></i>${id==='AI'?t({en:'AI',pt:'IA',es:'IA'}):t(id==='library'?titles.library:{en:'Routes',pt:'Rotas',es:'Rutas'})}: ${stateLabel(value)}</span>`).join('');
}
// Startup panel: one bar per background program while it starts, from /api/status → startup
// ({library|routes|ai: {state, elapsed, expected}}). Shown only if something was starting since the page opened.
let startupSeen=false, startupHideAt=0, startupTimer=null;
const mmss=s=>{s=Math.max(0,Math.round(s));return s<60?`${s}s`:`${Math.floor(s/60)}:${String(s%60).padStart(2,'0')}`;};
function paintStartup(s) {
  const el=document.getElementById('startup'), boot=s?.startup||{};
  const order=['library','routes','ai'].filter(k=>boot[k]);
  const busy=order.some(k=>boot[k].state==='starting');
  if(busy){startupSeen=true;startupHideAt=0;}
  if(!startupSeen||!order.length){el.hidden=true;return;}
  const failed=order.some(k=>boot[k].state==='failed');
  if(!busy&&!failed&&!startupHideAt)startupHideAt=Date.now()+5000;
  if(startupHideAt&&Date.now()>startupHideAt){el.hidden=true;startupSeen=false;clearInterval(startupTimer);startupTimer=null;return;}
  const names={library:titles.library,routes:{en:'Routes',pt:'Rotas',es:'Rutas'},ai:{en:'AI assistant',pt:'Assistente de IA',es:'Asistente de IA'}};
  const since=(Date.now()-statusAt)/1000, ready=order.filter(k=>boot[k].state==='ready').length;
  const rows=order.map(k=>{
    const b=boot[k], el2=b.state==='starting'?b.elapsed+since:b.elapsed, exp=Math.max(b.expected,1);
    let pct, note;
    if(b.state==='ready'){pct=100;note=t({en:`Ready in ${mmss(el2)}`,pt:`Pronto em ${mmss(el2)}`,es:`Listo en ${mmss(el2)}`});}
    else if(b.state==='failed'){pct=100;note=t({en:"Didn't start – see 🩺 Drive › Diagnostics",pt:'Não iniciou – veja 🩺 Drive › Diagnóstico',es:'No se inició – ver 🩺 Drive › Diagnóstico'});}
    else if(el2<exp){pct=Math.min(95,el2/exp*100);const left=exp-el2;note=t({en:`${mmss(el2)} · about ${mmss(left)} left`,pt:`${mmss(el2)} · faltam cerca de ${mmss(left)}`,es:`${mmss(el2)} · quedan unos ${mmss(left)}`});}
    else {pct=95;note=b.measured?t({en:`${mmss(el2)} · taking longer than last time…`,pt:`${mmss(el2)} · demorando mais que da última vez…`,es:`${mmss(el2)} · tarda más que la última vez…`})
                                  :t({en:`${mmss(el2)} · almost there…`,pt:`${mmss(el2)} · quase lá…`,es:`${mmss(el2)} · casi listo…`});}
    const retry=b.state==='failed'?` <button type="button" class="boot-retry" data-retry="${k}">${esc(restartWords().retry)}</button>`:'';
    return `<div class="boot-row ${b.state}"><span class="boot-name">${b.state==='ready'?'✓':b.state==='failed'?'✕':'⏳'} ${esc(t(names[k]))}</span><span class="boot-bar"><i style="width:${pct.toFixed(1)}%"></i></span><span class="boot-note">${esc(note)}${retry}</span></div>`;
  }).join('');
  const head=busy?t({en:`Starting up from the drive… ${ready} of ${order.length} ready`,pt:`Iniciando a partir do pendrive… ${ready} de ${order.length} prontos`,es:`Iniciando desde la unidad… ${ready} de ${order.length} listos`})
                 :failed?t({en:'Something didn\'t start',pt:'Algo não iniciou',es:'Algo no se inició'}):t({en:'Everything is ready',pt:'Tudo pronto',es:'Todo listo'});
  const hint=busy?`<small>${esc(t({en:'Big files load straight from the USB stick. Pages that need them work as soon as they show ✓.',pt:'Arquivos grandes carregam direto do pendrive. As páginas que dependem deles funcionam assim que aparecer ✓.',es:'Los archivos grandes se cargan directo desde la unidad USB. Las páginas que los usan funcionan cuando aparece ✓.'}))}</small>`:'';
  el.innerHTML=`<div class="boot-head"><strong>${esc(head)}</strong>${hint}</div>${rows}`;
  el.hidden=false;
  if(!startupTimer)startupTimer=setInterval(()=>paintStartup(statusValue),1000);
}
async function navigate(force) {   // force=true: re-render even if the page could update() in place
  const ticket=++routeId;
  document.getElementById('more-dialog').close();
  const [raw,query='']=location.hash.replace(/^#\/?/,'').split('?'); const path=raw==='phone'?'tips':raw; const id=ids.includes(path)?path:'home';   // #/phone: the page before Tips
  // A page with update() handles its own params (e.g. Library history): no re-render, no flash.
  if(force!==true && activeId===id && activePage?.update){activePage.update(new URLSearchParams(query));return;}
  for(const a of document.querySelectorAll('[data-page]')) {if(a.dataset.page===id)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');}
  const more=document.getElementById('more-button'); if(ids.indexOf(id)>=5)more.setAttribute('aria-current','page');else more.removeAttribute('aria-current');
  activePage?.destroy?.(); activePage=null; activeId=id;
  const page=document.getElementById('page');page.className='';page.replaceChildren();page.setAttribute('aria-busy','true');
  const mount=document.createElement('div'); mount.className='page-content';page.append(mount);
  document.title=t(titles[id])+' · Survival Drive';
  let module;
  try { module=(await import(`./pages/${id}.js`)).default; }
  catch {
    if(ticket!==routeId)return;
    mount.innerHTML=`<h1>${esc(t(titles[id]))}</h1><p class="empty">${esc(t({en:'Coming soon',pt:'Em breve',es:'Próximamente'}))}</p>`;
    page.setAttribute('aria-busy','false');page.focus();return;
  }
  if(ticket!==routeId)return;
  activePage=module; if(module.wide)mount.classList.add('page-wide');
  try { await module.render(mount,{lang,t,api,status,data,go,params:new URLSearchParams(query),home,resolvePlace,km,toast}); }
  catch(e) {
    if(ticket!==routeId)return;
    module.destroy?.();activePage=null;
    mount.replaceChildren(); const h=document.createElement('h1');h.textContent=t(titles[id]);const p=document.createElement('p');p.className='error';p.setAttribute('role','alert');p.textContent=e.message;
    const retry=document.createElement('button');retry.textContent=t({en:'Try again',pt:'Tentar novamente',es:'Reintentar'});retry.onclick=navigate;mount.append(h,p,retry);
  }
  finally { if(ticket===routeId){page.setAttribute('aria-busy','false');page.focus({preventScroll:true});} }
}
async function poll() {
  try {paintStatus(await status(true));} catch {paintStatus(null);}
  const starting=Object.values(statusValue?.startup||{}).some(b=>b.state==='starting');
  setTimeout(poll,starting?2000:statusValue?.model?.state==='ready'?15000:3000);
}
async function boot() {
  try {await status();} catch {}
  const saved=storage.get('lang');lang=langs.includes(saved)?saved:[shortLang(navigator.language),shortLang(statusValue?.config?.lang),'en'].find(v=>langs.includes(v));
  shellText();
  document.querySelector('.skip-link').onclick=e=>{e.preventDefault();document.getElementById('page').focus();};
  document.getElementById('close-more').onclick=()=>document.getElementById('more-dialog').close();
  window.addEventListener('hashchange',navigate);await navigate();poll();
}
boot();
