import {esc, suggestions, storage} from '../app.js';
import {createMap} from './map-view.js';

let cleanup = () => {};
export default {
 id:'map', icon:'🧭', title:{en:'Directions',pt:'Rotas',es:'Rutas'},
 destroy() { cleanup(); },
 async render(el, ctx) {
  const tr = (en,pt,es) => ctx.t({en,pt,es});
  let disposed = false, request = 0, view = null, lastRoute = null;
  const controller = new AbortController(), selected = {from:null,to:null};
  cleanup = () => { disposed = true; request++; controller.abort(); view?.destroy(); };
  el.innerHTML = `<h1>${tr('Directions','Rotas','Rutas')}</h1>
   <p class="muted">${tr('Offline turn-by-turn directions. No live traffic.','Rotas offline passo a passo. Sem trânsito em tempo real.','Rutas sin conexión paso a paso. Sin tráfico en tiempo real.')}</p>
   <div class="directions-layout"><div class="directions-panel">
    <form id="route-form" class="card">
     <div class="grid route-fields">${[['from',tr('From','De','Desde')],['to',tr('To','Até','Hasta')]].map(([id,label]) => `
      <div class="field"><label for="${id}">${label}</label>
       <input id="${id}" list="${id}-suggestions" aria-describedby="${id}-label" autocomplete="off" placeholder="${tr('Place or lat,lon','Local ou lat,lon','Lugar o lat,lon')}" required>
       <datalist id="${id}-suggestions"></datalist><small id="${id}-label"></small>
       <button type="button" data-home="${id}">${tr('Use my home','Usar minha localização','Usar mi ubicación')}</button>
      </div>`).join('')}
     </div>
     <div class="field"><label for="mode">${tr('Travel mode','Como ir','Cómo ir')}</label>
      <select id="mode"><option value="foot">${tr('Walk','A pé','A pie')}</option><option value="bike">${tr('Bike','Bicicleta','Bicicleta')}</option><option value="car">${tr('Car','Carro','Coche')}</option></select>
     </div>
     <button class="primary" id="route-submit">${tr('Get directions','Calcular rota','Calcular ruta')}</button>
     <label class="check map-services-toggle"><input type="checkbox" id="map-services"> ${tr('Show services on the map','Mostrar serviços no mapa','Mostrar servicios en el mapa')}</label>
    </form>
    <div id="route-result" aria-live="polite"></div>
   </div><div class="directions-map" role="region" aria-label="${tr('Offline street map','Mapa de ruas offline','Mapa de calles sin conexión')}"></div></div>`;
  const $ = selector => el.querySelector(selector);
  const toggle = $('#map-services'); toggle.checked = storage.get('map.services',true) !== false;
  toggle.onchange = () => { storage.set('map.services',toggle.checked); view?.showServices(toggle.checked); };
  function restoreMarkers() {
   for (const kind of ['from','to']) if (selected[kind]) {
    const p = selected[kind]; view?.setMarker(kind,p.lat,p.lon,p.label);
   }
  }
  function invalidate() {
   request++; lastRoute = null; view?.clearRoute();
   $('#route-submit').disabled = false;
   $('#route-result').removeAttribute('aria-busy');
   $('#route-result').className = ''; $('#route-result').replaceChildren();
  }
  function setPoint(kind, point, coordinates = true) {
   if (disposed) return;
   invalidate(); selected[kind] = point;
   $('#'+kind).value = coordinates ? `${point.lat},${point.lon}` : point.label;
   $('#'+kind+'-label').textContent = point.label;
   restoreMarkers();
  }
  for (const id of ['from','to']) {
   const input = $('#'+id); input.value = ctx.params.get(id) || '';
   input.oninput = () => {
    selected[id] = null; $('#'+id+'-label').textContent = '';
    invalidate(); restoreMarkers(); suggestions(input,$('#'+id+'-suggestions'),ctx);
   };
  }
  if ($('#to').value && ctx.params.get('label')) $('#to-label').textContent = ctx.params.get('label');
  if (!$('#from').value && ctx.home()) setPoint('from',ctx.home(),false);
  for (const button of el.querySelectorAll('[data-home]')) button.onclick = () => {
   const h = ctx.home();
   if (!h) return ctx.toast(tr('Save your home location on Home first.','Salve sua localização na página Início.','Guarda tu ubicación en Inicio primero.'));
   setPoint(button.dataset.home,h,false);
  };
  $('#mode').onchange = () => { invalidate(); restoreMarkers(); };
  // Loading the street map must never delay routing or coordinate entry.
  createMap($('.directions-map'),ctx,{showServices:toggle.checked,signal:controller.signal,onSelect:(kind,point)=>{
   setPoint(kind,point);
   if ($('#from').value && $('#to').value) route();   // picked on the map: show the new route right away
  }}).then(created => {
   if (disposed) { created?.destroy(); return; }
   view = created;
   view?.showServices(toggle.checked);
   if (lastRoute) view?.showRoute(lastRoute.shape,lastRoute.from,lastRoute.to);
   else restoreMarkers();
  });
  async function route(event) {
   event?.preventDefault(); const ticket = ++request;
   lastRoute = null; view?.clearRoute(); restoreMarkers();
   $('#route-submit').disabled = true;
   const result = $('#route-result'); result.className = ''; result.setAttribute('aria-busy','true');
   result.textContent = tr('Finding a route…','Calculando rota…','Calculando ruta…');
   const stale = () => disposed || ticket !== request;
   try {
    const a = selected.from || await ctx.resolvePlace($('#from').value);
    if (stale()) return;
    const b = selected.to || await ctx.resolvePlace($('#to').value,a);
    if (stale()) return;
    const toLabel = $('#to-label').textContent;
    if (toLabel) b.label = toLabel;
    const params = new URLSearchParams({from:`${a.lat},${a.lon}`,to:`${b.lat},${b.lon}`,
     mode:$('#mode').value,lang:{pt:'pt-BR',en:'en-US',es:'es'}[ctx.lang] || 'en-US'});
    const r = await ctx.api('/api/route?' + params);
    if (stale()) return;
    if (!Array.isArray(r.steps)) throw new Error(tr('No route found','Rota não encontrada','Ruta no encontrada'));
    result.innerHTML = `<section class="card"><h2>${esc(b.label)}</h2>
     <p>${esc(a.label)} → ${esc(b.label)}</p>
     <p class="route-summary">${(r.distance_m/1000).toFixed(1)} km · ${Math.max(1,Math.round(r.time_s/60))} min</p>
     ${[a.note,b.note].filter(Boolean).map(n => `<p class="notice">${esc(n)}</p>`).join('')}
     <ol class="route-steps">${r.steps.map(s => `<li>${esc(s.text)}${s.distance_m>0 ? ` <small class="muted">(${s.distance_m>=1000 ? (s.distance_m/1000).toFixed(1)+' km' : Math.round(s.distance_m)+' m'})</small>` : ''}</li>`).join('')}</ol></section>`;
    lastRoute = {shape:r.shape,from:a,to:b}; view?.showRoute(r.shape,a,b);
   } catch (error) {
    if (!stale()) { result.className = 'error'; result.textContent = error.message; }
   } finally {
    if (!stale()) { $('#route-submit').disabled = false; result.removeAttribute('aria-busy'); }
   }
  }
  $('#route-form').onsubmit = route;
  if ($('#from').value && $('#to').value) await route();
 }
};
