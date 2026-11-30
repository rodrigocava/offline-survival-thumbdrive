import {esc,norm,categoryLabel} from '../app.js';
let cleanup=()=>{};
export default {
 id:'services',icon:'✚',title:{en:'Services',pt:'Serviços',es:'Servicios'},destroy(){cleanup();},
 async render(el,ctx){
  const tr=(en,pt,es)=>ctx.t({en,pt,es});let disposed=false,timer;cleanup=()=>{disposed=true;clearTimeout(timer);};
  el.innerHTML=`<h1>${tr('Nearby services','Serviços próximos','Servicios cercanos')}</h1><p class="muted">${tr('OpenStreetMap directory. Hours and phone numbers may have changed.','Diretório OpenStreetMap. Horários e telefones podem ter mudado.','Directorio OpenStreetMap. Los horarios y teléfonos pueden haber cambiado.')}</p><div class="card filters"><div class="field"><label for="service-search">${tr('Name, address or area','Nome, endereço ou bairro','Nombre, dirección o zona')}</label><input type="search" id="service-search"></div><div class="field"><label for="category">${tr('Category','Categoria','Categoría')}</label><select id="category"></select></div><label class="check"><input type="checkbox" id="open24"> ${tr('Open 24h','Aberto 24h','Abierto 24h')}</label></div><p id="service-count" role="status"></p><p id="distance-note" class="muted"></p><div id="services-list" class="service-list"></div><button id="show-more" hidden>${tr('Show more','Mostrar mais','Mostrar más')}</button>`;
  const $=s=>el.querySelector(s),d=await ctx.data();if(disposed)return;
  $('#category').innerHTML=`<option value="">${tr('All categories','Todas as categorias','Todas las categorías')}</option>`+Object.entries(d.categories || {}).map(([key,label])=>`<option value="${esc(key)}">${esc(categoryLabel(key,d))}</option>`).join('');
  $('#category').value=ctx.params.get('cat') || '';
  $('#distance-note').textContent=ctx.home()?tr('Sorted by straight-line distance from ','Por distância em linha reta de ','Por distancia en línea recta desde ')+ctx.home().label:tr('Save a home location on Home to sort by distance.','Salve sua localização no Início para ordenar por distância.','Guarda tu ubicación en Inicio para ordenar por distancia.');
  const home=ctx.home();const services=d.svc.map(s=>({...s,search:norm([s.name,s.addr,s.bairro,s.city].join(' ')),distance:home?ctx.km(home,s):null}));
  services.sort((a,b)=>home?a.distance-b.distance:String(a.name).localeCompare(String(b.name),ctx.lang));
  let limit=200,filtered=[];
  function draw(reset=true){
   if(reset){limit=200;const q=norm($('#service-search').value),cat=$('#category').value,open=$('#open24').checked;
    filtered=services.filter(s=>(!cat||s.cat===cat)&&(!q||s.search.includes(q))&&(!open||/24h|24\/7/i.test(s.flags)));}
   $('#service-count').textContent=`${Math.min(limit,filtered.length)} / ${filtered.length} · ${d.data_date || ''}`;
   $('#services-list').innerHTML=filtered.slice(0,limit).map(s=>`<article class="card service"><div class="page-heading"><h2>${esc(s.name)}</h2>${s.distance!=null?`<strong>${s.distance.toFixed(1)} km</strong>`:''}</div><div class="tags"><span>${esc(categoryLabel(s.cat,d))}</span>${s.flags?`<span>${esc(s.flags)}</span>`:''}</div><p>${esc(s.addr || tr('Address unavailable','Endereço indisponível','Dirección no disponible'))}${s.bairro?'<br>'+esc(s.bairro):''}${s.city?' · '+esc(s.city):''}</p><div class="actions">${s.phone?`<a class="button" href="tel:${esc(String(s.phone).replace(/[^+\d*#,;]/g,''))}">${esc(s.phone)}</a>`:''}<a class="button" href="#/map?${esc(new URLSearchParams({to:`${s.lat},${s.lon}`,label:s.name}).toString())}">${tr('Route here','Rota até aqui','Ruta hasta aquí')}</a></div></article>`).join('') || `<p class="empty">${tr('No matching services. Try another category or search.','Nenhum serviço encontrado. Tente outra categoria ou busca.','No se encontraron servicios. Prueba otra categoría o búsqueda.')}</p>`;
   $('#show-more').hidden=filtered.length<=limit;
  }
  $('#service-search').oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>draw(),120);};$('#category').onchange=()=>draw();$('#open24').onchange=()=>draw();
  $('#show-more').onclick=()=>{limit+=200;draw(false);};draw();
 }
};
