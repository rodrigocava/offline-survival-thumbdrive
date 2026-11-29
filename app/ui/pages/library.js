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
  el.innerHTML=`<h1>${tr('Offline library','Biblioteca offline','Biblioteca sin conexión')}</h1><form id="library-form" class="card"><label for="library-query">${tr('Search the books on this drive','Pesquisar nos livros deste pendrive','Buscar en los libros de este USB')}</label><div class="input-row"><input type="search" id="library-query" required><button class="primary">${tr('Search','Pesquisar','Buscar')}</button></div><p class="muted">${tr('Title suggestions also find books without a full-text index.','Sugestões de títulos também encontram livros sem índice de texto completo.','Las sugerencias de títulos también encuentran libros sin índice de texto completo.')}</p></form>
  <section id="title-section" hidden><h2>${tr('Title suggestions','Sugestões de títulos','Sugerencias de títulos')}</h2><div id="title-results" class="link-list" aria-live="polite"></div></section>
  <section id="search-section" hidden><h2>${tr('Search results','Resultados da pesquisa','Resultados de búsqueda')}</h2><div id="library-results" class="link-list" aria-live="polite"></div></section>
  <section id="reader" hidden><div class="page-heading"><h2 id="article-title"></h2><button id="close-reader">${tr('Close article','Fechar artigo','Cerrar artículo')}</button></div><iframe id="article-frame" title="${tr('Offline article','Artigo offline','Artículo sin conexión')}" sandbox="allow-same-origin allow-scripts allow-forms allow-popups allow-popups-to-escape-sandbox"></iframe></section>
  <section><h2>${tr('Books on this drive','Livros neste pendrive','Libros en este USB')}</h2><div id="books" class="grid">${tr('Loading…','Carregando…','Cargando…')}</div></section>`;
  const $=s=>el.querySelector(s);
  // Books are shown straight from kiwix-serve's own origin (127.0.0.1:8090), not through /kiwix:
  // some books are small JS apps, and a separate origin lets their scripts run without reaching this app.
  const direct=href=>'http://127.0.0.1:8090'+href.replace(/^\/kiwix(?=\/)/,'');
  function open(href,title){$('#reader').hidden=false;$('#article-title').textContent=title;$('#article-frame').src=direct(href);$('#reader').scrollIntoView({behavior:'smooth',block:'start'});}
  function links(target,items){target.replaceChildren();for(const item of items){const row=document.createElement('article');row.className='search-result';const a=document.createElement('a');a.href=item.href;a.textContent=item.title;a.onclick=e=>{e.preventDefault();open(item.href,item.title);};row.append(a);const p=document.createElement('p');p.className='muted';p.textContent=item.snippet || item.book || '';row.append(p);target.append(row);}}
  $('#close-reader').onclick=()=>{$('#reader').hidden=true;$('#article-frame').removeAttribute('src');$('#library-query').focus();};
  const setup=Promise.allSettled([catalog(localFetch),ctx.status()]).then(results=>{
   if(disposed)return;
   if(results[1].status==='fulfilled')kitLang=language3(results[1].value.config?.lang);
   if(results[0].status==='rejected'){$('#books').textContent=results[0].reason.message;return;}
   books=results[0].value;$('#books').replaceChildren();
   for(const book of books){const card=document.createElement('article');card.className='card';const h=document.createElement('h3');h.textContent=book.title;const p=document.createElement('p');p.className='muted';p.textContent=[book.lang,plain(book.summary)].filter(Boolean).join(' · ');const a=document.createElement('a');a.className='button';a.href=book.href;a.textContent=tr('Browse','Explorar','Explorar');a.onclick=e=>{e.preventDefault();open(book.href,book.title);};card.append(h,p,a);$('#books').append(card);}
   if(!books.length)$('#books').textContent=tr('No books installed. Open Drive to update your kit.','Nenhum livro instalado. Abra Pendrive para atualizar o kit.','No hay libros instalados. Abre USB para actualizar el kit.');
  });
  async function suggest(q){
   suggestCtl?.abort();const ctl=new AbortController();suggestCtl=ctl;
   await setup;if(disposed||ctl.signal.aborted)return;
   const matching=books;
   try{const items=await titleSuggestions(q,matching,(path)=>localFetch(path,{signal:ctl.signal}));if(disposed||ctl.signal.aborted||$('#library-query').value.trim()!==q)return;
    $('#title-section').hidden=false;links($('#title-results'),items);if(!items.length)$('#title-results').textContent=tr('No matching titles.','Nenhum título encontrado.','No se encontraron títulos.');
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
