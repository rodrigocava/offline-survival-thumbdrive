import {kiwixPath,language3} from '../app.js';
const segment = value => { try { return encodeURIComponent(decodeURIComponent(value)); } catch { return encodeURIComponent(value); } };
const plain = html => new DOMParser().parseFromString(String(html || ''),'text/html').body.textContent.trim();
export async function catalog(fetcher=fetch) {
 const response=await fetcher('/kiwix/catalog/v2/entries?count=-1');
 if(!response.ok)throw new Error(`Library: ${response.status} ${response.statusText}`);
 const doc=new DOMParser().parseFromString(await response.text(),'application/xml');
 if(doc.querySelector('parsererror'))throw new Error('Library catalog could not be read.');
 return [...doc.getElementsByTagNameNS('*','entry')].map(entry=>{
  const text=name=>entry.getElementsByTagNameNS('*',name)[0]?.textContent.trim() || '';
  const links=[...entry.getElementsByTagNameNS('*','link')];
  let href=links.map(l=>kiwixPath(l.getAttribute('href'))).find(Boolean);
  const name=text('name') || (href?decodeURIComponent(href.split('/')[3]):'');
  if(!href && name)href='/kiwix/content/'+encodeURIComponent(name)+'/';
  return {title:text('title') || name,name,lang:text('language'),summary:text('summary'),href};
 }).filter(book=>book.href);
}
export async function titleSuggestions(query,books,fetcher=fetch,limit=30) {
 const out=[];let index=0;
 async function worker(){
  while(index<books.length){const book=books[index++];
   try{
    const r=await fetcher('/kiwix/suggest?'+new URLSearchParams({content:book.name,term:query,count:'4'}));if(!r.ok)continue;
    const data=await r.json(); const items=Array.isArray(data?.[1])?data[1]:Array.isArray(data)?data:data.suggestions || [];
    for(const item of items){
     if(item.kind && item.kind!=='path')continue;
     const value=typeof item==='string'?item:item.path || item.value || item.title;
     if(!value)continue;
     const href=/^(?:\/kiwix)?\/content\//.test(value)?kiwixPath(value):kiwixPath('/kiwix/content/'+encodeURIComponent(book.name)+'/'+String(value).replace(/^\//,'').split('/').map(segment).join('/'));
     if(href)out.push({title:plain(typeof item==='string'?item:item.label || item.value || item.title || value),href,book:book.title});
    }
   }catch(e){if(e.name==='AbortError')throw e;}
  }
 }
 await Promise.all(Array.from({length:Math.min(4,books.length)},worker));return out.slice(0,limit);
}
export function parseSearch(html,base='/kiwix/search') {
 const doc=new DOMParser().parseFromString(html,'text/html'),seen=new Set(),out=[];
 for(const a of doc.querySelectorAll('a[href]')){
  const href=kiwixPath(a.getAttribute('href'),base);if(!href || seen.has(href))continue;
  const title=a.textContent.trim();if(!title)continue;seen.add(href);
  const row=a.closest('li,.search-result,.result,article') || a.parentElement?.parentElement;
  const snippet=row?.querySelector('.snippet,.description,.searchresult,.search-result-snippet,.result-description,p')?.textContent || row?.textContent || '';
  out.push({title,href,snippet:snippet.replace(/\s+/g,' ').trim().replace(title,'').slice(0,500)});
 }
 return out;
}
let cleanup=()=>{};
export default {
 id:'library',icon:'▤',title:{en:'Library',pt:'Biblioteca',es:'Biblioteca'},destroy(){cleanup();},
 async render(el,ctx){
  const tr=(en,pt,es)=>ctx.t({en,pt,es});let disposed=false,books=[],kitLang='',timer,searchCtl,suggestCtl,searchTicket=0;
  const controller=new AbortController();
  cleanup=()=>{disposed=true;controller.abort();searchCtl?.abort();suggestCtl?.abort();clearTimeout(timer);};
  const localFetch=(path,options={})=>fetch(path,{...options,signal:options.signal || controller.signal});
  el.innerHTML=`<div class="library-layout">
  <aside class="library-side" aria-label="${tr('Books and search','Livros e pesquisa','Libros y búsqueda')}">
   <h1>${tr('Library','Biblioteca','Biblioteca')}</h1>
   <form id="library-form" role="search"><label class="sr-only" for="library-query">${tr('Search the books on this drive','Pesquisar nos livros deste pendrive','Buscar en los libros de este USB')}</label><div class="input-row"><input type="search" id="library-query" required placeholder="${tr('Search all books…','Pesquisar em todos os livros…','Buscar en todos los libros…')}"><button class="primary">${tr('Search','Pesquisar','Buscar')}</button></div></form>
   <section id="title-section" hidden><h2>${tr('Titles','Títulos','Títulos')}</h2><div id="title-results" class="library-list" aria-live="polite"></div></section>
   <section id="search-section" hidden><div class="library-list-head"><h2>${tr('Search results','Resultados','Resultados')}</h2><button type="button" id="clear-search" class="link-button">${tr('Clear','Limpar','Borrar')}</button></div><div id="library-results" class="library-list" aria-live="polite"></div></section>
   <section id="books-section"><h2>${tr('Books on this drive','Livros neste pendrive','Libros en este USB')}</h2><div id="books" class="library-list">${tr('Loading…','Carregando…','Cargando…')}</div></section>
  </aside>
  <section id="reader" class="library-reader" aria-labelledby="article-title">
   <div class="reader-bar"><button type="button" id="close-reader" class="reader-back">← ${tr('Books','Livros','Libros')}</button><h2 id="article-title">${tr('Pick a book','Escolha um livro','Elige un libro')}</h2><a id="reader-tab" class="button" target="_blank" rel="noopener" hidden>${tr('Open in new tab','Abrir em nova aba','Abrir en pestaña nueva')} ↗</a></div>
   <div id="reader-empty" class="reader-empty"><p>${tr('Choose a book on the left to start reading, or search across all of them. Everything here works offline.','Escolha um livro à esquerda para começar a ler, ou pesquise em todos. Tudo aqui funciona offline.','Elige un libro a la izquierda para empezar a leer, o busca en todos. Todo funciona sin conexión.')}</p></div>
   <iframe id="article-frame" hidden title="${tr('Offline article','Artigo offline','Artículo sin conexión')}" sandbox="allow-same-origin allow-scripts allow-forms allow-popups allow-popups-to-escape-sandbox"></iframe>
  </section>
  </div>`;
  const $=s=>el.querySelector(s);
  // Books are shown straight from kiwix-serve's own origin (127.0.0.1:8090), not through /kiwix:
  // some books are small JS apps, and a separate origin lets their scripts run without reaching this app.
  const direct=href=>'http://127.0.0.1:8090'+href.replace(/^\/kiwix(?=\/)/,'');
  let current='';
  function mark(){for(const a of el.querySelectorAll('.library-list a'))a.toggleAttribute('aria-current',a.getAttribute('href')===current);}
  function open(href,title){
   current=href;el.querySelector('.library-layout').classList.add('reading');
   $('#article-title').textContent=title;$('#reader-empty').hidden=true;
   const frame=$('#article-frame');frame.hidden=false;frame.src=direct(href);
   $('#reader-tab').href=direct(href);$('#reader-tab').hidden=false;mark();
   try{history.replaceState(null,'','#/library?'+new URLSearchParams({open:href,title}));}catch{}
   if(matchMedia('(max-width:1000px)').matches)$('#reader').scrollIntoView({block:'start'});   // narrow: the reader replaces the list
  }
  function item(target,{href,title,sub}){const a=document.createElement('a');a.href=href;a.onclick=e=>{e.preventDefault();open(href,title);};const b=document.createElement('strong');b.textContent=title;a.append(b);if(sub){const s=document.createElement('span');s.textContent=sub;a.append(s);}target.append(a);}
  function links(target,items){target.replaceChildren();for(const i of items)item(target,{href:i.href,title:i.title,sub:i.snippet || i.book || ''});mark();}
  $('#close-reader').onclick=()=>{el.querySelector('.library-layout').classList.remove('reading');$('#library-query').focus();};
  $('#clear-search').onclick=()=>{$('#library-query').value='';$('#search-section').hidden=true;$('#title-section').hidden=true;searchCtl?.abort();suggestCtl?.abort();};
  if(ctx.params.get('open')?.startsWith('/kiwix/'))open(ctx.params.get('open'),ctx.params.get('title') || '');
  const setup=Promise.allSettled([catalog(localFetch),ctx.status()]).then(results=>{
   if(disposed)return;
   if(results[1].status==='fulfilled')kitLang=language3(results[1].value.config?.lang);
   if(results[0].status==='rejected'){$('#books').textContent=results[0].reason.message;return;}
   books=results[0].value;$('#books').replaceChildren();
   for(const book of books)item($('#books'),{href:book.href,title:book.title,sub:[book.lang,plain(book.summary)].filter(Boolean).join(' · ')});mark();
   if(!books.length)$('#books').textContent=tr('No books installed. Open Drive to update your kit.','Nenhum livro instalado. Abra Pendrive para atualizar o kit.','No hay libros instalados. Abre USB para actualizar el kit.');
  });
  async function suggest(q){
   suggestCtl?.abort();const ctl=new AbortController();suggestCtl=ctl;
   await setup;if(disposed||ctl.signal.aborted)return;
   const matching=books;
   try{const items=await titleSuggestions(q,matching,(path)=>localFetch(path,{signal:ctl.signal}));if(disposed||ctl.signal.aborted||$('#library-query').value.trim()!==q)return;
    $('#title-section').hidden=!items.length;links($('#title-results'),items);   // no titles → no empty section
   }catch(e){if(e.name!=='AbortError'&&!disposed)$('#title-results').textContent=e.message;}
  }
  $('#library-query').oninput=()=>{clearTimeout(timer);suggestCtl?.abort();const q=$('#library-query').value.trim();if(q.length<2){$('#title-section').hidden=true;return;}timer=setTimeout(()=>suggest(q),250);};
  $('#library-form').onsubmit=async e=>{
   e.preventDefault();const q=$('#library-query').value.trim();if(!q)return;const ticket=++searchTicket;
   searchCtl?.abort();const ctl=new AbortController();searchCtl=ctl;
   $('#search-section').hidden=false;$('#library-results').textContent=tr('Searching…','Pesquisando…','Buscando…');
   await setup;if(disposed||ctl.signal.aborted)return;
   const params=new URLSearchParams({pattern:q});if(kitLang)params.set('books.filter.lang',kitLang);
   suggest(q);
   try{const response=await localFetch('/kiwix/search?'+params,{signal:ctl.signal});if(!response.ok)throw new Error(tr('Library unavailable','Biblioteca indisponível','Biblioteca no disponible')+` (${response.status})`);
    const items=parseSearch(await response.text());if(disposed||ticket!==searchTicket)return;
    links($('#library-results'),items);if(!items.length)$('#library-results').textContent=tr('No full-text results. Try title suggestions or fewer keywords.','Sem resultados de texto completo. Tente as sugestões de títulos ou menos palavras.','Sin resultados de texto completo. Prueba las sugerencias de títulos o menos palabras.');
   }catch(e){if(!disposed&&ticket===searchTicket&&e.name!=='AbortError')$('#library-results').textContent=e.message;}
  };
  await setup;
 }
};
