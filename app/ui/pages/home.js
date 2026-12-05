import {esc,placeName,setHome,suggestions,serviceState,serviceOf,stateLabel} from '../app.js';
import {openPrintKit} from './printkit.js';
let cleanup=()=>{};
export default {
 id:'home',icon:'⌂',title:{en:'Home',pt:'Início',es:'Inicio'},destroy(){cleanup();},
 async render(el,ctx){
  const tr=(en,pt,es)=>ctx.t({en,pt,es}); let disposed=false;
  el.innerHTML=`<h1>${tr('Ready when you need it','Pronto quando precisar','Listo cuando lo necesites')}</h1><p class="muted" id="home-place"></p>
  <section aria-labelledby="emergency-title"><h2 id="emergency-title">${tr('Emergency numbers','Números de emergência','Números de emergencia')}</h2><div class="grid emergency-grid" id="emergency-numbers" aria-live="polite">${tr('Loading…','Carregando…','Cargando…')}</div></section>
  <section><h2>${tr('Go straight to…','Acesso rápido','Acceso rápido')}</h2><div class="grid quick-actions"><a class="card action" href="#/services?cat=hospital">✚ ${tr('Nearest hospital','Hospital mais próximo','Hospital más cercano')}</a><a class="card action" href="#/map">🧭 ${tr('Directions','Rotas','Rutas')}</a><a class="card action" href="#/assistant">💬 ${tr('Ask the assistant','Pergunte ao assistente','Pregunta al asistente')}</a><a class="card action" href="#/tips" id="home-print">🖨 ${tr('Print the paper kit','Imprimir o kit em papel','Imprimir el kit en papel')}</a></div></section>
  <section><h2>${tr('Quick guides','Guias rápidos','Guías rápidas')}</h2><div class="pills quick-guides">${[['call-for-help','📞',tr('Calling for help','Pedir ajuda','Pedir ayuda')],['cpr','❤️',tr('CPR','RCP','RCP')],['bleeding','🩸',tr('Severe bleeding','Sangramento grave','Sangrado grave')],['choking','😮',tr('Choking','Engasgo','Atragantamiento')],['burns','🔥',tr('Burns','Queimaduras','Quemaduras')],['fire','🚒',tr('Fire','Incêndio','Incendio')],['flood','🌊',tr('Flood','Enchente','Inundación')],['power-outage','🔦',tr('Power cut','Falta de energia','Corte de luz')],['safe-water','💧',tr('Safe water','Água segura','Agua segura')]].map(([id,icon,label])=>`<a class="pill guide-link" href="#/tips?s=${id}">${icon} ${label}</a>`).join('')}</div></section>
  <section><h2>${tr('On this drive','Neste pendrive','En este USB')}</h2><div id="home-status" class="grid" aria-live="polite"></div></section>
  <section class="card"><h2>${tr('Your home location','Sua localização habitual','Tu ubicación habitual')}</h2><p class="muted">${tr('Used for nearby services and route starts. Saved only in this browser.','Usada para serviços próximos e início das rotas. Salva apenas neste navegador.','Se usa para servicios cercanos e inicio de rutas. Se guarda solo en este navegador.')}</p>
  <form id="home-form"><label for="home-input">${tr('Neighborhood, street or lat,lon','Bairro, rua ou lat,lon','Barrio, calle o lat,lon')}</label><div class="input-row"><input id="home-input" list="home-places" autocomplete="off" required><button class="primary">${tr('Save home','Salvar localização','Guardar ubicación')}</button></div><datalist id="home-places"></datalist></form><p id="saved-home" role="status"></p></section>`;
  const $=s=>el.querySelector(s), input=$('#home-input');$('#home-print').onclick=e=>{e.preventDefault();openPrintKit(ctx);};input.value=ctx.home()?.label || '';
  const showHome=()=>{$('#saved-home').textContent=ctx.home()?`${ctx.home().label} · ${ctx.home().lat}, ${ctx.home().lon}`:tr('No home location saved. Distances need a starting point.','Sem localização salva. As distâncias precisam de um ponto inicial.','Sin ubicación guardada. Las distancias necesitan un punto de partida.');};showHome();
  input.oninput=()=>suggestions(input,$('#home-places'),ctx);
  $('#home-form').onsubmit=async e=>{e.preventDefault();const b=e.submitter || $('#home-form button');b.disabled=true;try{const h=await ctx.resolvePlace(input.value);if(disposed)return;setHome(h);input.value=h.label;showHome();ctx.toast(h.note || tr('Home location saved','Localização salva','Ubicación guardada'));}catch(e){if(!disposed)$('#saved-home').textContent=e.message;}finally{b.disabled=false;}};
  async function update(){
   try{const s=await ctx.status();if(disposed)return;$('#home-place').textContent=placeName(s.config);
    $('#home-status').innerHTML=[
     [tr('AI assistant','Assistente IA','Asistente IA'),serviceOf(s,'model')], [tr('Library','Biblioteca','Biblioteca'),serviceOf(s,'library')],[tr('Routes','Rotas','Rutas'),serviceOf(s,'routes')],
     [tr('Services data','Dados de serviços','Datos de servicios'),s.data]
    ].map(([label,value])=>`<div class="card"><h3>${esc(label)}</h3><span class="pill ${serviceState(value)}">${esc(stateLabel(value))}</span></div>`).join('')+`<div class="card"><h3>${tr('App version','Versão do app','Versión de la app')}</h3>${esc(s.app_version || '—')}</div>`;
   }catch(e){if(!disposed)$('#home-status').textContent=e.message;}
  }
  const timer=setInterval(update,5000);cleanup=()=>{disposed=true;clearInterval(timer);};
  await Promise.allSettled([update(),(async()=>{try{
   const e=await ctx.api('/api/emergency?lang='+ctx.lang);if(disposed)return;
   $('#emergency-numbers').innerHTML=(e.numbers || []).map(n=>`<a class="emergency-call" href="tel:${esc(String(n.number).replace(/[^+\d*#]/g,''))}"><strong>${esc(n.number)}</strong><span>${esc(n.label)}</span>${n.note?`<small>${esc(n.note)}</small>`:''}</a>`).join('') || tr('No emergency numbers configured. Check your local emergency service.','Nenhum número configurado. Consulte o serviço de emergência local.','No hay números configurados. Consulta el servicio local de emergencias.');
  }catch(e){if(!disposed)$('#emergency-numbers').textContent=e.message;}})()]);
 }
};
