// All map assets are served by this drive. No style or geocoding service is used.
let assetsPromise, protocol;
const colors = {
 hospital:'#e44755', urgent:'#ef8435', ubs:'#27aa91', pharmacy:'#a569dc',
 fire:'#cc4b19', police:'#3986d7', civil:'#b09b23', shelter:'#d75da1', water:'#20b6d0'
};
const categoryNames = {
 hospital:['Hospital','Hospital','Hospital'], urgent:['Urgent care','Pronto atendimento','Urgencias'],
 ubs:['Health clinic','Unidade de saúde','Centro de salud'], pharmacy:['Pharmacy','Farmácia','Farmacia'],
 fire:['Fire station','Bombeiros','Bomberos'], police:['Police','Polícia','Policía'],
 civil:['Civil defense','Defesa civil','Protección civil'], shelter:['Shelter','Abrigo','Refugio'],
 water:['Water','Água','Agua']
};

function loadAssets() {
 if (!assetsPromise) assetsPromise = (async () => {
  const cssURL = new URL('/vendor/maplibre-gl.css', location.origin).href;
  let link = Array.from(document.querySelectorAll('link[rel="stylesheet"]')).find(el => el.href === cssURL);
  const css = new Promise((resolve, reject) => {
   if (link?.sheet) return resolve();
   if (!link) { link = document.createElement('link'); link.rel = 'stylesheet'; link.href = cssURL; }
   link.addEventListener('load', resolve, {once:true});
   link.addEventListener('error', () => { link.remove(); reject(new Error('Map stylesheet unavailable')); }, {once:true});
   if (!link.isConnected) document.head.append(link);
  });
  const pm = globalThis.pmtiles ? Promise.resolve() : new Promise((resolve, reject) => {
   const script = document.createElement('script');
   script.src = '/vendor/pmtiles.js';
   script.onload = resolve;
   script.onerror = () => { script.remove(); reject(new Error('PMTiles unavailable')); };
   document.head.append(script);
  });
  const [gl, basemap] = await Promise.all([
   import('/vendor/maplibre-gl.mjs'), import('/vendor/basemaps.mjs'), css, pm
  ]);
  if (!protocol) {
   const nextProtocol = new globalThis.pmtiles.Protocol();
   gl.addProtocol('pmtiles', nextProtocol.tile);
   protocol = nextProtocol;
  }
  return {gl, basemap};
 })().catch(error => { assetsPromise = null; throw error; });
 return assetsPromise;
}

function validPoint(lat, lon) {
 return lat !== null && lat !== '' && lon !== null && lon !== '' &&
  Number.isFinite(+lat) && Number.isFinite(+lon) && Math.abs(+lat) <= 90 && Math.abs(+lon) <= 180;
}

// opts: {showServices=true, onSelect(kind, {lat,lon,label}), signal}.
// The signal also cancels initialization when the page is left before assets load.
export async function createMap(container, ctx, opts = {}) {
 const tr = (en, pt, es) => ({en,pt,es}[ctx.lang] || en);
 const message = (text, placeholder = false) => {
  container.replaceChildren();
  const note = document.createElement('p');
  note.className = placeholder ? 'map-placeholder' : 'map-message';
  note.textContent = text; note.setAttribute('role', 'status'); container.append(note);
 };
 container.classList.add('map-view');
 container.setAttribute('role', 'region');
 container.setAttribute('aria-label', tr('Offline street map','Mapa de ruas offline','Mapa de calles sin conexión'));
 message(tr('Loading offline map…','Carregando mapa offline…','Cargando mapa sin conexión…'));
 let map, observer, popup, theme, onTheme, destroyed = false;
 const markers = new Map();
 const listeners = [];
 const listen = (event, handler) => { map.on(event, handler); listeners.push([event, handler]); };
 const destroy = () => {
  if (destroyed) return;
  destroyed = true;
  opts.signal?.removeEventListener('abort', destroy);
  theme?.removeEventListener('change', onTheme);
  observer?.disconnect(); popup?.remove();
  for (const marker of markers.values()) marker.remove();
  for (const [event, handler] of listeners) map.off(event, handler);
  listeners.length = 0;
  markers.clear(); map?.remove();
 };
 opts.signal?.addEventListener('abort', destroy, {once:true});
 if (opts.signal?.aborted) { destroy(); return null; }
 try {
  const response = await fetch('/data/map.pmtiles', {method:'HEAD', signal:opts.signal, cache:'no-store'});
  if (destroyed) return null;
  if (response.status === 404) {
   destroy();
   message(tr('No street map on this drive yet. Run Update on the Drive page (with internet) to add it.',
    'Este drive ainda não tem mapa de ruas. Execute Atualizar na página Drive (com internet) para adicioná-lo.',
    'Esta unidad aún no tiene mapa de calles. Ejecuta Actualizar en la página Unidad (con internet) para añadirlo.'), true);
   return null;
  }
  if (!response.ok) throw new Error('Map unavailable');
  const [{gl, basemap}, status, data] = await Promise.all([
   loadAssets(), ctx.status().catch(() => ({})), ctx.data().catch(() => ({}))
  ]);
  if (destroyed) return null;
  const config = status.config || {}, home = ctx.home();
  theme = window.matchMedia('(prefers-color-scheme: dark)');
  const style = () => {
   const flavor = theme.matches ? 'dark' : 'light';
   return {version:8,
    glyphs:location.origin + '/data/map-assets/fonts/{fontstack}/{range}.pbf',
    sprite:location.origin + '/data/map-assets/sprites/v4/' + flavor,
    sources:{protomaps:{type:'vector', url:'pmtiles://' + location.origin + '/data/map.pmtiles',
     attribution:'© OpenStreetMap · Protomaps'}},
    layers:basemap.layers('protomaps', basemap.namedFlavor(flavor), {lang:['en','pt','es'].includes(ctx.lang) ? ctx.lang : 'en'})
   };
  };
  let bounds;
  const bbox = config.bbox;
  if (Array.isArray(bbox) && bbox.length === 4 && bbox.every(Number.isFinite) && bbox[0] < bbox[2] && bbox[1] < bbox[3]) {
   const dx = Math.max(.01, (bbox[2]-bbox[0])*.05), dy = Math.max(.01, (bbox[3]-bbox[1])*.05);
   bounds = [[Math.max(-180,bbox[0]-dx),Math.max(-85,bbox[1]-dy)],
    [Math.min(180,bbox[2]+dx),Math.min(85,bbox[3]+dy)]];
  }
  const place = config.place;
  const center = validPoint(place?.lat, place?.lon) ? [+place.lon,+place.lat] :
   home ? [home.lon,home.lat] : bounds ? [(bbox[0]+bbox[2])/2,(bbox[1]+bbox[3])/2] : [0,0];
  container.replaceChildren();
  const canvas = document.createElement('div'); canvas.className = 'map-canvas'; container.append(canvas);
  map = new gl.Map({container:canvas, center, zoom:12, maxBounds:bounds, style:style(), attributionControl:false});
  map.addControl(new gl.NavigationControl(), 'top-right');
  map.addControl(new gl.ScaleControl({unit:'metric'}), 'bottom-left');
  map.addControl(new gl.AttributionControl({compact:false}), 'bottom-right');
  const legend = document.createElement('details'); legend.className = 'map-legend';
  const summary = document.createElement('summary');
  const legendText = () => { summary.textContent = map.getZoom() < 12
   ? tr('Services · zoom in to see them','Serviços · aproxime para ver','Servicios · acerca para verlos')
   : tr('Services','Serviços','Servicios'); };
  legendText(); map.on('zoomend', legendText);
  legend.append(summary);
  const categoryLabel = cat => {
   const label = data.categories?.[cat];
   return label ? (typeof label === 'string' ? label : label[ctx.lang] || label.en || cat) :
    (categoryNames[cat]?.[{en:0,pt:1,es:2}[ctx.lang] ?? 0] || cat);
  };
  for (const [cat, color] of Object.entries(colors)) {
   const row = document.createElement('div'), dot = document.createElement('i');
   dot.style.backgroundColor = color; dot.setAttribute('aria-hidden','true');
   row.append(dot, document.createTextNode(categoryLabel(cat))); legend.append(row);
  }
  container.append(legend);
  // Read raw rows through their field declaration, never the shell's positional projection.
  const fields = data.fields?.services || [];
  const features = (data.services || []).flatMap(row => {
   const s = Array.isArray(row) ? Object.fromEntries(fields.map((field,i) => [field,row[i]])) : row;
   if (!s || !validPoint(s.lat,s.lon)) return [];
   return [{type:'Feature', geometry:{type:'Point',coordinates:[+s.lon,+s.lat]}, properties:{
    cat:s.cat || '', name:s.name || '', address:s.address || s.addr || '', bairro:s.bairro || '',
    city:s.city || '', phone:s.phone || ''
   }}];
  });
  const services = {type:'FeatureCollection', features};
  let route = {type:'FeatureCollection',features:[]}, servicesOn = opts.showServices !== false;
  const accent = () => getComputedStyle(container).getPropertyValue('--accent').trim() || '#176b5b';
  function addLayers() {
   if (destroyed) return;
   map.addSource('drive-services', {type:'geojson', data:services});
   map.addLayer({id:'drive-services', type:'circle', source:'drive-services', minzoom:12,
    layout:{visibility:servicesOn ? 'visible' : 'none'}, paint:{
     'circle-radius':['interpolate',['linear'],['zoom'],12,4,16,7],
     'circle-color':['match',['get','cat'],...Object.entries(colors).flat(),'#738783'],
     'circle-stroke-color':theme.matches ? '#15201e' : '#ffffff', 'circle-stroke-width':1.5
    }});
   map.addSource('drive-route', {type:'geojson', data:route});
   map.addLayer({id:'drive-route-casing', type:'line', source:'drive-route',
    layout:{'line-cap':'round','line-join':'round'},
    paint:{'line-color':theme.matches ? '#101b19' : '#ffffff', 'line-width':10}});
   map.addLayer({id:'drive-route-line', type:'line', source:'drive-route',
    layout:{'line-cap':'round','line-join':'round'}, paint:{'line-color':accent(),'line-width':6}});
  }
  listen('style.load', addLayers);
  onTheme = () => { if (!destroyed) map.setStyle(style()); };
  theme.addEventListener('change', onTheme);
  function setMarker(kind, lat, lon, label) {
   if (destroyed) return;
   markers.get(kind)?.remove(); markers.delete(kind);
   if (!validPoint(lat,lon)) return;
   const pin = document.createElement('button'); pin.type = 'button';
   pin.className = 'map-pin map-pin-' + (kind === 'home' ? 'home' : kind === 'from' ? 'from' : 'to');
   pin.textContent = kind === 'home' ? '⌂' : kind === 'from' ? 'A' : 'B';
   const title = (kind === 'home' ? tr('Home','Casa','Casa') : kind === 'from' ?
    tr('From','De','Desde') : tr('To','Até','Hasta')) + ': ' + (label || `${lat},${lon}`);
   pin.setAttribute('aria-label',title); pin.title = title;
   markers.set(kind, new gl.Marker({element:pin}).setLngLat([+lon,+lat])
    .setPopup(new gl.Popup({maxWidth:'280px'}).setText(title)).addTo(map));
  }
  function clearRoute() {
   route = {type:'FeatureCollection',features:[]};
   if (destroyed) return;
   map.getSource('drive-route')?.setData(route);
   for (const kind of ['from','to']) { markers.get(kind)?.remove(); markers.delete(kind); }
  }
  function showRoute(shape, from, to) {
   if (destroyed) return;
   const coordinates = (shape || []).filter(p => Array.isArray(p) && validPoint(p[0],p[1])).map(p => [+p[1],+p[0]]);
   route = {type:'FeatureCollection', features:coordinates.length > 1 ?
    [{type:'Feature',properties:{},geometry:{type:'LineString',coordinates}}] : []};
   map.getSource('drive-route')?.setData(route);
   if (from) setMarker('from',from.lat,from.lon,from.label);
   if (to) setMarker('to',to.lat,to.lon,to.label);
   const points = coordinates.length ? coordinates : [from,to].filter(p => p && validPoint(p.lat,p.lon)).map(p => [+p.lon,+p.lat]);
   if (points.length) {
    const extent = points.reduce((b,p) => b.extend(p), new gl.LngLatBounds(points[0],points[0]));
    map.fitBounds(extent,{padding:48,maxZoom:16,duration:0});
   }
  }
  function showServices(on) {
   servicesOn = !!on; legend.hidden = !servicesOn;
   if (!destroyed && map.getLayer('drive-services')) map.setLayoutProperty('drive-services','visibility',servicesOn ? 'visible' : 'none');
   popup?.remove();
  }
  function select(kind, point) {
   popup?.remove(); setMarker(kind,point.lat,point.lon,point.label); opts.onSelect?.(kind,point);
  }
  function action(parent, text, kind, point) {
   const button = document.createElement('button'); button.type = 'button'; button.textContent = text;
   button.addEventListener('click', () => select(kind,point)); parent.append(button);
  }
  listen('click', event => {
   if (event.originalEvent?.target?.closest?.('.map-pin')) return;
   const hit = servicesOn && map.getLayer('drive-services') ? map.queryRenderedFeatures(event.point,{layers:['drive-services']})[0] : null;
   const content = document.createElement('div'); content.className = 'map-popup';
   const heading = document.createElement('h3'); content.append(heading);
   let point;
   if (hit) {
    const s = hit.properties, [lon,lat] = hit.geometry.coordinates;
    point = {lat,lon,label:s.name}; heading.textContent = s.name;
    const category = document.createElement('p'); category.textContent = categoryLabel(s.cat); content.append(category);
    const address = document.createElement('p');
    address.textContent = [s.address,s.bairro,s.city].filter(Boolean).join(' · ') || tr('Address unavailable','Endereço indisponível','Dirección no disponible');
    content.append(address);
    if (s.phone) {
     const tel = document.createElement('a'); tel.textContent = s.phone;
     tel.href = 'tel:' + String(s.phone).replace(/[^+\d*#,;]/g,''); content.append(tel);
    }
    action(content,tr('Route here','Rota até aqui','Ruta hasta aquí'),'to',point);
   } else {
    const {lat,lng:lon} = event.lngLat;
    point = {lat:+lat.toFixed(6),lon:+lon.toFixed(6),label:tr('Point on map','Ponto no mapa','Punto en el mapa') + ` (${lat.toFixed(2)}, ${lon.toFixed(2)})`};
    heading.textContent = point.label;
    action(content,tr('Directions from here','Rotas a partir daqui','Rutas desde aquí'),'from',point);
    action(content,tr('Directions to here','Rotas até aqui','Rutas hasta aquí'),'to',point);
   }
   popup?.remove(); popup = new gl.Popup({maxWidth:'300px'}).setLngLat([point.lon,point.lat]).setDOMContent(content).addTo(map);
  });
  listen('mousemove', event => {
   const hit = servicesOn && map.getLayer('drive-services') && map.queryRenderedFeatures(event.point,{layers:['drive-services']}).length;
   map.getCanvas().style.cursor = hit ? 'pointer' : '';
  });
  showServices(servicesOn);
  if (home) setMarker('home',home.lat,home.lon,home.label);
  observer = new ResizeObserver(() => { if (!destroyed) map.resize(); }); observer.observe(container);
  return {map, showRoute, clearRoute, setMarker, showServices, destroy};
 } catch (error) {
  const cancelled = destroyed || opts.signal?.aborted;
  destroy();
  if (!cancelled) message(tr('The offline map could not open. You can still get directions below.',
   'Não foi possível abrir o mapa offline. Você ainda pode calcular rotas abaixo.',
   'No se pudo abrir el mapa sin conexión. Puedes calcular rutas abajo.'), true);
  return null;
 }
}
