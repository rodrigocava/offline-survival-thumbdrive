import {esc,suggestions} from '../app.js';
let cleanup=()=>{};
export default {
 id:'map',icon:'🧭',title:{en:'Directions',pt:'Rotas',es:'Rutas'},destroy(){cleanup();},
 async render(el,ctx){
  const tr=(en,pt,es)=>ctx.t({en,pt,es});let disposed=false,request=0;
  cleanup=()=>{disposed=true;request++;};
  el.innerHTML=`<h1>${tr('Directions','Rotas','Rutas')}</h1><p class="muted">${tr('Offline turn-by-turn directions. No live traffic.','Rotas offline passo a passo. Sem trânsito em tempo real.','Rutas sin conexión paso a paso. Sin tráfico en tiempo real.')}</p>
  <form id="route-form" class="card"><div class="grid route-fields">${[['from',tr('From','De','Desde')],['to',tr('To','Até','Hasta')]].map(([id,label])=>`<div class="field"><label for="${id}">${label}</label><input id="${id}" list="${id}-suggestions" autocomplete="off" placeholder="${tr('Place or lat,lon','Local ou lat,lon','Lugar o lat,lon')}" required><datalist id="${id}-suggestions"></datalist><button type="button" data-home="${id}">${tr('Use my home','Usar minha localização','Usar mi ubicación')}</button></div>`).join('')}</div>
  <div class="input-row"><label for="mode">${tr('Travel mode','Como ir','Cómo ir')}</label><select id="mode"><option value="foot">${tr('Walk','A pé','A pie')}</option><option value="bike">${tr('Bike','Bicicleta','Bicicleta')}</option><option value="car">${tr('Car','Carro','Coche')}</option></select><button class="primary" id="route-submit">${tr('Get directions','Calcular rota','Calcular ruta')}</button></div></form>
  <div id="route-result" aria-live="polite"></div><div class="map-placeholder" role="img" aria-label="${tr('Offline map coming soon','Mapa offline em breve','Mapa sin conexión próximamente')}">🧭 <span>${tr('Offline map coming soon','Mapa offline em breve','Mapa sin conexión próximamente')}</span></div>`;
  const $=s=>el.querySelector(s);let fromHome=false,toHome=false;
  for(const id of ['from','to']){
   const input=$('#'+id);input.value=ctx.params.get(id) || '';
   input.oninput=()=>{if(id==='from')fromHome=false;else toHome=false;suggestions(input,$('#'+id+'-suggestions'),ctx);};
  }
  if(!$('#from').value && ctx.home()){fromHome=true;$('#from').value=ctx.home().label;}
  for(const button of el.querySelectorAll('[data-home]'))button.onclick=()=>{
   const h=ctx.home();if(!h)return ctx.toast(tr('Save your home location on Home first.','Salve sua localização na página Início.','Guarda tu ubicación en Inicio primero.'));
   $('#'+button.dataset.home).value=h.label;if(button.dataset.home==='from')fromHome=true;else toHome=true;
  };
  async function route(e){
   e?.preventDefault();const ticket=++request;$('#route-submit').disabled=true;$('#route-result').textContent=tr('Finding a route…','Calculando rota…','Calculando ruta…');
   try{
    const a=fromHome?ctx.home():await ctx.resolvePlace($('#from').value), b=toHome?ctx.home():await ctx.resolvePlace($('#to').value,a);
    const params=new URLSearchParams({from:`${a.lat},${a.lon}`,to:`${b.lat},${b.lon}`,mode:$('#mode').value,lang:{pt:'pt-BR',en:'en-US',es:'es'}[ctx.lang]});
    const r=await ctx.api('/api/route?'+params);if(disposed||ticket!==request)return;
    if(!Array.isArray(r.steps))throw new Error(tr('No route found','Rota não encontrada','Ruta no encontrada'));
    $('#route-result').innerHTML=`<section class="card"><h2>${esc(($('#to').value===ctx.params.get('to') && ctx.params.get('label')) || b.label)}</h2><p>${esc(a.label)} → ${esc(b.label)}</p><p class="route-summary">${(r.distance_m/1000).toFixed(1)} km · ${Math.max(1,Math.round(r.time_s/60))} min</p>${[a.note,b.note].filter(Boolean).map(n=>`<p class="notice">${esc(n)}</p>`).join('')}<ol class="route-steps">${r.steps.map(s=>`<li>${esc(s.text)}${s.distance_m>0?` <small class="muted">(${s.distance_m>=1000?(s.distance_m/1000).toFixed(1)+' km':Math.round(s.distance_m)+' m'})</small>`:''}</li>`).join('')}</ol></section>`;
   }catch(e){if(!disposed&&ticket===request){$('#route-result').className='error';$('#route-result').textContent=e.message;}}
   finally{if(!disposed&&ticket===request)$('#route-submit').disabled=false;}
  }
  $('#route-form').onsubmit=e=>{$('#route-result').className='';route(e);};
  if($('#from').value && $('#to').value)await route();
 }
};
